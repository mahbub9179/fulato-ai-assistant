"""FULATO in any Windows program: take the selected text, put an answer back, and write what is said.

The desktop app's shortcuts call this. Only the PC itself can (see server.py), and nothing is read or typed unless a
shortcut or a button was pressed. What was on the clipboard before is put back afterwards.
"""
from __future__ import annotations

import ctypes
import logging
import os
import queue
import threading
import time

import numpy as np

log = logging.getLogger(__name__)
MAX_TEXT = 20_000
SR, FRAME = 16000, 512
PHRASE_END = 0.9      # seconds of quiet that end one phrase
QUIET_END = 6.0       # seconds of quiet that end the dictation
LONGEST = 300.0       # seconds: a forgotten dictation stops by itself
NO_COPY = {  # Ctrl+C here would stop a running program or copy a whole line, not the selection
    "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "openconsole.exe", "mintty.exe", "putty.exe",
    "wezterm-gui.exe", "alacritty.exe", "code.exe", "cursor.exe", "windsurf.exe", "mstsc.exe"}
OWN = ("fulato",)
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "lwin": 0x5B, "rwin": 0x5C, "c": 0x43, "v": 0x56, "none": 0xE8}


# ── Windows ─────────────────────────────────────────────────────────────────
class Windows:
    """The few things asked of Windows, in one place, so the rest can be tried without touching the desktop."""

    def __init__(self):
        self.u = ctypes.WinDLL("user32", use_last_error=True)
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.u.GetForegroundWindow.restype = ctypes.c_void_p
        for f in (self.u.SetForegroundWindow, self.u.IsWindow, self.u.IsIconic):
            f.argtypes = [ctypes.c_void_p]
        self.u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.k.OpenProcess.restype = ctypes.c_void_p
        self.k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_void_p]

    def front(self) -> int:
        return int(self.u.GetForegroundWindow() or 0)

    def program(self, hwnd: int) -> str:
        pid = ctypes.c_ulong(0)
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = self.k.OpenProcess(0x1000, False, pid.value)
        if not h:
            return ""
        try:
            buf, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
            return os.path.basename(buf.value) if self.k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ""
        finally:
            self.k.CloseHandle(h)

    def blocked(self) -> bool:
        """An administrator program in front: Windows lets no ordinary program type into it."""
        from .screen_pilot import _foreground_is_elevated
        return _foreground_is_elevated()

    def bring(self, hwnd: int) -> bool:
        if not hwnd or not self.u.IsWindow(hwnd):
            return False
        for _ in range(12):
            if self.front() == hwnd:
                return True
            if self.u.IsIconic(hwnd):
                self.u.ShowWindow(hwnd, 9)
            self.key("none")  # Windows only lets the program that got the last key press choose the front window
            self.u.SetForegroundWindow(hwnd)
            time.sleep(0.06)
        return self.front() == hwnd

    def key(self, name: str, up: bool | None = None) -> None:
        code = VK[name]
        if up is not True:
            self.u.keybd_event(code, 0, 0, 0)
        if up is not False:
            self.u.keybd_event(code, 0, 2, 0)

    def let_go(self) -> None:
        """The shortcut's own keys must be up first, or Ctrl+C would arrive as Ctrl+Alt+C."""
        held = lambda: [k for k in ("ctrl", "alt", "shift", "lwin", "rwin") if self.u.GetAsyncKeyState(VK[k]) & 0x8000]
        if held():
            self.key("none")  # so that letting go of Alt does not open the program's menu
        end = time.time() + 0.8
        while held() and time.time() < end:
            time.sleep(0.02)
        for k in held():
            self.key(k, up=True)

    def chord(self, letter: str) -> None:
        self.key("ctrl", up=False)
        self.key(letter)
        self.key("ctrl", up=True)

    def selection(self) -> str | None:
        """What is selected, asked through Windows accessibility: '' nothing selected, None the program does not say."""
        try:
            import uiautomation as ui
            with ui.UIAutomationInitializerInThread():
                ui.SetGlobalSearchTimeout(0.3)
                c = ui.GetFocusedControl()
                p = c.GetPattern(ui.PatternId.TextPattern) if c else None
                if not p:
                    return None
                return "".join(r.GetText(MAX_TEXT + 1) for r in p.GetSelection())
        except Exception as e:
            log.info("selection not readable: %s", type(e).__name__)
            return None

    def clip_count(self) -> int:
        return int(self.u.GetClipboardSequenceNumber())

    def _clip(self, work):
        import win32clipboard as wc
        for _ in range(12):  # another program may hold it for a moment
            try:
                wc.OpenClipboard()
                break
            except Exception:
                time.sleep(0.03)
        else:
            return None
        try:
            return work(wc)
        finally:
            wc.CloseClipboard()

    def clip_text(self) -> str:
        return self._clip(lambda wc: wc.GetClipboardData(13) if wc.IsClipboardFormatAvailable(13) else "") or ""

    def clip_save(self) -> list:
        """Everything on the clipboard that can be put back: text, pictures, files, formatted text."""
        def work(wc):
            out, f = [], 0
            while f := wc.EnumClipboardFormats(f):
                if f in (2, 3, 9, 14):  # handles Windows makes again from the formats kept here
                    continue
                try:
                    d = wc.GetClipboardData(f)
                except Exception:
                    continue
                if isinstance(d, (str, bytes)):
                    out.append((f, d))
                elif f == 15 and isinstance(d, tuple):
                    out.append((f, d))
            return out
        return self._clip(work) or []

    def clip_restore(self, saved: list) -> None:
        def work(wc):
            wc.EmptyClipboard()
            for f, d in saved:
                if f == 15:  # a list of files: the block Explorer itself writes
                    d = b"\x14\0\0\0" + b"\0" * 12 + b"\1\0\0\0" + ("\0".join(d) + "\0\0").encode("utf-16-le")
                try:
                    wc.SetClipboardData(f, d)
                except Exception:
                    pass
        self._clip(work)

    def clip_set(self, text: str) -> bool:
        def work(wc):
            wc.EmptyClipboard()
            wc.SetClipboardData(13, text)
            # kept out of the clipboard history and the cloud clipboard: it is only there for a moment
            for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                try:
                    wc.SetClipboardData(wc.RegisterClipboardFormat(name), b"\0\0\0\0")
                except Exception:
                    pass
            return True
        return bool(self._clip(work))


