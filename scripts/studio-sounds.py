"""Writes assistant/studio_sounds.json: the recipes of every made sound and music track, for the phone's Video Studio.

The PC makes them with FFmpeg and numpy (asset_packs.py, sfx_gen.py, music_gen.py); the phone makes the same ones itself
(app/src/synth.worker.ts). Run this after changing a recipe; tests/test_studio_sounds.py fails until it is done.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def build() -> str:
    import numpy as np
    from assistant import asset_packs as a
    from assistant.music_gen import MOODS
    from assistant.sfx_gen import CATS

    def tune(spec: dict) -> dict:  # the four little melodies come from the recipe's seed; written out, so the phone plays the same
        rng = np.random.default_rng(spec.get("seed", 1))
        return {**spec, "motifs": [[int(x) for x in rng.integers(0, 8, 4)] for _ in range(4)]}
    packs = [{"id": a.SFX_PACK, "name": "Basics", "kind": "sounds", "items": [[n, d, s] for n, (d, s) in a.SFX.items()]}]
    packs += [{"id": a.SFX_PREFIX + k, "name": label, "kind": "sounds", "items": [[n, d, s] for n, (d, s) in v.items()]} for k, (label, v) in CATS.items()]
    packs += [{"id": a.MUSIC_PREFIX + k, "name": label, "kind": "music", "items": [[n, tune(s)] for n, s in v]} for k, (label, v) in MOODS.items()]
    return "[\n" + ",\n".join(json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in packs) + "\n]\n"


OUT = ROOT / "assistant" / "studio_sounds.json"
if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8", newline="\n")
    print(OUT, OUT.stat().st_size, "bytes")
