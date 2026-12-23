"""An engine for tests with its own empty data folder, settings file and port. It never reads or changes data/, so the
owner's accounts, keys, projects and emergency stop stay as they are.

    python -m tests.throwaway_engine FOLDER [PORT] [MODEL]

It makes one admin. Its password comes from FULATO_TEST_ADMIN_PASSWORD (chosen at random by the test that starts it)
or there is none; a signed-in session is written to FOLDER/session.txt either way.
"""
import json
import os
import sys
import threading
import time
from pathlib import Path


def main(folder: str, port: str = "8775", model: str = "") -> None:
    home = Path(folder).resolve()
    data, logs = home / "data", home / "logs"
    data.mkdir(parents=True, exist_ok=True)
    logs.mkdir(exist_ok=True)
    from assistant import config
    real = config.ROOT / "data"
    if home == config.ROOT or real in (home, *home.parents):
        sys.exit("Choose a folder outside data/.")
    cfg = json.loads(config.CONFIG_FILE.read_text(encoding="utf-8"))
    cfg.update(lan=False, server={"host": "127.0.0.1", "port": int(port), "tls_port": int(port) + 1}, pc_access=False,
               allow_commands=False, auto_update=False, catalog_core=False)
    cfg.pop("telegram", None)
    if model:
        cfg.setdefault("llm", {}).update(main=model, num_ctx=8192)
    config.DATA, config.LOGS, config.CONFIG_FILE = data, logs, home / "assistant.json"
    config.CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    # from here on: every module takes the folders above
    from assistant import accounts, core, server, studio, studio_ai, studio_fix, studio_flow, updater, video
    for m in (studio, studio_ai, studio_fix, studio_flow, video):  # these build their folder from ROOT
        for k, v in list(vars(m).items()):
            if isinstance(v, Path) and real / "studio" in (v, *v.parents):
                setattr(m, k, data / "studio" / v.relative_to(real / "studio"))
    for name, m in list(sys.modules.items()):
        for k, v in list(vars(m).items()) if name.startswith("assistant") and m else []:
            if isinstance(v, Path) and real in (v, *v.parents) and k != "DATA_DIR" and real / "models" not in v.parents:
                sys.exit(f"Stopped: {name}.{k} would use the real data folder.")
    updater.start_update = lambda: {"error": "off in tests"}

    admin = accounts._new_user("Test", "Admin", "admin@example.test", os.environ.pop("FULATO_TEST_ADMIN_PASSWORD", "") or None,
                               "admin", "password")
    accounts._save_users([admin])
    (home / "session.txt").write_text(accounts.new_session(admin, "test"), encoding="utf-8")
    config.setup_logging()
    cfg = config.load()
    hub = server.Hub(cfg["name"])
    asst = core.Assistant(cfg, hub, use_mic=False, use_voice=False)
    server.ServerControl(hub, asst, int(port), int(port) + 1).start(False)
    threading.Thread(target=asst.load, daemon=True).start()
    print("up", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(*sys.argv[1:4])
