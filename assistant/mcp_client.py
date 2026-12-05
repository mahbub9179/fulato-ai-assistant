"""MCP client: connect FULATO to Model Context Protocol servers the owner adds (Settings -> MCP servers).

Two transports: "stdio" (a program on this PC, spoken to over its stdin/stdout) and "http" (Streamable HTTP).
Only the owner can add, change or use servers; customers never see them. The AI reaches them through two tools,
mcp_tools (what a server offers) and mcp_call (run one tool). With "Ask first" on (the default) every call waits
for the owner's OK on this PC. Secrets in headers or environment values are sealed with Windows DPAPI.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid

from .config import DATA

log = logging.getLogger(__name__)
FILE = DATA / "mcp_servers.json"
PROTOCOL = "2025-06-18"
TIMEOUT = 60
_lock = threading.Lock()
_clients: dict[str, "Client"] = {}
__import__("atexit").register(lambda: stop_all())  # never leave server programs running after FULATO closes


# ── settings ──────────────────────────────────────────────────────────────────
def _seal(v: str) -> str:
    from . import secure
    return "sealed:" + secure.seal(v) if v and not v.startswith("sealed:") else v


def _unseal(v: str) -> str:
    from . import secure
    return secure.unseal(v[7:]) if isinstance(v, str) and v.startswith("sealed:") else v


def servers() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(items: list[dict]) -> None:
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(FILE)


def public(s: dict) -> dict:
    """A server as the app shows it: secret values hidden."""
    out = {k: v for k, v in s.items() if k not in ("headers", "env")}
    out["headers"] = {k: "••••" for k in (s.get("headers") or {})}
    out["env"] = {k: "••••" for k in (s.get("env") or {})}
    c = _clients.get(s["id"])
    out["status"] = c.status() if c else {"connected": False, "tools": [], "error": ""}
    return out


def save_server(body: dict) -> dict:
    items = servers()
    sid = str(body.get("id") or "")
    old = next((s for s in items if s["id"] == sid), None) if sid else None
    name = re.sub(r"[^\w .-]", "", str(body.get("name") or (old or {}).get("name") or "")).strip()[:40]
    if not name:
        raise ValueError("Give the server a name.")
    transport = str(body.get("transport") or (old or {}).get("transport") or "stdio")
    if transport not in ("stdio", "http"):
        raise ValueError("The connection type must be stdio or http.")
    s = {"id": sid or uuid.uuid4().hex[:10], "name": name, "transport": transport,
         "enabled": bool(body.get("enabled", (old or {}).get("enabled", True))),
         "ask_first": bool(body.get("ask_first", (old or {}).get("ask_first", True)))}
    if transport == "stdio":
        s["command"] = str(body.get("command") if "command" in body else (old or {}).get("command", "")).strip()
        args = body.get("args", (old or {}).get("args", []))
        s["args"] = [str(a) for a in args] if isinstance(args, list) else str(args).split()
        if not s["command"]:
            raise ValueError("Give the command that starts the server, for example: python or npx.")
    else:
        s["url"] = str(body.get("url") or (old or {}).get("url", "")).strip()
        if not re.match(r"^https?://", s["url"]):
            raise ValueError("Give the server's address, starting with http:// or https://.")
    for key in ("headers", "env"):
        new = body.get(key)
        keep = dict((old or {}).get(key) or {})
        if isinstance(new, dict):  # "••••" means: keep the saved value
            keep = {k: (keep.get(k, "") if v == "••••" else _seal(str(v))) for k, v in new.items() if str(k).strip()}
        s[key] = keep
    if any(x["name"].lower() == name.lower() and x["id"] != s["id"] for x in items):
        raise ValueError("Another server already has that name.")
    items = [x for x in items if x["id"] != s["id"]] + [s]
    _save(items)
    stop(s["id"])  # reconnect with the new settings on next use
    return public(s)


def delete_server(sid: str) -> None:
    stop(sid)
    _save([s for s in servers() if s["id"] != sid])


# ── the protocol ──────────────────────────────────────────────────────────────
class McpError(Exception):
    pass


class Client:
    def __init__(self, s: dict):
        self.s, self.proc, self.session = s, None, ""
        self.pending: dict[int, queue.Queue] = {}
        self.next_id, self.tools, self.error, self.info = 0, [], "", {}
        self.io = threading.Lock()

    # transport
    def _send(self, msg: dict, wait: bool = True) -> dict | None:
        if self.s["transport"] == "stdio":
            return self._send_stdio(msg, wait)
        return self._send_http(msg, wait)

    def _start_stdio(self) -> None:
        cmd = shutil.which(self.s["command"]) or self.s["command"]
        env = {**os.environ, **{k: _unseal(v) for k, v in (self.s.get("env") or {}).items()}}
        DATA.mkdir(parents=True, exist_ok=True)  # a fresh install has no data folder yet
        self.proc = subprocess.Popen([cmd, *self.s.get("args", [])], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env, cwd=str(DATA),
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()

    def _read(self) -> None:
        for raw in self.proc.stdout:
            try:
                msg = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("id") in self.pending and ("result" in msg or "error" in msg):
                self.pending[msg["id"]].put(msg)
        for q in list(self.pending.values()):
            q.put({"error": {"message": "the server stopped"}})

    def _drain(self) -> None:
        for raw in self.proc.stderr:  # servers log to stderr; keep the last line for errors
            line = raw.decode("utf-8", "replace").strip()
            if line:
                self.error = line[:300]

    def _send_stdio(self, msg: dict, wait: bool) -> dict | None:
        if not self.proc or self.proc.poll() is not None:
            raise McpError("the server is not running" + (f": {self.error}" if self.error else ""))
        q = queue.Queue() if wait else None
        if wait:
            self.pending[msg["id"]] = q
        with self.io:
            self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        if not wait:
            return None
        try:
            return q.get(timeout=TIMEOUT)
        except queue.Empty:
            raise McpError(f"no answer in {TIMEOUT} seconds")
        finally:
            self.pending.pop(msg["id"], None)

    def _send_http(self, msg: dict, wait: bool) -> dict | None:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": PROTOCOL,
                   **{k: _unseal(v) for k, v in (self.s.get("headers") or {}).items()}}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.s["url"], json.dumps(msg).encode(), headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                self.session = r.headers.get("Mcp-Session-Id") or self.session
                body = r.read().decode("utf-8", "replace")
                kind = r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            raise McpError(f"HTTP {e.code}: {e.read()[:200].decode('utf-8', 'replace')}")
        except urllib.error.URLError as e:
            raise McpError(f"cannot reach {self.s['url']}: {e.reason}")
        if not wait:
            return None
        if "text/event-stream" in kind:  # the answer comes as server-sent events; find the one for this request
            for block in body.split("\n\n"):
                data = "\n".join(l[5:].lstrip() for l in block.splitlines() if l.startswith("data:"))
                try:
                    m = json.loads(data) if data else None
                except ValueError:
                    continue
                if isinstance(m, dict) and m.get("id") == msg["id"]:
                    return m
            raise McpError("the server's answer had no result")
        return json.loads(body)

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        m = self._send({"jsonrpc": "2.0", "id": self.next_id, "method": method, **({"params": params} if params else {})})
        if "error" in m:
            raise McpError(str(m["error"].get("message") or m["error"]))
        return m.get("result") or {}

    # lifecycle
    def connect(self) -> None:
        if self.s["transport"] == "stdio":
            self._start_stdio()
        r = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                        "clientInfo": {"name": "FULATO", "version": "1.0"}})
        self.info = r.get("serverInfo") or {}
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"}, wait=False)
        self.refresh()
        self.error = ""

    def refresh(self) -> list[dict]:
        tools, cursor = [], None
        for _ in range(20):
            r = self.request("tools/list", {"cursor": cursor} if cursor else None)
            tools += r.get("tools") or []
            cursor = r.get("nextCursor")
            if not cursor:
                break
        self.tools = tools
        return tools

    def call(self, tool: str, arguments: dict) -> str:
        r = self.request("tools/call", {"name": tool, "arguments": arguments or {}})
        parts = []
        for c in r.get("content") or []:
            if c.get("type") == "text":
                parts.append(c.get("text", ""))
            elif c.get("type") == "resource":
                parts.append(str((c.get("resource") or {}).get("text") or (c.get("resource") or {}).get("uri", "")))
            else:
                parts.append(f"[{c.get('type')} content]")
        if not parts and r.get("structuredContent") is not None:
            parts.append(json.dumps(r["structuredContent"], ensure_ascii=False))
        text = "\n".join(parts) or "(no output)"
        return ("TOOL ERROR: " + text) if r.get("isError") else text

    def alive(self) -> bool:
        return self.s["transport"] == "http" or bool(self.proc and self.proc.poll() is None)

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def status(self) -> dict:
        return {"connected": self.alive() and bool(self.info or self.tools), "error": self.error,
                "server": self.info.get("name", ""), "version": self.info.get("version", ""),
                "tools": [{"name": t["name"], "description": (t.get("description") or "")[:200]} for t in self.tools]}


def client(sid_or_name: str) -> Client:
    s = next((x for x in servers() if x["id"] == sid_or_name or x["name"].lower() == str(sid_or_name).lower()), None)
    if not s:
        raise McpError(f"no MCP server called {sid_or_name}")
    if not s.get("enabled", True):
        raise McpError(f"the MCP server {s['name']} is turned off in Settings")
    with _lock:
        c = _clients.get(s["id"])
        if c and c.alive() and c.info:
            return c
        if c:
            c.close()
        c = Client(s)
        _clients[s["id"]] = c
        try:
            c.connect()
        except Exception as e:
            c.error = str(e)[:300]
            c.close()
            raise McpError(f"could not connect to {s['name']}: {e}")
        return c


def test(sid: str) -> dict:
    t = time.time()
    try:
        c = client(sid)
        c.refresh()
        return {"ok": True, "ms": int((time.time() - t) * 1000), **c.status()}
    except Exception as e:
        return {"ok": False, "ms": int((time.time() - t) * 1000), "error": str(e)[:300], "tools": []}


def stop(sid: str) -> None:
    with _lock:
        c = _clients.pop(sid, None)
    if c:
        c.close()


def stop_all() -> None:
    for sid in list(_clients):
        stop(sid)


def ask_first(server: str) -> bool:
    s = next((x for x in servers() if x["id"] == server or x["name"].lower() == str(server).lower()), None)
    return not s or s.get("ask_first", True)


def prompt_line() -> str:
    """One line for the system prompt naming the connected tool servers (empty when there are none)."""
    names = [s["name"] for s in servers() if s.get("enabled", True)]
    return ("- Extra tools from MCP servers: " + ", ".join(names) + ". Call mcp_tools to see what one offers, "
            "then mcp_call to use it.\n") if names else ""


# ── the AI's tools (owner only) ───────────────────────────────────────────────
def mcp_tools(server: str = "") -> str:
    """List the tools that an MCP server offers, with their parameters. Leave server empty to list the servers.

    Args:
        server: The MCP server's name (empty to list all servers).
    """
    if not server:
        items = [s for s in servers() if s.get("enabled", True)]
        return "MCP servers: " + ", ".join(s["name"] for s in items) if items else "No MCP servers are set up."
    try:
        c = client(server)
    except Exception as e:
        return f"FAILED: {e}"
    return "\n".join(f"- {t['name']}: {(t.get('description') or '')[:300]}\n  parameters: "
                     f"{json.dumps((t.get('inputSchema') or {}).get('properties', {}), ensure_ascii=False)[:600]}"
                     for t in c.tools) or "This server offers no tools."


def mcp_call(server: str, tool: str, arguments: dict | None = None) -> str:
    """Run one tool on an MCP server (call mcp_tools first to see its tools and parameters).

    Args:
        server: The MCP server's name.
        tool: The tool's name.
        arguments: The tool's parameters as an object.
    """
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except ValueError:
            return "FAILED: arguments must be a JSON object."
    try:
        c = client(server)
        if tool not in {t["name"] for t in c.tools}:
            return f"FAILED: {server} has no tool called {tool}. Its tools: {', '.join(t['name'] for t in c.tools)}"
        return c.call(tool, arguments or {})[:8000]
    except Exception as e:
        return f"FAILED: {e}"