# ── one helper for the whole PC ─────────────────────────────────────────────
class Anywhere:
    def __init__(self, asst=None, win=None):
        self.asst = asst
        self.win = win or (Windows() if os.name == "nt" else None)
        self._lock = threading.Lock()
        self._target = 0
        self._app = ""
        self._text = ""
        self._at = 0.0
        self._why = ""
        # dictation
        self.talk = {"on": False, "state": "off", "text": "", "error": "", "app": ""}
        self._stop = threading.Event()
        self._runs = 0

    def allowed(self) -> bool:
        from . import safety
        return bool(self.win and self.asst and self.asst.cfg.get("anywhere", True)) and not safety.halted()

    # ── take the selected text ──────────────────────────────────────────────
    def grab(self) -> None:
        """Called by the shortcut, before FULATO's small window comes to the front."""
        if not self.allowed():
            return
        with self._lock:
            hwnd = self.win.front()
            name = self.win.program(hwnd) if hwnd else ""
            if name.lower().startswith(OWN):
                return  # the shortcut was pressed inside FULATO: keep what was taken before
            self._target, self._app, self._text, self._at, self._why = hwnd, _nice(name), "", time.time(), ""
            if not hwnd or self.win.blocked():
                self._target, self._why = 0, "admin" if hwnd else ""
                return
            got = self.win.selection()
            if got is None and name.lower() not in NO_COPY:
                got = self._copy()
            self._text = (got or "").strip()[:MAX_TEXT]

    def _copy(self) -> str:
        self.win.let_go()
        kept, before = self.win.clip_save(), self.win.clip_count()
        self.win.chord("c")
        end = time.time() + 0.35
        while self.win.clip_count() == before:
            if time.time() > end:
                return ""  # nothing was selected: the clipboard is untouched
            time.sleep(0.02)
        time.sleep(0.03)
        text = self.win.clip_text()
        self.win.clip_restore(kept)
        return text

    def taken(self) -> dict:
        fresh = time.time() - self._at < 900
        return {"text": self._text if fresh else "", "app": self._app if fresh else "", "can_paste": bool(fresh and self._target), "at": self._at,
                "admin_app": self._why == "admin"}

    # ── put an answer into that program ─────────────────────────────────────
    def paste(self, text: str) -> dict:
        text = str(text or "")[:MAX_TEXT * 5]
        if not text.strip():
            return {"ok": False, "error": "There is nothing to paste."}
        if not self.allowed():
            return {"ok": False, "error": "FULATO in other apps is turned off in Settings."}
        with self._lock:
            if not self._target or not self.win.bring(self._target):
                return {"ok": False, "error": "That window is not open any more. Copy the answer instead."}
            return {"ok": self._put(text, self._target), "app": self._app}

    def _put(self, text: str, hwnd: int) -> bool:
        self.win.let_go()
        kept = self.win.clip_save()
        if self.win.front() != hwnd or not self.win.clip_set(text):
            return False
        self.win.chord("v")
        time.sleep(0.35)  # the program reads the clipboard a moment after the keys
        self.win.clip_restore(kept)
        return True

    # ── write what is said ──────────────────────────────────────────────────
    def dictate(self) -> bool:
        """The shortcut: starts writing what is said into the program in front; pressed again, it stops."""
        if self.talk["on"]:
            self._stop.set()
            return False
        if not self.allowed():
            return False
        hwnd = self.win.front()
        self._runs += 1
        self._stop = threading.Event()
        self.talk = {"on": True, "state": "starting", "text": "", "error": "", "app": _nice(self.win.program(hwnd)) if hwnd else ""}
        if not hwnd or self.win.blocked():
            self._end("Click into a text box first." if not hwnd else "Windows does not let FULATO type into a program that runs as administrator.")
            return True
        threading.Thread(target=self._dictation, args=(hwnd, self._stop), daemon=True, name="dictation").start()
        return True

    def _end(self, error: str = "") -> None:
        self.talk.update(on=False, state="error" if error else "off", error=error)

    def _dictation(self, hwnd: int, stop: threading.Event) -> None:
        listener = getattr(self.asst, "listener", None)
        phrases: queue.Queue = queue.Queue()
        writer = threading.Thread(target=self._writer, args=(phrases, hwnd), daemon=True, name="dictation-writer")
        error = ""
        try:
            if listener is None and not _can_hear_online():
                raise Problem("Speech needs a free Groq or Gemini key, or the offline voice models. Add one in API Keys.")
            if listener:
                listener.mute()  # what is dictated is not a command for FULATO
            writer.start()
            for audio in self._phrases(stop):
                phrases.put(audio)
        except Problem as e:
            error = str(e)
        except Exception as e:
            log.exception("dictation failed")
            error = "The microphone is not available." if "PortAudio" in type(e).__name__ else "Dictation stopped because of a problem."
        finally:
            if listener:
                listener.unmute()
            phrases.put(None)
            if writer.is_alive():
                self.talk["state"] = "writing"
                writer.join(40)
            self._end(error or self.talk["error"])

    def _phrases(self, stop: threading.Event):
        for audio in cut(self._microphone(stop), lambda s: self.talk.update(state=s)):
            yield audio

    def _microphone(self, stop: threading.Event):
        import sounddevice as sd
        q: queue.Queue = queue.Queue()
        with sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=FRAME, callback=lambda d, *_: q.put(d[:, 0].copy())):
            while not stop.is_set():
                try:
                    yield q.get(timeout=0.3)
                except queue.Empty:
                    continue

    def _writer(self, phrases: queue.Queue, hwnd: int) -> None:
        said = ""
        while (audio := phrases.get()) is not None:
            try:
                text = " ".join(self._hear(audio).split())
            except Exception:
                log.exception("phrase not understood")
                self.talk["error"] = "FULATO could not understand that. Check the internet and try again."
                continue
            if not text:
                continue
            if self.win.front() != hwnd:  # the person went somewhere else: never type into the wrong window
                self.talk["error"] = "Another window came to the front, so the rest was not typed."
                self._stop.set()
                return
            if self._put((" " if said else "") + text, hwnd):
                said = (said + " " + text).strip()
                self.talk["text"] = said[-160:]

    def _hear(self, audio: np.ndarray) -> str:
        listener = getattr(self.asst, "listener", None)
        if listener:
            rough, lang = listener.quick_listen(audio)
            return (listener.transcribe(audio, lang) or rough) if rough else ""
        from .screen_pilot import _pcm_to_wav_bytes, transcribe_audio_via_api
        return transcribe_audio_via_api(_pcm_to_wav_bytes(audio))


