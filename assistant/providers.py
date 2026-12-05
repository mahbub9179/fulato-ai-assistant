"""Optional AI APIs and custom API tools.

The assistant always runs on its own local models. Adding an API key here lets you also pick that
provider's models as the brain (or for an agent). Most providers speak the OpenAI chat format, so one
client covers OpenAI, Claude (Anthropic), Gemini, OpenRouter, Groq, DeepSeek, Mistral, xAI, Together,
LM Studio, another Ollama PC, or any custom OpenAI-compatible server.

Custom API tools are any REST APIs the assistant may call (weather, a CRM, your own server...).
Every account has its own keys: the PC owner's stay in data/providers.json, every other account's in
data/providers/<account>.json. Keys are encrypted with Windows DPAPI, never sent back to the app in full, and one
account can never list or use another account's keys (the admin cannot read a customer's keys either).
"""
from __future__ import annotations

import copy
import os
import json
import logging
import re
import time
import uuid
from types import SimpleNamespace

import requests

from .config import DATA
from . import secure

log = logging.getLogger(__name__)
FILE = DATA / "providers.json"

# tier: "free" = has a free tier (a key is still needed), "paid" = pay as you go, "local" = no key, your own machine.
PRESETS = {
    "gemini": {"name": "Google Gemini (AI Studio)", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "key_url": "https://aistudio.google.com/apikey", "tier": "free", "note": "Free tier: Gemini Flash models"},
    "groq": {"name": "Groq", "base_url": "https://api.groq.com/openai/v1", "key_url": "https://console.groq.com/keys",
             "tier": "free", "note": "Free tier: very fast Llama and Qwen models"},
    "openrouter": {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "key_url": "https://openrouter.ai/keys",
                   "tier": "free", "note": "Free models marked :free, plus paid ones"},
    "mistral": {"name": "Mistral", "base_url": "https://api.mistral.ai/v1", "key_url": "https://console.mistral.ai/api-keys",
                "tier": "free", "note": "Free experiment plan"},
    "cerebras": {"name": "Cerebras", "base_url": "https://api.cerebras.ai/v1", "key_url": "https://cloud.cerebras.ai/platform",
                 "tier": "free", "note": "Free tier: fast Llama models"},
    "openai": {"name": "OpenAI", "base_url": "https://api.openai.com/v1", "key_url": "https://platform.openai.com/api-keys",
               "tier": "paid", "note": "GPT models"},
    "anthropic": {"name": "Anthropic Claude", "base_url": "https://api.anthropic.com/v1",
                  "key_url": "https://console.anthropic.com/settings/keys", "tier": "paid", "note": "Claude models"},
    "deepseek": {"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "key_url": "https://platform.deepseek.com/api_keys",
                 "tier": "paid", "note": "Low-cost reasoning models"},
    "xai": {"name": "xAI Grok", "base_url": "https://api.x.ai/v1", "key_url": "https://console.x.ai", "tier": "paid",
            "note": "Grok models"},
    "together": {"name": "Together AI", "base_url": "https://api.together.xyz/v1",
                 "key_url": "https://api.together.ai/settings/api-keys", "tier": "paid", "note": "Open models, pay as you go"},
    "lmstudio": {"name": "LM Studio (this PC)", "base_url": "http://127.0.0.1:1234/v1", "no_key": True, "tier": "local"},
    "ollama-remote": {"name": "Ollama on another PC", "base_url": "http://192.168.0.2:11434/v1", "no_key": True,
                      "tier": "local"},
    "custom": {"name": "Custom (OpenAI-compatible)", "base_url": "https://", "no_key": False, "tier": "local"},
}


# Customers may only connect these hosted providers (fixed addresses): never this PC, the local network or a custom
# server, which would let a customer make the PC reach places it should not.
MEMBER_KINDS = {"gemini", "groq", "openrouter", "deepseek", "mistral", "cerebras", "openai", "anthropic", "xai",
                "together"}
MAX_PER_ACCOUNT = 12


def account() -> str:
    """Whose keys: "" for the PC owner (voice, the PC itself and the owner's admin account), else the account id."""
    from .tools import who
    w = who()
    uid = w["uid"]
    if not uid:
        return ""
    if w["admin"]:
        from . import accounts
        if uid == next((u["id"] for u in accounts.users() if u.get("role") == "admin"), ""):
            return ""
    return uid


def is_member() -> bool:
    from .tools import is_member as m
    return m()


def _path():
    a = account()
    return FILE if not a else DATA / "providers" / (re.sub(r"[^A-Za-z0-9_-]", "", a) + ".json")


