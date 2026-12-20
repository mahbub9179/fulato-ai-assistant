"""Smart tools for the Video Studio editor. Everything runs on this PC with models that are already here:
captions with Whisper (the same models as the auto edit), beats with librosa, auto reframe from motion + saliency
(numpy), noise removal with ffmpeg. A tool returns a *change* for the editor to apply, so the user can undo it.

Run as `python -m assistant.studio_ai transcribe <file> <lang> <out.json>` for the GPU part (own process, so the
models leave the GPU memory when it ends).
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import ROOT
from . import studio
from .studio import Problem, NO_WINDOW

WORDS = studio.DATA / "words"
BEATS = studio.DATA / "beats"
CLEAN = studio.DATA / "clean"
TOOLS = ("captions", "beats", "reframe")
_state: dict[str, dict] = {}
_lock = threading.Lock()


def state(pid: str, uid: str, admin: bool) -> dict:
    studio.get(pid, uid, admin)
    return _state.get(pid) or {"status": ""}


def start(pid: str, uid: str, admin: bool, body: dict) -> dict:
    pr = studio.get(pid, uid, admin)
    tool = body.get("tool")
    if tool not in TOOLS:
        raise Problem("Unknown tool.")
    with _lock:
        if (_state.get(pid) or {}).get("status") == "running":
            raise Problem("A smart tool is already working on this video. Wait for it to finish.")
        _state[pid] = {"tool": tool, "status": "running", "step": "Starting…", "started": time.time()}
    fn = {"captions": _captions, "beats": _beats, "reframe": _reframe}[tool]

    def run():
        try:
            res = fn(pid, pr, body)
            _state[pid] = {"tool": tool, "status": "done", "result": res}
        except Exception as e:  # shown to the user
            _state[pid] = {"tool": tool, "status": "error", "error": str(e)[:300] if isinstance(e, Problem) else f"{tool} failed: {e}"[:300]}
    threading.Thread(target=run, daemon=True, name=f"studio-ai-{tool}").start()
    return _state[pid]


def _step(pid: str, text: str) -> None:
    if pid in _state:
        _state[pid]["step"] = text


# ── captions ─────────────────────────────────────────────────────────────────
def words_of(mid: str, lang: str = "auto") -> list[dict]:
    """Every spoken word of a media file with its time in the file (made once, then kept)."""
    lang = lang if lang in ("auto", "bn", "en", "hi", "ar", "ur") else "auto"
    out = WORDS / f"{mid}-{lang}.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))["words"]
    WORDS.mkdir(parents=True, exist_ok=True)
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    r = subprocess.run([str(py if py.exists() else sys.executable), "-m", "assistant.studio_ai", "transcribe",
                        str(studio.media_path(mid)), lang, str(out)], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW, timeout=3600)
    if r.returncode or not out.exists():
        raise Problem("Could not make captions: " + (r.stderr.strip().splitlines() or ["speech model failed"])[-1][:200])
    return json.loads(out.read_text(encoding="utf-8"))["words"]


def group(words: list[tuple[float, float, str]], n: int = 3) -> list[dict]:
    """Short captions: up to n words, and a new one after a pause."""
    groups: list[list] = []
    for w in words:
        if not groups or len(groups[-1]) >= n or w[0] - groups[-1][-1][1] > 0.7:
            groups.append([])
        groups[-1].append(w)
    out = []
    for k, g in enumerate(groups):
        end = g[-1][1] + 0.15
        if k + 1 < len(groups):
            end = min(end if groups[k + 1][0][0] - g[-1][1] > 0.7 else groups[k + 1][0][0], groups[k + 1][0][0])
        out.append({"text": " ".join(x[2] for x in g).strip(), "start": round(g[0][0], 3),
                    "dur": round(max(0.3, min(end - g[0][0], 1.2 * len(g) + 0.6)), 3)})
    return out


def _lyrics(pid: str, pr: dict, body: dict) -> dict:
    """Lyrics mode: captions from the songs on the audio tracks, one sung line at a time."""
    m = studio.media()
    songs = [a for a in pr.get("audio") or [] if a["media"] in m and a.get("volume", 1) > 0]
    if not songs:
        raise Problem("Add a song to the audio track first.")
    lang = str(body.get("lang") or "auto")
    cache: dict[str, list] = {}
    for k, mid in enumerate(dict.fromkeys(a["media"] for a in songs)):
        _step(pid, f"Listening to the song {m[mid]['name']} ({k + 1})…")
        cache[mid] = words_of(mid, lang)
    words = []
    for a in songs:
        for w in cache.get(a["media"], []):
            if a["in"] <= w["s"] < a["out"]:
                words.append((a["start"] + w["s"] - a["in"], a["start"] + min(w["e"], a["out"]) - a["in"], w["w"]))
    words.sort()
    n = max(3, min(12, int(body.get("words") or 9)))
    lines: list[list] = []
    for w in words:  # a new line after a breath (0.6 s), the end of a sentence, or when the line is full
        if not lines or len(lines[-1]) >= n or w[0] - lines[-1][-1][1] > 0.6 or lines[-1][-1][2].rstrip()[-1:] in ".!?;":
            lines.append([])
        lines[-1].append(w)
    out = []
    for k, g in enumerate(lines):
        nxt = lines[k + 1][0][0] if k + 1 < len(lines) else g[-1][1] + 1.0
        end = min(nxt, g[-1][1] + 0.8)
        out.append({"text": " ".join(x[2] for x in g).strip(), "start": round(g[0][0], 3), "dur": round(max(0.4, end - g[0][0]), 3)})
    return {"captions": out, "count": len(words)}


def translate_lines(asst, lines: list, target: str, target_name: str = "") -> dict:
    """The second caption line: every line translated on this PC (an offline Argos pack, else a local model)."""
    from . import translate as tr
    from . import workspace as wsp
    lines = [str(x or "").strip()[:300] for x in lines][:500]
    tgt = tr._valid_code(target)
    if not tgt:
        raise Problem("Pick a language.")
    if not lines:
        return {"lines": [], "by": ""}
    res = [tr.translate_with_argos(x, "auto", tgt) for x in lines[:1]]
    if res[0]:  # an offline pack for this pair is installed
        res += [tr.translate_with_argos(x, "auto", tgt) for x in lines[1:]]
        if all(res):
            return {"lines": [r[0] for r in res], "by": res[0][2]}
    main = asst.brain.model if asst.brain else ""
    local = [x["value"] for x in wsp.models(main, online=False) if x["value"] != "auto" and not x.get("online")
             and "coder" not in x["value"] and "embed" not in x["value"]]
    use = main if main in local else (local[0] if local else "")
    if not use:
        raise Problem("No translator on this PC. Download an offline language pack in Translate, or add a local model.")
    name = (target_name or tgt).strip()
    out: list[str] = []
    for i in range(0, len(lines), 40):
        part = lines[i:i + 40]
        msgs = [{"role": "system", "content": "You translate video captions. Translate each numbered line on its own, short and natural, "
                 'keeping the numbering. Reply ONLY with JSON: {"lines": ["...", "..."]} with exactly one entry per input line.'},
                {"role": "user", "content": f"Translate into {name} ({tgt}):\n" + "\n".join(f"{k + 1}. {x}" for k, x in enumerate(part))}]
        raw = tr._run_chat(asst, use, msgs)
        got = tr._parse_json_reply(raw, "lines").get("lines")
        if not isinstance(got, list) or len(got) != len(part):
            import re
            got = [re.sub(r"^\s*\d+[.)]\s*", "", x) for x in raw.splitlines() if re.match(r"^\s*\d+[.)]", x)]
        if len(got) != len(part):
            raise Problem("The translation came back incomplete. Try again.")
        out += [str(x).strip() for x in got]
    return {"lines": out, "by": use}


def _captions(pid: str, pr: dict, body: dict) -> dict:
    if body.get("source") == "music":
        return _lyrics(pid, pr, body)
    m = studio.media()
    clips = [c for c in pr["clips"] if c["media"] in m]
    st = studio.clip_starts(clips)
    talk = [c["media"] for c in clips if m[c["media"]]["kind"] == "video" and m[c["media"]].get("has_audio") and c["volume"] > 0]
    if not talk:
        raise Problem("No clip with sound to make captions from.")
    lang = str(body.get("lang") or "auto")
    cache: dict[str, list] = {}
    for k, mid in enumerate(dict.fromkeys(talk)):
        _step(pid, f"Listening to {m[mid]['name']} ({k + 1}/{len(set(talk))})…")
        cache[mid] = words_of(mid, lang)
    _step(pid, "Placing captions…")
    words = []
    for i, c in enumerate(clips):
        for w in cache.get(c["media"], []):
            if c["in"] <= w["s"] < c["out"]:
                words.append((st[i] + (w["s"] - c["in"]) / c["speed"], st[i] + (min(w["e"], c["out"]) - c["in"]) / c["speed"], w["w"]))
    words.sort()
    n = max(1, min(8, int(body.get("words") or 3)))
    return {"captions": group(words, n), "count": len(words)}


def _transcribe_main(path: str, lang: str, out: str) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("autoedit", ROOT / "skills" / "video-edit" / "autoedit.py")
    ae = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ae)
    timing, words, language = ae.transcribe(Path(path), lang)
    tmp = Path(out).with_suffix(".part")
    tmp.write_text(json.dumps({"language": language, "words": words}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out)


# ── beats ────────────────────────────────────────────────────────────────────
def beats_of(mid: str) -> dict:
    out = BEATS / f"{mid}.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    import warnings
    import librosa
    import numpy as np
    warnings.filterwarnings("ignore")
    y, sr = librosa.load(str(studio.media_path(mid)), sr=22050, mono=True, duration=1200)
    if not len(y):
        raise Problem("That file has no sound.")
    tempo, frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    times = librosa.frames_to_time(frames, sr=sr)
    res = {"bpm": round(float(np.atleast_1d(tempo)[0]), 1), "beats": [round(float(t), 3) for t in times]}
    BEATS.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res), encoding="utf-8")
    return res


def _beats(pid: str, pr: dict, body: dict) -> dict:
    mid = str(body.get("media") or "")
    if mid not in {a["media"] for a in pr["audio"]} | {c["media"] for c in pr["clips"]}:
        raise Problem("Put the music on the timeline first.")
    _step(pid, "Finding the beat…")
    return {"media": mid, **beats_of(mid)}


# ── auto reframe ─────────────────────────────────────────────────────────────
def subject(path: Path, a: float, b: float, w: int, h: int) -> tuple[float, float, bool]:
    """Where the main subject is between a and b seconds: (x, y) from 0..1 and whether it is a face.
    People first: the highest patch of skin tone is the face. Otherwise what stands out (spectral-residual
    saliency). No face model needed."""
    import numpy as np
    from scipy import ndimage
    W = 160
    H = max(2, round(W * h / max(w, 1) / 2) * 2)
    n = 10
    fps = n / max(0.2, b - a)
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(max(0.2, b - a)), "-i", str(path),
                        "-vf", f"fps={fps:.4f},scale={W}:{H}", "-frames:v", str(n), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                       capture_output=True, creationflags=NO_WINDOW, timeout=300)
    raw = np.frombuffer(r.stdout, dtype=np.uint8)
    k = len(raw) // (W * H * 3)
    if k < 1:
        return 0.5, 0.5, False
    f = raw[: k * W * H * 3].reshape(k, H, W, 3).astype(np.float32)
    R, G, B = f[..., 0], f[..., 1], f[..., 2]
    Y = 0.299 * R + 0.587 * G + 0.114 * B
    cr, cb = (R - Y) * 0.713 + 128, (B - Y) * 0.564 + 128
    skin = ((cr > 135) & (cr < 180) & (cb > 80) & (cb < 130) & (Y > 45)).mean(axis=0)
    skin = ndimage.gaussian_filter(skin.astype(np.float32), 2)
    if skin.mean() > 0.004:
        rows = skin.mean(axis=1)
        top = np.nonzero(rows > rows.max() * 0.35)[0]
        band = [top[0]]
        for i in top[1:]:  # first run of skin rows from the top = the head
            if i - band[-1] > 2:
                break
            band.append(i)
        y0, y1 = band[0], band[-1] + 1
        cols = skin[y0:y1].sum(axis=0)
        x = float((cols * (np.arange(W) + 0.5)).sum() / max(cols.sum(), 1e-6)) / W
        return x, (y0 + y1) / 2 / H, True
    g = Y / 255

    def norm(m):
        m = m - m.min()
        return m / m.max() if m.max() > 1e-6 else m
    sal = np.zeros((H, W), np.float32)
    for img in g:
        s = np.fft.fft2(img)
        amp, ph = np.log(np.abs(s) + 1e-8), np.angle(s)
        sal += np.abs(np.fft.ifft2(np.exp(amp - ndimage.uniform_filter(amp, 3) + 1j * ph))) ** 2
    sal = norm(ndimage.gaussian_filter(sal, 3))

    def peak(prof):  # centre of the strongest part only, not of the whole frame
        prof = ndimage.gaussian_filter1d(prof, 2)
        prof = np.clip(prof / max(prof.max(), 1e-6) - 0.55, 0, None) ** 2
        return float((prof * (np.arange(len(prof)) + 0.5)).sum() / max(prof.sum(), 1e-9)) / len(prof) if prof.sum() > 0 else 0.5
    return peak(sal.mean(axis=0)), peak(sal.mean(axis=1)), False


def focus_for(src_w: int, src_h: int, fw: int, fh: int, x: float, y: float, face: bool = False) -> tuple[float, float]:
    """object-position (0..1) that keeps (x, y) of the source inside a fw×fh frame filled with it (object-fit: cover).
    A face sits a little above the middle, where a camera operator would put it."""
    sa, fa = src_w / max(src_h, 1), fw / max(fh, 1)

    def pos(c, part, at=0.5):  # part = visible share of the source along this axis
        if part >= 0.999:
            return 0.5
        left = min(max(c - part * at, 0), 1 - part)
        return round(float(left / (1 - part)), 3)
    return (pos(x, fa / sa), 0.5) if sa > fa else (0.5, pos(y, sa / fa, 0.36 if face else 0.5))


def _reframe(pid: str, pr: dict, body: dict) -> dict:
    m = studio.media()
    out = {}
    vids = [c for c in pr["clips"] if m.get(c["media"], {}).get("kind") in ("video", "image")]
    for k, c in enumerate(vids):
        it = m[c["media"]]
        _step(pid, f"Finding the subject in clip {k + 1} of {len(vids)}…")
        if it["kind"] == "image":
            x, y, face = subject(Path(it["path"]), 0, 0.2, it["w"], it["h"])
        else:
            x, y, face = subject(Path(it["path"]), c["in"], c["out"], it["w"], it["h"])
        fx, fy = focus_for(it["w"], it["h"], pr["w"], pr["h"], x, y, face)
        out[c["id"]] = {"fx": fx, "fy": fy}
    return {"focus": out}


# ── noise removal ────────────────────────────────────────────────────────────
DENOISE = ("highpass=f=70,afftdn=nf=-25:tn=1,acompressor=threshold=-20dB:ratio=3:attack=5:release=80,"
           "loudnorm=I=-16:TP=-1.5:LRA=11")


_clean_lock = threading.Lock()


def clean(mid: str) -> Path:
    """A copy of the file with background noise and hum taken out of the voice, made once and kept."""
    with _clean_lock:
        return _clean(mid)


def _clean(mid: str) -> Path:
    it = studio.media().get(mid) or {}
    src = studio.media_path(mid)
    CLEAN.mkdir(parents=True, exist_ok=True)
    if it.get("kind") == "audio":
        out = CLEAN / f"{mid}.m4a"
        cmd = [["-vn", "-af", DENOISE, "-c:a", "aac", "-b:a", "192k"]]
    elif it.get("kind") == "video" and it.get("has_audio"):
        out = CLEAN / f"{mid}.mp4"
        base = ["-map", "0:v:0", "-map", "0:a:0", "-af", DENOISE, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        cmd = [base + ["-c:v", "copy"], base + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]]
    else:
        raise Problem("This file has no sound to clean.")
    if out.exists():
        return out
    tmp = out.with_name(out.stem + ".part" + out.suffix)
    err = ""
    for extra in cmd:
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), *extra, str(tmp)],
                           capture_output=True, text=True, creationflags=NO_WINDOW, timeout=3600)
        if not r.returncode and tmp.exists():
            tmp.replace(out)
            return out
        err = r.stderr.strip()[-200:]
    tmp.unlink(missing_ok=True)
    raise Problem("Could not clean the sound: " + err)


# ── voice effects, loudness and channels (one processed copy per setting, used by the preview and the export) ──
VOICE_FX = {
    "chipmunk": "aresample=48000,asetrate=72000,aresample=48000,atempo=0.6667",
    "high": "aresample=48000,asetrate=60000,aresample=48000,atempo=0.8",
    "deep": "aresample=48000,asetrate=38400,aresample=48000,atempo=1.25",
    "giant": "aresample=48000,asetrate=31200,aresample=48000,atempo=1.5385",
    "robot": "afftfilt=real='hypot(re,im)*sin(0)':imag='hypot(re,im)*cos(0)':win_size=512:overlap=0.75",
    "telephone": "highpass=f=300,lowpass=f=3400,acompressor=threshold=-18dB:ratio=4",
    "radio": "highpass=f=250,lowpass=f=4500,acrusher=bits=10:mix=0.25,acompressor=threshold=-18dB:ratio=3",
    "megaphone": "highpass=f=600,lowpass=f=2800,acrusher=bits=6:mix=0.45,volume=1.6",
    "echo": "aecho=0.8:0.7:180|360:0.35|0.18",
    "hall": "aecho=0.8:0.85:40|75|110|160:0.35|0.28|0.2|0.12",
    "bass": 'bass=g=9:f=110,alimiter=limit=0.95',
    "treble": 'treble=g=7:f=4500,alimiter=limit=0.95',
    "bright": 'highpass=f=90,equalizer=f=3500:t=q:w=1.2:g=5,equalizer=f=9000:t=q:w=1:g=3',
    "warm": 'highpass=f=70,equalizer=f=220:t=q:w=1:g=4,equalizer=f=6000:t=q:w=1:g=-3',
    "enhance": 'highpass=f=80,afftdn=nf=-25,equalizer=f=250:t=q:w=1:g=-3,equalizer=f=3000:t=q:w=1.4:g=4,acompressor=threshold=-20dB:ratio=3:makeup=2',
    "whisper": "highpass=f=1200,afftfilt=real='hypot(re,im)*cos((random(0)*2-1)*2*PI)':imag='hypot(re,im)*sin((random(1)*2-1)*2*PI)':win_size=512:overlap=0.75,volume=2.5",
    "underwater": 'lowpass=f=500,aecho=0.8:0.6:60:0.4,vibrato=f=4:d=0.25',
    "lofi": 'highpass=f=200,lowpass=f=3800,acrusher=bits=8:mix=0.3,volume=1.2',
    "vinyl": 'highpass=f=60,lowpass=f=7000,equalizer=f=1000:t=q:w=1:g=2,vibrato=f=0.6:d=0.04',
    "room": 'aecho=0.9:0.6:18|33|47:0.3|0.22|0.15',
    "stadium": 'aecho=0.8:0.9:120|260|420|600:0.4|0.3|0.22|0.15',
    "cathedral": 'aecho=0.8:0.9:90|210|380|620|900:0.45|0.38|0.3|0.22|0.15,lowpass=f=6000',
    "distorted": 'acrusher=bits=4:mix=0.6:mode=log,volume=0.7',
    "alien": 'aresample=48000,asetrate=57600,aresample=48000,atempo=0.8333,vibrato=f=7:d=0.5',
    "monster": 'aresample=48000,asetrate=33600,aresample=48000,atempo=1.4286,aecho=0.8:0.5:30:0.3',
    "tremolo": 'tremolo=f=6:d=0.7',
    "kid": "aresample=48000,asetrate=62400,aresample=48000,atempo=0.7692,equalizer=f=2500:t=q:w=1:g=3",
    "old": "aresample=48000,asetrate=43200,aresample=48000,atempo=1.1111,vibrato=f=5:d=0.12,highpass=f=150",
    "elf": "aresample=48000,asetrate=66000,aresample=48000,atempo=0.7273,aecho=0.8:0.4:25:0.25",
    "troll": "aresample=48000,asetrate=36000,aresample=48000,atempo=1.3333,acrusher=bits=8:mix=0.2",
    "cyborg": "aecho=0.8:0.7:8|16:0.5|0.3,acrusher=bits=7:mix=0.3,highpass=f=200",
    "ghost": "aecho=0.8:0.85:120|240|360:0.5|0.35|0.2,vibrato=f=3:d=0.3,highpass=f=300,lowpass=f=5000",
    "demon": "aresample=48000,asetrate=31200,aresample=48000,atempo=1.5385,acrusher=bits=6:mix=0.25,aecho=0.8:0.6:45:0.4",
    "mouse": "aresample=48000,asetrate=86400,aresample=48000,atempo=0.5556",
    "bee": "aresample=48000,asetrate=67200,aresample=48000,atempo=0.7143,tremolo=f=28:d=0.6",
    "drunk": "vibrato=f=1.2:d=0.6,aecho=0.8:0.5:60:0.3",
    "astronaut": "highpass=f=400,lowpass=f=3000,acrusher=bits=9:mix=0.2,aecho=0.8:0.4:12:0.3",
    "announcer": "equalizer=f=120:t=q:w=1:g=5,equalizer=f=3000:t=q:w=1:g=3,acompressor=threshold=-20dB:ratio=5:makeup=3,aecho=0.8:0.5:70:0.15",
    "walkie": "highpass=f=500,lowpass=f=2600,acrusher=bits=7:mix=0.35,acompressor=threshold=-20dB:ratio=6,volume=1.4",
    "choir": "chorus=0.6:0.9:50|60|70:0.4|0.35|0.3:0.25|0.4|0.3:2|2.3|1.3,aecho=0.8:0.7:60:0.2",
    "flanger": "flanger=delay=3:depth=4:speed=0.4",
    "phaser": "aphaser=in_gain=0.6:out_gain=0.9:delay=3:decay=0.5:speed=0.6",
    "8bit": "aresample=8000,acrusher=bits=4:mix=0.6,aresample=48000",
    "cave": "aecho=0.8:0.8:150|300|450:0.4|0.28|0.18,lowpass=f=4000",
    "space": "aecho=0.8:0.9:300|600|900|1200:0.45|0.35|0.25|0.15,highpass=f=150",
}
VOICE_CH = {"left": "pan=stereo|c0=c0|c1=c0", "right": "pan=stereo|c0=c1|c1=c1",
            "mono": "pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1"}
LOUD = "loudnorm=I=-14:TP=-1.5:LRA=11"
_voice_lock = threading.Lock()


def voice_opts(v) -> dict:
    """The saved form of a clip's voice settings; empty when nothing is on."""
    v = v if isinstance(v, dict) else {}
    out = {}
    if v.get("fx") in VOICE_FX:
        out["fx"] = v["fx"]
    if v.get("ch") in VOICE_CH:
        out["ch"] = v["ch"]
    if v.get("loud"):
        out["loud"] = True
    # mixing: 3-band EQ (dB), compressor and reverb / echo amounts (0..1), limiter and voice clean-up switches
    eq = v.get("eq")
    if isinstance(eq, (list, tuple)) and len(eq) == 3:
        try:
            g = [round(max(-12.0, min(12.0, float(x))), 1) for x in eq]
        except (TypeError, ValueError):
            g = [0, 0, 0]
        if any(g):
            out["eq"] = g
    for k in ("comp", "rev", "echo"):
        try:
            a = round(max(0.0, min(1.0, float(v.get(k) or 0))), 2)
        except (TypeError, ValueError):
            a = 0
        if a:
            out[k] = a
    for k in ("lim", "vclean"):
        if v.get(k):
            out[k] = True
    return out


