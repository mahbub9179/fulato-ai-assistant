"""Simple work on pictures, sound and video with the programs on this PC.

The original always stays as it is: every result is a new file with a name of its own, and it is measured after it was made."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .bloom_data import free
from .bloom_files import size

PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic")
SOUNDS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma")
ACTIONS = ("info", "convert", "resize", "compress", "crop", "rotate", "adjust", "watermark", "images_to_pdf", "extract_audio", "trim_video", "compress_video",
           "video_to_gif", "join", "speed", "normalize", "mute", "add_audio", "remove_silence", "snapshot", "subtitles")
_NAMES = {"trim": "trim_video", "cut": "trim_video", "gif": "video_to_gif", "merge": "join", "louder": "normalize", "analyze": "info", "screenshot": "snapshot", "frame": "snapshot",
          "transcribe": "subtitles", "flip": "rotate", "trim_audio": "trim_video"}


def seconds(v) -> float | None:
    """12, "12.5", "1:30", "00:01:30.5", "90s", "2m" """
    s = str(v if v is not None else "").strip().lower()
    if not s:
        return None
    if m := re.fullmatch(r"(?:(\d+):)?(\d{1,3}):(\d{1,2}(?:\.\d+)?)", s):
        return int(m[1] or 0) * 3600 + int(m[2]) * 60 + float(m[3])
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*(s|sec|seconds?|m|min|minutes?)?", s):
        return float(m[1]) * (60 if (m[2] or "s").startswith("m") else 1)
    raise ValueError(f"I do not understand the time {v}. Use seconds or minutes:seconds.")


def clock(s: float) -> str:
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02}:{int(s % 60):02}" if s >= 3600 else f"{int(s // 60)}:{int(s % 60):02}"


def _run(cmd: list[str], stop: threading.Event | None = None, limit: float = 1800) -> str:
    """Runs to the end, and can be stopped. The answer is what the program wrote about it."""
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    said: list[bytes] = []
    reader = threading.Thread(target=lambda: said.append(p.stderr.read()), daemon=True)
    reader.start()
    end = time.monotonic() + limit
    while p.poll() is None:
        if stop is not None and stop.is_set() or time.monotonic() > end:
            p.kill()
            p.wait()
            raise RuntimeError("It was stopped." if time.monotonic() <= end else "It took too long.")
        time.sleep(0.03)
    reader.join(5)
    text = b"".join(said).decode("utf-8", "replace")
    if p.returncode:
        raise RuntimeError("ffmpeg: " + " ".join(text.strip().splitlines()[-3:])[-300:])
    return text


def probe(p: Path) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("ffmpeg is not installed on this PC.")
    r = subprocess.run([exe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(p)], capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    d = json.loads(r.stdout or b"{}")
    v = next((s for s in d.get("streams", []) if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in d.get("streams", []) if s["codec_type"] == "audio"), None)
    if not v and not a:
        raise ValueError(f"{p.name} is no picture, sound or video that can be read.")
    w, h = (v["width"], v["height"]) if v else (0, 0)
    turn = next((abs(int(x["rotation"])) for x in (v or {}).get("side_data_list", []) if "rotation" in x), 0)
    if turn in (90, 270):
        w, h = h, w
    num, den = ((v or {}).get("avg_frame_rate") or "0/1").split("/")
    return {"long": float(d.get("format", {}).get("duration") or 0), "w": w, "h": h, "fps": float(num) / (float(den) or 1), "video": (v or {}).get("codec_name", ""),
            "sound": (a or {}).get("codec_name", ""), "channels": (a or {}).get("channels", 0), "rate": int(float(d.get("format", {}).get("bit_rate") or 0))}


def _quiet(p: Path, ff: str, stop=None, level: str = "-38dB", least: float = 0.6) -> tuple[list[tuple[float, float]], dict]:
    """(silent parts, loudness)"""
    said = _run([ff, "-hide_banner", "-i", str(p), "-vn", "-af", f"silencedetect=noise={level}:d={least},loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], stop)
    starts, ends = ([max(0.0, float(x)) for x in re.findall(rf"silence_{w}: (-?[\d.]+)", said)] for w in ("start", "end"))
    m = re.search(r"\{[^{}]*input_i[^{}]*\}", said)
    return list(zip(starts, [*ends, float("inf")][:len(starts)])), json.loads(m.group(0)) if m else {}


def info(p: Path, stop=None) -> str:
    """What a file is, measured."""
    st = size(p.stat().st_size)
    if p.suffix.lower() in PICTURES:
        from PIL import Image, ImageOps, ImageStat
        with Image.open(p) as im:
            ex = im.getexif()
            shot = ex.get_ifd(0x8769).get(0x9003) or ex.get(0x0132)
            place = bool(ex.get_ifd(0x8825))
            im2 = ImageOps.exif_transpose(im)
            light = ImageStat.Stat(im2.convert("L").resize((200, 200))).mean[0]
            return (f"{p.name}: picture {im2.width} x {im2.height}, {im.format}, {st}" + (f", taken {shot}" if shot else "") + (f", {ex.get(0x0110)}" if ex.get(0x0110) else "")
                    + (". It carries the place where it was taken; compress or convert leaves that out" if place else "") + f". Brightness {light / 2.55:.0f} of 100" + (", dark" if light < 70 else ", very bright" if light > 200 else "") + ".")
    d = probe(p)
    out = f"{p.name}: {clock(d['long'])} long, {st}" + (f", {d['w']} x {d['h']}, {d['fps']:.4g} pictures per second, {d['video']}" if d["w"] else "") + (f", sound {d['sound']}, {d['channels']} channels" if d["sound"] else ", no sound")
    if d["sound"] and d["long"] < 3 * 3600:
        gaps, loud = _quiet(p, shutil.which("ffmpeg"), stop)
        still = sum(min(b, d["long"]) - a for a, b in gaps)
        i, top = float(loud.get("input_i", "-99").replace("inf", "99")), float(loud.get("input_tp", "-99").replace("inf", "99"))
        out += f". Loudness {i:.1f} LUFS, peak {top:.1f} dB" + (", nearly silent" if i < -45 else ", too quiet for the web (about -14 is usual)" if i < -20 else ", very loud" if i > -9 else "") + (", it may crackle" if top > -0.1 else "")
        out += f". {len(gaps)} silent parts, {still:.0f} seconds together" + (f", the longest at {clock(max(gaps, key=lambda g: min(g[1], d['long']) - g[0])[0])}" if gaps else "")
    return out + "."


def _picture(act: str, src: Path, o: dict, out) -> Path:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
    im = ImageOps.exif_transpose(Image.open(src))  # otherwise a phone picture lies on its side
    ext = src.suffix.lower() if src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ".png"
    name, keep = act, {}
    w, h = im.size
    if act == "resize":
        nw, nh = int(o.get("width") or 0), int(o.get("height") or 0)
        if o.get("percent"):
            nw = round(w * float(str(o["percent"]).rstrip("% ")) / 100)
        if nw <= 0 and nh <= 0:
            raise ValueError("resize needs a width, a height or a percent.")
        if nw > 0 and nh > 0 and o.get("fit") != "stretch":
            im = ImageOps.fit(im, (nw, nh), Image.Resampling.LANCZOS)  # fills the size, nothing gets distorted
        else:
            im = im.resize((nw or max(1, round(w * nh / h)), nh or max(1, round(h * nw / w))), Image.Resampling.LANCZOS)
        name = f"{im.width}x{im.height}"
    elif act == "crop":
        if r := o.get("ratio"):
            a, b = (float(x) for x in re.split(r"[:/x]", str(r)))
            cw, ch = (w, w * b / a) if w / h < a / b else (h * a / b, h)
            x, y = (w - cw) / 2, (h - ch) / 2
        else:
            x, y = float(o.get("x") or 0), float(o.get("y") or 0)
            cw, ch = float(o.get("width") or w - x), float(o.get("height") or h - y)
        im = im.crop((round(max(0, x)), round(max(0, y)), round(min(w, x + cw)), round(min(h, y + ch))))
        name = "cropped"
    elif act == "rotate":
        f = str(o.get("flip") or "").lower()
        im = ImageOps.mirror(im) if f.startswith("h") else ImageOps.flip(im) if f.startswith("v") else im.rotate(-float(o.get("degrees") or 90), expand=True, resample=Image.Resampling.BICUBIC)
        name = "turned"
    elif act == "adjust":
        for k, e in (("brightness", ImageEnhance.Brightness), ("contrast", ImageEnhance.Contrast), ("color", ImageEnhance.Color), ("sharpness", ImageEnhance.Sharpness)):
            if o.get(k) not in (None, ""):  # 0 leaves it as it is, +30 is a third more
                im = e(im.convert("RGBA" if im.mode in ("RGBA", "P", "LA") else "RGB")).enhance(max(0, 1 + float(o[k]) / 100))
        name = "adjusted"
    elif act == "watermark":
        words = str(o.get("text") or "").strip()
        if not words:
            raise ValueError("watermark needs the text.")
        im = im.convert("RGBA")
        big = max(14, round(min(im.size) * 0.045))
        font = next((ImageFont.truetype(f, big) for f in (r"C:\Windows\Fonts\Nirmala.ttc", r"C:\Windows\Fonts\segoeui.ttf") if Path(f).is_file()), ImageFont.load_default(big))
        top = Image.new("RGBA", im.size)
        d = ImageDraw.Draw(top)
        x0, y0, x1, y1 = d.textbbox((0, 0), words, font=font)
        where, gap = str(o.get("position") or "bottom right"), big
        at = (gap if "left" in where else (im.width - x1) / 2 if "right" not in where else im.width - x1 - gap, gap if "top" in where else (im.height - y1) / 2 if "bottom" not in where else im.height - y1 - gap)
        d.text(at, words, font=font, fill=(255, 255, 255, 190), stroke_width=max(1, big // 18), stroke_fill=(0, 0, 0, 110))
        im = Image.alpha_composite(im, top)
        name = "marked"
    elif act == "compress":
        ext, keep = (".webp" if ext == ".webp" or im.mode in ("RGBA", "LA", "P") else ".jpg"), {"quality": max(15, min(95, int(o.get("quality") or 78)))}
        name = "small"
    elif act == "convert":
        ext = "." + {"jpeg": "jpg", "tiff": "tif"}.get(f := str(o.get("format") or "webp").strip().lower().lstrip("."), f)
        name = ""
    to = out(name, ext)
    if to.suffix.lower() in (".jpg", ".jpeg", ".bmp") and im.mode != "RGB":
        im = im.convert("RGBA")
        white = Image.new("RGB", im.size, "white")  # without it see-through parts turn black
        white.paste(im, mask=im.getchannel("A"))
        im = white
    if to.suffix.lower() == ".pdf":
        im = im.convert("RGB")
    im.save(to, **({"quality": 92, "optimize": True} | keep if to.suffix.lower() in (".jpg", ".jpeg", ".webp") else {}))
    return to


def work(action: str, files: list[Path], opts: dict | None = None, name: str = "", stop: threading.Event | None = None, step=lambda s: None) -> tuple[str, list[Path]]:
    """(what was done, the new files)"""
    act, o = _NAMES.get(action, action), dict(opts or {})
    src = files[0]
    if act == "info":
        return "\n".join(info(p, stop) for p in files[:12]), []

    def out(mark: str, ext: str) -> Path:
        base = re.sub(r'[\\/:*?"<>|]+', "_", name).strip(". ") if name else f"{src.stem}{' ' + mark if mark else ''}"
        base = base[:-len(ext)] if base.lower().endswith(ext) else base
        return free(src.parent / (base + ext))
    picture = src.suffix.lower() in PICTURES and src.suffix.lower() != ".gif" or src.suffix.lower() == ".gif" and act in ("resize", "crop", "compress")
    if act == "images_to_pdf":
        from PIL import Image, ImageOps
        pages = [ImageOps.exif_transpose(Image.open(p)).convert("RGB") for p in files]
        to = out("pages" if len(files) > 1 else "", ".pdf")
        pages[0].save(to, save_all=True, append_images=pages[1:], resolution=150)
        return f"{len(pages)} pictures in {to}", [to]
    if picture and act in ("convert", "resize", "compress", "crop", "rotate", "adjust", "watermark"):
        made = []
        for p in files:
            if stop is not None and stop.is_set():
                break
            src = p
            made.append(_picture(act, p, o, out))
        was, now = sum(p.stat().st_size for p in files[:len(made)]), sum(p.stat().st_size for p in made)
        return f"Saved processed image: {made[0] if len(made) == 1 else f'{len(made)} pictures in {made[0].parent}'} ({size(was)} before, {size(now)} now). The original is unchanged.", made

    ff = shutil.which("ffmpeg")
    if not ff:
        raise RuntimeError("ffmpeg is not installed on this PC.")
    d = probe(src)
    see = bool(d["w"])
    go = [ff, "-hide_banner", "-nostdin", "-y"]
    v, a = ["-c:v", "libx264", "-crf", "19", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart"], ["-c:a", "aac", "-b:a", "192k"]
    ext = src.suffix.lower() if src.suffix.lower() in ((".mp4", ".mov", ".mkv", ".m4v") if see else (".mp3", ".wav", ".m4a", ".flac")) else ".mp4" if see else ".mp3"
    fit = ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]  # the encoder takes even sizes only
    how = [*v, *a] if see else {".wav": [], ".flac": [], ".m4a": a}.get(ext, ["-q:a", "2"])
    even = "trunc(iw/2)*2:trunc(ih/2)*2"
    step(f"{act.replace('_', ' ')} {src.name}")
    want = None
    if act == "extract_audio":
        if not d["sound"]:
            raise ValueError(f"{src.name} has no sound.")
        f = str(o.get("format") or "mp3").lower().lstrip(".")
        to = out("sound", "." + f)
        _run([*go, "-i", str(src), "-vn", *(["-q:a", "2"] if f == "mp3" else a if f in ("m4a", "aac") else []), str(to)], stop)
        want = d["long"]
    elif act == "trim_video":
        start, long, end = seconds(o.get("start")) or 0, seconds(o.get("duration")), seconds(o.get("end"))
        end = min(d["long"], start + long if long else end or d["long"])
        if not 0 <= start < end:
            raise ValueError(f"The part from {clock(start)} to {clock(end)} does not exist; the file is {clock(d['long'])} long.")
        to, want = out("part", ext), end - start
        _run([*go, "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{want:.3f}", *(fit if see else []), *how, str(to)], stop)
    elif act == "compress_video" or act == "compress" and see:
        to, mb = out("small", ".mp4"), float(o.get("mb") or 0)
        high = int(o.get("height") or (1080 if min(d["w"], d["h"]) > 1080 else 0))
        scale = ["-vf", f"scale='if(gt(iw,ih),-2,min(iw,{high}))':'if(gt(iw,ih),min(ih,{high}),-2)'"] if high else ["-vf", f"scale={even}"]
        if mb:  # a size that must not be passed, e.g. for a mail
            whole = mb * 8192 * 0.94 / max(1, d["long"])
            ear = (min(128, max(32, int(whole * 0.15))) if d["sound"] else 0)
            rate = int(whole - ear)
            if rate < 60:
                raise ValueError(f"{clock(d['long'])} do not fit into {mb:g} MB with a picture one can recognize. Possible from about {92 * d['long'] / 7700:.1f} MB, or cut it shorter first.")
            if not o.get("height") and min(d["w"], d["h"]) > (high := 360 if rate < 350 else 480 if rate < 900 else 720 if rate < 2500 else high or 1080):
                scale = ["-vf", f"scale='if(gt(iw,ih),-2,min(iw,{high}))':'if(gt(iw,ih),min(ih,{high}),-2)'"]
            log = str(to.with_name(to.stem + ".pass"))
            try:
                for _ in range(3):  # short files carry more weight around the picture than one can foresee
                    base = [*go, "-i", str(src), *scale, "-c:v", "libx264", "-b:v", f"{rate}k", "-maxrate", f"{rate * 2}k", "-bufsize", f"{rate * 4}k", "-preset", "fast", "-pix_fmt", "yuv420p", "-passlogfile", log]
                    _run([*base, "-pass", "1", "-an", "-f", "null", "-"], stop)
                    _run([*base, "-pass", "2", "-c:a", "aac", "-b:a", f"{ear or 64}k", "-movflags", "+faststart", str(to)], stop)
                    if (now := to.stat().st_size) <= mb * 1024 * 1024:
                        break
                    rate = max(30, int((rate + ear) * mb * 1024 * 1024 / now * 0.95 - ear))
            finally:
                for f in to.parent.glob(to.stem.replace("[", "[[]") + ".pass*"):
                    f.unlink(missing_ok=True)
        else:
            _run([*go, "-i", str(src), *scale, "-c:v", "libx264", "-crf", str(int(o.get("quality") or 27)), "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(to)], stop)
        if mb and to.stat().st_size > mb * 1024 * 1024:
            raise RuntimeError(f"It became {size(to.stat().st_size)}, more than {mb:g} MB. It is in {to}.")
        if to.stat().st_size >= src.stat().st_size and not mb:
            to.unlink()
            return f"{src.name} is already small ({size(src.stat().st_size)}); pressing it again would not make it smaller. Say a height (720) or a size in MB.", []
        want = d["long"]
    elif act == "video_to_gif":
        start, long = seconds(o.get("start")) or 0, seconds(o.get("duration")) or min(10, d["long"])
        to = out("", ".gif")
        _run([*go, "-ss", str(start), "-t", str(long), "-i", str(src), "-vf", f"fps=12,scale='min(iw,{int(o.get('width') or 480)})':-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse", str(to)], stop)
    elif act == "convert":
        f = str(o.get("format") or ("mp4" if see else "mp3")).lower().lstrip(".")
        to, want = out("", "." + f), d["long"]
        if "." + f in SOUNDS:
            _run([*go, "-i", str(src), "-vn", *({"mp3": ["-q:a", "2"], "m4a": a, "aac": a}.get(f, [])), str(to)], stop)
        else:
            _run([*go, "-i", str(src), *([*v, *a, "-vf", f"scale={even}"] if f in ("mp4", "mov", "mkv", "m4v") else []), str(to)], stop)
    elif act in ("rotate", "crop", "resize", "watermark", "adjust") and see:
        if act == "rotate":
            f, g = str(o.get("flip") or "").lower(), int(float(o.get("degrees") or 90)) % 360
            fl = "hflip" if f.startswith("h") else "vflip" if f.startswith("v") else {90: "transpose=1", 180: "hflip,vflip", 270: "transpose=2"}.get(g)
            if not fl:
                raise ValueError("A video can be turned by 90, 180 or 270 degrees.")
        elif act == "crop":
            if r := o.get("ratio"):
                x, y = (float(q) for q in re.split(r"[:/x]", str(r)))
                fl = f"crop='trunc(min(iw,ih*{x / y})/2)*2':'trunc(min(ih,iw*{y / x})/2)*2'"
            else:
                fl = f"crop={int(o.get('width') or d['w']) // 2 * 2}:{int(o.get('height') or d['h']) // 2 * 2}:{int(o.get('x') or 0)}:{int(o.get('y') or 0)}"
        elif act == "resize":
            fl = f"scale={int(o.get('width') or 0) // 2 * 2 or -2}:{int(o.get('height') or 0) // 2 * 2 or -2}"
        elif act == "adjust":
            fl = f"eq=brightness={float(o.get('brightness') or 0) / 200}:contrast={1 + float(o.get('contrast') or 0) / 100}:saturation={1 + float(o.get('color') or 0) / 100}"
        else:
            words = str(o.get("text") or "").strip()
            if not words:
                raise ValueError("watermark needs the text.")
            from PIL import Image
            to, want = out("marked", ext), d["long"]
            mark = to.with_suffix(".mark.png")  # drawn as a picture, so that every script is shaped correctly
            clear = to.with_suffix(".clear.png")
            try:
                Image.new("RGBA", (d["w"], d["h"]), (0, 0, 0, 0)).save(clear)
                _picture("watermark", clear, {**o, "text": words}, lambda *_: mark)
                _run([*go, "-i", str(src), "-i", str(mark), "-filter_complex", f"[0:v][1:v]overlay,scale={even}", "-map", "0:a?", *v, *a, str(to)], stop)
            finally:
                mark.unlink(missing_ok=True)
                clear.unlink(missing_ok=True)
            fl = ""
        if fl:
            to, want = out({"rotate": "turned", "crop": "cropped", "resize": "resized", "adjust": "adjusted"}[act], ext), d["long"]
            _run([*go, "-i", str(src), "-vf", f"{fl},scale={even}", *v, *(["-c:a", "copy"] if ext == src.suffix.lower() else a), str(to)], stop)
    elif act == "join":
        if len(files) < 2:
            raise ValueError("join needs two or more files.")
        ds = [probe(p) for p in files]
        both, to, want = all(x["w"] for x in ds), None, sum(x["long"] for x in ds)
        if any(x["w"] for x in ds) != both:
            raise ValueError("Videos and sounds cannot be put one after the other. To lay sound under a video use add_audio.")
        to, parts, sound = out("joined", ext), "", any(x["sound"] for x in ds)
        for n, x in enumerate(ds):
            if both:
                parts += f"[{n}:v]scale={d['w'] // 2 * 2}:{d['h'] // 2 * 2}:force_original_aspect_ratio=decrease,pad={d['w'] // 2 * 2}:{d['h'] // 2 * 2}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={min(60, d['fps'] or 30):.5g},format=yuv420p[v{n}];"
            if sound:
                parts += (f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={x['long']}[a{n}];" if x["sound"] else f"anullsrc=r=48000:cl=stereo,atrim=duration={x['long']}[a{n}];")
        parts += "".join((f"[v{n}]" if both else "") + (f"[a{n}]" if sound else "") for n in range(len(ds))) + f"concat=n={len(ds)}:v={int(both)}:a={int(sound)}" + ("[v]" if both else "") + ("[a]" if sound else "")
        _run([*go, *(y for p in files for y in ("-i", str(p))), "-filter_complex", parts, *(["-map", "[v]"] if both else []), *(["-map", "[a]"] if sound else []), *how, str(to)], stop)
    elif act == "speed":
        f = float(str(o.get("factor") or o.get("speed") or 2).rstrip("x "))
        if not 0.25 <= f <= 8:
            raise ValueError("The speed can be 0.25 to 8 times.")
        to, want = out(f"{f:g}x", ext), d["long"] / f
        tempo, left = [], f
        while left > 2:
            tempo.append("atempo=2")
            left /= 2
        while left < 0.5:
            tempo.append("atempo=0.5")
            left *= 2
        tempo.append(f"atempo={left:.6g}")
        _run([*go, "-i", str(src), *(["-vf", f"setpts=PTS/{f},fps={min(60, d['fps'] or 30):.5g},scale={even}"] if see else []), *(["-af", ",".join(tempo)] if d["sound"] else []), *how, str(to)], stop)
    elif act == "normalize":
        if not d["sound"]:
            raise ValueError(f"{src.name} has no sound.")
        loud, goal = _quiet(src, ff, stop)[1], float(o.get("loudness") or -14)
        if not loud or "inf" in loud.get("input_i", "inf"):
            raise ValueError(f"{src.name} is silent.")
        to, want = out("even loudness", ext), d["long"]
        fl = (f"loudnorm=I={goal}:TP=-1.5:LRA=11:measured_I={loud['input_i']}:measured_TP={loud['input_tp']}:measured_LRA={loud['input_lra']}:measured_thresh={loud['input_thresh']}:offset={loud['target_offset']}:linear=true,aresample=48000")
        _run([*go, "-i", str(src), "-af", fl, *(["-c:v", "copy", *a] if see and ext == src.suffix.lower() else [*(fit if see else []), *how]), str(to)], stop)
    elif act == "mute":
        to, want = out("without sound", ext), d["long"]
        _run([*go, "-i", str(src), "-an", *(["-c:v", "copy"] if ext == src.suffix.lower() else [*fit, *v]), str(to)], stop)
    elif act == "add_audio":
        if len(files) < 2 or not see or not probe(files[1])["sound"]:
            raise ValueError("add_audio needs the video first and then the sound file.")
        to, want = out("with sound", ext), d["long"]
        low = max(0.0, min(2.0, float(o.get("volume") or (25 if d["sound"] else 100)) / 100))  # music under speech is quieter
        mix = f"[1:a]volume={low},aresample=48000,apad,atrim=duration={d['long']}[m]" + (";[0:a]aresample=48000[o];[o][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]" if d["sound"] and not o.get("replace") else "")
        _run([*go, "-i", str(src), "-stream_loop", "-1", "-i", str(files[1]), "-filter_complex", mix, "-map", "0:v", "-map", "[a]" if "[a]" in mix else "[m]", "-c:v", "copy", *a, "-t", str(d["long"]), str(to)], stop)
    elif act == "remove_silence":
        if not d["sound"]:
            raise ValueError(f"{src.name} has no sound.")
        gaps = [(max(0, s + 0.12), min(e, d["long"]) - 0.12) for s, e in _quiet(src, ff, stop, least=float(o.get("least") or 0.7))[0]]
        gaps = [g for g in gaps if g[1] - g[0] > 0.2]
        if not gaps:
            return f"{src.name} has no silent parts worth cutting.", []
        keep, at = [], 0.0
        for s, e in gaps:
            if s - at > 0.05:
                keep.append((at, s))
            at = e
        if d["long"] - at > 0.05:
            keep.append((at, d["long"]))
        if sum(e - s for s, e in keep) < 0.3:
            raise ValueError(f"{src.name} is silent from start to end.")
        pick = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in keep)
        to, want = out("without pauses", ext), sum(e - s for s, e in keep)
        script = to.with_name(to.stem + ".filter")
        fl = (f"[0:v]select='{pick}',setpts=N/FRAME_RATE/TB,scale={even}[v];" if see else "") + f"[0:a]aselect='{pick}',asetpts=N/SR/TB[a]"
        script.write_text(fl, encoding="ascii")  # long lists do not fit into a command line
        try:
            _run([*go, "-i", str(src), "-/filter_complex", str(script), *(["-map", "[v]"] if see else []), "-map", "[a]", *how, str(to)], stop)
        finally:
            script.unlink(missing_ok=True)
    elif act == "snapshot" and see:
        at = min(seconds(o.get("start") or o.get("at")) or 0, max(0, d["long"] - 0.1))
        to = out(f"at {clock(at).replace(':', '-')}", ".png")
        _run([*go, "-ss", f"{at:.3f}", "-i", str(src), "-frames:v", "1", str(to)], stop)
    elif act == "subtitles":
        if not d["sound"]:
            raise ValueError(f"{src.name} has no sound.")
        return _subtitles(src, str(o.get("language") or ""), stop, step)
    else:
        raise ValueError(f"{act} does not work with {src.name}." if act in ACTIONS else f"There is no action {action}. Possible: {', '.join(ACTIONS)}, remove_bg, merge_pdf, split_pdf.")
    if not to.is_file() or not to.stat().st_size:
        raise RuntimeError("No file came out of it.")
    n = probe(to) if to.suffix.lower() not in PICTURES else None
    if n and want and abs(n["long"] - want) > max(0.5, want * 0.03):
        raise RuntimeError(f"The result is {n['long']:.1f} instead of {want:.1f} seconds long, so something went wrong. It is in {to}.")
    return f"Saved {to} ({size(to.stat().st_size)}" + (f", {clock(n['long'])} long" if n else "") + f"; before {size(src.stat().st_size)}). The original is unchanged.", [to]


_ear: dict = {}


def _subtitles(src: Path, lang: str, stop, step) -> tuple[str, list[Path]]:
    """Writes down what is said, with times, on this PC and without the internet."""
    from . import config
    folder = config.path(config.load()["stt"]["main"])
    if not (folder / "model.bin").is_file():
        raise ValueError("The speech model is not on this PC. Install it in Settings, Voice.")
    import torch  # noqa: F401 - loads the libraries for the graphics card
    from faster_whisper import WhisperModel
    try:
        ear = WhisperModel(str(folder), device="cuda", compute_type="int8_float16")
    except Exception:  # noqa: BLE001 - no card or no room on it
        ear = WhisperModel(str(folder), device="cpu", compute_type="int8")
    try:
        parts, about = ear.transcribe(str(src), language=lang[:2].lower() or None, vad_filter=True, condition_on_previous_text=False)
        lines, words = [], []

        def t(s):
            return f"{int(s // 3600):02}:{int(s % 3600 // 60):02}:{int(s % 60):02},{int(s % 1 * 1000):03}"
        for p in parts:
            if stop is not None and stop.is_set():
                raise RuntimeError("It was stopped.")
            if p.text.strip():
                lines.append(f"{len(lines) + 1}\n{t(p.start)} --> {t(p.end)}\n{p.text.strip()}\n")
                words.append(p.text.strip())
                step(f"{clock(p.end)} of {clock(about.duration)}")
    finally:
        del ear
    if not lines:
        return f"Nobody speaks in {src.name}.", []
    to = free(src.with_suffix(".srt"))
    to.write_text("\n".join(lines), encoding="utf-8")
    plain = free(src.with_name(src.stem + " text.txt"))
    plain.write_text("\n".join(words), encoding="utf-8")
    return f"Subtitles in {to}, the text in {plain}. Language {about.language}, {len(lines)} lines. It begins: {' '.join(words)[:500]}", [to, plain]
