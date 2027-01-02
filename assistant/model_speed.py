"""Which model of an API key answers, and how it is asked to answer quickly.

Names are matched by family and version, not by one fixed list: a new version of a family is picked up by itself from
the list the key returns. Keep in step with app/src/models.ts (tests/test_model_speed.py runs both on the same cases).
"""
from __future__ import annotations

import re

# Families in the order they answer fastest, per provider. Inside one family the newest version wins.
FAST: dict[str, tuple[str, ...]] = {
    "gemini": (r"flash-lite", r"^gemini-3\.6-flash", r"^gemini-helium", r"^gemini-3-flash", r"flash", r"^gemini-"),
    "groq": (r"gpt-oss-20b", r"gpt-oss-120b", r"8b-instant", r"qwen", r"llama"),
    "cerebras": (r"gpt-oss", r"qwen", r"8b", r"llama"),
    "openai": (r"luna", r"terra", r"nano", r"mini", r"-sol", r"^gpt-4", r"^gpt-"),
    "anthropic": (r"haiku", r"sonnet", r"opus"),
    "mistral": (r"nano", r"ministral-.*3b", r"ministral-.*8b", r"ministral", r"small", r"flash"),
    "deepseek": (r"flash", r"chat"),
    "xai": (r"fast", r"mini", r"^grok-\d"),
    "perplexity": (r"^sonar$", r"^sonar"),
    "openrouter": (r"flash-lite", r"luna", r"haiku", r"gpt-oss-20b", r"lightning", r"nano(?!-omni)", r"gpt-oss",
                   r"gemma-.*26b", r"flash", r"gemma"),
}
FAST_ANY = (r"flash-lite|instant|lightning", r"nano|luna|haiku", r"gpt-oss-20b", r"(?<!ge)mini(?!max|stral)", r"flash|turbo",
            r"small|lite", r"gpt-oss|\b(?:7|8|9|17|20|26|27)b\b")

# Good for conversation: quick, and better at long answers than the smallest ones.
CHAT: dict[str, tuple[str, ...]] = {
    "gemini": (r"^gemini-3\.8-flash", r"^gemini-helium", r"^gemini-3\.6-flash", r"^gemini-3\.5-flash-lite",
               r"^gemini-3-flash", r"flash(?!-lite)", r"flash"),
    "groq": (r"gpt-oss-120b", r"gpt-oss-20b", r"qwen", r"llama"),
    "cerebras": (r"gpt-oss", r"qwen", r"llama"),
    "openai": (r"terra", r"luna", r"-sol", r"gpt-4\.1$", r"gpt-4o$", r"mini"),
    "anthropic": (r"sonnet", r"haiku", r"opus"),
    "mistral": (r"mistral.*flash", r"mistral-small", r"mistral.*large", r"nano", r"mistral-medium"),
    "deepseek": (r"flash", r"chat"),
    "xai": (r"^grok-\d",),
    "perplexity": (r"^sonar$", r"^sonar-pro$", r"^sonar"),
    "openrouter": (r"glm-\d", r"nemotron-3\.5", r"gemini-.*flash", r"terra", r"gpt-oss-120b", r"deepseek", r"gemma",
                   r"llama", r"qwen"),
}
CHAT_ANY = (r"gemini-.*flash", r"gpt-oss-120b", r"glm-\d", r"deepseek", r"qwen", r"llama", r"gpt-", r"mistral",
            r"grok", r"sonar")

# Never picked by itself: batch queues, costly "pro" versions, models for one special field, models made to think long.
NOT_AUTO = re.compile(r":batch|:tee|-pro\b|-cyber|codex|search-preview|reasoner|deep-research|-mythos|-fable|-astra|thinking")
LIGHT = re.compile(r"flash|helium|lite|luna|terra|haiku|nano|gpt-oss|instant|(?<!ge)mini(?!max|stral)|ministral|small")


