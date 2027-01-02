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

from . import model_speed
from .config import DATA
from . import secure

log = logging.getLogger(__name__)
FILE = DATA / "providers.json"

# tier: "free" = recurring free tier (no credit card required), "paid" = pay-as-you-go or one-time trial credits, "local" = no key, your own machine.
PRESETS = {
    "gemini": {"name": "Google Gemini (AI Studio)", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "key_url": "https://aistudio.google.com/apikey", "tier": "free",
               "note": "Free tier: Gemini Flash, Flash-Lite & Gemma (no card)"},
    "groq": {"name": "Groq", "base_url": "https://api.groq.com/openai/v1",
             "key_url": "https://console.groq.com/keys", "tier": "free",
             "note": "Free tier: fast Llama, Qwen & Gemma (no card)"},
    "openrouter": {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1",
                   "key_url": "https://openrouter.ai/keys", "tier": "free",
                   "note": "Free tier: :free models only (paid models hidden)"},
    "github": {"name": "GitHub Models", "base_url": "https://models.inference.ai.azure.com",
               "key_url": "https://github.com/settings/tokens", "tier": "free",
               "note": "Free with GitHub account: GPT-4o, Llama, DeepSeek & Phi"},
    "cerebras": {"name": "Cerebras", "base_url": "https://api.cerebras.ai/v1",
                 "key_url": "https://cloud.cerebras.ai/platform", "tier": "free",
                 "note": "Free tier: ultra-fast Llama & Qwen (no card)"},
    "nvidia": {"name": "NVIDIA NIM", "base_url": "https://integrate.api.nvidia.com/v1",
               "key_url": "https://build.nvidia.com/settings/api-keys", "tier": "paid",
               "note": "Limited free trial credits; phone/card may be required"},
    "sambanova": {"name": "SambaNova Cloud", "base_url": "https://api.sambanova.ai/v1",
                  "key_url": "https://cloud.sambanova.ai/apis", "tier": "paid",
                  "note": "Limited free trial credits; pay as you go"},
    "mistral": {"name": "Mistral", "base_url": "https://api.mistral.ai/v1",
                "key_url": "https://console.mistral.ai/api-keys", "tier": "paid",
                "note": "Phone verification for Experiment plan; pay as you go"},
    "huggingface": {"name": "Hugging Face", "base_url": "https://router.huggingface.co/v1",
                    "key_url": "https://huggingface.co/settings/tokens", "tier": "paid",
                    "note": "Small monthly credit ($0.10/mo); mostly pay as you go"},
    "anthropic": {"name": "Anthropic Claude", "base_url": "https://api.anthropic.com/v1",
                  "key_url": "https://console.anthropic.com/settings/keys", "tier": "paid",
                  "note": "Claude Sonnet, Opus & Haiku (native Messages API)"},
    "openai": {"name": "OpenAI", "base_url": "https://api.openai.com/v1",
               "key_url": "https://platform.openai.com/api-keys", "tier": "paid",
               "note": "GPT-4o, GPT-4.1 & o-series reasoning models"},
    "deepseek": {"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
                 "key_url": "https://platform.deepseek.com/api_keys", "tier": "paid",
                 "note": "Low-cost DeepSeek Chat & Reasoner (R1) models"},
    "xai": {"name": "xAI Grok", "base_url": "https://api.x.ai/v1",
            "key_url": "https://console.x.ai", "tier": "paid",
            "note": "Grok reasoning & vision models"},
    "perplexity": {"name": "Perplexity", "base_url": "https://api.perplexity.ai",
                   "key_url": "https://www.perplexity.ai/settings/api", "tier": "paid",
                   "note": "Sonar models with live web search built in"},
    "together": {"name": "Together AI", "base_url": "https://api.together.xyz/v1",
                 "key_url": "https://api.together.ai/settings/api-keys", "tier": "paid",
                 "note": "Open-source models, pay as you go"},
    "fireworks": {"name": "Fireworks AI", "base_url": "https://api.fireworks.ai/inference/v1",
                  "key_url": "https://fireworks.ai/account/api-keys", "tier": "paid",
                  "note": "Fast serverless Llama, Qwen & DeepSeek"},
    "lmstudio": {"name": "LM Studio (this PC)", "base_url": "http://127.0.0.1:1234/v1", "no_key": True, "tier": "local"},
    "ollama-remote": {"name": "Ollama on another PC", "base_url": "http://192.168.0.2:11434/v1", "no_key": True,
                      "tier": "local"},
    "custom": {"name": "Custom (OpenAI-compatible)", "base_url": "https://", "no_key": False, "tier": "local"},
}


