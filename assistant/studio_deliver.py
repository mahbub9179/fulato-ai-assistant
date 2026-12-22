"""The Video Studio's Deliver page: master formats, picture sequences, sound files, burnt-in information and a render queue.

The film is still rendered by studio.export; this module says what to ask the renderer for and turns its result into the
chosen file. Everything runs on this PC with FFmpeg."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PRORES = ("proxy", "lt", "422", "hq", "4444")
DNX = {"lb": "yuv422p", "sq": "yuv422p", "hq": "yuv422p", "hqx": "yuv422p10le"}
# format: (extension, "" = a folder of pictures)
FMTS = {"prores": ".mov", "dnxhr": ".mov", "av1": ".mp4", "png": "", "tiff": "", "exr": "", "wav": ".wav", "mp3": ".mp3", "flac": ".flac"}
SOUND = {"wav": ["-c:a", "pcm_s24le"], "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], "flac": ["-c:a", "flac"], "audio": ["-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart"]}
PLACES = {"tl": "left:2%;top:2.5%", "tc": "left:50%;top:2.5%;transform:translateX(-50%)", "tr": "right:2%;top:2.5%", "bl": "left:2%;bottom:2.5%",
          "bc": "left:50%;bottom:2.5%;transform:translateX(-50%)", "br": "right:2%;bottom:2.5%"}
BURNS = ("tc", "clip", "name", "date", "text")


def opts(v) -> dict:
    """The Deliver page's own settings; empty for an ordinary export."""
    v = v if isinstance(v, dict) else {}
    o: dict = {}
    if v.get("fmt") in FMTS or v.get("fmt") == "audio":
        o["fmt"] = v["fmt"]
    if o.get("fmt") in ("wav", "flac", "audio") and v.get("ch") in (1, 6):
        o["ch"] = v["ch"]
    if v.get("fmt") == "prores":
        o["profile"] = v.get("profile") if v.get("profile") in PRORES else "hq"
    if v.get("fmt") == "dnxhr":
        o["profile"] = v.get("profile") if v.get("profile") in DNX else "hq"
    if v.get("alpha") and v.get("fmt") in ("prores", "webm", "png", "tiff", "exr"):
        o["alpha"] = True
        if v["fmt"] == "prores":
            o["profile"] = "4444"
    burn = []
    for b in (v.get("burn") if isinstance(v.get("burn"), list) else [])[:6]:
        if isinstance(b, dict) and b.get("k") in BURNS and b.get("at") in PLACES:
            t = str(b.get("text") or "").strip()[:120]
            if b["k"] != "text" or t:
                burn.append({"k": b["k"], "at": b["at"], **({"text": t} if b["k"] == "text" else {})})
    if burn:
        o["burn"] = burn
        o["size"] = round(max(1.0, min(8.0, float(v["size"]))), 2) if isinstance(v.get("size"), (int, float)) else 2.6
    if name := re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", str(v.get("name") or "")).strip(" .")[:120]:
        o["name"] = name
    if re.fullmatch(r"\d\d:[0-5]\d:[0-5]\d", str(v.get("tc0") or "")):
        o["tc0"] = v["tc0"]
    return o


def speakers(x: dict, gain: list[str]) -> list[str]:
    """The sound filter: the loudness gain given, and the mix folded to one speaker or spread over 5.1 (dialogue to the
    centre, room to the back). The mix itself is stereo, so 5.1 is worked out from it, not mixed by hand."""
    more = {1: "pan=mono|c0=0.5*c0+0.5*c1", 6: "surround=chl_out=5.1:level_out=0.9,aformat=channel_layouts=5.1"}.get(x.get("ch"))
    if not more:
        return gain
    return ["-af", (gain[1] + "," if len(gain) == 2 else "") + more]


def is_sound(x: dict) -> bool:
    return x.get("fmt") in SOUND


def ext(x: dict, normal: str) -> str:
    return FMTS.get(x.get("fmt", ""), normal)


def rendered(x: dict) -> tuple[str, list[str]]:
    """What the renderer makes first: its extension ("" for a folder) and arguments."""
    f = x.get("fmt")
    if f == "prores":
        return ".mov", ["--format", "mov", "--prores-profile", x["profile"]]
    if f == "dnxhr":
        return ".mov", ["--format", "mov", "--prores-profile", "hq"]
    if f in ("png", "tiff", "exr"):
        return "", ["--format", "png-sequence"]
    return ".mp4", []


def needs_post(x: dict, small: bool) -> bool:
    return x.get("fmt") in ("dnxhr", "av1", "tiff", "exr") or (small and x.get("fmt") in ("prores", "png"))


def _ff(args: list, timeout: int = 7200) -> str:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True, errors="ignore", creationflags=NO_WINDOW, timeout=timeout)
    return "" if not r.returncode else (r.stderr.strip()[-250:] or "FFmpeg failed.")


