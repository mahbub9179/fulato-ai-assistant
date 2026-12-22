"""Start the assistant: python -m assistant  (or run.bat / the desktop app)

Options:
  --app             started by the desktop app: no console input
  --text            type commands in this window instead of using the PC microphone
  --no-voice        no speech in or out (text only)
  --once "TEXT"     answer one command and exit
  --selftest        offline check: speak, listen to the recording, think (no mic needed)
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time

os.environ.setdefault("HF_HUB_OFFLINE", "1")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from . import config  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(prog="assistant")
    ap.add_argument("--app", action="store_true")
    ap.add_argument("--text", action="store_true")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--once", default="")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    config.setup_logging()
    cfg = config.load()
    name = cfg["name"]

    from . import privacy
    privacy.apply_restore()  # a backup the owner chose to restore, before anything reads the data

    if a.selftest:
        from .selftest import run
        sys.exit(run(cfg))
    if a.once:
        from .brain import Brain
        reply = Brain(cfg).ask(a.once)
        print(f"{name}: {reply}")
        if not a.no_voice:
            from .voice_out import Speaker
            Speaker(cfg).say(reply)
        return

    from .core import Assistant
    from .server import Hub, ServerControl
    hub = Hub(name)
    asst = Assistant(cfg, hub, use_mic=not (a.text or a.no_voice), use_voice=not a.no_voice)
    srv = ServerControl(hub, asst, cfg["server"]["port"], cfg["server"].get("tls_port"))
    asst.on_lan_change = srv.restart
    srv.start(cfg.get("lan", False))
    print(f"[{name}] open http://localhost:{cfg['server']['port']}", flush=True)
    if cfg.get("lan", False):
        print(f"[{name}] Wi-Fi TLS active on port {srv.tls_port}", flush=True)
    threading.Thread(target=asst.load, daemon=True, name="load").start()

    try:
        if asst.use_mic:
            asst.ready.wait()
            if asst.ready.is_set() and asst.listener:
                print(f"[{name}] listening. Say \"{name}\" and your command.", flush=True)
                asst.mic_loop()
        elif a.text:
            while True:
                line = input("> ").strip()
                if line:
                    asst.submit_pc(line, "console")
        while True:
            time.sleep(3600)
    except (KeyboardInterrupt, EOFError):
        print(f"\n[{name}] bye.")