# Customers may only connect these hosted providers (fixed addresses): never this PC, the local network or a custom
# server, which would let a customer make the PC reach places it should not.
MEMBER_KINDS = {"nvidia", "gemini", "groq", "openrouter", "github", "sambanova", "cerebras", "mistral", "huggingface",
                "anthropic", "openai", "deepseek", "xai", "perplexity", "together", "fireworks"}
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
    if p.get("kind") == "openrouter" or "openrouter.ai" in (p.get("base_url") or "").lower():
        h["HTTP-Referer"] = "https://fulato.com"
        h["X-Title"] = "FULATO"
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


FALLBACK_MODELS = {
    "perplexity": ["sonar", "sonar-pro", "sonar-reasoning-pro", "sonar-deep-research"],
}


NON_CHAT_HINTS = (
    "antigravity", "allam", "orpheus", "guard", "shield", "reward", "embedding", "embed-",
    "aqa", "imagen", "veo", "tts", "whisper", "audio", "realtime", "transcribe", "moderation",
    "rerank", "lyria", "bison", "gecko", "learnlm", "robotics", "computer-use", "dall-e",
    "sora", "playai", "compound", "live-", "image-gen", "image-preview", "preview-tts",
    "native-audio", "flux", "stable-diffusion", "sdxl", "bge-", "nomic-embed", "voyage-",
    "text-moderation", "nvclip", "deplot", "kosmos", "paligemma",
    "-image", "flash-image", "pro-image", "nano-banana", "deep-research", "prompt-guard",
    "image-generation", "exp-0",
)
GEMINI_PAID_OR_RETIRED_HINTS = (
    "gemini-2.5-pro", "gemini-2.0-pro", "gemini-1.5-pro", "gemini-1.0",
    "gemini-ultra", "gemini-3-pro", "gemini-3.1-pro", "gemini-1.5-", "gemini-2.0-", "gemini-3.1-flash-lite-preview",
)
GITHUB_PAID_HINTS = ("o1-pro", "o3-pro", "gpt-5-pro")

def _is_chat_model(model_id: str) -> bool:
    low = model_id.lower()
    return not any(h in low for h in NON_CHAT_HINTS)


def _is_free_model(kind: str, model_id: str) -> bool:
    low = model_id.lower()
    if not _is_chat_model(model_id):
        return False
    preset = PRESETS.get(kind, {})
    if kind == "openrouter":
        return ":free" in low
    if kind == "gemini":
        return low.startswith(("gemini-", "gemma-")) and not any(h in low for h in GEMINI_PAID_OR_RETIRED_HINTS)
    if kind == "github":
        return not any(h in low for h in GITHUB_PAID_HINTS)
    return preset.get("tier") == "free"


def filter_models_for_kind(kind: str, models: list[str]) -> list[str]:
    """Keep working chat models only; for free-tier providers, hide paid/retired models."""
    chat = [m for m in models if _is_chat_model(m)]
    if PRESETS.get(kind, {}).get("tier") == "free":
        return [m for m in chat if _is_free_model(kind, m)]
    return chat


def _rank_models(models: list[str], kind: str = "") -> list[str]:
    """Best for conversation first: quick, current models of this provider."""
    base = filter_models_for_kind(kind, models) if kind else [m for m in models if _is_chat_model(m)]
    return model_speed.order_for_chat(kind, base)


_PILOT_KINDS = ("gemini", "groq", "openai", "cerebras", "anthropic", "mistral", "openrouter", "xai", "deepseek")


