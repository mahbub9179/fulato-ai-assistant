"""Multi-step tasks: understand the goal, plan steps, run each step with the same brain and tools as the chat,
check every result, retry a failed step, and keep the whole state on disk.

Built on the existing pieces, not beside them:
  - brain._loop runs the tools (customer allowlist, emergency stop and owner approval are enforced there);
  - the step runs as the account that asked (tools.who), so a customer's task can never touch the owner's PC;
  - in a task every sensitive tool (run_command, write_text_file, power) needs the owner's OK, even on this PC.
Limits: at most MAX_STEPS steps, MAX_ROUNDS tool rounds per step, STEP_SECONDS per step, TASK_SECONDS per task,
RETRIES retries per step, MAX_OPEN open tasks per account. One task runs at a time; the rest wait in the queue.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import threading
import time
import uuid
from types import SimpleNamespace

from . import providers, tools
from .config import DATA

log = logging.getLogger(__name__)
ROOT = DATA / "tasks"
MAX_STEPS, MAX_ROUNDS, RETRIES, MAX_OPEN = 8, 8, 1, 3
STEP_SECONDS, TASK_SECONDS = 240, 1200
RETRY_WAIT = 5  # seconds before a step is tried again after an error
OPEN = ("queued", "planning", "running")


class SlowStep(Exception):
    """One step took too long: it may be tried again, the task goes on."""


class Stopped(Exception):
    """The task was cancelled or ran out of time."""


# ── storage: one JSON file per task, per account ─────────────────────────────
def _dir(uid: str):
    d = ROOT / (re.sub(r"[^a-zA-Z0-9_-]", "", uid) or "owner")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _save(t: dict) -> None:
    p = _dir(t["uid"]) / f"{t['id']}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def get(uid: str, tid: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{12}", tid or ""):
        raise ValueError("Unknown task.")
    p = _dir(uid) / f"{tid}.json"
    if not p.exists():
        raise ValueError("That task does not exist.")
    return json.loads(p.read_text(encoding="utf-8"))


def listing(uid: str) -> list[dict]:
    out = []
    for p in _dir(uid).glob("*.json"):
        try:
            t = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append({k: t[k] for k in ("id", "goal", "status", "created", "updated", "model")}
                   | {"steps": len(t["steps"]), "done": sum(s["status"] == "done" for s in t["steps"])})
    return sorted(out, key=lambda x: -x["created"])[:50]


# ── the engine ───────────────────────────────────────────────────────────────
class Engine:
    def __init__(self, asst):
        self.asst = asst
        self.q: queue.Queue = queue.Queue()
        self.cancelled: set[str] = set()
        self._recover()
        threading.Thread(target=self._worker, daemon=True, name="tasks").start()

    def _recover(self) -> None:
        """Tasks that were open when FULATO stopped are marked as interrupted, never silently re-run."""
        if not ROOT.exists():
            return
        for p in ROOT.glob("*/*.json"):
            try:
                t = json.loads(p.read_text(encoding="utf-8"))
                if t["status"] in OPEN:
                    t["status"] = "interrupted"
                    self._log(t, "FULATO was restarted while this task was open. Start it again if you still want it.")
                    _save(t)
            except Exception:
                log.exception("task recovery failed for %s", p)

    # public ------------------------------------------------------------------
    def submit(self, user: dict, remote: bool, goal: str, model: str) -> dict:
        goal = goal.strip()[:2000]
        if len(goal) < 4:
            raise ValueError("Describe the task in a few words.")
        uid = user["id"]
        if sum(x["status"] in OPEN for x in listing(uid)) >= MAX_OPEN:
            raise ValueError(f"You already have {MAX_OPEN} tasks open. Wait for one to finish or cancel one.")
        t = {"id": uuid.uuid4().hex[:12], "uid": uid, "goal": goal, "model": model or "auto", "status": "queued",
             "created": time.time(), "updated": time.time(), "steps": [], "result": "", "log": [],
             "who": {"id": uid, "role": user.get("role", "user"), "first": user.get("first", ""), "remote": remote}}
        self._log(t, "Queued.")
        _save(t)
        self.q.put((uid, t["id"]))
        self._emit(t)
        return t

    def cancel(self, uid: str, tid: str) -> dict:
        t = get(uid, tid)
        if t["status"] not in OPEN:
            raise ValueError("This task is not running.")
        self.cancelled.add(tid)
        if t["status"] == "queued":  # not started yet: stop it now
            t["status"] = "cancelled"
            self._log(t, "Cancelled before it started.")
            _save(t)
            self._emit(t)
        return t

    def again(self, uid: str, tid: str) -> dict:
        """Go on with a task that did not finish: the same plan, from the first step that is not done."""
        t = get(uid, tid)
        if t["status"] in OPEN or t["status"] == "done":
            raise ValueError("Only a task that did not finish can be tried again.")
        if sum(x["status"] in OPEN for x in listing(uid)) >= MAX_OPEN:
            raise ValueError(f"You already have {MAX_OPEN} tasks open. Wait for one to finish or cancel one.")
        t["status"], t["result"] = "queued", ""
        self._log(t, "Trying again from the first step that is not done.")
        _save(t)
        self.q.put((uid, tid))
        self._emit(t)
        return t

    # worker ------------------------------------------------------------------
    def _worker(self) -> None:
        while True:
            uid, tid = self.q.get()
            try:
                t = get(uid, tid)
                if t["status"] != "queued":
                    continue
                self._run(t)
            except Exception:
                log.exception("task %s crashed", tid)
            finally:
                self.cancelled.discard(tid)

    def _run(self, t: dict) -> None:
        w = t["who"]
        token = tools._WHO.set({"uid": w["id"], "admin": w["role"] == "admin", "name": w["first"],
                                "remote": w["remote"], "task": True})  # the account that asked, in this thread
        start = time.time()

        def check(step_start: float | None = None) -> None:
            if t["id"] in self.cancelled:
                raise Stopped("Cancelled by the user.")
            if time.time() - start > TASK_SECONDS:
                raise Stopped(f"The task took longer than {TASK_SECONDS // 60} minutes.")
            if step_start and time.time() - step_start > STEP_SECONDS:
                raise SlowStep(f"The step took longer than {STEP_SECONDS // 60} minutes")
        try:
            brain = self.asst.brain
            model = self._model(t, brain)
            online = self.asst.online()
            names = [f.__name__ for f in brain._tools(online)]
            t["status"] = "planning"
            self._log(t, f"Planning with {model}.")
            self._save_emit(t)
            if t["steps"]:  # tried again: keep the plan and what is finished
                for s in t["steps"]:
                    if s["status"] != "done":
                        s.update(status="pending", result="", attempts=0, notes="", tools=[])
            else:
                with self.asst._lock:
                    plan = self._plan(brain, model, t["goal"], names)
                t["steps"] = [{"n": i + 1, "title": s, "status": "pending", "result": "", "attempts": 0, "notes": ""}
                              for i, s in enumerate(plan)]
            t["status"] = "running"
            self._log(t, f"Plan: {len(t['steps'])} step(s).")
            self._save_emit(t)
            for s in t["steps"]:
                if s["status"] == "done":
                    continue
                check()
                self._step(t, s, brain, model, online, check)
                if s["status"] != "done":
                    raise Stopped(f"Step {s['n']} could not be completed: {s['notes'] or 'no result'}")
            with self.asst._lock:
                t["result"] = self._summary(brain, model, t)
            t["status"] = "done"
            self._log(t, "Finished.")
        except Stopped as e:
            t["status"] = "cancelled" if "Cancelled" in str(e) else "failed"
            for s in t["steps"]:
                if s["status"] in ("pending", "running"):
                    s["status"] = "skipped" if s["status"] == "pending" else "failed"
            self._log(t, str(e))
            t["result"] = t["result"] or self._partial(t, str(e))
        except Exception as e:
            log.exception("task failed")
            from .workspace import readable
            why = readable(e)
            t["status"] = "failed"
            for s in t["steps"]:
                if s["status"] in ("pending", "running"):
                    s["status"] = "skipped" if s["status"] == "pending" else "failed"
            self._log(t, f"Error: {why}")
            t["result"] = self._partial(t, why)
        finally:
            tools._WHO.reset(token)
            self._save_emit(t)

    def _model(self, t: dict, brain) -> str:
        if t["model"] in ("", "auto"):
            return brain.model
        from .workspace import pick_model
        return pick_model(t["model"], brain.model, False, self.asst.online())[0]  # exactly the chosen one

    def _step(self, t, s, brain, model, online, check) -> None:
        done = [f"Step {x['n']} ({x['title']}): {x['result'][:1200]}" for x in t["steps"] if x["status"] == "done"]
        feedback = ""
        for attempt in range(RETRIES + 1):
            s["status"], s["attempts"] = "running", attempt + 1
            self._log(t, f"Step {s['n']}: {s['title']}" + (f" (try {attempt + 1})" if attempt else ""))
            self._save_emit(t)
            began = time.time()
            msgs = [{"role": "system", "content": brain.system_prompt(online)},
                    {"role": "system", "content": "You are carrying out ONE step of a larger task for the user. Use "
                     "your tools when the step needs real information or an action, and call them IN THIS REPLY: "
                     "never say you will do it later, and never pretend a tool ran. Put every detail the task asks "
                     "for into the tool's arguments (for example the full text of a note). When the step is done, "
                     "reply with the concrete result (numbers, names, links, file paths). If you cannot do it, say "
                     "exactly why. Use ONLY facts that are in tool results or earlier steps' results: if a source "
                     "is only a headline, say only what the headline says and never fill in details yourself."
                     "\n\nTHE WHOLE TASK: " + t["goal"] +
                     ("\n\nRESULTS OF EARLIER STEPS:\n" + "\n".join(done) if done else "") +
                     f"\n\nThe user's next message is step {s['n']} of {len(t['steps'])}; do only that step." +
                     (f"\n\nYour last try was not accepted: {feedback}. Fix that." if feedback else "")},
                    {"role": "user", "content": s["title"]}]
            with self.asst._lock:
                first = len(msgs)
                brain.acted = []
                try:
                    result = brain._loop(msgs, model, online, rounds=MAX_ROUNDS, stop=lambda: check(began), ground=not done)
                except Stopped:
                    raise
                except Exception as e:
                    from .workspace import readable
                    feedback = str(e) if isinstance(e, SlowStep) else readable(e)
                    s["status"], s["notes"] = "failed", feedback
                    self._log(t, f"Step {s['n']} did not work: {feedback}")
                    self._save_emit(t)
                    if brain.acted:  # it already did something, for example sent a message: doing it twice is worse
                        s["notes"] += f". It is not repeated by itself, because this was already done: {', '.join(brain.acted)}"
                        return
                    check()
                    if attempt < RETRIES and not isinstance(e, SlowStep):
                        time.sleep(RETRY_WAIT)
                    continue
                result = re.sub(r"<think>.*?</think>", "", result or "", flags=re.S).strip()
                ran = self._tool_runs(msgs[first:])
                result = self._fix_links(result, "\n".join(r["output"] for r in ran) + "\n" + "\n".join(done))
                verdict = self._verify(brain, model, t["goal"], s["title"], result, ran, done)
            s["result"], s["tools"] = result[:4000], ran[:12]
            if verdict["ok"]:
                s["status"], s["notes"] = "done", verdict.get("reason", "")
                self._log(t, f"Step {s['n']} verified.")
                self._save_emit(t)
                return
            feedback = verdict.get("reason") or "the result does not complete the step"
            if not ran:
                feedback += ". No tool was called: call the right tool now instead of describing what you would do"
            s["status"], s["notes"] = "failed", feedback
            self._log(t, f"Step {s['n']} not verified: {feedback}")
            self._save_emit(t)

    # model calls --------------------------------------------------------------
    def _chat(self, brain, model: str, msgs: list, as_json: bool = False) -> str:
        if providers.is_api_model(model):
            text = providers.chat(model, msgs, [], temperature=0.1).message.content or ""
        else:
            text = brain.client.chat(model=model, messages=msgs, think=False, keep_alive="30m",
                                     **({"format": "json"} if as_json else {}),
                                     options={"temperature": 0.1, "num_ctx": 16384}).message.content or ""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()

    @staticmethod
    def _json(text: str):
        m = re.search(r"\{.*\}|\[.*\]", text, re.S)
        if not m:
            raise ValueError("no JSON")
        return json.loads(m.group(0))

    def _plan(self, brain, model, goal, names) -> list[str]:
        msgs = [{"role": "system", "content": "You plan tasks for an AI assistant. Break the user's task into the "
                 f"fewest steps (1 to {MAX_STEPS}; simple tasks need only 1 or 2). Each step is a short plain-language "
                 "sentence saying what to do and with which details, never a tool or function name. Only steps the "
                 "user asked for: never add saving files, opening apps or anything else they did not ask for. "
                 "(For your information, the assistant's tools are: " + ", ".join(names) + ".) "
                 'Example: task "Find the weather in Dhaka and save a note about it" -> {"steps": ["Look up the '
                 'current weather in Dhaka", "Save a note with the weather and what it means for today"]}. '
                 'Reply only with JSON: {"steps": [...]}. Write the steps in the language of the task.'},
                {"role": "user", "content": goal}]
        for _ in range(2):
            try:
                steps = [str(x).strip() for x in self._json(self._chat(brain, model, msgs, True))["steps"] if str(x).strip()]
                if steps and not any(re.fullmatch(r"[a-z_]+(\(.*\))?", s) or s in names for s in steps):
                    return steps[:MAX_STEPS]
                msgs.append({"role": "user", "content": "Write each step as a sentence for a person, not tool names."})
            except Exception:
                continue
        return [goal]  # the model could not plan: do it as one step, honestly

    @staticmethod
    def _fix_links(text: str, sources: str) -> str:
        """Small models garble long links while copying them. Put back the real link from the sources when one
        clearly matches (a long shared beginning, and only one such link); unknown links are left for the check."""
        real = set(re.findall(r"https?://[^\s|)\]>\"']+", sources))

        def fix(m):
            url = m.group(0).rstrip(".,;:।)")
            if url in real:
                return m.group(0)
            def common(a, b):
                n = 0
                while n < min(len(a), len(b)) and a[n] == b[n]:
                    n += 1
                return n
            scored = sorted(((common(url, r), r) for r in real), reverse=True)
            if scored and scored[0][0] >= 48 and (len(scored) == 1 or scored[1][0] < scored[0][0]):
                return m.group(0).replace(url, scored[0][1])
            return m.group(0)
        return re.sub(r"https?://[^\s|)\]>\"']+", fix, text)

    @staticmethod
    def _tool_runs(new: list) -> list[dict]:
        """The tools this step really called, with their real arguments and outputs (from the conversation)."""
        runs, calls = [], []
        for m in new:
            tc = getattr(m, "tool_calls", None) or (m.get("tool_calls") if isinstance(m, dict) else None)
            for c in tc or []:
                f = c.function if hasattr(c, "function") else SimpleNamespace(**c["function"])
                calls.append({"tool": f.name, "args": json.dumps(f.arguments, ensure_ascii=False)[:600]
                              if not isinstance(f.arguments, str) else f.arguments[:600]})
            if isinstance(m, dict) and m.get("role") == "system" and str(m.get("content", "")).startswith("Live search results"):
                runs.append({"tool": "web_answer (automatic)", "args": "", "output": str(m["content"])[:1500]})
            if isinstance(m, dict) and m.get("role") == "tool":
                out = {"output": str(m.get("content", ""))[:1500]}
                runs.append((calls.pop(0) if calls else {"tool": m.get("tool_name", "?")}) | out)
        return runs

    def _verify(self, brain, model, goal, step, result, ran=None, earlier=None) -> dict:
        if not result or result.startswith(("I stopped after many steps", "Error:")):
            return {"ok": False, "reason": "no usable result"}
        outs = [r["output"] for r in ran or []]
        if outs and all(re.search(r"SEARCH FAILED|NO RESULTS|^Live search results[^\n]*\n\s*(SEARCH FAILED|NO RESULTS)", o)
                        for o in outs):  # a fixed rule, not the model's opinion: nothing was found, so not done
            return {"ok": False, "reason": "every search came back empty. Call web_answer yourself with a short "
                                           "keyword query (for example 'Bangladesh news today' or 'বাংলাদেশ খবর')"}
        evidence = "\n".join(f"- {r['tool']}({r.get('args', '')}) returned: {r['output'][:800]}" for r in ran or [])
        msgs = [{"role": "system", "content": "You check an AI assistant's work strictly. Given a step and the "
                 "assistant's report, decide whether the report shows the step was really done (a concrete result, "
                 "or a clear correct answer). Trust the REAL TOOL CALLS over the report: if the report claims an "
                 "action or a detail that the tool calls do not show (for example a note saved without the text the "
                 "task asked for), it is NOT done. Every fact, number, name and date in the report must appear in the "
                 "tool results or the earlier steps' results; if the report adds any detail that is not there (for "
                 "example a death toll when the source is only a headline), it is NOT done, and name that detail. "
                 "Judge ONLY this step, never the rest of the overall task: later steps do the rest. "
                 "For an action (saving, creating, sending), the tool calls decide: if they really did what the step "
                 "asked with suitable content, it is done even when the report words it differently (the user sees "
                 "the real tool calls). "
                 "A report that only promises, asks a question, or says it could "
                 'not do it is NOT done. Reply only with JSON: {"ok": true or false, "reason": "short reason"}.'},
                {"role": "user", "content": f"Overall task: {goal}\nStep: {step}\n\n" +
                 ("RESULTS OF EARLIER STEPS (already checked; also valid evidence):\n" + "\n".join(earlier)[:5000]
                  + "\n\n" if earlier else "") +
                 f"REAL TOOL CALLS OF THIS STEP:\n{evidence or '(none)'}\n\nReport:\n{result[:6000]}"}]
        try:
            v = self._json(self._chat(brain, model, msgs, True))
            return {"ok": bool(v.get("ok")), "reason": str(v.get("reason", ""))[:300]}
        except Exception:
            return {"ok": False, "reason": "the check could not be read"}

    def _summary(self, brain, model, t) -> str:
        parts = "\n\n".join(f"Step {s['n']} ({s['title']}):\n{s['result'][:3000]}" for s in t["steps"])
        msgs = [{"role": "system", "content": "Write the final answer for the user from these step results only. "
                 "Do not add facts that are not in them. Be clear and complete; keep links exactly. Answer in the "
                 "language of the task."},
                {"role": "user", "content": f"TASK: {t['goal']}\n\n{parts}"}]
        try:
            return self._chat(brain, model, msgs) or parts
        except Exception:
            return parts

    @staticmethod
    def _partial(t: dict, why: str) -> str:
        got = [f"Step {s['n']} ({s['title']}): {s['result'][:800]}" for s in t["steps"] if s["status"] == "done"]
        return f"Not finished: {why}" + ("\n\nWhat was done:\n" + "\n\n".join(got) if got else "")

    # bookkeeping ------------------------------------------------------------------
    @staticmethod
    def _log(t: dict, text: str) -> None:
        t["log"].append({"t": time.time(), "text": text[:500]})
        t["log"] = t["log"][-200:]
        t["updated"] = time.time()

    def _save_emit(self, t: dict) -> None:
        _save(t)
        self._emit(t)

    def _emit(self, t: dict) -> None:
        to = "admin" if t["who"]["role"] == "admin" else t["uid"]
        self.asst.hub.emit("task", to=to, id=t["id"], status=t["status"],
                           steps=[{k: s[k] for k in ("n", "title", "status")} for s in t["steps"]])