def mix_chain(v: dict) -> list[str]:
    """The mixing filters of a voice setting, in playing order (after the voice effect, before loudness)."""
    out = []
    if v.get("vclean"):  # voice clean-up: rumble off, noise down, softer "s", steadier level
        out.append("highpass=f=80,afftdn=nf=-25,deesser=i=0.4,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=120:makeup=1.5")
    if v.get("eq"):
        lo, mid, hi = v["eq"]
        out.append(f"bass=g={lo}:f=250,equalizer=f=1000:t=q:w=1:g={mid},treble=g={hi}:f=5000")
    if v.get("comp"):
        a = v["comp"]
        out.append(f"acompressor=threshold={round(-10 - 20 * a, 1)}dB:ratio={round(1.5 + 6.5 * a, 2)}:attack=10:release=150:makeup={round(1 + 3 * a, 2)}")
    if v.get("rev"):  # a room: many close echoes that fade
        a = v["rev"]
        taps = [23, 37, 53, 71, 97, 131, 173, 229]
        dec = [round(x * a, 3) for x in (0.42, 0.36, 0.31, 0.26, 0.21, 0.17, 0.13, 0.1)]
        out.append(f"aecho=0.9:0.9:{'|'.join(map(str, taps))}:{'|'.join(map(str, dec))}")
    if v.get("echo"):
        a = v["echo"]
        out.append(f"aecho=0.8:0.9:320|640|960:{round(0.5 * a, 3)}|{round(0.28 * a, 3)}|{round(0.14 * a, 3)}")
    return out