def quickest(models: list[dict], sees: bool = True, order=model_speed.order_for_speed) -> list[str]:
    """all_models() in the order Bloom asks them: the quickest of every key first, those that see the screen ahead."""
    kinds = {p["id"]: p.get("kind", "") for p in _load().get("providers", [])}
    groups: dict[tuple, dict] = {}
    for m in models:
        if is_api_model(m.get("value", "")):
            pid, _, name = m["value"][4:].partition("/")
            groups.setdefault((sees and not m.get("vision"), pid), {})[name] = m["value"]
    out = []
    for (blind, pid), names in groups.items():
        kind = kinds.get(pid, "")
        place = _PILOT_KINDS.index(kind) if kind in _PILOT_KINDS else len(_PILOT_KINDS)
        out += [((blind, i, place), names[n]) for i, n in enumerate(order(kind, list(names)))]
    return [v for _, v in sorted(out, key=lambda x: x[0])]


def test_provider(pid: str) -> dict:
    """Check the key and fetch the model list (costs nothing)."""
    p = _get(pid)
    t = time.time()
    r = requests.get(p["base_url"] + "/models", headers=_headers(p), timeout=20)
    if r.status_code in (401, 403):
        return {"ok": False, "error": "The API key was rejected (401/403)."}
    if not r.ok:
        if p.get("kind") in FALLBACK_MODELS and r.status_code in (404, 405):
            models = _rank_models(list(FALLBACK_MODELS[p["kind"]]), p.get("kind", ""))
        else:
            return {"ok": False, "error": f"HTTP {r.status_code}: {r.text[:200]}"}
    else:
        data = r.json()
        items = data.get("data") if isinstance(data, dict) else data
        raw = sorted({str(m.get("id") or m.get("name", "")).removeprefix("models/") for m in (items or []) if isinstance(m, dict)} - {""})
        models = _rank_models(raw, p.get("kind", ""))
    d = _load()
    for x in d["providers"]:
        if x["id"] == pid:
            x["models"] = models[:400]
            x["tested"] = int(time.time())
    _save(d)
    return {"ok": True, "models": models[:400], "ms": int((time.time() - t) * 1000)}


VISION_HINTS = ("claude-", "gpt-4o", "gpt-4.1", "gpt-5", "gpt-6", "gpt-7", "gemini-", "gemma-3", "gemma-4", "llama-4",
                "qwen2.5-vl", "qwen3-vl", "qwen3.8", "qwen-3.8", "grok-2-vision", "grok-4", "grok-5", "pixtral", "mistral-small",
                "mistral-large-4", "ministral", "deepseek-flash", "-vl", "-omni")


def _is_vision_model(model_id: str) -> bool:
    low = model_id.lower()
    return any(h in low for h in VISION_HINTS)


def all_models() -> list[dict]:
    """Models from every API connection, as choices for the brain: value 'api:<id>/<model>'."""
    free_out, paid_out = [], []
    for p in _load()["providers"]:
        if p.get("enabled", True):
            kind = p.get("kind", "")
            filtered = _rank_models(list(p.get("models", [])), kind)
            for m in filtered:
                free = _is_free_model(kind, m)
                item = {
                    "value": f"api:{p['id']}/{m}",
                    "label": m,
                    "group": "Free Models" if free else p["name"],
                    "provider": p["name"],
                    "free": free,
                    "vision": _is_vision_model(m),
                }
                (free_out if free else paid_out).append(item)
    return free_out + paid_out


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


def _is_reasoning_model(name: str) -> bool:
    """Detect reasoning models that reject `temperature` or require `max_completion_tokens`."""
    low = (name or "").strip().lower().rsplit("/", 1)[-1]
    return re.match(r"o[1-9]|gpt-[5-9]", low) is not None or "deepseek-reasoner" in low or "deepseek-r1" in low


def _is_openai_strict_reasoning(name: str) -> bool:
    low = (name or "").strip().lower().rsplit("/", 1)[-1]
    return re.match(r"o[1-9]|gpt-[5-9]", low) is not None