def post(src: Path, final: Path, x: dict, w: int, h: int, small: int = 0, rate: str = "") -> None:
    """Turns the renderer's file (or folder of pictures) into the chosen format."""
    scale = [f"scale={small}:-2:flags=lanczos" if w <= h else f"scale=-2:{small}:flags=lanczos"] if small else []
    f = x["fmt"]
    if f in ("png", "tiff", "exr"):
        pics = sorted(p for p in src.iterdir() if p.suffix.lower() == ".png")
        if not pics:
            raise RuntimeError("The renderer made no pictures.")
        final.mkdir(parents=True, exist_ok=True)
        lst = src / "list.txt"
        lst.write_text("ffconcat version 1.0\n" + "".join(f"file '{p.name}'\nduration 1\n" for p in pics), encoding="utf-8")
        vf = [*scale]
        if f == "exr":  # scene-linear, half float, as compositing programs expect it
            vf += ["format=gbrapf32le" if x.get("alpha") else "format=gbrpf32le", "zscale=transferin=iec61966-2-1:transfer=linear:primariesin=709:primaries=709:matrixin=gbr:matrix=gbr:rangein=full:range=full"]
        codec = {"png": ["-c:v", "png"], "tiff": ["-c:v", "tiff", "-compression_algo", "lzw"], "exr": ["-c:v", "exr", "-format", "half", "-compression", "zip16"]}[f]
        bad = _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-fps_mode", "passthrough", *(["-vf", ",".join(vf)] if vf else []), *codec, str(final / f"frame_%06d.{'tif' if f == 'tiff' else f}")])
        if bad:
            shutil.rmtree(final, ignore_errors=True)
            raise RuntimeError(bad)
        for q in src.glob("audio.*"):  # the sound goes beside the pictures
            shutil.copy2(q, final / q.name)
        return
    vf = ["-vf", ",".join(scale)] if scale else []
    if f == "dnxhr":
        tries = [["-c:v", "dnxhd", "-profile:v", f"dnxhr_{x['profile']}", "-pix_fmt", DNX[x["profile"]], "-c:a", "pcm_s24le"]]
    elif f == "prores":
        n = {"proxy": 0, "lt": 1, "422": 2, "hq": 3, "4444": 4}[x["profile"]]
        tries = [["-c:v", "prores_ks", "-profile:v", str(n), "-pix_fmt", "yuva444p10le" if n == 4 else "yuv422p10le", "-vendor", "apl0", "-c:a", "pcm_s24le"]]
    else:  # av1
        rt = ["-b:v", rate] if rate else []
        tail = ["-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart"]
        tries = [["-c:v", "av1_nvenc", "-preset", "p5", *(rt or ["-cq", "28", "-b:v", "0"]), *tail], ["-c:v", "libsvtav1", "-preset", "7", *(rt or ["-crf", "28"]), *tail]]
    bad = ""
    for t in tries:
        bad = _ff(["-i", str(src), *vf, *t, str(final)])
        if not bad and final.exists() and final.stat().st_size:
            return
        final.unlink(missing_ok=True)
    raise RuntimeError(bad or "Could not convert the video.")


def burn(index: Path, x: dict, pr: dict, fps: float, names: list, day: str) -> None:
    """Puts timecode, clip names or a text over the picture of the export only; the project does not change."""
    if not x.get("burn"):
        return
    px = round(min(pr["w"], pr["h"]) * x["size"] / 100, 1)
    els = []
    for i, b in enumerate(x["burn"]):
        t = {"name": pr["name"], "date": day, "text": b.get("text", "")}.get(b["k"], "")
        els.append(f'<div id="burn{i}" style="position:absolute;z-index:99990;{PLACES[b["at"]]};margin-{"top" if b["at"][0] == "t" else "bottom"}:{sum(px * 1.9 for q in x["burn"][:i] if q["at"] == b["at"])}px;'
                   f'padding:.25em .6em;border-radius:.2em;background:rgba(0,0,0,.6);color:#fff;font:600 {px}px/1.2 Consolas,\'Courier New\',monospace;white-space:pre">{html.escape(t)}</div>')
    h, m, s = (int(q) for q in x.get("tc0", "00:00:00").split(":"))
    live = [[i, b["k"]] for i, b in enumerate(x["burn"]) if b["k"] in ("tc", "clip")]
    table = json.dumps(names).replace("</", "<\\/")
    js = f"""<script>(function () {{
  var F = {fps}, R = Math.round(F), Z = {h * 3600 + m * 60 + s} * R, C = {table}, L = {json.dumps(live)}, v = 0
  var two = function (n) {{ return (n < 10 ? '0' : '') + n }}
  function put() {{
    var n = Math.floor(v * F + 0.001) + Z, s = Math.floor(n / R), c = ''
    for (var i = 0; i < C.length; i++) if (v >= C[i][0] - 1e-4 && v < C[i][1] - 1e-4) {{ c = C[i][2]; break }}
    L.forEach(function (l) {{ document.getElementById('burn' + l[0]).textContent = l[1] === 'tc' ? [two(Math.floor(s / 3600)), two(Math.floor(s / 60) % 60), two(s % 60), two(n % R)].join(':') : c }})
  }}
  var o = {{}}; Object.defineProperty(o, 't', {{ get: function () {{ return v }}, set: function (x) {{ v = +x || 0; put() }} }})
  var tl = window.__timelines['main'], d = {max(names[-1][1] if names else 0, 1)}
  d = Math.max(d, tl.duration()); tl.fromTo(o, {{ t: 0 }}, {{ t: d, duration: d, ease: 'none' }}, 0); put()
}})()</script>"""
    page = index.read_text(encoding="utf-8")
    at = page.index("</div>\n<script>")
    page = page[:at] + "\n".join(els) + "\n" + page[at:]
    k = page.rindex("tl.seek(0);\n</script>") + len("tl.seek(0);\n</script>")
    index.write_text(page[:k] + "\n" + js + page[k:], encoding="utf-8")
