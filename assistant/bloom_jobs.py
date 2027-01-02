"""Bloom's tasks. Each runs on its own, so Bloom keeps listening: a task can be stopped, changed or asked about while it
works, it can stop to ask the person something, and long ones go on in the background.

Only one task at a time uses the mouse and the screen. A new one ends the one before it."""
from __future__ import annotations

import contextvars
import logging
import queue
import threading
import time
import uuid

log = logging.getLogger("assistant.bloom_jobs")

ANSWER_WAIT = 45.0
BACKGROUND = {"coding_agent", "web_research", "create_document", "create_presentation", "create_spreadsheet", "process_media",
              "most_viewed_videos", "video_seo", "analyze_data", "find_in_files", "collect_from_web", "download_file", "install_app", "analyze_media"}
SCREEN = {"do_on_screen", "search_in", "do_steps", "click_on", "open_chat", "message_person", "type_text", "press_key", "scroll_screen", "run_lesson", "upload_file_dialog"}


class Ended(Exception):
    """The task was stopped."""


_here: contextvars.ContextVar["Job | None"] = contextvars.ContextVar("bloom_job", default=None)


def here() -> "Job | None":
    """The task this code runs in."""
    return _here.get()


class Job:
    def __init__(self, name: str, what: str, board: "Board") -> None:
        self.id = uuid.uuid4().hex[:8]
        self.name, self.what, self.board = name, what, board
        self.target, self.args = "", None  # whom or what it is about, and the call it came from
        self.stop = threading.Event()
        self.began = time.time()
        self.ended = 0.0
        self.state = "working"     # working, asking, done, stopped, failed
        self.step = ""
        self.result = ""
        self.question = ""
        self.asked_at = 0.0
        self.background = False
        self.steps: list[str] = []
        self.notes: list[str] = []  # what the person added while it was working
        self.allowed: set[str] = set()
        self.undo: list[dict] = []
        self._news: queue.Queue = queue.Queue()
        self._answer: queue.Queue = queue.Queue()

    def check(self) -> None:
        if self.stop.is_set():
            raise Ended

    def note(self, step: str) -> None:
        self.step = step
        self.steps = (self.steps + [step])[-60:]
        self.board.changed(self)

    def take_notes(self) -> list[str]:
        out, self.notes = self.notes, []
        return out

    def ask(self, question: str, key: str = "") -> bool:
        """Asks the person and waits. No answer is a no. What was allowed once in a task is not asked again."""
        if key and key in self.allowed:
            return True
        self.check()
        while not self._answer.empty():
            self._answer.get_nowait()
        self.question, self.asked_at, self.state = question, time.monotonic(), "asking"
        self._news.put(("ask", question))
        self.board.changed(self)
        end = time.monotonic() + self.board.answer_wait
        yes = False
        try:
            while time.monotonic() < end:
                self.check()
                try:
                    yes = self._answer.get(timeout=0.1)
                    break
                except queue.Empty:
                    continue
        finally:
            self.question, self.state = "", "working"
            self.board.changed(self)
        if yes and key:
            self.allowed.add(key)
        return yes

    def answer(self, yes: bool) -> None:
        self._answer.put(bool(yes))

    def news(self, wait: float | None = None) -> tuple[str, str]:
        """("ask", question), ("end", result) or ("", "") when nothing came in time."""
        try:
            return self._news.get(timeout=wait)
        except queue.Empty:
            return "", ""

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "what": self.what, "state": self.state, "step": self.step,
                "question": self.question, "result": self.result[:400], "background": self.background, "began": self.began}


class Board:
    def __init__(self, on_change=None, on_end=None) -> None:
        self.jobs: list[Job] = []
        self.answer_wait = ANSWER_WAIT
        self._lock = threading.RLock()
        self.on_change = on_change or (lambda job: None)
        self.on_end = on_end or (lambda job: None)

    def changed(self, job: Job) -> None:
        try:
            self.on_change(job)
        except Exception:
            log.exception("bloom job news")

    def running(self) -> list[Job]:
        with self._lock:
            return [j for j in self.jobs if not j.ended]

    def screen(self) -> Job | None:
        return next((j for j in reversed(self.running()) if j.name in SCREEN or j.name == "task"), None)

    def asking(self) -> Job | None:
        return next((j for j in reversed(self.running()) if j.state == "asking"), None)

    def _add(self, name: str, what: str) -> Job:
        if name in SCREEN or name == "task":
            for old in self.running():
                if old.name in SCREEN or old.name == "task":
                    old.stop.set()
        job = Job(name, what, self)
        with self._lock:
            self.jobs = [j for j in self.jobs if not j.ended][-20:] + [j for j in self.jobs if j.ended][-10:] + [job]
        return job

    def start(self, name: str, what: str, fn) -> Job:
        """Runs fn(job) on its own thread."""
        job = self._add(name, what)
        before = [j for j in self.running() if j is not job and j.stop.is_set() and (j.name in SCREEN or j.name == "task")]

        def go():
            for old in before:  # the mouse has one owner
                end = time.monotonic() + 3
                while not old.ended and time.monotonic() < end:
                    time.sleep(0.02)
            self.inside(job, fn)
        ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(go,), daemon=True, name=f"bloom-{name}").start()
        return job

    def inside(self, job: Job, fn) -> str:
        mark = _here.set(job)
        try:
            job.check()
            job.result = str(fn(job) or "Done.")
            job.state = "stopped" if job.stop.is_set() else "done"
        except Ended:
            job.state, job.result = "stopped", "Stopped."
        except Exception as e:
            log.exception("bloom task %s", job.name)
            job.state, job.result = "failed", f"That did not work: {str(e)[:200]}"
        finally:
            _here.reset(mark)
            job.ended = time.time()
            job._news.put(("end", job.result))
            try:
                self.on_end(job)
            except Exception:
                log.exception("bloom task end")
            self.changed(job)
        return job.result

    def run(self, name: str, what: str, fn) -> str:
        """Runs fn(job) right here. Inside another task it is part of that one."""
        job = here()
        return str(fn(job) or "Done.") if job else self.inside(self._add(name, what), fn)

    def stop_all(self, background: bool = True) -> int:
        n = 0
        for j in self.running():
            if background or not j.background:
                j.stop.set()
                n += 1
        return n

    def answer(self, yes: bool, job_id: str = "") -> Job | None:
        job = next((j for j in self.running() if j.id == job_id), None) if job_id else self.asking()
        if job and job.state == "asking":
            job.answer(yes)
            return job
        return None