def _strip_images_openai(msgs: list[dict]) -> list[dict]:
    out = []
    for m in msgs:
        c = m.get("content")
        if isinstance(c, list):
            texts = [str(part.get("text") or "") for part in c if isinstance(part, dict) and part.get("type") == "text"]
            out.append({**m, "content": "\n".join(t for t in texts if t) or "[Image omitted: model is text-only]"})
        else:
            out.append(m)
    return out


def _merge_anthropic_roles(msgs: list[dict]) -> list[dict]:
    """Ensure Anthropic messages alternate cleanly between `user` and `assistant`, starting with `user`."""
    merged: list[dict] = []
    for m in msgs:
        role = m.get("role", "user")
        content = m.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": str(content or "")}]
        if merged and merged[-1]["role"] == role:
            prev = merged[-1]["content"]
            prev_blocks = prev if isinstance(prev, list) else [{"type": "text", "text": str(prev or "")}]
            merged[-1]["content"] = prev_blocks + blocks
        else:
            merged.append({"role": role, "content": blocks})
    while merged and merged[0]["role"] != "user":
        merged.pop(0)
    return merged or [{"role": "user", "content": [{"type": "text", "text": "Hello"}]}]


def _strip_images_anthropic(msgs: list[dict]) -> list[dict]:
    out = []
    for m in msgs:
        c = m.get("content")
        if isinstance(c, list):
            kept = [b for b in c if not (isinstance(b, dict) and b.get("type") == "image")]
            out.append({**m, "content": kept or [{"type": "text", "text": "[Image omitted: model is text-only]"}]})
        else:
            out.append(m)
    return out


def _to_anthropic(msgs: list) -> tuple[str, list[dict]]:
    """Convert internal chat history into Anthropic Messages API (system prompt + messages)."""
    sys_parts: list[str] = []
    out: list[dict] = []
    for m in msgs:
        m = m if isinstance(m, dict) else {"role": m.role, "content": m.content or "",
                                           **({"tool_calls": m.tool_calls} if getattr(m, "tool_calls", None) else {})}
        role = m.get("role", "user")
        if role == "system":
            if m.get("content"):
                sys_parts.append(str(m["content"]))
            continue
        if role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.get("tool_call_id") or "tool",
                     "content": str(m.get("content") or "")}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
            continue
        if role == "assistant":
            blocks: list[dict] = []
            if m.get("content"):
                blocks.append({"type": "text", "text": str(m["content"])})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function", {}) if isinstance(tc, dict) else getattr(tc, "function", None)
                name = fn.get("name", "") if isinstance(fn, dict) else getattr(fn, "name", "")
                args = fn.get("arguments", {}) if isinstance(fn, dict) else getattr(fn, "arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                tid = tc.get("id", "") if isinstance(tc, dict) else getattr(tc, "id", "")
                blocks.append({"type": "tool_use", "id": tid or uuid.uuid4().hex[:12], "name": name, "input": args or {}})
            first = next((b["id"] for b in blocks if b["type"] == "tool_use"), "")
            blocks = _thoughts.get(first, []) + blocks
            out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": ""}]})
            continue
        # user
        if m.get("images"):
            blocks = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": i}}
                      for i in m["images"]]
            blocks.append({"type": "text", "text": str(m.get("content") or "What is in this picture?")})
            out.append({"role": "user", "content": blocks})
        else:
            out.append({"role": "user", "content": str(m.get("content") or "")})
    return "\n\n".join(sys_parts), _merge_anthropic_roles(out)


_plain_post = requests.post
_lines = requests.Session()
_lines.mount("https://", requests.adapters.HTTPAdapter(pool_connections=12, pool_maxsize=12))


def post(url: str, **kw):
    """requests.post over a connection that stays open: the next question skips the handshake (often 0.1 to 0.3 s)."""
    if requests.post is not _plain_post:  # replaced by a test
        return requests.post(url, **kw)
    try:
        return _lines.post(url, **kw)
    except requests.exceptions.ConnectionError as e:
        if isinstance(e, requests.exceptions.Timeout) or "aborted" not in str(e).lower():
            raise
        return _lines.post(url, **kw)  # the other side had closed the kept connection meanwhile


