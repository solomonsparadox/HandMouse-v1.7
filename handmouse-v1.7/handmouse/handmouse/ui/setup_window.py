"""
Fist setup: records your relaxed hand, open hand and fist, then shows a live
meter so you can try the result before saving.

Protocol notes (experiment design):
  * Each step waits for you (Space or the Ready button), then counts down,
    then records. Nothing is recorded while you're still getting into position.
  * The RELAXED step is the important one: move your hand around the way you
    will when moving the cursor, fingers loose. That's what must NOT count as
    a fist, so it has to be represented the way it really occurs.
  * The fist is recorded twice, with a relaxed break between, so the
    calibration sees two separate fists rather than one long one.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import numpy as np

from ..fist import CalibrationError, calibrate
from .common import draw_meter, ACCENT, BG, FG, MUTED, draw_hand, fit_window, grab_focus, px

STEPS = [
    ("relaxed", "Relaxed hand, moving",
     "Hold your hand up as you will when moving the cursor, fingers loose and natural. "
     "Move it around slowly: left, right, up, down.", 1.4),
    ("open", "Open hand",
     "Fingers straight and spread, palm towards the camera. Keep it still.", 1.0),
    ("fist", "Fist",
     "Close your hand into a firm fist, the way you'd like to click. Hold it.", 0.8),
    ("relaxed2", "Relax",
     "Open your hand again, loosely.", 0.6),
    ("fist2", "Fist again",
     "Close it into a fist once more and hold it.", 0.8),
]


class FistSetupWindow:
    def __init__(self, app):
        self.app = app
        s = app.settings
        self.win = tk.Toplevel(app.root, bg=BG)
        self.win.title("HandMouse: fist setup")
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        self.win.bind("<Escape>", lambda e: self.cancel())
        self.win.bind("<space>", lambda e: self._ready())

        left = tk.Frame(self.win, bg=BG); left.pack(side="left", padx=28, pady=20, fill="both")
        right = tk.Frame(self.win, bg=BG); right.pack(side="right", padx=20, pady=20)
        self.title = tk.Label(left, text="", fg=FG, bg=BG, font=("Segoe UI", 26, "bold"))
        self.title.pack(anchor="w")
        self.body = tk.Label(left, text="", fg=FG, bg=BG, font=("Segoe UI", 12),
                             wraplength=px(left, 440), justify="left")
        self.body.pack(anchor="w", pady=(6, 10))
        self.instr = tk.Label(left, text="", fg=ACCENT, bg=BG, font=("Segoe UI", 14, "bold"))
        self.instr.pack(anchor="w")
        self.bar = ttk.Progressbar(left, length=px(left, 440), maximum=1.0)
        self.bar.pack(anchor="w", pady=10)
        self.meter = tk.Canvas(left, width=px(left, 440), height=px(left, 46), bg=BG, highlightthickness=0)
        self.meter.pack(anchor="w")
        self.buttons = tk.Frame(left, bg=BG); self.buttons.pack(anchor="w", pady=(14, 0))
        size = px(right, 300)
        self.canvas = tk.Canvas(right, width=size, height=size, bg="#2b2c2f", highlightthickness=0)
        self.canvas.pack()
        self._size = size
        tk.Label(right, text="live view (mirrored)", fg=MUTED, bg=BG, font=("Segoe UI", 9)).pack()
        self.live = tk.Label(right, text="", fg=MUTED, bg=BG, font=("Segoe UI", 10))
        self.live.pack()

        self.rec = {}
        self.cal = None
        self.waiting = False
        self._preview()
        self.intro()
        fit_window(self.win, app.screen_w, app.screen_h)
        grab_focus(self.win)

    # ------------------------------------------------------------- helpers
    def _buttons(self, *specs):
        for b in self.buttons.winfo_children():
            b.destroy()
        for text, cmd in specs:
            tk.Button(self.buttons, text=text, command=cmd, font=("Segoe UI", 11), width=14
                      ).pack(side="left", padx=(0, 8))

    def _preview(self):
        if not self.win.winfo_exists():
            return
        lt = self.app.engine.latest
        draw_hand(self.canvas, lt["image"] if lt["present"] else None, self._size)
        r = lt.get("r")
        self.live.configure(text="no hand visible" if r is None else f"openness {r:.2f}")
        if self.cal is not None:
            self._draw_meter(None if r is None else self.cal.score(r))
        self.win.after(50, self._preview)

    def _draw_meter(self, score):
        """Live fist meter: your score against the thresholds."""
        draw_meter(self.meter, score, self.cal.thresholds(self.app.settings.sensitivity),
                   int(self.meter["width"]), int(self.meter["height"]))

    # ---------------------------------------------------------------- flow
    def intro(self):
        self.title.configure(text="Fist setup")
        self.body.configure(text=(
            "This teaches HandMouse what YOUR relaxed hand and YOUR fist look like, so it can tell "
            "them apart. Five short steps, each starting when you're ready.\n\n"
            "Use the hand you'll control the mouse with, about where you'll hold it while working. "
            "Check that the live view shows your hand."))
        self.instr.configure(text="")
        self._buttons(("Start", self.start), ("Cancel", self.cancel))

    def start(self):
        self.app.engine.begin_setup("fist setup")
        self.rec, self.cal, self.i = {}, None, 0
        self.meter.delete("all")
        self._buttons(("Cancel", self.cancel))
        self._prompt()

    def _prompt(self):
        if self.i >= len(STEPS):
            return self._finish()
        key, title, body, _ = STEPS[self.i]
        self.title.configure(text=f"{self.i + 1}/{len(STEPS)}  {title}")
        self.body.configure(text=body)
        self.instr.configure(text="Press SPACE (or Ready) when you're in position")
        self.bar.configure(value=0)
        self.waiting = True
        self._buttons(("Ready", self._ready), ("Cancel", self.cancel))

    def _ready(self):
        if not self.waiting:
            return
        self.waiting = False
        self._buttons(("Cancel", self.cancel))
        self._countdown(int(round(self.app.settings.setup_countdown_s)))

    def _countdown(self, n):
        if not self.win.winfo_exists():
            return
        if n > 0:
            self.instr.configure(text=f"Starting in {n}…")
            self.win.after(1000, self._countdown, n - 1)
        else:
            self._record()

    def _record(self):
        key, _, _, factor = STEPS[self.i]
        eng = self.app.engine
        dur = self.app.settings.setup_record_s * factor
        t0 = eng.clock()
        self.instr.configure(text="Recording…")

        def tick():
            if not self.win.winfo_exists():
                return
            frac = (eng.clock() - t0) / dur
            self.bar.configure(value=min(1.0, frac))
            if frac < 1.0:
                self.win.after(50, tick); return
            vals = [s.extra.get("openness") for s in eng.samples_between(t0 + 0.2, eng.clock())]
            vals = [v for v in vals if v is not None]
            if len(vals) < 15:
                self.instr.configure(text="Your hand wasn't visible enough. Let's repeat this step.")
                self.win.after(1500, self._prompt)
                return
            self.rec[key] = vals
            self.i += 1
            self._prompt()
        tick()

    def _finish(self):
        self.app.engine.end_setup("fist setup")
        r = self.rec
        relaxed = r["relaxed"] + r["relaxed2"]
        try:
            self.cal, warnings = calibrate(relaxed, r["open"], r["fist"] + r["fist2"])
        except CalibrationError as exc:
            self.title.configure(text="Setup didn't work")
            self.body.configure(text=str(exc))
            self.instr.configure(text="")
            self._buttons(("Try again", self.start), ("Cancel", self.cancel))
            return
        self.title.configure(text="Try it")
        txt = ("Make fists and relax: the bar shows how closed your hand is. Past the yellow "
               "line the cursor holds still; past the green line it's a click.\n\n"
               f"Gap between your relaxed hand and your fist: {self.cal.margin:.2f} "
               f"({'good' if self.cal.margin >= 0.15 else 'small'})")
        if warnings:
            txt += "\n\n⚠ " + "\n⚠ ".join(warnings)
        self.body.configure(text=txt)
        self.instr.configure(text="")
        self.bar.configure(value=1.0)
        self._buttons(("Save", self.save), ("Redo", self.start), ("Cancel", self.cancel))
        fit_window(self.win, self.app.screen_w, self.app.screen_h)

    def save(self):
        self.app.save_calibration(self.cal, {"recordings": self.rec})
        self.win.destroy()

    def cancel(self):
        if self.app.engine.mode == "setup":
            self.app.engine.end_setup("fist setup (cancelled)")
        self.win.destroy()
