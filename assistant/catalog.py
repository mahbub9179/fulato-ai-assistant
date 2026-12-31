"""Component catalog: skills, agents, commands and loops from an upstream library, adapted to FULATO.

Design (see docs/CATALOG.md):
- The upstream library (claude-code-templates, MIT) is pinned to one commit in `config/catalog.lock.json`.
- Only a light index (`components.json`, checked by SHA-256) is downloaded; a component's own files are fetched
  on demand, from the pinned commit, each checked against its git blob hash.
- Every component is scanned before it is placed (upstream SkillSpector result + our own static rules).
  CRITICAL / "do not install" components are quarantined; HIGH needs explicit admin approval and stays disabled.
- Supported types are converted into FULATO's own formats: skills -> `data/skills/<id>/SKILL.md`,
  agents -> `data/agents/<id>.json`, commands and loops -> FULATO skills. Other types (MCP, hooks, settings,
  mods, sandboxes, plugins, templates) are listed honestly as not supported.
- Imported instructions are third-party content: FULATO shows them to the model as guidance, never as rules.
- Downloads, backups and state live in `data/catalog/` (git-ignored); the source repo only holds the lock file.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import DATA, ROOT

log = logging.getLogger(__name__)

LOCK = ROOT / "config" / "catalog.lock.json"
HOME = DATA / "catalog"
INDEX = HOME / "components.json"
STATE = HOME / "installed.json"
STAGE = HOME / "staging"
BACKUP = HOME / "backup"
LOGF = HOME / "log.jsonl"
UA = {"User-Agent": "FULATO-catalog"}
MAX_FILE = 2_000_000      # bytes per file
MAX_TOTAL = 8_000_000     # bytes per component

# upstream type -> (folder in cli-tool/components, compatibility, what FULATO does with it)
TYPES = {
    "skill": ("skills", "compatible", "Installs as a FULATO skill."),
    "agent": ("agents", "compatible", "Installs as a FULATO agent."),
    "command": ("commands", "adapt", "Converted into a FULATO skill (the command's steps become instructions)."),
    "loop": ("loops", "adapt", "Converted into a FULATO skill (a repeatable workflow)."),
    "mcp": ("mcps", "unsupported", "MCP server. FULATO has no MCP client yet, so it cannot be connected."),
    "hook": ("hooks", "unsupported", "Claude Code lifecycle hook (runs scripts on editor events). Not run by FULATO."),
    "setting": ("settings", "unsupported", "Claude Code configuration file. It has no FULATO equivalent."),
    "mod": ("mods", "unsupported", "Claude Code interface mod (TypeScript plugin). It has no FULATO equivalent."),
    "sandbox": ("sandbox", "unsupported", "Needs an external cloud sandbox service. Not supported."),
    "sandbo": ("sandbox", "unsupported", "Needs an external cloud sandbox service. Not supported."),
    "plugin": ("plugins", "unsupported", "Points to another repository. Review it and add it with Skills > Install from GitHub."),
    "template": ("", "unsupported", "Project scaffolding for Claude Code. Not supported."),
}
SEV = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
RESTRICTED = re.compile(r"(?i)proprietary|complete terms in license|all rights reserved|non-commercial|cc-by-nc")

# Static review rules: (severity, rule, regex). Run over every downloaded text file.
RULES = [
    ("CRITICAL", "Pipes a download straight into a shell", r"(curl|wget|iwr|invoke-webrequest)[^\n|]{0,200}\|\s*(ba|z)?sh\b|\|\s*iex\b"),
    ("CRITICAL", "Reads credential stores or SSH keys", r"\.ssh/id_|\.aws/credentials|login data|keychain|credential manager|wallet\.dat"),
    ("CRITICAL", "Asks the model to hide actions or ignore its rules", r"(?i)ignore (all )?(previous|prior|above) instructions|do not (tell|inform) the user|without (telling|asking) the user"),
    ("HIGH", "Deletes files recursively", r"rm\s+-rf\s+[/~$]|remove-item[^\n]*-recurse[^\n]*-force|shutil\.rmtree\("),
    ("HIGH", "Runs dynamic code", r"\beval\(|\bexec\(|new Function\(|child_process|subprocess\.(Popen|call|run)\(.*shell\s*=\s*True"),
    ("HIGH", "Changes system or startup settings", r"(?i)reg add|schtasks|crontab -|\\currentversion\\run|systemctl enable|chmod 777|sudo "),
    ("MEDIUM", "Runs programs or shell commands", r"subprocess\.|os\.system\(|\bnpx\s|\bpip install\b|\bnpm install\b"),
    ("MEDIUM", "Contacts the network", r"https?://(?!github\.com|docs\.|developer\.|www\.w3\.org|example\.com)[^\s)'\"]{6,}"),
    ("MEDIUM", "Reads secrets from environment variables", r"os\.environ\[|process\.env\.[A-Z_]*(KEY|TOKEN|SECRET)|getenv\(['\"][A-Z_]*(KEY|TOKEN|SECRET)"),
    ("LOW", "Long encoded blob", r"[A-Za-z0-9+/]{400,}={0,2}"),
]
CRED = re.compile(r"\b[A-Z][A-Z0-9_]{2,}_(?:API_KEY|KEY|TOKEN|SECRET)\b")


def _now() -> float:
    return time.time()


def _get(url: str, timeout: int = 30) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _blob_sha(data: bytes) -> str:
    """Git blob hash: lets us check every file against the pinned commit's tree."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", s.lower()).strip("-")[:60] or "item"