class Problem(Exception):
    pass


def _can_hear_online() -> bool:
    from . import providers
    return any(p.get("enabled", True) and p.get("api_key") and p.get("kind") in ("groq", "gemini", "openai") for p in providers._load().get("providers") or [])


def _nice(exe: str) -> str:
    names = {"winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "notepad": "Notepad",
             "outlook": "Outlook", "olk": "Outlook", "whatsapp": "WhatsApp", "whatsapp.root": "WhatsApp", "telegram": "Telegram", "code": "VS Code", "slack": "Slack",
             "discord": "Discord", "explorer": "File Explorer", "ms-teams": "Teams", "brave": "Brave", "opera": "Opera"}
    stem = exe[:-4] if exe.lower().endswith(".exe") else exe
    return names.get(stem.lower(), stem)


def cut(frames, state=lambda s: None):
    """Cuts sound into phrases by loudness against the room's own noise. Ends after a long quiet."""
    buf: list = []
    before: list = []
    floor, quiet, loud, total, silent = 0.004, 0.0, 0.0, 0.0, 0.0
    step = FRAME / SR
    state("listening")
    for f in frames:
        total += step
        level = float(np.sqrt(np.mean(np.square(f)))) if len(f) else 0.0
        voice = level > max(0.006, floor * 2.8)
        if not voice:
            floor = floor * 0.97 + level * 0.03
        if voice:
            if not buf:
                buf = list(before)
                state("hearing")
            loud, quiet, silent = loud + step, 0.0, 0.0
        else:
            quiet, silent = quiet + step, silent + step
        if buf:
            buf.append(f)
            if quiet >= PHRASE_END or len(buf) * step > 25:
                if loud >= 0.25:
                    yield np.concatenate(buf)
                buf, loud = [], 0.0
                state("listening")
        before = (before + [f])[-12:]
        if silent >= QUIET_END or total >= LONGEST:
            break
    if buf and loud >= 0.25:
        yield np.concatenate(buf)
