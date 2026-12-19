"""Free asset packs for the video editor, added only when the person asks.

Sticker packs are downloaded from a pinned commit (see asset_packs.json) and every file is checked
against its SHA-256 before it is kept. The sound pack is made on this PC with FFmpeg from our own
recipes, so it needs no download. Nothing here runs until someone presses Download or Make.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import threading
import urllib.request
from pathlib import Path

from . import studio
from .studio import NO_WINDOW, Problem

PACKS = studio.DATA / "packs"
CATALOG = json.loads(Path(__file__).with_name("asset_packs.json").read_text(encoding="utf-8"))
_lock = threading.Lock()

# Original sound effects, synthesised here (no samples from anyone else). name -> (seconds, ffmpeg lavfi source)
SFX = {
    "Pop": (0.25, "aevalsrc='0.8*sin(2*PI*(380+1300*exp(-t*28))*t)*exp(-t*22)':d=0.25"),
    "Click": (0.08, "aevalsrc='0.9*(random(0)*2-1)*exp(-t*260)+0.4*sin(2*PI*2200*t)*exp(-t*120)':d=0.08"),
    "Ding": (1.6, "aevalsrc='0.55*sin(2*PI*1318.5*t)*exp(-t*3.5)+0.25*sin(2*PI*2637*t)*exp(-t*6)+0.1*sin(2*PI*3955*t)*exp(-t*9)':d=1.6"),
    "Success": (1.2, "aevalsrc='0.5*sin(2*PI*783.99*t)*exp(-t*6)*lt(t,0.14)+0.5*sin(2*PI*1046.5*(t-0.14))*exp(-(t-0.14)*3.5)*gte(t,0.14)':d=1.2"),
    "Error": (0.5, "aevalsrc='0.35*sgn(sin(2*PI*150*t))*exp(-t*4)+0.2*sin(2*PI*110*t)*exp(-t*4)':d=0.5"),
    "Whoosh": (0.9, "anoisesrc=d=0.9:c=pink:a=0.8,highpass=f=250,lowpass=f=3500,afade=t=in:d=0.4:curve=exp,afade=t=out:st=0.45:d=0.45"),
    "Swipe": (0.35, "anoisesrc=d=0.35:c=white:a=0.6,bandpass=f=3000:width_type=o:w=1.5,afade=t=in:d=0.12,afade=t=out:st=0.15:d=0.2"),
    "Rise": (1.4, "aevalsrc='0.45*sin(2*PI*(180*t+380*t*t))*min(1,t*3)*(1-0.4*t/1.4)':d=1.4"),
    "Drop": (0.9, "aevalsrc='0.55*sin(2*PI*(900*t-380*t*t))*exp(-t*2.5)':d=0.9"),
    "Boom": (1.8, "aevalsrc='0.9*sin(2*PI*(42+70*exp(-t*9))*t)*exp(-t*2.2)':d=1.8"),
    "Impact": (0.7, "aevalsrc='0.8*sin(2*PI*(70+120*exp(-t*20))*t)*exp(-t*6)+0.5*(random(0)*2-1)*exp(-t*35)':d=0.7"),
    "Tick tock": (2.0, "aevalsrc='0.7*(random(0)*2-1)*exp(-mod(t,0.5)*400)*(1-0.4*lt(mod(t,1),0.5))':d=2"),
}
SFX_PACK = "made-sounds"


def _items(pid: str) -> list[dict]:
    if pid == SFX_PACK:
        return [{"name": n, "file": f"{n.lower().replace(' ', '-')}.m4a"} for n in SFX]
    p = CATALOG.get(pid)
    if not isinstance(p, dict):
        raise Problem("Pack not found.")
    return [{"name": f["name"], "file": f["name"].lower().replace(" ", "-") + ".png", "src": f} for f in p["files"]]


def catalog() -> list[dict]:
    out = []
    packs = [(SFX_PACK, {"name": "Sound effects", "kind": "sounds", "licence": "Made on this PC", "credit": "Original sounds made by Fulato"})]
    packs += [(k, v) for k, v in CATALOG.items() if not k.startswith("_")]
    for pid, p in packs:
        items = _items(pid)
        have = [it for it in items if (PACKS / pid / it["file"]).exists()]
        out.append({"id": pid, "name": p["name"], "kind": p["kind"], "licence": p["licence"], "credit": p["credit"],
                    "count": len(items), "installed": len(have) == len(items),
                    "size": sum(it["src"]["bytes"] for it in items if "src" in it),
                    "items": [{"name": it["name"], "file": it["file"]} for it in have]})
    return out


def install(pid: str) -> dict:
    """Download (or make) every file of a pack. A file that does not match its checksum is not kept."""
    items = _items(pid)
    folder = PACKS / pid
    with _lock:
        folder.mkdir(parents=True, exist_ok=True)
        for it in items:
            dest = folder / it["file"]
            if dest.exists():
                continue
            tmp = dest.with_name(dest.name + ".part")
            if pid == SFX_PACK:
                dur, src = SFX[it["name"]]
                r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-t", str(dur), "-ac", "2", "-ar", "48000",
                                    "-af", "alimiter=limit=0.9", "-c:a", "aac", "-b:a", "160k", "-f", "mp4", str(tmp)],
                                   capture_output=True, text=True, creationflags=NO_WINDOW, timeout=60)
                if r.returncode or not tmp.exists():
                    tmp.unlink(missing_ok=True)
                    raise Problem(f"Could not make “{it['name']}”: {r.stderr.strip()[-160:]}")
            else:
                f = it["src"]
                if not f["url"].startswith("https://raw.githubusercontent.com/microsoft/fluentui-emoji/"):
                    raise Problem("This pack points somewhere unexpected.")
                try:
                    with urllib.request.urlopen(urllib.request.Request(f["url"], headers={"User-Agent": "fulato-editor"}), timeout=30) as res:
                        data = res.read(5 * 1024 ** 2)
                except Exception as e:
                    raise Problem(f"Download failed ({it['name']}). Check the internet connection. {e}")
                if hashlib.sha256(data).hexdigest() != f["sha256"]:
                    raise Problem(f"“{it['name']}” did not match its checksum, so it was not kept.")
                tmp.write_bytes(data)
            tmp.replace(dest)
        if pid != SFX_PACK:  # keep the licence next to the files it covers
            (folder / "LICENSE.txt").write_text(CATALOG.get("_licence_text", ""), encoding="utf-8")
    return next(p for p in catalog() if p["id"] == pid)


def remove(pid: str) -> dict:
    """Delete a pack's files, except ones already added to someone's media (projects keep working)."""
    _items(pid)
    used = {it["path"] for it in studio.media().values()}
    with _lock:
        for f in (PACKS / pid).glob("*"):
            if str(f) not in used:
                f.unlink(missing_ok=True)
    return next(p for p in catalog() if p["id"] == pid)


def item_path(pid: str, file: str) -> Path | None:
    """A downloaded pack file, only by its listed name (never a free path)."""
    try:
        ok = file in {it["file"] for it in _items(pid)}
    except Problem:
        return None
    f = PACKS / pid / file
    return f if ok and f.exists() else None


def use(pid: str, file: str, uid: str) -> dict:
    """Add one pack item to this person's media so it can go on the timeline."""
    if file not in {it["file"] for it in _items(pid)}:
        raise Problem("Item not found.")
    path = PACKS / pid / file
    if not path.exists():
        raise Problem("Download the pack first.")
    return studio.add_media(path, uid)
