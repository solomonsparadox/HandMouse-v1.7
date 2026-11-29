"""
"Tune from my use": proposes a new fist calibration from how your hand
actually behaved while you worked (see learning.py), and shows the expected
effect on that same data before you apply it.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..fist import CalibrationError
from .common import fit_window, grab_focus, px, style_tables


def _pct(v):
    return "–" if v is None else f"{v:.0%}"


class TuningWindow:
    def __init__(self, app):
        self.app = app
        eng = app.engine
        self.top = tk.Toplevel(app.root)
        self.top.title("HandMouse: tune from my use")
        self.top.attributes("-topmost", True)
        frm = ttk.Frame(self.top, padding=16); frm.pack(fill="both", expand=True)
        st = eng.bank.stats()
        ttk.Label(frm, font=("Segoe UI", 10), wraplength=px(frm, 580), justify="left", text=(
            f"Collected while you worked: {st['open_samples']} open-hand samples "
            f"(from {st['open_seen']} frames), {st['fists']} clicks, {st['near_misses']} near misses.\n"
            f"Your labels: {st['false_labelled']} wrong clicks (left out), "
            f"{st['missed_labelled']} missed fists (added).")).pack(anchor="w")
        self.proposal = None
        if eng.cal is None:
            ttk.Label(frm, text="Run Fist setup first.").pack(anchor="w", pady=10)
        else:
            try:
                self.proposal = eng.bank.tune(eng.cal, app.settings.sensitivity)
            except CalibrationError as exc:
                ttk.Label(frm, text=str(exc), wraplength=px(frm, 580), foreground="#b26a00").pack(anchor="w", pady=10)
        if self.proposal:
            p = self.proposal
            style_tables(self.top)
            tree = ttk.Treeview(frm, columns=("what", "now", "tuned"), show="headings", height=3)
            for c, w, t in (("what", 420, "On your real use"), ("now", 80, "Now"), ("tuned", 80, "Tuned")):
                tree.heading(c, text=t); tree.column(c, width=px(frm, w), anchor="w" if c == "what" else "e")
            b, a = p["before"], p["after"]
            for label, key in (("Open-hand frames that freeze the cursor", "open_frames_freezing"),
                               ("Open-hand frames counted as a fist (accidental clicks)", "open_frames_as_fist"),
                               ("Fists that would be missed", "fists_missed")):
                tree.insert("", "end", values=(label, _pct(b[key]), _pct(a[key])))
            tree.pack(fill="x", pady=12)
            for w in p["warnings"]:
                ttk.Label(frm, text="⚠ " + w, foreground="#b26a00", wraplength=px(frm, 580)).pack(anchor="w")
            ttk.Label(frm, foreground="#5f6368", wraplength=px(frm, 580), justify="left", text=(
                "These numbers are measured on the same data the tuning learned from, so they're "
                "optimistic. Watch the next session (or run summarize_session.py) for the real effect.")
            ).pack(anchor="w", pady=(6, 0))
        b = ttk.Frame(frm); b.pack(pady=(14, 0))
        if self.proposal:
            ttk.Button(b, text="Apply tuning", command=self.apply).pack(side="left", padx=4)
        ttk.Button(b, text="Close", command=self.close).pack(side="left", padx=4)
        fit_window(self.top, app.screen_w, app.screen_h)
        grab_focus(self.top)

    def _log(self, applied):
        p = self.proposal
        self.app.log_json("tuning", {"applied": applied, "before": p["before"], "after": p["after"],
                                     "stats": p["stats"], "proposed": p["proposed"].to_dict(),
                                     "current": self.app.engine.cal.to_dict()})

    def apply(self):
        self._log(True)
        self.app.save_calibration(self.proposal["proposed"], {"tuned_from_use": self.proposal["stats"]})
        self.top.destroy()

    def close(self):
        if self.proposal:
            self._log(False)
        self.top.destroy()
