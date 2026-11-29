"""Settings window: sliders and checkboxes bound to the Settings dataclass."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .common import fit_window, grab_focus, px

SLIDERS = [
    ("Fist", None, None, None, None),
    ("sensitivity", "Fist sensitivity (higher = looser fist counts)", 0.1, 0.9, 0.05),
    ("stable_ms", "Fist must last (ms) before it presses", 40, 300, 10),
    ("release_ms", "Open hand needed to release (ms)", 40, 300, 10),
    ("hold_ms", "Hold fist this long to drag (ms)", 250, 1200, 10),
    ("Cursor", None, None, None, None),
    ("cursor_speed", "Cursor speed (pixels per hand-length moved)", 100, 1200, 10),
    ("cursor_accel", "Acceleration for fast moves", 0.0, 4.0, 0.1),
    ("cursor_min_cutoff", "Smoothing when still (lower = smoother)", 0.2, 3.0, 0.1),
    ("cursor_beta", "Responsiveness when moving fast", 0.0, 0.2, 0.005),
    ("post_click_still_ms", "Cursor stays put after a click (ms)", 0, 600, 10),
]
CHECKS = [
    ("camera_mirrored", "My camera shows a mirror image (cursor moves the wrong way left/right)"),
    ("overlay_status", "Show status label"),
]


class SettingsWindow:
    def __init__(self, app):
        self.app = app
        s = app.settings
        self.top = tk.Toplevel(app.root)
        self.top.title("HandMouse settings")
        self.top.attributes("-topmost", True)
        frm = ttk.Frame(self.top, padding=14); frm.pack(fill="both", expand=True)
        self.vars, row = {}, 0
        for field, label, lo, hi, step in SLIDERS:
            if label is None:
                ttk.Label(frm, text=field, font=("Segoe UI", 11, "bold")).grid(
                    row=row, column=0, sticky="w", pady=(10, 2)); row += 1
                continue
            is_int = isinstance(getattr(s, field), int)
            var = tk.IntVar(value=getattr(s, field)) if is_int else tk.DoubleVar(value=getattr(s, field))
            self.vars[field] = var
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w")
            val = ttk.Label(frm, width=7); val.grid(row=row, column=2)

            def on_move(v, var=var, val=val, step=step, is_int=is_int):
                x = round(float(v) / step) * step
                var.set(int(round(x)) if is_int else round(x, 3))
                val.configure(text=str(var.get()))
            sc = ttk.Scale(frm, from_=lo, to=hi, length=px(frm, 240), command=on_move)
            sc.set(getattr(s, field)); on_move(getattr(s, field))
            sc.grid(row=row, column=1, padx=8); row += 1
        ttk.Label(frm, text="Options", font=("Segoe UI", 11, "bold")).grid(
            row=row, column=0, sticky="w", pady=(10, 2)); row += 1
        for field, label in CHECKS:
            var = tk.BooleanVar(value=getattr(s, field)); self.vars[field] = var
            ttk.Checkbutton(frm, text=label, variable=var).grid(row=row, column=0, columnspan=3,
                                                               sticky="w"); row += 1
        b = ttk.Frame(frm); b.grid(row=row, column=0, columnspan=3, pady=(14, 0))
        ttk.Button(b, text="Save", command=self.save).pack(side="left", padx=6)
        ttk.Button(b, text="Close", command=self.top.destroy).pack(side="left", padx=6)
        fit_window(self.top, app.screen_w, app.screen_h)
        grab_focus(self.top)

    def save(self):
        for field, var in self.vars.items():
            setattr(self.app.settings, field, type(getattr(self.app.settings, field))(var.get()))
        self.app.apply_settings()
        self.top.destroy()