def _unknown_speed_field(err_low: str) -> bool:
    return any(k in err_low for k in ("reason", "think", "effort", "output_config", "unknown", "unrecognized", "extra"))


# What Claude thought before it used a tool has to go back to it together with the result of that tool.
_thoughts: dict[str, list] = {}


def _anthropic_tools(tools: list) -> list[dict]:
    out = []
    for t in tools:
        schema = _tool_schema(t)
        fn = schema.get("function", schema)
        out.append({
            "name": fn["name"],
            "description": fn.get("description") or fn["name"],
            "input_schema": fn.get("parameters") or {"type": "object", "properties": {}},
        })
    return out


def _chat_anthropic(p: dict, name: str, msgs: list, tools: list, temperature: float, timeout: float = 180,
                    max_tokens: int = 2048, on_text=None, fast: bool = False) -> SimpleNamespace:
    system_prompt, anth_msgs = _to_anthropic(msgs)
    body: dict = {"model": name, "messages": anth_msgs or [{"role": "user", "content": "Hello"}],
                  "max_tokens": max_tokens, **model_speed.speed_fields("anthropic", name, fast)}
    if model_speed.takes_temperature(name):
        body["temperature"] = temperature
    if on_text:
        body["stream"] = True
    if system_prompt:
        body["system"] = system_prompt
    if tools:
        body["tools"] = _anthropic_tools(tools)
    headers = {"Content-Type": "application/json", "x-api-key": p.get("api_key", ""), "anthropic-version": "2023-06-01"}
    more = {"stream": True} if on_text else {}
    r = post(p["base_url"] + "/messages", headers=headers, json=body, timeout=timeout, **more)
    if not r.ok and r.status_code in (400, 422):
        err_low = (r.text or "").lower()
        retried = False
        if any(k in body for k in model_speed.SPEED_KEYS) and _unknown_speed_field(err_low):
            for k in model_speed.SPEED_KEYS:
                body.pop(k, None)
            retried = True
        if "temperature" in body and "temperature" in err_low:
            body.pop("temperature")
            retried = True
        if "tools" in body and any(k in err_low for k in ("tool", "function", "input_schema")):
            body.pop("tools", None)
            retried = True
        if any(k in err_low for k in ("image", "vision", "media_type", "source")):
            body["messages"] = _strip_images_anthropic(body["messages"])
            retried = True
        if retried:
            r = post(p["base_url"] + "/messages", headers=headers, json=body, timeout=timeout, **more)
    if not r.ok:
        raise RuntimeError(f"{p['name']} error {r.status_code}: {r.text[:300]}")
    streamed = bool(on_text) and "text/event-stream" in (r.headers.get("content-type") or "").lower()
    data = _read_anthropic_stream(r, on_text) if streamed else r.json()
    text_parts: list[str] = []
    calls = []
    for blk in data.get("content") or []:
        if blk.get("type") == "text":
            text_parts.append(blk.get("text", ""))
        elif blk.get("type") == "tool_use":
            calls.append(SimpleNamespace(
                id=blk.get("id") or uuid.uuid4().hex[:12],
                function=SimpleNamespace(name=blk.get("name", ""), arguments=blk.get("input") or {}),
            ))
    content = "".join(text_parts)
    if on_text and content and not calls and not streamed:
        try:
            on_text(content)
        except Exception:
            pass
    thought = [b for b in data.get("content") or [] if b.get("type") in ("thinking", "redacted_thinking")]
    if calls and thought:
        _thoughts[calls[0].id] = thought
        while len(_thoughts) > 60:
            _thoughts.pop(next(iter(_thoughts)))
    raw = {"role": "assistant", "content": content,
           **({"tool_calls": [{"id": c.id, "type": "function",
                               "function": {"name": c.function.name, "arguments": json.dumps(c.function.arguments)}}
                              for c in calls]} if calls else {})}
    return SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=calls, raw=raw))