# ── LUTs (.cube colour tables) uploaded by each account ──
LUTS = studio.DATA / "luts"
_lut_lock = threading.Lock()


def _lut_index() -> dict:
    try:
        return json.loads((LUTS / "index.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def luts(uid: str, admin: bool) -> list[dict]:
    return [{"id": k, "name": v["name"], "size": v["size"]} for k, v in _lut_index().items() if admin or v["owner"] == uid]


def add_lut(name: str, data: bytes, uid: str) -> dict:
    """Checks a .cube file (a 3D colour table) and keeps it for this account."""
    if len(data) > 12 * 1024 ** 2:
        raise Problem("The LUT file is larger than 12 MB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Problem("This is not a .cube text file.")
    size, rows = 0, 0
    for line in text.splitlines():
        t = line.strip()
        if t.upper().startswith("LUT_3D_SIZE"):
            size = int(float(t.split()[1]))
        elif t and (t[0].isdigit() or t[0] in "-."):
            if len(t.split()) != 3:
                raise Problem("This .cube file has a broken row.")
            rows += 1
    if not 2 <= size <= 65 or rows != size ** 3:
        raise Problem("Only 3D .cube LUTs are supported (LUT_3D_SIZE 2 to 65).")
    import secrets
    lid = secrets.token_hex(5)
    with _lut_lock:
        LUTS.mkdir(parents=True, exist_ok=True)
        (LUTS / f"{lid}.cube").write_text(text, encoding="utf-8")
        idx = _lut_index()
        idx[lid] = {"owner": uid, "name": (Path(name).stem or "LUT")[:60], "size": size, "added": time.time()}
        (LUTS / "index.json").write_text(json.dumps(idx, indent=1), encoding="utf-8")
    return {"id": lid, "name": idx[lid]["name"], "size": size}


def delete_lut(lid: str, uid: str, admin: bool) -> None:
    with _lut_lock:
        idx = _lut_index()
        if lid not in idx or not (admin or idx[lid]["owner"] == uid):
            raise Problem("LUT not found.")
        idx.pop(lid)
        (LUTS / "index.json").write_text(json.dumps(idx, indent=1), encoding="utf-8")
        (LUTS / f"{lid}.cube").unlink(missing_ok=True)


def lut_opts(v) -> dict:
    v = v if isinstance(v, dict) else {}
    lid = str(v.get("id", ""))
    if lid not in _lut_index():
        return {}
    try:
        amt = float(v.get("amt", 1))
    except (TypeError, ValueError):
        amt = 1.0
    return {"id": lid, "amt": round(min(1.0, max(0.1, amt)), 2)}


def voice(mid: str, denoise: bool, v: dict, lut: dict | None = None) -> Path:
    """A copy with noise removal, a voice effect, a channel fix, loudness levelling and a LUT, made once and kept."""
    v, lut = voice_opts(v), lut_opts(lut)
    if not v and not lut:
        return clean(mid) if denoise else studio.media_path(mid)
    chain = [f for f in (VOICE_CH.get(v.get("ch", "")), DENOISE if denoise else "", VOICE_FX.get(v.get("fx", "")), *mix_chain(v),
                         LOUD if v.get("loud") and not denoise else "", "alimiter=limit=0.75:level=disabled" if v.get("lim") else "") if f]
    mix = "".join([f"e{'_'.join(map(str, v['eq']))}" if v.get("eq") else "", *(f"{k[0]}{v[k]}" for k in ("comp", "rev", "echo") if v.get(k)),
                   "L" if v.get("lim") else "", "V" if v.get("vclean") else ""])
    tag = "-".join(x for x in ["clean" if denoise else "", v.get("ch", ""), v.get("fx", ""), "loud" if v.get("loud") else "", mix,
                                f"lut{lut['id']}x{round(lut['amt'] * 100)}" if lut else ""] if x)
    it = studio.media().get(mid) or {}
    src = studio.media_path(mid)
    af = ",".join(chain)
    vf = ""
    if lut:
        cube = f"lut3d=file={lut['id']}.cube"  # relative: ffmpeg runs in the LUT folder (no drive-letter escaping)
        vf = (f"format=gbrp,{cube},format=yuv420p" if lut["amt"] >= 1 else
              f"format=gbrp,split[a][b];[b]{cube}[l];[a][l]blend=all_mode=normal:all_opacity={lut['amt']},format=yuv420p")
    sound = it.get("kind") == "audio" or bool(it.get("has_audio"))
    if (v or denoise) and not sound:
        raise Problem("This file has no sound.")
    if it.get("kind") == "audio":
        if lut and not v and not denoise:
            raise Problem("A LUT changes pictures, not sound.")
        out = CLEAN / f"{mid}.v-{tag}.m4a"
        cmds = [["-vn", "-af", af, "-c:a", "aac", "-b:a", "192k"]]
    elif it.get("kind") == "image":
        out = CLEAN / f"{mid}.v-{tag}.png"
        cmds = [["-vf", vf.replace("format=yuv420p", "format=rgb24"), "-frames:v", "1"]]
    else:
        out = CLEAN / f"{mid}.v-{tag}.mp4"
        a_part = (["-map", "0:a:0", "-af", af, "-c:a", "aac", "-b:a", "192k"] if af else ["-map", "0:a:0?", "-c:a", "copy"]) if sound else []
        base = ["-map", "0:v:0", *a_part, "-movflags", "+faststart"]
        v_part = [["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]] if lut else [["-c:v", "copy"], ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]]
        cmds = [base + x for x in v_part]
    with _voice_lock:
        if out.exists():
            return out
        CLEAN.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.stem + ".part" + out.suffix)
        err = ""
        for extra in cmds:
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), *extra, str(tmp)], cwd=LUTS if lut else None,
                               capture_output=True, text=True, creationflags=NO_WINDOW, timeout=3600)
            if not r.returncode and tmp.exists():
                tmp.replace(out)
                return out
            err = r.stderr.strip()[-200:]
        tmp.unlink(missing_ok=True)
        raise Problem("Could not make the changed copy: " + err)


if __name__ == "__main__" and len(sys.argv) == 5 and sys.argv[1] == "transcribe":
    _transcribe_main(sys.argv[2], sys.argv[3], sys.argv[4])
