"""System-wide Windows Always-On-Top draggable floating FULATO Flower overlay.

Floats over every desktop window (Chrome, YouTube, Explorer, Word, Desktop) —
not trapped inside the FULATO web/desktop window. Uses Python's built-in tkinter
with a transparent color key, living animated 5-petal FULATO Flower (blinking eyes,
smile, gentle sway/dance), click-to-type/run pill, and free drag anywhere on screen.
"""
from __future__ import annotations

import math
import os
import threading
import time

from . import screen_pilot

_PETALS = ("#7eecd8", "#2ccdb2", "#38b6f6", "#4184f6", "#6c6ef5")
_KEY = "#010203"  # Transparent color key on Windows


class FloatingFlowerOverlay:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._close_ev = threading.Event()
        self._active = False

    def is_open(self) -> bool:
        with self._lock:
            return self._active and self._thread is not None and self._thread.is_alive()

    def open(self) -> dict:
        if os.name != "nt":
            return {"ok": False, "error": "Desktop floating overlay is currently supported on Windows."}
        with self._lock:
            if self._active and self._thread and self._thread.is_alive():
                return {"ok": True, "open": True}
            self._close_ev = threading.Event()
            self._active = True
            self._thread = threading.Thread(target=self._run_tk, daemon=True)
            self._thread.start()
        return {"ok": True, "open": True}

    def close(self) -> dict:
        self._close_ev.set()
        with self._lock:
            self._active = False
        return {"ok": True, "open": False}

    def _run_tk(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            with self._lock:
                self._active = False
            return

        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=_KEY)
        try:
            root.wm_attributes("-transparentcolor", _KEY)
        except Exception:
            pass

        sw = root.winfo_screenwidth()
        win_w, win_h = 260, 128
        x0 = max(12, (sw - win_w) // 2)
        y0 = 14
        root.geometry(f"{win_w}x{win_h}+{x0}+{y0}")

        # Living Flower canvas (freely draggable anywhere on desktop!)
        canvas = tk.Canvas(root, width=win_w, height=74, bg=_KEY, highlightthickness=0, bd=0)
        canvas.pack(side="top")

        # Whisper-thin floating pill right under the flower
        pill = tk.Frame(root, bg="#0f172a", highlightbackground="#2dd4bf", highlightthickness=1, padx=8, pady=3)
        pill.pack(side="top", pady=(2, 0))

        status_var = tk.StringVar(value="Ready · drag anywhere")
        mode_var = tk.StringVar(value="drive")

        lbl = tk.Label(pill, textvariable=status_var, bg="#0f172a", fg="#f8fafc", font=("Segoe UI", 8, "bold"))
        lbl.pack(side="left", padx=(0, 6))

        entry_visible = {"on": False}
        entry_frame = tk.Frame(root, bg="#0f172a", highlightbackground="#38b6f6", highlightthickness=1, padx=6, pady=3)
        entry = tk.Entry(
            entry_frame,
            bg="#0f172a",
            fg="#f8fafc",
            insertbackground="#2dd4bf",
            relief="flat",
            font=("Segoe UI", 9),
            width=26,
        )
        entry.pack(side="left", padx=(2, 4))

        def submit_cmd(_ev=None):
            txt = entry.get().strip()
            if not txt:
                return
            entry.delete(0, "end")
            entry_frame.pack_forget()
            entry_visible["on"] = False
            res = screen_pilot.pilot.start(task=txt, mode=mode_var.get(), model="auto")
            if not res.get("ok"):
                status_var.set((res.get("error") or "Error")[:28])

        entry.bind("<Return>", submit_cmd)
        tk.Button(
            entry_frame,
            text="Go",
            command=submit_cmd,
            bg="#0d9488",
            fg="#ffffff",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=6,
            cursor="hand2",
        ).pack(side="left")

        def toggle_type():
            if entry_visible["on"]:
                entry_frame.pack_forget()
                entry_visible["on"] = False
            else:
                entry_frame.pack(side="top", pady=(4, 0))
                entry_visible["on"] = True
                entry.focus_force()

        def stop_or_close():
            st = screen_pilot.pilot.status()
            if st.get("running"):
                screen_pilot.pilot.stop("Stopped")
            else:
                self._close_ev.set()

        tk.Button(
            pill,
            text="Ask",
            command=toggle_type,
            bg="#1e293b",
            fg="#e2e8f0",
            relief="flat",
            font=("Segoe UI", 8),
            padx=5,
            cursor="hand2",
        ).pack(side="left", padx=(0, 3))

        tk.Button(
            pill,
            text="×",
            command=stop_or_close,
            bg="#1e293b",
            fg="#fda4af",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=5,
            cursor="hand2",
        ).pack(side="left")

        # Drag anywhere across the entire desktop (all monitors)
        drag = {"x": 0, "y": 0, "moved": False}

        def on_press(ev):
            drag["x"] = ev.x_root - root.winfo_x()
            drag["y"] = ev.y_root - root.winfo_y()
            drag["moved"] = False

        def on_motion(ev):
            drag["moved"] = True
            nx = ev.x_root - drag["x"]
            ny = ev.y_root - drag["y"]
            root.geometry(f"+{nx}+{ny}")

        def on_release(_ev):
            if not drag["moved"]:
                toggle_type()

        for widget in (canvas, pill, lbl):
            widget.bind("<ButtonPress-1>", on_press)
            widget.bind("<B1-Motion>", on_motion)
        canvas.bind("<ButtonRelease-1>", on_release)

        # Draw & animate the 5-petal living FULATO Flower
        cx, cy = win_w // 2, 37
        t0 = time.monotonic()

        def draw_flower():
            if self._close_ev.is_set():
                root.destroy()
                return

            now = time.monotonic() - t0
            st = screen_pilot.pilot.status()
            running = bool(st.get("running"))
            steps = st.get("steps") or []
            if running:
                last_lbl = (steps[-1].get("label") if steps else "") or st.get("task") or "Working…"
                status_var.set(last_lbl[:28])
            elif st.get("status") == "error" and st.get("error"):
                status_var.set(str(st["error"])[:28])
            elif st.get("status") == "done" and st.get("summary"):
                status_var.set(str(st["summary"])[:28])
            else:
                status_var.set("FULATO Pilot · drag me")

            canvas.delete("all")
            sway = math.sin(now * (5.2 if running else 1.8)) * (0.22 if running else 0.08)
            bob = math.sin(now * (6.0 if running else 2.2)) * (3.0 if running else 1.5)
            fy = cy + bob

            # 5 overlapping petals
            for i, col in enumerate(_PETALS):
                ang = math.radians(i * 72 - 90) + sway
                px = cx + math.cos(ang) * 14.5
                py = fy + math.sin(ang) * 14.5
                r = 12.2
                canvas.create_oval(px - r, py - r, px + r, py + r, fill=col, outline="")

            # White face center
            canvas.create_oval(cx - 10.5, fy - 10.5, cx + 10.5, fy + 10.5, fill="#ffffff", outline="")

            # Blinking eyes (blink every ~4.2s)
            blink = (now % 4.2) > 4.06
            eh = 0.7 if blink else 2.7
            canvas.create_oval(cx - 5.2, fy - 1.2 - eh, cx - 2.0, fy - 1.2 + eh, fill="#14152b", outline="")
            canvas.create_oval(cx + 2.0, fy - 1.2 - eh, cx + 5.2, fy - 1.2 + eh, fill="#14152b", outline="")

            # Gentle smile
            canvas.create_arc(
                cx - 3.6, fy + 0.5, cx + 3.6, fy + 5.6,
                start=200, extent=140, style="arc", outline="#14152b", width=1.6,
            )

            root.after(40, draw_flower)

        draw_flower()
        try:
            root.mainloop()
        finally:
            with self._lock:
                self._active = False


overlay = FloatingFlowerOverlay()
