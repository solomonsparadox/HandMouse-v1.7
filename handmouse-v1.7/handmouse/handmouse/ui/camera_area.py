"""
Camera area: choose the part of the camera picture where your hand works.

Why this matters from a distance
--------------------------------
MediaPipe first FINDS the hand in a heavily shrunk copy of the picture (a
couple of hundred pixels across), then follows it. From across a desk your
hand is a small part of a 1080p frame, and in that shrunk copy it can become
too small to find. Searching only the area where your hand actually works
makes it larger in the detector's view, so it's found from further away.
The rest of the program still uses full-frame coordinates.

This window shows a live, downscaled camera image so you can see what the
camera sees. It's kept in memory while the window is open and never saved.
While it's open, the whole frame is searched, so you can see your hand
anywhere; your chosen area takes effect when you save.

Drag a box around the space where your hand will move (with some margin),
then Save. "Whole frame" goes back to using everything.
"""
from __future__ import annotations

import tkinter as tk

import numpy as np

from ..features import FINGERS
from .common import ACCENT, BG, FG, MUTED, fit_window, grab_focus, px

FULL = [0.0, 0.0, 1.0, 1.0]


def hand_share(palm_px, zone, frame_size) -> float | None:
    """Hand size (wrist to middle knuckle) as a fraction of the camera area's
    height: what the detector effectively has to work with."""
    if not palm_px or not frame_size:
        return None
    zone_h = (zone[3] - zone[1]) * frame_size[1]
    return palm_px / zone_h if zone_h > 0 else None


class CameraAreaWindow:
    def __init__(self, app):
        self.app = app
        self.tracker = app.tracker
        self.zone = list(app.settings.camera_zone)        # camera coordinates (not mirrored)
        self._saved_zone = list(self.zone)
        self.tracker.preview_wanted = True
        self.tracker.set_zone(FULL)                       # see the hand anywhere while choosing
        self.win = tk.Toplevel(app.root, bg=BG)
        self.win.title("HandMouse: camera area")
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        self.W = px(self.win, 640)
        self.H = int(self.W * 9 / 16)
        tk.Label(self.win, bg=BG, fg=FG, font=("Segoe UI", 11), justify="left",
                 wraplength=self.W, text=(
                     "Drag a box around the space where your hand will move, with a little "
                     "margin. Only that part of the picture is searched for your hand, so it can "
                     "be found from further away. Shown mirrored, like a mirror.")).pack(
            padx=12, pady=(12, 6), anchor="w")
        self.c = tk.Canvas(self.win, width=self.W, height=self.H, bg="#111", highlightthickness=0,
                           cursor="crosshair")
        self.c.pack(padx=12)
        self.info = tk.Label(self.win, bg=BG, fg=MUTED, font=("Segoe UI", 10), justify="left",
                             wraplength=self.W)
        self.info.pack(padx=12, pady=6, anchor="w")
        b = tk.Frame(self.win, bg=BG); b.pack(pady=(0, 12))
        for text, cmd in (("Save", self.save), ("Whole frame", self.whole), ("Cancel", self.cancel)):
            tk.Button(b, text=text, command=cmd, width=12, font=("Segoe UI", 10)).pack(side="left", padx=5)
        self.c.bind("<ButtonPress-1>", self._press)
        self.c.bind("<B1-Motion>", self._drag)
        self.c.bind("<ButtonRelease-1>", self._drag)
        self._drag_from = None
        self._photo = None
        fit_window(self.win, app.screen_w, app.screen_h)
        grab_focus(self.win)
        self._tick()

    # ----- mirrored display <-> camera coordinates -------------------------
    def _to_canvas(self, x, y):
        return (1 - x) * self.W, y * self.H

    def _to_camera(self, cx, cy):
        return float(np.clip(1 - cx / self.W, 0, 1)), float(np.clip(cy / self.H, 0, 1))

    def _press(self, e):
        self._drag_from = self._to_camera(e.x, e.y)

    def _drag(self, e):
        if self._drag_from is None:
            return
        x1, y1 = self._to_camera(e.x, e.y)
        x0, y0 = self._drag_from
        self.zone = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]

    # ----- drawing ------------------------------------------------------------
    def _tick(self):
        if not self.win.winfo_exists():
            return
        c = self.c
        c.delete("all")
        img = self.tracker.preview
        if img is not None:
            from PIL import Image, ImageTk
            pic = Image.fromarray(img[:, ::-1]).resize((self.W, self.H))   # mirrored
            self._photo = ImageTk.PhotoImage(pic)
            c.create_image(0, 0, image=self._photo, anchor="nw")
        else:
            c.create_text(self.W / 2, self.H / 2, text="waiting for the camera…", fill=MUTED,
                          font=("Segoe UI", 12))
        # dim everything outside the chosen area
        x0, y0 = self._to_canvas(self.zone[2], self.zone[1])      # mirrored: right edge is on the left
        x1, y1 = self._to_canvas(self.zone[0], self.zone[3])
        for box in ((0, 0, self.W, y0), (0, y1, self.W, self.H), (0, y0, x0, y1), (x1, y0, self.W, y1)):
            c.create_rectangle(*box, fill="black", stipple="gray50", outline="")
        c.create_rectangle(x0, y0, x1, y1, outline=ACCENT, width=3)
        # the hand, as the tracker sees it
        snap = self.app.engine.latest
        pts = snap.get("image") if snap.get("present") else None
        if pts is not None:
            P = [self._to_canvas(x, y) for x, y in pts[:, :2]]
            for f in FINGERS:
                chain = [0, *f]
                for a, b in zip(chain, chain[1:]):
                    c.create_line(*P[a], *P[b], fill="#7CFC00", width=2)
        self._update_info(pts is not None)
        self.win.after(66, self._tick)

    def _update_info(self, hand_seen):
        t = self.tracker
        size = t.actual_size
        cam = (f"Camera: {size[0]}×{size[1]}" if size else "Camera: starting…")
        if t.measured_fps:
            cam += f" at {t.measured_fps:.0f} fps"
        if size and size[0] < 1900:
            cam += "  (not 1080p: the camera may not support it in this mode)"
        area = f"Area: {100 * (self.zone[2] - self.zone[0]):.0f}% × {100 * (self.zone[3] - self.zone[1]):.0f}% of the picture"
        hand = "Hand: not visible. Hold it up where you'll use it."
        if hand_seen:
            latest = self.app.engine.latest
            share = hand_share(latest.get("palm_px"), self.zone, latest.get("frame_size"))
            if share is not None:
                verdict = ("good" if share >= 0.10 else
                           "small: a tighter area around your hand will help" if share >= 0.05 else
                           "very small: choose a tighter area, or move the camera closer")
                hand = f"Hand size in this area: {100 * share:.0f}% of its height ({verdict})"
        self.info.configure(text=f"{cam}\n{area}\n{hand}")

    # ----- buttons ------------------------------------------------------------
    def whole(self):
        self.zone = list(FULL)

    def save(self):
        s = self.app.settings
        s.camera_zone = [round(v, 4) for v in self.zone]
        self._close(s.camera_zone)
        self.app.apply_settings()
        self.app.logger.event(self.app.engine.clock(), "camera_area", str(s.camera_zone))

    def cancel(self):
        self._close(self._saved_zone)

    def _close(self, zone):
        self.tracker.set_zone(zone)
        self.tracker.preview_wanted = False
        self.tracker.preview = None                       # drop the picture from memory
        self.win.destroy()