def _load() -> dict:
    try:
        d = json.loads(_path().read_text(encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("providers", [])
    d.setdefault("apis", [])
    for p in d["providers"]:
        if p.get("api_key"):
            p["api_key"] = secure.unseal(p["api_key"])
    for a in d["apis"]:
        a["headers"] = {h: secure.unseal(v) for h, v in (a.get("headers") or {}).items()}
    return d


def _save(d: dict) -> None:
    f = _path()
    f.parent.mkdir(parents=True, exist_ok=True)
    d = copy.deepcopy(d)
    for p in d.get("providers", []):
        if p.get("api_key"):
            p["api_key"] = secure.seal(p["api_key"])
    for a in d.get("apis", []):
        a["headers"] = {h: secure.seal(v) for h, v in (a.get("headers") or {}).items()}
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, f)


def _mask(k: str) -> str:
    return (k[:4] + "…" + k[-4:]) if k and len(k) > 10 else ("set" if k else "")


def _headers(p: dict) -> dict:
    h = {"Content-Type": "application/json"}
    if p.get("api_key"):
        h["Authorization"] = f"Bearer {p['api_key']}"
        if p.get("kind") == "anthropic":
            h["x-api-key"] = p["api_key"]
            h["anthropic-version"] = "2023-06-01"
    if p.get("kind") == "openrouter":
        h["X-Title"] = "Offline Assistant"
    return h


# ── providers ───────────────────────────────────────────────────────────────
def listing() -> dict:
    d = _load()
    if is_member():  # a customer: its own keys for the hosted providers only, no custom API tools
        return {"presets": {k: v for k, v in PRESETS.items() if k in MEMBER_KINDS}, "member": True,
                "providers": [{k: v for k, v in p.items() if k != "api_key"} | {"key": _mask(p.get("api_key", ""))}
                              for p in d["providers"]], "apis": []}
    return {"presets": PRESETS,
            "providers": [{k: v for k, v in p.items() if k != "api_key"} | {"key": _mask(p.get("api_key", ""))}
                          for p in d["providers"]],
            "apis": [{k: v for k, v in a.items() if k != "headers"} | {"headers": {h: _mask(v) for h, v in a.get("headers", {}).items()}}
                     for a in d["apis"]]}


def save_provider(body: dict) -> dict:
    d = _load()
    pid = body.get("id") or uuid.uuid4().hex[:8]
    old = next((p for p in d["providers"] if p["id"] == pid), None)
    kind = body.get("kind") or (old or {}).get("kind") or "custom"
    if is_member():
        if kind not in MEMBER_KINDS:
            raise ValueError("Choose one of the listed AI providers.")
        if not old and len(d["providers"]) >= MAX_PER_ACCOUNT:
            raise ValueError(f"You can keep up to {MAX_PER_ACCOUNT} API connections.")
        body = {**body, "base_url": PRESETS[kind]["base_url"]}  # always the provider's own address
        if not (body.get("api_key") or (old or {}).get("api_key")):
            raise ValueError("Paste your API key.")
    p = {"id": pid, "kind": kind,
         "name": (body.get("name") or (old or {}).get("name") or PRESETS.get(kind, {}).get("name") or kind).strip(),
         "base_url": (body.get("base_url") or (old or {}).get("base_url") or PRESETS.get(kind, {}).get("base_url", "")).rstrip("/"),
         "api_key": body.get("api_key") if body.get("api_key") else (old or {}).get("api_key", ""),
         "models": (old or {}).get("models", []), "enabled": body.get("enabled", (old or {}).get("enabled", True))}
    d["providers"] = [x for x in d["providers"] if x["id"] != pid] + [p]
    _save(d)
    return p


def delete_provider(pid: str) -> None:
    d = _load()
    d["providers"] = [x for x in d["providers"] if x["id"] != pid]
    _save(d)


def _get(pid: str) -> dict:
    p = next((x for x in _load()["providers"] if x["id"] == pid), None)
    if not p:
        raise ValueError(f"No API connection {pid}")
    return p


def test_provider(pid: str) -> dict:
    """Check the key and fetch the model list (costs nothing)."""
    p = _get(pid)
    t = time.time()
    r = requests.get(p["base_url"] + "/models", headers=_headers(p), timeout=20)
    if r.status_code in (401, 403):
        return {"ok": False, "error": "The API key was rejected (401/403)."}
    if not r.ok:
        return {"ok": False, "error": f"HTTP {r.status_code}: {r.text[:200]}"}
    data = r.json()
    items = data.get("data") if isinstance(data, dict) else data
    models = sorted({str(m.get("id") or m.get("name", "")).removeprefix("models/") for m in (items or []) if isinstance(m, dict)} - {""})
    d = _load()
    for x in d["providers"]:
        if x["id"] == pid:
            x["models"] = models[:400]
            x["tested"] = int(time.time())
    _save(d)
    return {"ok": True, "models": models[:400], "ms": int((time.time() - t) * 1000)}


def all_models() -> list[dict]:
    """Models from every API connection, as choices for the brain: value 'api:<id>/<model>'."""
    out = []
    for p in _load()["providers"]:
        if p.get("enabled", True):
            out += [{"value": f"api:{p['id']}/{m}", "label": m, "group": p["name"]} for m in p.get("models", [])]
    return out


def is_api_model(model: str) -> bool:
    return model.startswith("api:")


def _tool_schema(fn) -> dict:
    from ollama._utils import convert_function_to_tool
    return convert_function_to_tool(fn).model_dump(exclude_none=True)


def _to_openai(msgs: list) -> list[dict]:
    out = []
    for m in msgs:
        m = m if isinstance(m, dict) else {"role": m.role, "content": m.content or "",
                                           **({"tool_calls": m.tool_calls} if getattr(m, "tool_calls", None) else {})}
        if m.get("images"):
            parts = [{"type": "text", "text": m.get("content") or "What is in this picture?"}]
            parts += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + i}} for i in m["images"]]
            out.append({"role": m["role"], "content": parts})
        else:
            out.append({k: v for k, v in m.items() if k in ("role", "content", "tool_calls", "tool_call_id", "name")})
    return out