def _read_anthropic_stream(r, on_text) -> dict:
    """Put Claude's answer together from its pieces, handing the words on as they come."""
    blocks: dict[int, dict] = {}
    for raw_line in r.iter_lines():
        line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
        if not line.startswith("data:"):
            continue
        try:
            ev = json.loads(line[5:])
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "error":
            raise RuntimeError(f"Claude error: {(ev.get('error') or {}).get('message', 'the answer stopped halfway')}")
        if ev.get("type") == "content_block_start":
            blocks[ev["index"]] = {**ev["content_block"], "_json": ""}
        elif ev.get("type") == "content_block_delta" and ev.get("index") in blocks:
            b, d = blocks[ev["index"]], ev.get("delta") or {}
            if d.get("type") == "text_delta":
                b["text"] = b.get("text", "") + d.get("text", "")
                try:
                    on_text(d.get("text", ""))
                except Exception:
                    pass
            elif d.get("type") == "input_json_delta":
                b["_json"] += d.get("partial_json", "")
            elif d.get("type") == "thinking_delta":
                b["thinking"] = b.get("thinking", "") + d.get("thinking", "")
            elif d.get("type") == "signature_delta":
                b["signature"] = b.get("signature", "") + d.get("signature", "")
    for b in blocks.values():
        text = b.pop("_json")
        if b.get("type") == "tool_use" and text:
            try:
                b["input"] = json.loads(text)
            except json.JSONDecodeError:
                b["input"] = {}
    return {"content": [blocks[i] for i in sorted(blocks)]}


def _parse_sse_stream(r, on_text=None) -> tuple[str, list, list]:
    """Read an OpenAI-compatible Server-Sent Events stream, invoking on_text per token."""
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tc_map: dict[int, dict] = {}
    for raw_line in r.iter_lines(decode_unicode=True):
        if not raw_line:
            continue
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            break
        try:
            ev = json.loads(payload)
        except json.JSONDecodeError:
            continue
        choices = ev.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        piece = delta.get("content")
        if piece:
            content_parts.append(piece)
            if on_text:
                try:
                    on_text(piece)
                except Exception:
                    pass
        rpiece = delta.get("reasoning_content")
        if rpiece:
            reasoning_parts.append(rpiece)
        for tc in delta.get("tool_calls") or []:
            idx = int(tc.get("index", 0))
            slot = tc_map.setdefault(idx, {
                "id": "",
                "type": tc.get("type") or "function",
                "function": {"name": "", "arguments": ""},
            })
            if tc.get("id"):
                slot["id"] = tc["id"]
            if tc.get("extra_content"):
                slot["extra_content"] = tc["extra_content"]
            fn = tc.get("function") or {}
            if fn.get("name"):
                slot["function"]["name"] += fn["name"]
            if fn.get("arguments"):
                slot["function"]["arguments"] += fn["arguments"]

    content = "".join(content_parts)
    raw_tcs = [tc_map[k] for k in sorted(tc_map)]
    calls = []
    for c in raw_tcs:
        args_str = c["function"].get("arguments") or "{}"
        try:
            args = json.loads(args_str) if isinstance(args_str, str) else args_str
        except json.JSONDecodeError:
            args = {}
        calls.append(SimpleNamespace(
            id=c.get("id") or uuid.uuid4().hex[:12],
            function=SimpleNamespace(name=c["function"]["name"], arguments=args),
        ))
    if not content and not calls and reasoning_parts:
        content = "".join(reasoning_parts)
        if on_text and content:
            try:
                on_text(content)
            except Exception:
                pass
    return content, calls, raw_tcs


