"""Settings from config/assistant.json. Every path in the config is relative to the project folder."""
import json
import logging
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LOGS = ROOT / "logs"

DEFAULTS = {
    "name": "Jarvis",
    "wake_words": [],
    "user_title": "",
    "reply_language": "auto",
    "languages": ["bn", "en"],
    "server": {"host": "127.0.0.1", "port": 8765, "tls_port": 8766},
    "listen": {"vad_threshold": 0.5, "silence_ms": 1100, "max_seconds": 25, "follow_up_seconds": 12},
    "mode": "auto", "anywhere": True, "pc_access": False, "pc_access_locked": False, "call_names": [], "allow_commands": False, "name_bn": "", "name_say_en": "",   # auto: online extras when there is internet; offline: never use the internet; online
    "lan": False,     # let phones on the same Wi-Fi connect (needs the pair code)
    "online": {"llm": "", "voices": True, "bn_voice": "bn-BD-PradeepNeural", "en_voice": "en-GB-RyanNeural"},
}
CONFIG_FILE = ROOT / "config" / "assistant.json"


def save(cfg: dict) -> None:
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(CONFIG_FILE)


def renamed(cfg: dict) -> dict:
    """Up to 1.5.0 the assistant came as MAHBUB. An update keeps the settings file, so the new name is given here; the old
    names are still heard, and a name the user chose stays."""
    if cfg.get("name") == "MAHBUB":
        cfg["name"] = "FULATO"
        new = ["fulato", "ফুলাতো", "ফুলাটো", "foolato"]
        cfg["wake_words"] = new + [w for w in cfg.get("wake_words", []) if w not in new]
        for k, old, now in (("name_bn", "মাহবুব", "ফুলাতো"), ("name_say_en", "Mahboob", "Foolahto")):  # how a voice says it
            if cfg.get(k) == old:
                cfg[k] = now
    return cfg


def load() -> dict:
    cfg = renamed(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    for k, v in DEFAULTS.items():
        if isinstance(v, dict):
            cfg[k] = {**v, **cfg.get(k, {})}
        else:
            cfg.setdefault(k, v)
    return cfg


def path(p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else ROOT / q


def setup_logging() -> logging.Logger:
    LOGS.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(LOGS / "assistant.log", encoding="utf-8")],
    )
    return logging.getLogger("assistant")
