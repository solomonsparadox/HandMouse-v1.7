"""Small helpers shared by the windows."""
from __future__ import annotations

import tkinter as tk

from ..features import FINGERS
from ..platform_win import force_foreground

BG, FG, MUTED, ACCENT = "#202124", "#e8eaed", "#9aa0a6", "#1E88E5"


def grab_focus(win):
    """Bring a window to the front with keyboard focus (tried a few times:
    on Windows the first attempt can happen before the window is shown)."""
    def attempt():
        try:
            if win.winfo_exists():
                win.lift(); force_foreground(win); win.focus_force()
        except tk.TclError:
            pass
    for ms in (50, 250, 700):
        win.after(ms, attempt)


def fit_window(win, screen_w, screen_h, center=True):
    """Size a window to its content (survives Windows display scaling)."""
    win.update_idletasks()
    w = min(win.winfo_reqwidth(), screen_w - 40)
    h = min(win.winfo_reqheight(), screen_h - 80)
    if center:
        win.geometry(f"{w}x{h}+{(screen_w - w) // 2}+{(screen_h - h) // 2}")


def draw_hand(canvas: tk.Canvas, image_pts, size: int, mirrored_view=True, color=ACCENT):
    """Draw the 21 landmarks as a skeleton, scaled to fit the canvas. Shown
    mirrored by default so it moves like a mirror (natural to watch)."""
    canvas.delete("hand")
    if image_pts is None:
        canvas.create_text(size / 2, size / 2, text="no hand visible", fill=MUTED,
                           font=("Segoe UI", 12), tag="hand")
        return
    pts = image_pts[:, :2].copy()
    if mirrored_view:
        pts[:, 0] = 1 - pts[:, 0]
    lo, hi = pts.min(0), pts.max(0)
    span = max(hi - lo) + 1e-6
    pts = (pts - (lo + hi) / 2) / span * size * 0.8 + size / 2
    for f in FINGERS:
        chain = [0, *f]
        for a, b in zip(chain, chain[1:]):
            canvas.create_line(*pts[a], *pts[b], fill=color, width=3, tag="hand")
    for x, y in pts:
        canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill="white", outline="", tag="hand")


# ---------------------------------------------------------------------------
# Windows display scaling
# ---------------------------------------------------------------------------
# With scaling at 125 % / 150 %, Tk enlarges FONTS automatically, but anything
# given in pixels (table row heights, column widths, text wrap widths, slider
# lengths) stays the same, so text gets squeezed and clipped. These helpers
# turn "pixels at 100 %" into pixels at your actual scaling.

def ui_scale(widget) -> float:
    """1.0 at 100 % display scaling, 1.5 at 150 %, ... (never below 1)."""
    try:
        return max(1.0, float(widget.tk.call("tk", "scaling")) / (96 / 72))
    except Exception:
        return 1.0


def px(widget, n: float) -> int:
    return int(round(n * ui_scale(widget)))


def style_tables(widget):
    """Make table rows tall enough for the (scaled) font."""
    from tkinter import font, ttk
    line = font.nametofont("TkDefaultFont").metrics("linespace")
    st = ttk.Style(widget)
    st.configure("Treeview", rowheight=line + px(widget, 8))
    st.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
    return line + px(widget, 8)


def draw_meter(c, score, thr, width: int, height: int):
    """Fist meter: how closed the hand is, against the two thresholds.
    Past the yellow line the cursor holds still; past the green line it's a fist."""
    import numpy as np
    c.delete("all")
    W, H = width, height
    lo, hi = -0.2, 1.3
    x = lambda v: (np.clip(v, lo, hi) - lo) / (hi - lo) * (W - 4) + 2
    c.create_rectangle(2, 10, W - 2, H - 14, outline=MUTED)
    if thr is None:
        return
    if score is not None:
        col = "#2e7d32" if score >= thr["close"] else ("#f9a825" if score >= thr["onset"] else ACCENT)
        c.create_rectangle(3, 11, x(score), H - 15, fill=col, outline="")
    for name, v, col in (("hold still", thr["onset"], "#f9a825"), ("fist", thr["close"], "#2e7d32")):
        c.create_line(x(v), 4, x(v), H - 10, fill=col, width=2)
        c.create_text(x(v), H - 2, text=name, fill=col, font=("Segoe UI", 8), anchor="s")
