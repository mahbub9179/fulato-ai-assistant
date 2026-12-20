"""Download the optional AI models for the video editor into data/models (progress bars in this window).

Run again any time: finished files are skipped and stopped downloads continue where they left off.
Every model here is free and open (licence next to each). Nothing in the editor needs these to start;
they switch on AI remove, AI expand, AI video, face-only retouch and body / hair retouch.
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

from huggingface_hub import snapshot_download
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "data" / "models"
sys.path.insert(0, str(ROOT))

MEDIAPIPE = {  # Google MediaPipe, Apache-2.0
    "blaze_face_short_range.tflite": "face_detector/blaze_face_short_range/float16/latest/blaze_face_short_range.tflite",
    "face_landmarker.task": "face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
    "selfie_multiclass_256x256.tflite": "image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite",
}
HF = [  # (title, repo, folder, files to take)
    ("LaMa (AI remove), Apache-2.0, ~0.2 GB", "Carve/LaMa-ONNX", "lama", ["lama_fp32.onnx", "README.md"]),
    ("SDXL inpainting (AI expand), OpenRAIL++, ~7 GB", "diffusers/stable-diffusion-xl-1.0-inpainting-0.1", "sdxl-inpaint",
     ["*.json", "*.txt", "*.fp16.safetensors", "README.md"]),
    ("Wan2.1 1.3B (AI video from text), Apache-2.0, ~29 GB", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers", "wan2.1-t2v-1.3b",
     ["*.json", "*.txt", "*.model", "*.safetensors", "LICENSE*", "README.md", "tokenizer/*", "google/*"]),
]


def step(n: int, title: str) -> None:
    print(f"\n=== {n}/6  {title} ===", flush=True)


def fetch(url: str, dest: Path) -> None:
    if dest.exists():
        print(f"  {dest.name}: already here")
        return
    part = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fulato-editor"}), timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        with open(part, "wb") as f, tqdm(total=total, unit="B", unit_scale=True, desc=f"  {dest.name}") as bar:
            while chunk := r.read(1 << 16):
                f.write(chunk)
                bar.update(len(chunk))
    part.replace(dest)


def main() -> None:
    step(1, "Sticker packs (Microsoft Fluent Emoji, MIT, ~2 MB)")
    from assistant import asset_packs
    for p in asset_packs.catalog():
        if p["kind"] == "stickers" and not p["installed"]:
            asset_packs.install(p["id"])
            print(f"  {p['name']}: {p['count']} stickers")
    print("  done")

    step(2, "MediaPipe face and body models (Google, Apache-2.0, ~20 MB)")
    mp = MODELS / "mediapipe"
    mp.mkdir(parents=True, exist_ok=True)
    for name, path in MEDIAPIPE.items():
        fetch("https://storage.googleapis.com/mediapipe-models/" + path, mp / name)

    for i, (title, repo, folder, pats) in enumerate(HF, start=3):
        step(i, title)
        snapshot_download(repo, local_dir=MODELS / folder, allow_patterns=pats)

    step(6, "Check")
    for d in sorted(MODELS.iterdir()):
        size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        print(f"  {d.name:<20} {size / 1e9:6.2f} GB")
    print("\nAll models are on this PC.")


if __name__ == "__main__":
    main()
