"""Make every music and sound pack of the editor on this PC (skips what is already made). Run again to resume."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from assistant import asset_packs  # noqa: E402

left = [p for p in asset_packs.catalog() if p["kind"] in ("sounds", "music") and not p["installed"]]
print(f"{len(left)} packs left to make", flush=True)
t = time.time()
for p in left:
    asset_packs.install(p["id"])
    print(f"  {p['name']} ({p['count']}) done, {round(time.time() - t)} s", flush=True)
print("All music and sounds are made.")