def _version(low: str) -> float:
    m = re.search(r"(?:^|[a-z])[-/]?v?(\d{1,2})(?:[.-](\d{1,2}))?(?![\db])", re.sub(r"\d{4}-?\d{2}-?\d{2}|\d{6,}", "", low))
    return int(m[1]) + int(m[2] or 0) / 100 if m else 0


def _order(models: list[str], lists: tuple[tuple[str, ...], ...]) -> list[str]:
    def score(m: str) -> tuple:
        low, base = m.lower(), 0
        late = 500 if NOT_AUTO.search(low) else 0
        for patterns in lists:
            for i, pattern in enumerate(patterns):
                if re.search(pattern, low):
                    return base + i + late, -_version(low), len(m), m
            base += len(patterns)
        return base + late, -_version(low), len(m), m

    return sorted(models, key=score)


def order_for_chat(kind: str, models: list[str]) -> list[str]:
    return _order(models, (CHAT.get(kind, ()), CHAT_ANY))


def order_for_speed(kind: str, models: list[str]) -> list[str]:
    return _order(models, (FAST.get(kind, ()), FAST_ANY))


def _gemini_effort(low: str, fast: bool) -> str:
    if re.match(r"gemini-(4|3\.8)", low) or "pro" in low:
        return "low"  # no "minimal" there
    return "minimal" if fast or "lite" in low else "low"


def gemini_thinking(model: str, fast: bool = True) -> dict | None:
    """Gemini's own "generateContent": how much it thinks before it answers."""
    low = model.lower().removeprefix("models/")
    if not low.startswith("gemini-") or (not fast and not LIGHT.search(low)) or low.startswith("gemini-2.5-pro"):
        return None
    if low.startswith("gemini-2"):
        return {"thinkingBudget": 0} if low.startswith("gemini-2.5") else None
    return {"thinkingLevel": _gemini_effort(low, fast)}


def speed_fields(kind: str, model: str, fast: bool = False, tools: bool = False) -> dict:
    """Extra fields for a request in the OpenAI or Anthropic form, so the answer starts soon. A provider that does not
    know one of them answers 400; the caller then asks again without them."""
    low = model.lower().split("/")[-1]
    if not fast and not LIGHT.search(low) and kind != "deepseek":
        return {}
    if kind == "anthropic":
        if re.search(r"haiku-(4-5|5)", low):
            return {"thinking": {"type": "disabled"}} if fast else {"output_config": {"effort": "low"}}
        return {"output_config": {"effort": "low"}} if re.search(r"(sonnet|opus)-5", low) else {}
    if kind == "deepseek":
        return {} if "reasoner" in low else {"thinking": {"type": "disabled"}}
    if kind == "openrouter":
        known = r"gpt-oss|gpt-[5-9]|gemini-[3-9]|gemini-helium|grok|glm|nemotron|haiku|sonnet-5|deepseek-v4"
        return {"reasoning": {"effort": "low"}} if re.search(known, low) else {}
    if kind == "gemini":
        if re.match(r"gemini-2\.5-(flash|lite)", low):
            return {"reasoning_effort": "none"}
        return {"reasoning_effort": _gemini_effort(low, fast)} if re.match(r"gemini-([3-9]|helium)", low) else {}
    if "gpt-oss" in low:
        return {"reasoning_effort": "low"}
    if re.match(r"gpt-[6-9]", low) and ("luna" in low or "terra" in low):
        return {"reasoning_effort": "none" if fast or tools else "low"}
    if re.match(r"(gpt-[5-9]|o[1-9])", low):
        return {"reasoning_effort": "low"}
    if kind == "xai" and re.match(r"grok-(4\.[5-9]|[5-9])", low):
        return {"reasoning_effort": "low"}
    if kind == "groq" and "qwen" in low:
        return {"reasoning_effort": "none"}
    return {}


SPEED_KEYS = ("reasoning_effort", "reasoning", "thinking", "output_config")


def takes_temperature(model: str) -> bool:
    low = model.lower()
    return not re.match(r"(gpt-[5-9]|o[1-9])", low.split("/")[-1]) and not re.search(r"claude-([a-z]+-[5-9]|opus-4-[7-9])", low)
