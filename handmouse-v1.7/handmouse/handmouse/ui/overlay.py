"""
Status pill (top right, click-through): state, a live fist meter (how closed
your hand is), and CLICK / DRAG while the button is down. Watching the meter
is the quickest way to learn how the detector sees your hand.
"""
from __future__ import annotations

import tkinter as tk

from ..platform_win import make_click_through

STYLE = {"off": ("#5f6368", "HandMouse OFF (Ctrl+Alt+H)"),
         "on": ("#2e7d32", "HandMouse ON"),
         "setup": ("#6a1b9a", "HandMouse SETUP")}


class Overlay:
    def __init__(self, root, settings, screen_w):
        self.s, self.screen_w = settings, screen_w
        self.pill = tk.Toplevel(root)
        self.pill.overrideredirect(True)
        self.pill.attributes("-topmost", True)
        self.pill.attributes("-alpha", 0.9)
        self.label = tk.Label(self.pill, text="", fg="white", bg="#5f6368",
                              font=("Segoe UI", 10, "bold"), padx=10, pady=4)
        self.label.pack()
        make_click_through(self.pill)
        self._last = None

    @staticmethod
    def text_for(snap) -> tuple[str, str]:
        key = "setup" if snap["mode"] == "setup" else snap["state"]
        bg, text = STYLE[key]
        if key == "setup":
            return bg, text
        if not snap["calibrated"]:
            return bg, text + "  ·  run Fist setup (tray menu)"
        if not snap["present"]:
            return bg, text + "  ·  no hand"
        if snap["dragging"]:
            return bg, text + "  ·  ✊ DRAG"
        if snap["pressed"]:
            return bg, text + "  ·  ✊ CLICK"
        score, thr = snap["score"], snap["thresholds"]
        if score is None or not thr:
            return bg, text
        # 5-segment meter: full at the fist threshold
        filled = int(round(max(0.0, min(1.0, score / max(thr["close"], 1e-6))) * 5))
        text += "  ·  ✋ " + "▮" * filled + "▯" * (5 - filled)
        if snap["frozen"]:
            text += "  holding still"
        return bg, text

    def update(self, snap, hidden=False):
        if not self.s.overlay_status or hidden:
            if self._last is not None:
                self.pill.withdraw(); self._last = None
            return
        bg, text = self.text_for(snap)
        if (bg, text) != self._last:
            self.label.configure(text=text, bg=bg)
            self.pill.update_idletasks()
            self.pill.geometry(f"+{self.screen_w - self.pill.winfo_reqwidth() - 12}+8")
            self.pill.deiconify()
            self._last = (bg, text)