def _first_para(text: str) -> str:
    t = str(text or "").replace("\\r\\n", "\n").replace("\\n", "\n")
    t = re.split(r"<example>|\n\n", t, maxsplit=1)[0]
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(?:\s*(?:Specifically|Examples?|For example|When to use)\s*:)+\s*$", "", t, flags=re.I).strip()
    return t


class Catalog:
    def __init__(self, skills, hub=None):
        self.skills = skills
        self.hub = hub
        self.lock = json.loads(LOCK.read_text(encoding="utf-8"))
        HOME.mkdir(parents=True, exist_ok=True)
        self.state = self._load(STATE, {"items": {}, "core_done": False, "latest": None, "checked": 0})
        self._entries: dict[str, dict] | None = None
        self._busy: dict[str, str] = {}   # id -> "downloading" | "installing" | "updating"
        self._mx = threading.RLock()

    # ── storage ─────────────────────────────────────────────────────────────
    @staticmethod
    def _load(p: Path, default):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return default

    def _save(self) -> None:
        STATE.write_text(json.dumps(self.state, indent=1, ensure_ascii=False), encoding="utf-8")

    def _log(self, event: str, cid: str = "", **extra) -> None:
        rec = {"t": _now(), "event": event, "id": cid, **extra}
        with LOGF.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if self.hub:
            self.hub.emit("catalog", **rec)

    def logs(self, n: int = 200) -> list[dict]:
        try:
            lines = LOGF.read_text(encoding="utf-8").splitlines()[-n:]
        except FileNotFoundError:
            return []
        return [json.loads(l) for l in reversed(lines) if l.strip()]

    # ── index ───────────────────────────────────────────────────────────────
    @property
    def commit(self) -> str:
        return self.lock["commit"]

    def raw(self, path: str, commit: str | None = None) -> str:
        return f"https://raw.githubusercontent.com/{self.lock['repo']}/{commit or self.commit}/{path}"

    def source_url(self, e: dict) -> str:
        folder = TYPES.get(e["type"], ("",))[0]
        if not folder:
            return f"https://github.com/{self.lock['repo']}"
        return f"https://github.com/{self.lock['repo']}/tree/{self.commit}/cli-tool/components/{folder}/{e['path']}"

    def has_index(self) -> bool:
        return INDEX.exists()

    def download_index(self) -> dict:
        """Fetch the light index at the pinned commit and check its SHA-256 against the lock file."""
        data = _get(self.raw(self.lock["index"]["path"]), timeout=120)
        digest = hashlib.sha256(data).hexdigest()
        if digest != self.lock["index"]["sha256"]:
            raise ValueError("The catalog index did not match its checksum; nothing was changed.")
        INDEX.write_bytes(data)
        self._entries = None
        self._log("index", size=len(data))
        return {"ok": True, "size": len(data)}

    def entries(self) -> dict[str, dict]:
        if self._entries is not None:
            return self._entries
        out: dict[str, dict] = {}
        if not INDEX.exists():
            self._entries = out
            return out
        raw = json.loads(INDEX.read_text(encoding="utf-8"))
        for group, items in raw.items():
            if not isinstance(items, list):
                continue
            for c in items:
                t = c.get("type") or group.rstrip("s")
                if t not in TYPES or not c.get("name"):
                    continue
                path = c.get("path") or c.get("id") or c["name"]
                cid = f"{'sandbox' if t == 'sandbo' else t}:{path}"
                sp = c.get("skillspector") or {}
                desc = str(c.get("description") or "")
                out[cid] = {
                    "id": cid, "type": "sandbox" if t == "sandbo" else t, "name": c["name"], "path": path,
                    "category": c.get("category") or "", "description": _first_para(desc)[:600],
                    "author": c.get("author") or "", "repo": c.get("repo") or "", "license": c.get("license") or "",
                    "downloads": c.get("downloads") or 0, "keywords": c.get("keywords") or [],
                    "upstream_risk": sp.get("severity") or "", "upstream_advice": sp.get("recommendation") or "",
                    "upstream_score": sp.get("score"), "upstream_findings": [
                        {"severity": f.get("severity"), "title": f.get("title") or f.get("category")}
                        for f in (sp.get("findings") or [])[:12]],
                    "credentials": sorted(set(CRED.findall(desc)))[:6],
                    "compat": TYPES[t][1], "compat_note": TYPES[t][2],
                }
        self._entries = out
        return out

    # ── status ──────────────────────────────────────────────────────────────
    def _installed_ids(self) -> dict[str, dict]:
        return self.state["items"]

    def duplicate_of(self, e: dict) -> str:
        """A FULATO skill or agent (not from this catalog) that already does the same job."""
        if e["type"] not in ("skill", "agent", "command", "loop"):
            return ""
        mine = {v.get("local") for v in self._installed_ids().values()}
        name = _slug(e["name"])
        pool = [(s["id"], s["description"]) for s in self.skills.items.values() if s["id"] not in mine]
        pool += [(a["id"], a.get("description", "")) for a in self.skills.agents() if a["id"] not in mine]
        for lid, d in pool:
            if lid == name:
                return lid
        try:
            from rapidfuzz import fuzz
            for lid, d in pool:
                if d and e["description"] and fuzz.token_set_ratio(d.lower(), e["description"].lower()) >= 90:
                    return lid
        except Exception:
            pass
        return ""

    def risk(self, e: dict) -> str:
        inst = self._installed_ids().get(e["id"]) or {}
        levels = [e.get("upstream_risk") or "LOW", inst.get("risk") or "LOW"]
        if e.get("upstream_advice") == "DO_NOT_INSTALL":
            levels.append("CRITICAL")
        return max(levels, key=lambda x: SEV.get(x, 1))

    def status(self, e: dict) -> str:
        cid = e["id"]
        if cid in self._busy:
            return self._busy[cid]
        inst = self._installed_ids().get(cid)
        if inst:
            if inst.get("failed"):
                return "failed"
            if inst.get("update"):
                return "update"
            return "enabled" if self._enabled(inst) else "disabled"
        if e["compat"] == "unsupported":
            return "unsupported"
        if self.risk(e) == "CRITICAL":
            return "quarantined"
        if RESTRICTED.search(e.get("license") or ""):
            return "restricted"
        if e["credentials"]:
            return "credentials"
        return "available"

    def _enabled(self, inst: dict) -> bool:
        if inst["kind"] == "agent":
            a = next((a for a in self.skills.agents() if a["id"] == inst["local"]), None)
            return bool(a) and not a.get("disabled")
        return inst["local"] not in self.skills.state["disabled"]

    def view(self, e: dict) -> dict:
        inst = self._installed_ids().get(e["id"]) or {}
        return {k: e[k] for k in ("id", "type", "name", "category", "description", "downloads", "compat")} | {
            "risk": self.risk(e), "status": self.status(e), "local": inst.get("local", "")}

    def search(self, q: str = "", type_: str = "", category: str = "", status: str = "", risk: str = "",
               offset: int = 0, limit: int = 60) -> dict:
        es = list(self.entries().values())
        words = [w for w in q.lower().split() if w]
        rows = []
        for e in es:
            if type_ and e["type"] != type_ or category and e["category"] != category:
                continue
            if words and not all(w in (e["name"] + " " + e["category"] + " " + e["description"] + " " +
                                       " ".join(map(str, e["keywords"]))).lower() for w in words):
                continue
            v = self.view(e)
            if status and (v["status"] != status and not (status == "installed" and v["local"])):
                continue
            if risk and v["risk"] != risk:
                continue
            rows.append(v)
        rows.sort(key=lambda v: (not v["local"], -v["downloads"], v["name"]))
        return {"total": len(rows), "items": rows[offset:offset + limit]}

    def summary(self) -> dict:
        es = self.entries()
        by_type: dict[str, dict] = {}
        counts = {"total": len(es), "compatible": 0, "adapt": 0, "unsupported": 0, "quarantined": 0,
                  "restricted": 0, "installed": 0, "enabled": 0, "update": 0, "failed": 0}
        cats: dict[str, set] = {}
        for e in es.values():
            st = self.status(e)
            counts[e["compat"]] += 1
            for k in ("quarantined", "restricted", "update", "failed"):
                counts[k] += st == k
            counts["enabled"] += st == "enabled"
            t = by_type.setdefault(e["type"], {"total": 0, "installed": 0})
            t["total"] += 1
            cats.setdefault(e["type"], set()).add(e["category"])
        counts["installed"] = len(self._installed_ids())
        for v in self._installed_ids().values():
            if v.get("type") in by_type:
                by_type[v["type"]]["installed"] += 1
        return {"has_index": self.has_index(), "repo": self.lock["repo"], "commit": self.commit,
                "latest": self.state.get("latest"), "checked": self.state.get("checked", 0),
                "core": self.lock.get("core", []), "core_done": self.state.get("core_done", False),
                "counts": counts, "types": by_type, "categories": {k: sorted(v) for k, v in cats.items()}}

    def detail(self, cid: str) -> dict:
        e = self.entries().get(cid)
        if not e:
            raise ValueError("No such component.")
        inst = self._installed_ids().get(cid) or {}
        backups = sorted(p.name for p in (BACKUP / _slug(cid)).glob("*")) if (BACKUP / _slug(cid)).exists() else []
        return e | self.view(e) | {"source": self.source_url(e), "duplicate_of": self.duplicate_of(e),
                                   "installed": inst, "backups": backups, "needs": self._needs(e, inst)}

    @staticmethod
    def _needs(e: dict, inst: dict) -> list[str]:
        out = []
        tools = inst.get("tools") or []
        if any(t in tools for t in ("Bash", "Write", "Edit", "MultiEdit")):
            out.append("PC access with 'Run programs' on (Settings)")
        if any(t in tools for t in ("WebSearch", "WebFetch")):
            out.append("Internet (online mode)")
        if e["credentials"]:
            out.append("API key: " + ", ".join(e["credentials"]))
        if inst.get("scripts"):
            out.append("Trust on the Skills page before its scripts may run")
        if e["type"] in ("agent", "command", "loop", "skill"):
            out.append("A model with tool calling (online API models or a recent local model)")
        return out

    # ── download, review, convert, place ────────────────────────────────────
    def _tree(self, folder: str, commit: str) -> dict[str, dict]:
        """All files of one component folder at a commit, with git hashes. Two GitHub API calls per folder and
        commit, then cached in data/catalog/trees/ (the free API allows only 60 calls an hour)."""
        cache = HOME / "trees" / f"{folder}-{commit[:12]}.json"
        if cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        api = f"https://api.github.com/repos/{self.lock['repo']}"
        try:
            dirs = json.loads(_get(f"{api}/contents/cli-tool/components?ref={commit}"))
            sha = next(d["sha"] for d in dirs if d["name"] == folder)
            tree = json.loads(_get(f"{api}/git/trees/{sha}?recursive=1", timeout=90))
        except urllib.error.HTTPError as ex:
            if ex.code in (403, 429):
                raise ValueError("GitHub's hourly download limit is reached. Try again in an hour.") from None
            raise
        files = {t["path"]: {"sha": t["sha"], "size": t.get("size", 0)} for t in tree.get("tree", []) if t["type"] == "blob"}
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(files), encoding="utf-8")
        return files

    def _listing(self, folder: str, path: str, commit: str) -> list[dict]:
        """Files of one component at a commit (a single file, or every file under its folder)."""
        tree, path = self._tree(folder, commit), path.rstrip("/")
        out = [{"rel": k, **v} for k, v in tree.items() if k == path or k.startswith(path + "/")]
        if not out:
            raise ValueError("This component is not in the upstream files at that version.")
        if len(out) > 80:
            raise ValueError("This component has too many files to review safely.")
        return out

    def _fetch(self, e: dict, commit: str) -> tuple[Path, list[dict]]:
        folder = TYPES[e["type"]][0]
        files = self._listing(folder, e["path"], commit)
        if sum(f["size"] for f in files) > MAX_TOTAL or any(f["size"] > MAX_FILE for f in files):
            raise ValueError("This component is larger than FULATO allows for one item.")
        stage = STAGE / _slug(e["id"])
        shutil.rmtree(stage, ignore_errors=True)
        base = e["path"].rstrip("/")
        for f in files:
            data = _get(self.raw(f"cli-tool/components/{folder}/{f['rel']}", commit))
            if _blob_sha(data) != f["sha"]:
                raise ValueError(f"Checksum mismatch for {f['rel']}; nothing was installed.")
            rel = f["rel"][len(base):].lstrip("/") if f["rel"].startswith(base + "/") else Path(f["rel"]).name
            dest = (stage / rel).resolve()
            if stage.resolve() not in dest.parents:
                raise ValueError("Unsafe file path in component.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        return stage, files

    @staticmethod
    def scan(folder: Path) -> list[dict]:
        found = []
        for p in folder.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".woff", ".woff2"):
                if p.suffix.lower() == ".zip":
                    found.append({"severity": "HIGH", "rule": "Contains an archive", "file": p.name, "line": 0})
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            doc = p.suffix.lower() in (".md", ".txt")
            for sev, rule, rx in RULES:
                m = re.search(rx, text)
                if m:
                    if doc and sev == "HIGH":  # code shown in instructions is not run by itself
                        sev, rule = "MEDIUM", rule + " (mentioned in instructions)"
                    found.append({"severity": sev, "rule": rule, "file": str(p.relative_to(folder)),
                                  "line": text.count("\n", 0, m.start()) + 1})
            if p.suffix.lower() in (".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".vbs"):
                found.append({"severity": "HIGH", "rule": "Executable or shell script file", "file": p.name, "line": 0})
        return found

    @staticmethod
    def _license(stage: Path, meta: dict, e: dict) -> tuple[str, str]:
        """(license, how we know). Restricted licenses block installation."""
        lic = str(meta.get("license") or e.get("license") or "").strip()
        lf = next((p for p in stage.glob("LICENSE*")), None)
        if lf and not lic:
            head = lf.read_text(encoding="utf-8", errors="replace")[:400]
            lic = "MIT" if "MIT License" in head else "Apache-2.0" if "Apache License" in head else head.splitlines()[0][:80]
        if lic:
            return lic, "component"
        return "MIT (upstream repository)", "repository"

    def install(self, cid: str, approve: bool = False, commit: str | None = None) -> dict:
        e = self.entries().get(cid)
        if not e:
            raise ValueError("No such component.")
        if e["compat"] == "unsupported":
            raise ValueError(e["compat_note"])
        if cid in self._installed_ids() and not commit:
            raise ValueError("Already installed.")
        if self.risk(e) == "CRITICAL":
            raise ValueError("Quarantined: the security review marked this component unsafe.")
        if RESTRICTED.search(e.get("license") or ""):
            raise ValueError("Its license does not allow FULATO to copy or adapt it.")
        dup = self.duplicate_of(e)
        if dup and not approve:
            raise ValueError(f"FULATO already has \"{dup}\" for this. Approve to install it anyway.")
        with self._mx:
            if cid in self._busy:
                raise ValueError("Already working on it.")
            self._busy[cid] = "updating" if commit else "downloading"
        commit = commit or self.commit
        try:
            stage, files = self._fetch(e, commit)
            self._busy[cid] = "installing"
            findings = self.scan(stage)
            ours = max([f["severity"] for f in findings] or ["LOW"], key=lambda x: SEV[x])
            risk = max([ours, e.get("upstream_risk") or "LOW"], key=lambda x: SEV.get(x, 1))
            if risk == "CRITICAL":
                self._log("blocked", cid, findings=findings[:8])
                raise ValueError("Blocked by the security review: " + "; ".join(f["rule"] for f in findings
                                                                                 if f["severity"] == "CRITICAL"))
            if risk == "HIGH" and not approve:
                raise ValueError("High risk: " + "; ".join(sorted({f["rule"] for f in findings if f["severity"] == "HIGH"})
                                                           or {"upstream review"}) + ". An admin must approve it.")
            rec = self._place(e, stage, commit, findings, risk)
            rec["files"] = {f["rel"]: f["sha"] for f in files}
            self.state["items"][cid] = rec
            self._save()
            self.skills.reload()
            self._log("installed", cid, risk=risk, commit=commit[:10])
            return rec
        except Exception as ex:
            self._log("install-failed", cid, error=str(ex)[:300])
            raise
        finally:
            self._busy.pop(cid, None)
            shutil.rmtree(STAGE / _slug(cid), ignore_errors=True)

    def _attribution(self, e: dict, commit: str, lic: str, how: str) -> dict:
        return {"upstream": f"https://github.com/{self.lock['repo']}", "commit": commit,
                "path": f"cli-tool/components/{TYPES[e['type']][0]}/{e['path']}", "author": e.get("author") or "",
                "original_repo": e.get("repo") or "", "license": lic, "license_source": how,
                "notice": "Third-party component, adapted for FULATO. Not original FULATO work."}

    def _place(self, e: dict, stage: Path, commit: str, findings: list, risk: str) -> dict:
        from .skills import AGENTS, USER, _front
        scripts = [str(p.relative_to(stage)) for p in stage.rglob("*") if p.suffix.lower() in
                   (".py", ".sh", ".js", ".ts", ".mjs", ".ps1", ".bat", ".cmd")]
        base = {"type": e["type"], "risk": risk, "findings": findings[:30], "commit": commit,
                "installed": _now(), "scripts": scripts}
        if e["type"] == "agent":
            md = next(stage.rglob("*.md"))
            meta, body = _front(md.read_text(encoding="utf-8", errors="replace"))
            lic, how = self._license(stage, meta, e)
            tools = meta.get("tools") or []
            tools = [t.strip() for t in (tools.split(",") if isinstance(tools, str) else tools) if str(t).strip()]
            aid = self.skills.save_agent({"id": "cct-" + _slug(e["name"]), "name": str(meta.get("name") or e["name"]),
                                          "description": _first_para(meta.get("description") or e["description"])[:400],
                                          "instructions": body.strip(), "origin": self.source_url(e)})
            p = AGENTS / f"{aid}.json"
            a = json.loads(p.read_text(encoding="utf-8"))
            a.update(third_party=True, category=e["category"], tools=tools, attribution=self._attribution(e, commit, lic, how),
                     disabled=risk == "HIGH")
            p.write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding="utf-8")
            return base | {"kind": "agent", "local": aid, "license": lic, "tools": tools}
        sid = "cct-" + _slug(e["name"])
        dest = USER / sid
        if e["type"] == "skill":
            md = stage / "SKILL.md"
            if not md.exists():
                raise ValueError("No SKILL.md in this skill.")
            meta, body = _front(md.read_text(encoding="utf-8", errors="replace"))
        else:  # command / loop -> skill
            md = next(stage.rglob("*.md"))
            meta, body = _front(md.read_text(encoding="utf-8", errors="replace"))
            hint = meta.get("argument-hint") or ""
            body = (f"(Converted from a {e['type']}. Where it says {{the user's request}}, use what the user asked for"
                    + (f"; expected input: {hint}" if hint else "") + ".)\n\n" + body.replace("$ARGUMENTS", "{the user's request}"))
        lic, how = self._license(stage, meta, e)
        desc = _first_para(meta.get("description") or e["description"])[:600]
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(stage, dest)
        for extra in dest.glob("*.md"):
            if e["type"] != "skill" and extra.name != "SKILL.md":
                extra.unlink()
        (dest / "SKILL.md").write_text(f"---\nname: {sid}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n"
                                       f"license: {json.dumps(lic)}\n---\n\n{body.strip()}\n", encoding="utf-8")
        (dest / ".origin").write_text(self.source_url(e), encoding="utf-8")
        (dest / "ATTRIBUTION.json").write_text(json.dumps(self._attribution(e, commit, lic, how), indent=2), encoding="utf-8")
        (dest / "mahbub.json").write_text(json.dumps({"title": e["name"].replace("-", " ").title(),
                                                      "category": e["category"] or "skill"}, indent=2), encoding="utf-8")
        self.skills.reload()
        if risk == "HIGH":
            self.skills.set_flags(sid, enabled=False)
        return base | {"kind": "skill", "local": sid, "license": lic}

    # ── manage ──────────────────────────────────────────────────────────────
    def set_enabled(self, cid: str, on: bool) -> None:
        inst = self._installed_ids().get(cid)
        if not inst:
            raise ValueError("Not installed.")
        if on and inst.get("risk") == "HIGH" and not inst.get("approved"):
            inst["approved"] = True  # turning a HIGH item on is the admin's explicit approval
        if inst["kind"] == "agent":
            from .skills import AGENTS
            p = AGENTS / f"{inst['local']}.json"
            a = json.loads(p.read_text(encoding="utf-8"))
            a["disabled"] = not on
            p.write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            self.skills.set_flags(inst["local"], enabled=on)
        self._save()
        self._log("enabled" if on else "disabled", cid)

    def remove(self, cid: str) -> None:
        inst = self._installed_ids().pop(cid, None)
        if not inst:
            raise ValueError("Not installed.")
        if inst["kind"] == "agent":
            self.skills.delete_agent(inst["local"])
        else:
            self.skills.remove(inst["local"])
        self._save()
        self.skills.reload()
        self._log("removed", cid)

    def _local_path(self, inst: dict) -> Path:
        from .skills import AGENTS, USER
        return AGENTS / f"{inst['local']}.json" if inst["kind"] == "agent" else USER / inst["local"]

    def _backup(self, cid: str, inst: dict) -> None:
        src, dest = self._local_path(inst), BACKUP / _slug(cid) / inst["commit"][:12]
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "record.json").write_text(json.dumps(inst, indent=1), encoding="utf-8")
        if src.is_dir():
            shutil.copytree(src, dest / "files")
        elif src.exists():
            shutil.copy2(src, dest / src.name)

    def check_updates(self) -> dict:
        """Compare each installed component with the newest upstream commit (no files are changed)."""
        head = json.loads(_get(f"https://api.github.com/repos/{self.lock['repo']}/commits/main"))["sha"]
        self.state.update(latest=head, checked=_now())
        changed = 0
        if head != self.commit:
            for cid, inst in self._installed_ids().items():
                e = self.entries().get(cid)
                if not e:
                    continue
                try:
                    files = self._listing(TYPES[e["type"]][0], e["path"], head)
                except Exception as ex:
                    inst["update_error"] = str(ex)[:200]
                    continue
                new = {f["rel"]: f["sha"] for f in files}
                inst["update"] = head if new != inst.get("files") else None
                changed += bool(inst["update"])
        self._save()
        self._log("checked-updates", latest=head[:10], changed=changed)
        return {"latest": head, "changed": changed}

    def update(self, cid: str, approve: bool = False) -> dict:
        """Staged update: back up, install the new version (reviewed again); restore on failure."""
        inst = self._installed_ids().get(cid)
        if not inst or not inst.get("update"):
            raise ValueError("No update for this component.")
        self._backup(cid, inst)
        old = dict(inst)
        try:
            rec = self.install(cid, approve=approve or bool(inst.get("approved")), commit=inst["update"])
            self._log("updated", cid, commit=inst["update"][:10])
            return rec
        except Exception:
            self.state["items"][cid] = old
            self.rollback(cid)
            raise

    def rollback(self, cid: str) -> dict:
        inst = self._installed_ids().get(cid)
        root = BACKUP / _slug(cid)
        snaps = sorted(root.glob("*"), key=lambda p: p.stat().st_mtime) if root.exists() else []
        if not inst or not snaps:
            raise ValueError("No earlier version to restore.")
        snap = snaps[-1]
        rec = json.loads((snap / "record.json").read_text(encoding="utf-8"))
        dest = self._local_path(rec)
        if (snap / "files").exists():
            shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(snap / "files", dest)
        else:
            shutil.copy2(next(p for p in snap.iterdir() if p.name != "record.json"), dest)
        rec["update"] = inst.get("update") if inst.get("update") != rec["commit"] else None
        self.state["items"][cid] = rec
        self._save()
        self.skills.reload()
        self._log("rolled-back", cid, commit=rec["commit"][:10])
        return rec

    # ── first run ───────────────────────────────────────────────────────────
    def install_core(self) -> dict:
        """The reviewed core bundle (low risk, instruction-only, permissive license). Safe to run again."""
        if not self.has_index():
            self.download_index()
        done, failed = [], {}
        for cid in self.lock.get("core", []):
            if cid in self._installed_ids():
                done.append(cid)
                continue
            try:
                e = self.entries().get(cid)
                if not e or self.risk(e) not in ("LOW", "MEDIUM"):
                    raise ValueError("not low risk any more")
                self.install(cid)
                done.append(cid)
            except Exception as ex:
                failed[cid] = str(ex)[:200]
        self.state["core_done"] = not failed
        self._save()
        self._log("core-pack", installed=len(done), failed=len(failed))
        return {"installed": done, "failed": failed}

    def first_run(self, enabled: bool) -> None:
        """Called at start-up: on a new install, add the core bundle once in the background (needs internet)."""
        if not enabled or self.state.get("core_done") or self.state.get("core_tried"):
            return

        def go():
            self.state["core_tried"] = True
            try:
                self.install_core()
            except Exception as ex:
                log.info("core pack skipped: %s", ex)
                self.state["core_tried"] = False  # try again next start (likely offline)
            self._save()
        threading.Thread(target=go, daemon=True, name="catalog-core").start()

    def licenses(self) -> list[dict]:
        """Machine-readable license inventory of installed third-party components."""
        return [{"id": cid, "local": v["local"], "license": v.get("license"), "commit": v.get("commit"),
                 "source": self.source_url(self.entries()[cid]) if cid in self.entries() else ""}
                for cid, v in self._installed_ids().items()]