def chat(model: str, msgs: list, tools: list, temperature: float = 0.4, timeout: float = 180,
         max_tokens: int = 2000, on_text=None, fast: bool = False) -> SimpleNamespace:
    """One step of a tool-using chat with any API model (OpenAI-compatible or Anthropic).

    Automatically adapts payloads across all 16+ providers: handles reasoning models
    (max_completion_tokens / no temperature), strips unsupported tools or images on
    HTTP 400/422, falls back to `reasoning_content` when `content` is empty, and
    streams tokens in real time via SSE when `on_text` is provided.
    """
    pid, _, name = model[4:].partition("/")
    p = _get(pid)
    kind = (p.get("kind") or "").lower()
    if kind == "anthropic":
        return _chat_anthropic(p, name, msgs, tools, temperature, timeout, max_tokens=max_tokens, on_text=on_text, fast=fast)

    oa_msgs = _to_openai(msgs)
    body: dict = {"model": name, "messages": oa_msgs}
    if _is_openai_strict_reasoning(name):
        body["max_completion_tokens"] = max_tokens
    else:
        body["temperature"] = temperature
        body["max_tokens"] = max_tokens
    body.update(model_speed.speed_fields(kind, name, fast, bool(tools)))

    skip_tools = kind == "perplexity" or "deepseek-reasoner" in name.lower()
    if tools and not skip_tools:
        body["tools"] = [_tool_schema(t) for t in tools]

    url = p["base_url"] + "/chat/completions"
    hdrs = _headers(p)
    want_stream = on_text is not None
    if want_stream:
        body["stream"] = True

    r = post(url, headers=hdrs, json=body, timeout=timeout, **({"stream": True} if want_stream else {}))

    for _ in range(3):
        if r.ok or r.status_code not in (400, 422):
            break
        err_low = (r.text or "").lower()
        changed = False
        if any(k in body for k in model_speed.SPEED_KEYS) and _unknown_speed_field(err_low):
            for k in model_speed.SPEED_KEYS:
                body.pop(k, None)
            changed = True
        if body.get("stream") and "stream" in err_low:
            body.pop("stream", None)
            want_stream = False
            changed = True
        if "max_tokens" in body and any(k in err_low for k in ("max_completion_tokens", "max_tokens", "temperature")):
            body.pop("max_tokens", None)
            body["max_completion_tokens"] = max_tokens
            body.pop("temperature", None)
            changed = True
        elif "temperature" in body and "temperature" in err_low:
            body.pop("temperature", None)
            changed = True
        if "tools" in body and any(k in err_low for k in ("tool", "function", "not support")):
            body.pop("tools", None)
            changed = True
        if any(k in err_low for k in ("image", "vision", "multimodal", "image_url")):
            stripped = _strip_images_openai(body["messages"])
            if stripped != body["messages"]:
                body["messages"] = stripped
                changed = True
        if not changed:
            break
        r = post(url, headers=hdrs, json=body, timeout=timeout, **({"stream": True} if want_stream else {}))

    if not r.ok:
        raise RuntimeError(f"{p['name']} error {r.status_code}: {r.text[:300]}")

    ctype = (r.headers.get("content-type") or "").lower() if hasattr(r, "headers") else ""
    if want_stream and "text/event-stream" in ctype:
        content, calls, raw_tcs = _parse_sse_stream(r, on_text=on_text)
        raw = {"role": "assistant", "content": content,
               **({"tool_calls": [{**orig, "id": c.id, "type": "function",
                                   "function": {"name": c.function.name, "arguments": json.dumps(c.function.arguments)}}
                                  for c, orig in zip(calls, raw_tcs)]} if calls else {})}
        return SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=calls, raw=raw))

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
    content = msg.get("content") or ""
    if not content and not calls:
        content = str(msg.get("reasoning_content") or "")
    if on_text and content and not calls:
        try:
            on_text(content)
        except Exception:
            pass
    # Send the tool calls back exactly as they came, extra fields included: Gemini 3 refuses the next step
    # (error 400) without its "extra_content.google.thought_signature".
    raw = {"role": "assistant", "content": content,
           **({"tool_calls": [{**orig, "id": c.id, "type": "function",
                               "function": {"name": c.function.name, "arguments": json.dumps(c.function.arguments)}}
                              for c, orig in zip(calls, msg.get("tool_calls") or [])]} if calls else {})}
    return SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=calls, raw=raw))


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
