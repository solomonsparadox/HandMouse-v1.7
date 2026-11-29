"""
Hand view: a small always-on-top window you can keep open while you use
HandMouse. It shows what the program sees and what it's doing:

  * your hand as a skeleton (mirrored, like a mirror), coloured by state
  * the fist meter: past the yellow line the cursor holds still, past the
    green line it's a fist (button pressed)
  * one line saying what's happening right now, plus the camera frame rate

It never takes keyboard focus, so you can type in another app while it's
open. Drag it anywhere by its title bar; the position is remembered. Toggle it
from the tray menu or with Ctrl+Alt+V.

It draws the 21 landmark points only: no camera image is shown or stored.
"""
from __future__ import annotations

import tkinter as tk

from ..platform_win import make_no_activate
from .common import ACCENT, BG, FG, MUTED, draw_hand, draw_meter, px

STATES = {   # key: (text, colour)
    "off": ("OFF: Ctrl+Alt+H turns it on", MUTED),
    "uncalibrated": ("Run Fist setup first (tray menu)", "#b26a00"),
    "setup": ("Setup in progress", "#6a1b9a"),
    "no_hand": ("Hand out of view: cursor stopped", MUTED),
    "moving": ("Moving the cursor", ACCENT),
    "frozen": ("Hand closing: cursor held still", "#f9a825"),
    "pressed": ("FIST: button pressed", "#2e7d32"),
    "dragging": ("DRAGGING: open your hand to drop", "#2e7d32"),
}


def describe(snap: dict) -> str:
    """Which of STATES applies (kept separate so it can be tested)."""
    if snap.get("mode") not in (None, "normal"):
        return "setup"
    if not snap["calibrated"]:
        return "uncalibrated"
    if snap["state"] != "on":
        return "off"
    if not snap["present"]:
        return "no_hand"
    if snap["dragging"]:
        return "dragging"
    if snap["pressed"]:
        return "pressed"
    if snap["frozen"]:
        return "frozen"
    return "moving"


class HandView:
    SIZE = 230

    def __init__(self, app):
        self.app = app
        s = app.settings
        self.win = tk.Toplevel(app.root, bg=BG)
        self.win.title("HandMouse hand view")
        self.win.attributes("-topmost", True)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        size = px(self.win, self.SIZE)
        self.canvas = tk.Canvas(self.win, width=size, height=size, bg="#2b2c2f", highlightthickness=0)
        self.canvas.pack(padx=8, pady=(8, 4))
        self.meter_w, self.meter_h = size, px(self.win, 40)
        self.meter = tk.Canvas(self.win, width=self.meter_w, height=self.meter_h, bg=BG, highlightthickness=0)
        self.meter.pack(padx=8)
        self.status = tk.Label(self.win, text="", fg=FG, bg=BG, font=("Segoe UI", 10, "bold"),
                               wraplength=size, justify="center")
        self.status.pack(padx=8, pady=(2, 0))
        self.small = tk.Label(self.win, text="", fg=MUTED, bg=BG, font=("Segoe UI", 8))
        self.small.pack(pady=(0, 6))
        if s.hand_view_geometry:
            self.win.geometry(s.hand_view_geometry)
        else:   # bottom-right, above the taskbar
            self.win.update_idletasks()
            w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
            self.win.geometry(f"+{app.screen_w - w - 24}+{app.screen_h - h - px(self.win, 90)}")
        make_no_activate(self.win)
        self._last_key = None
        self._tick()

    def _tick(self):
        if not self.win.winfo_exists():
            return
        eng = self.app.engine
        snap = eng.snapshot()
        key = describe(snap)
        text, col = STATES[key]
        image = eng.latest.get("image") if snap["present"] else None
        draw_hand(self.canvas, image, int(self.canvas["width"]), color=col)
        draw_meter(self.meter, snap["score"] if snap["present"] else None, snap["thresholds"],
                   self.meter_w, self.meter_h)
        if key != self._last_key:
            self.status.configure(text=text, fg=col)
            self._last_key = key
        fps = getattr(self.app.tracker, "measured_fps", 0) or 0
        size = getattr(self.app.tracker, "actual_size", None)
        cam = f"camera {size[0]}×{size[1]}" if size else "camera"
        self.small.configure(text=(f"{cam} · {fps:.0f} fps  ·  Ctrl+Alt+V hides this" if fps
                                   else "Ctrl+Alt+V hides this"))
        self.win.after(50, self._tick)

    def remember_position(self):
        try:
            self.app.settings.hand_view_geometry = f"+{self.win.winfo_x()}+{self.win.winfo_y()}"
        except tk.TclError:
            pass

    def close(self):
        """Closing the window = 'don't show it' (also remembered)."""
        self.remember_position()
        self.app.settings.hand_view_visible = False
        self.app.apply_settings()
        self.win.destroy()
        self.app.hand_view = None
