"""Puts a text into a program in one piece, so that no letter is lost and nothing is changed on the way: no automatic numbers,
brackets, indents or spelling. What the person had copied before is put back afterwards."""
from __future__ import annotations

import ctypes
import os
import threading
import time

TEXT = 13
_NOT_MEMORY = {2, 3, 9, 14, 0x80, 0x81, 0x82, 0x83, 0x8E}  # pictures and palettes by handle; Windows makes them again from the others
MOST = 60_000_000
_lock = threading.RLock()
_before: list[tuple[int, bytes]] | None = None
_ours = 0
_timer: threading.Timer | None = None


def _api():
    from ctypes import wintypes as w
    u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    for f, res, args in ((u.OpenClipboard, w.BOOL, [w.HWND]), (u.GetClipboardData, w.HANDLE, [w.UINT]), (u.SetClipboardData, w.HANDLE, [w.UINT, w.HANDLE]),
                         (u.EnumClipboardFormats, w.UINT, [w.UINT]), (u.RegisterClipboardFormatW, w.UINT, [w.LPCWSTR]), (k.GlobalAlloc, w.HGLOBAL, [w.UINT, ctypes.c_size_t]),
                         (k.GlobalLock, ctypes.c_void_p, [w.HGLOBAL]), (k.GlobalUnlock, w.BOOL, [w.HGLOBAL]), (k.GlobalSize, ctypes.c_size_t, [w.HGLOBAL]),
                         (k.GlobalFree, w.HGLOBAL, [w.HGLOBAL])):
        f.restype, f.argtypes = res, args
    return u, k


class _Open:
    """The clipboard belongs to one program at a time; another one may hold it for a moment."""

    def __enter__(self):
        self.u, self.k = _api()
        for _ in range(40):
            if self.u.OpenClipboard(None):
                return self
            time.sleep(0.02)
        raise OSError("The clipboard is in use by another program.")

    def __exit__(self, *_):
        self.u.CloseClipboard()

    def put(self, kind: int, data: bytes) -> bool:
        h = self.k.GlobalAlloc(2, max(1, len(data)))
        p = self.k.GlobalLock(h) if h else None
        if not p:
            return False
        ctypes.memmove(p, data, len(data))
        self.k.GlobalUnlock(h)
        if not self.u.SetClipboardData(kind, h):
            self.k.GlobalFree(h)
            return False
        return True

    def get(self, kind: int) -> bytes | None:
        h = self.u.GetClipboardData(kind)
        size = self.k.GlobalSize(h) if h else 0
        p = self.k.GlobalLock(h) if size else None
        if not p:
            return None
        try:
            return ctypes.string_at(p, size)
        finally:
            self.k.GlobalUnlock(h)


def _all(c: _Open) -> list[tuple[int, bytes]]:
    out, kind, size = [], c.u.EnumClipboardFormats(0), 0
    while kind:
        if kind not in _NOT_MEMORY and not 0x200 <= kind <= 0x3FF and (d := c.get(kind)) is not None:
            size += len(d)
            if size > MOST:
                break
            out.append((kind, d))
        kind = c.u.EnumClipboardFormats(kind)
    return out


def read() -> str:
    with _lock, _Open() as c:
        return (c.get(TEXT) or b"").decode("utf-16-le", "replace").split("\0")[0]


def copy(text: str) -> bool:
    """For the person: it stays in the clipboard."""
    global _before
    with _lock:
        _before = None
        with _Open() as c:
            c.u.EmptyClipboard()
            return c.put(TEXT, _wide(text))


def _wide(text: str) -> bytes:
    return (text.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le", "surrogatepass")


def lay(text: str) -> None:
    """Lays a text ready for one paste. It does not show up in the clipboard history of Windows."""
    global _before, _ours, _timer
    with _lock:
        if _timer:
            _timer.cancel()
            _timer = None
        with _Open() as c:
            if _before is None or c.u.GetClipboardSequenceNumber() != _ours:  # ours may still lie there from a moment ago
                _before = _all(c)
            c.u.EmptyClipboard()
            if not c.put(TEXT, _wide(text)):
                raise OSError("The clipboard did not take the text.")
            c.put(c.u.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing"), b"\0\0\0\0")
            c.put(c.u.RegisterClipboardFormatW("CanIncludeInClipboardHistory"), b"\0\0\0\0")
            c.put(c.u.RegisterClipboardFormatW("CanUploadToCloudClipboard"), b"\0\0\0\0")
        _ours = ctypes.windll.user32.GetClipboardSequenceNumber()


def back(after: float = 1.5) -> None:
    """Gives the person their own clipboard back, a moment later: some programs fetch the text late."""
    global _timer
    with _lock:
        if _timer:
            _timer.cancel()
        _timer = threading.Timer(after, back_now)
        _timer.daemon = True
        _timer.start()


def back_now() -> None:
    global _before, _timer
    with _lock:
        _timer = None
        old, _before = _before, None
        if old is None or os.name != "nt" or ctypes.windll.user32.GetClipboardSequenceNumber() != _ours:
            return  # somebody has copied something else meanwhile: that counts
        try:
            with _Open() as c:
                c.u.EmptyClipboard()
                for kind, data in old:
                    c.put(kind, data)
        except OSError:
            pass


def paste(text: str) -> None:
    from . import bloom_hands
    lay(text)
    try:
        bloom_hands.keys("ctrl+v")
    finally:
        back()