def chat(model: str, msgs: list, tools: list, temperature: float = 0.4) -> SimpleNamespace:
    """One step of a tool-using chat with an API model. Returns an object shaped like Ollama's reply."""
    pid, _, name = model[4:].partition("/")
    p = _get(pid)
    body = {"model": name, "messages": _to_openai(msgs), "temperature": temperature, "max_tokens": 2000}
    if tools:
        body["tools"] = [_tool_schema(t) for t in tools]
    r = requests.post(p["base_url"] + "/chat/completions", headers=_headers(p), json=body, timeout=180)
    if not r.ok:
        raise RuntimeError(f"{p['name']} error {r.status_code}: {r.text[:300]}")
    msg = r.json()["choices"][0]["message"]
    calls = []
    for c in msg.get("tool_calls") or []:
        args = c["function"].get("arguments") or "{}"
        try:
            args = json.loads(args) if isinstance(args, str) else args
        except json.JSONDecodeError:
            args = {}
        calls.append(SimpleNamespace(id=c.get("id") or uuid.uuid4().hex[:12],
                                     function=SimpleNamespace(name=c["function"]["name"], arguments=args)))
    # Send the tool calls back exactly as they came, extra fields included: Gemini 3 refuses the next step
    # (error 400) without its "extra_content.google.thought_signature".
    raw = {"role": "assistant", "content": msg.get("content") or "",
           **({"tool_calls": [{**orig, "id": c.id, "type": "function",
                               "function": {"name": c.function.name, "arguments": json.dumps(c.function.arguments)}}
                              for c, orig in zip(calls, msg.get("tool_calls") or [])]} if calls else {})}
    return SimpleNamespace(message=SimpleNamespace(content=msg.get("content") or "", tool_calls=calls, raw=raw))


# ── custom API tools ────────────────────────────────────────────────────────
def save_api(body: dict) -> dict:
    d = _load()
    aid = re.sub(r"[^a-z0-9_-]+", "-", (body.get("id") or body.get("name") or "api").lower()).strip("-")
    old = next((a for a in d["apis"] if a["id"] == aid), {})
    headers = dict(old.get("headers", {}))
    for k, v in (body.get("headers") or {}).items():
        if v and "…" not in v and v != "set":
            headers[k] = v
    a = {"id": aid, "name": body.get("name") or aid, "base_url": (body.get("base_url") or "").rstrip("/"),
         "description": body.get("description", ""), "headers": headers}
    d["apis"] = [x for x in d["apis"] if x["id"] != aid] + [a]
    _save(d)
    return a


def delete_api(aid: str) -> None:
    d = _load()
    d["apis"] = [x for x in d["apis"] if x["id"] != aid]
    _save(d)


def apis_prompt() -> str:
    if is_member():
        return ""
    apis = _load()["apis"]
    return "\n".join(f"- {a['id']}: {a['base_url']} — {a['description'][:200]}" for a in apis)


def call_api(api: str, path: str = "", method: str = "GET", query: str = "", body: str = "") -> str:
    if is_member():
        return "Custom API tools are only for the owner."
    a = next((x for x in _load()["apis"] if x["id"] == api), None)
    if not a:
        return f"No API called {api}."
    url = a["base_url"] + ("/" + path.lstrip("/") if path else "")
    try:
        r = requests.request(method.upper(), url, headers={"Accept": "application/json", **a.get("headers", {})},
                             params=dict(x.split("=", 1) for x in query.split("&") if "=" in x) if query else None,
                             data=body.encode() if body else None, timeout=60)
    except Exception as e:
        return f"Request failed: {e}"
    return f"HTTP {r.status_code}\n{r.text[:6000]}"
