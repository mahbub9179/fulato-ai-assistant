"""Renders a project or a scene to one file, beside its place first: for drafts that somebody else looks at."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import sandbox

SOUNDS = {".wav": "wav", ".mp3": "mp3", ".flac": "flac", ".m4a": "audio"}
FILMS = {".mp4": "mp4", ".mov": "mov", ".webm": "webm"}


class Stop(Exception):
    """Something the person can put right."""


@contextmanager
def workplace():
    d = Path(tempfile.mkdtemp(prefix="fulato-"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def bare(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(name)).strip(" .")[:100] or "film"


def place(out: Path, over: bool) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    n, new = 1, out
    while new.exists() and not over:
        n += 1
        new = out.with_name(f"{out.stem}-v{n}{out.suffix}")
    return new


def draw(folder: Path, out: Path, a, w: int, h: int, fps: float, loud=None, clear: bool = False, tell=lambda p: None) -> None:
    """One film from a page that is ready, beside its place first: a file that is there is always a whole one."""
    from . import studio
    end = out.suffix.lower()
    part = out.with_name(f".{out.stem}.part{out.suffix}")
    if end in SOUNDS:
        return sound(folder, out, part, a, loud)
    if end not in FILMS:
        raise Stop(f"The file has to end with {', '.join([*FILMS, *SOUNDS])}.")
    more = ["--format", FILMS[end], "--quality", a.quality, "--fps", a.fps or fps, "--scale", round(a.size / min(w, h), 6) if a.size else 1]
    if a.codec == "hevc":
        more += ["--codec", "hevc"]
    if clear and end != ".mp4":
        more.append("--alpha")
    if loud is not None:
        more += ["--loud", loud]
    if a.start is not None:
        more += ["--start", a.start]
    if a.end is not None:
        more += ["--end", a.end]
    if a.gpu is False:
        more.append("--no-gpu")
    words = []
    p = subprocess.Popen(studio.engine_cmd("render", folder, "-o", part, *more), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=studio.engine_env(), creationflags=studio.NO_WINDOW)
    try:
        for line in p.stdout:
            if line.startswith("@progress"):
                tell(json.loads(line[10:]).get("pct") or 0)
            elif line.strip():
                words.append(line.strip())
        if p.wait() or not part.is_file():
            raise Stop("It could not be rendered: " + (" ".join(words)[-600:] or "no answer from the renderer"))
        os.replace(part, out)
    finally:
        if p.poll() is None:
            sandbox.kill(p)
            p.wait()
        part.unlink(missing_ok=True)


def sound(folder: Path, out: Path, part: Path, a, loud) -> None:
    from . import studio_deliver, studio_mix
    from .engine import loud as level
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8")) if (folder / "plan.json").is_file() else {"items": []}
    if not plan["items"]:
        raise Stop("It has no sound.")
    raw, even = folder / "mix.wav", folder / "even.wav"
    end = a.end if a.end is not None else plan.get("total") or max(x.get("start", 0) + x.get("dur", 0) for x in plan["items"])
    studio_mix.render(folder, plan, a.start or 0, end, raw, ["-c:a", "pcm_f32le"])
    level.finish(raw, even, ["-c:a", "pcm_f32le"], loud)
    if bad := studio_deliver._ff(["-i", str(even), *studio_deliver.SOUND[SOUNDS[out.suffix.lower()]], str(part)]):
        part.unlink(missing_ok=True)
        raise Stop(bad)
    os.replace(part, out)


def film(pr: dict, out: Path, a, tell) -> None:
    from . import studio
    if a.aspect:
        pr = {**pr, "w": studio.SIZES[a.aspect][0], "h": studio.SIZES[a.aspect][1]}
    studio.ensure_all(pr)
    with workplace() as d:
        studio.composition(pr, d, float(getattr(a, "size", 0) or 0))
        if out.suffix.lower() in SOUNDS and a.end is None:
            a = argparse.Namespace(**{**vars(a), "end": max(studio.duration(pr), 0.5)})
        draw(d, out, a, pr["w"], pr["h"], pr.get("fps", 30), (pr.get("master") or {}).get("lufs"), tell=tell)
