"""
The engine (v1.5): open hand moves the cursor, a fist clicks or drags.

Every camera frame:

    hand landmarks ─┬─ palm base position ─ One Euro filter ─ relative move ─► cursor
                    └─ openness ─ fist score ─ FistState ─ Recognizer ─► press / drag / release

Mapping a fist to the mouse button
----------------------------------
Like a real button: the fist PRESSES (after stable_ms), opening the hand
RELEASES. A quick fist is therefore a click, and two quick fists are a
double click (Windows combines them). While the fist is held the cursor stays
frozen; once it has been held for hold_ms it follows the fist, which is a drag.
Freezing first prevents tiny accidental drags on every click.

Keeping the click on target
---------------------------
As soon as the hand STARTS closing (score above the onset threshold) the
cursor freezes, so the motion of closing your hand can't move it. If no fist
follows within abort_freeze_ms, it unfreezes.

No UI code here: tests drive it with synthetic hands and a fake mouse.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque

import numpy as np

from .features import openness
from .filters import OneEuro
from .fist import FistCalibration, FistState
from .learning import UsageBank
from .recognizer import Recognizer

OFF, ON = "off", "on"
NORMAL, SETUP = "normal", "setup"
FIST = "fist"
MOVING_SPEED = 0.5           # hand speed (hand-lengths/s) that counts as "moving the cursor"
DEFAULT_PALM_FRACTION = 0.1  # hand size as a fraction of frame width, if it can't be measured
ACCEL_REF = 10.0             # hand-lengths/s at which acceleration reaches 1x its setting


class Engine:
    def __init__(self, settings, output, logger, screen_w, screen_h,
                 calibration: FistCalibration | None = None, bank: UsageBank | None = None,
                 notify=None, clock=time.perf_counter, wall=time.time, desktop=None):
        self.s = settings
        self.out = output
        self.log = logger
        self.screen_w, self.screen_h = screen_w, screen_h
        # The cursor may go anywhere on the desktop: ALL monitors, as
        # (left, top, right, bottom) in pixels. A monitor left of or above the
        # main one has negative coordinates. Default: just the main screen.
        self.desktop = tuple(desktop) if desktop else (0, 0, screen_w, screen_h)
        self._palm_lengths: deque = deque(maxlen=15)   # recent hand sizes in the picture
        self.cal = calibration
        self.fist = FistState(calibration, settings.sensitivity) if calibration else None
        self.bank = bank or UsageBank()
        self.notify = notify or (lambda *a, **k: None)
        self.clock, self.wall = clock, wall
        self.lock = threading.RLock()

        self.state = OFF if settings.start_state == "off" else ON
        self.mode = NORMAL
        self.rec = Recognizer(settings.stable_ms, settings.release_ms, settings.hold_ms)
        self.history: deque = deque(maxlen=1800)
        self.latest = {"present": False, "score": None, "fist": False, "image": None, "r": None,
                       "palm_px": None, "frame_size": None}
        self._fx = OneEuro(settings.cursor_min_cutoff, settings.cursor_beta)
        self._fy = OneEuro(settings.cursor_min_cutoff, settings.cursor_beta)
        self._prev = None            # previous filtered palm position
        self._prev_t = None
        self._cursor = None          # float cursor position we control
        self._last_set = None        # where we last put the cursor (to notice a real mouse)
        self.pressed = False
        self.dragging = False
        self.frozen_since = None     # closing started at (perf time), cursor frozen
        self._ep_r: list[float] = [] # openness values during the current closing/fist
        self._ep_peak = 0.0
        self._ep_reached_fist = False
        self._last_click = None
        self._still_until = 0.0      # after a click the cursor stays put until this time
        self._rearm = False          # after an aborted closing, wait for the hand to open again

    # ================================================================ setup
    def apply_settings(self, s):
        with self.lock:
            self.s = s
            self.rec.configure(s.stable_ms, s.release_ms, s.hold_ms)
            if self.fist:
                self.fist.set_sensitivity(s.sensitivity)
            for f in (self._fx, self._fy):
                f.min_cutoff, f.beta = s.cursor_min_cutoff, s.cursor_beta

    def set_calibration(self, cal: FistCalibration):
        with self.lock:
            self._release("recalibrated")
            self.cal = cal
            self.fist = FistState(cal, self.s.sensitivity)
            self.rec.reset()
            self.log.event(self.clock(), "calibration", cal.source)
            self.notify("status")

    def begin_setup(self, what):
        with self.lock:
            self._release("setup")
            self.mode = SETUP
            self.log.event(self.clock(), "setup_start", what)
            self.notify("status")

    def end_setup(self, what):
        with self.lock:
            self.mode = NORMAL
            self.rec.reset()
            self._prev = None
            self.log.event(self.clock(), "setup_end", what)
            self.notify("status")

    def samples_between(self, t0, t1):
        with self.lock:
            return [s for s in self.history if t0 <= s.t <= t1]

    def snapshot(self) -> dict:
        with self.lock:
            thr = self.fist.thr if self.fist else None
            return {"state": self.state, "mode": self.mode, "present": self.latest["present"],
                    "score": self.latest["score"], "fist": self.latest["fist"],
                    "pressed": self.pressed, "dragging": self.dragging,
                    "frozen": self.frozen_since is not None, "calibrated": self.cal is not None,
                    "thresholds": thr}

    # ================================================================ state
    def on_hotkey_toggle(self):
        with self.lock:
            new = ON if self.state == OFF else OFF
            if new == OFF:
                self._release("turned off")
            self.state = new
            self.rec.reset()
            self._prev = None
            self.log.event(self.clock(), "state", f"{new} (hotkey)")
            self.notify("status")

    def on_label(self, label):
        """'false_click' or 'missed_fist' (hotkeys): logged, and fed to the usage bank."""
        with self.lock:
            ep = self.bank.label_last("false" if label == "false_click" else "missed")
            ref_t = ""
            if label == "false_click" and self._last_click:
                ref_t = self.log.rel(self._last_click)
            self.log.row("labels", t=self.log.rel(self.clock()), label=label, ref_t=ref_t,
                         ref_kind=ep["kind"] if ep else "")

    # ========================================================== per sample
    def on_sample(self, smp):
        with self.lock:
            t = smp.t
            r = score = None
            if smp.present and smp.world is not None:
                r = openness(smp.world)
                if self.cal:
                    score = self.cal.score(r)
            smp.extra["openness"], smp.extra["score"] = r, score
            self.history.append(smp)

            is_fist, closing = (self.fist.update(score) if self.fist else (False, False))
            self.latest = {"present": smp.present, "score": score, "fist": is_fist,
                           "image": smp.image, "r": r, "palm_px": smp.palm_length_px,
                           "frame_size": smp.frame_size}
            active = self.state == ON and self.mode == NORMAL and self.cal is not None

            if active:
                self._track_closing(t, r, score, closing, is_fist)
                for ev in self.rec.update(t, FIST if is_fist else None, 1.0):
                    self._on_fist_event(ev)
                self._move_cursor(smp, t)
            else:
                self._prev = None
                self._fx.reset(); self._fy.reset()   # same reason: no glide when switched on

            cur = self.out.position()
            palm = smp.palm_xy
            self.log.row("hand_samples", t=self.log.rel(t), hand=int(smp.present),
                         openness=None if r is None else round(r, 4),
                         fist_score=None if score is None else round(score, 3),
                         fist=int(is_fist), frozen=int(self.frozen_since is not None),
                         palm_x=None if palm is None else round(float(palm[0]), 4),
                         palm_y=None if palm is None else round(float(palm[1]), 4),
                         cursor_x=cur[0], cursor_y=cur[1], state=self.state,
                         phase="drag" if self.dragging else ("pressed" if self.pressed else ""))

    # ------------------------------------------------- closing / near misses
    def _track_closing(self, t, r, score, closing, is_fist):
        if self._rearm:
            # A half-closed hand that timed out doesn't freeze the cursor again
            # until it has opened (or becomes a real fist).
            if not closing or is_fist:
                self._rearm = False
            else:
                return
        if closing and score is not None:
            if self.frozen_since is None:
                self.frozen_since = t
                self._ep_r, self._ep_peak, self._ep_reached_fist = [], 0.0, False
            self._ep_r.append(r)
            self._ep_peak = max(self._ep_peak, score)
            self._ep_reached_fist |= is_fist
            if (not is_fist and not self.pressed and not self._ep_reached_fist
                    and (t - self.frozen_since) * 1000 > self.s.abort_freeze_ms):
                self._end_closing(t, aborted=True)    # started closing but no fist: unfreeze
                self._rearm = True
        elif self.frozen_since is not None and not self.pressed:
            self._end_closing(t, aborted=False)

    def _end_closing(self, t, aborted):
        dur = (t - self.frozen_since) * 1000
        if not self._ep_reached_fist and dur >= self.s.stable_ms:
            # The hand closed part-way, long enough to be deliberate, but never
            # reached the fist threshold: a possible missed click.
            self.bank.add_episode(self.wall(), "near", self._ep_r, self._ep_peak)
            self.log.row("gestures", t_start=self.log.rel(self.frozen_since), t=self.log.rel(t),
                         kind="near_miss", duration_ms=round(dur), peak_score=round(self._ep_peak, 3),
                         outcome="aborted" if aborted else "opened", state=self.state)
        self.frozen_since = None
        self._prev = None            # resume movement from wherever the hand is now

    # ------------------------------------------------------- fist -> button
    def _on_fist_event(self, ev):
        t = ev["t"]
        if ev["type"] == "start":
            self.out.press("left")
            self.pressed = True
            self._log_action(t, "press")
            self.notify("status")
        elif ev["type"] == "hold":
            self.dragging = True           # cursor follows the fist from now on
            self._prev = None
            self._log_action(t, "drag_start")
            self.notify("status")
        elif ev["type"] == "end":
            kind = "hold" if ev["held"] else "tap"
            self._release("hand opened", t)
            if kind == "tap":
                self._still_until = t + self.s.post_click_still_ms / 1000
            if self._ep_r:
                self.bank.add_episode(self.wall(), "fist", self._ep_r, self._ep_peak)
            self._last_click = t
            self.log.row("gestures", t_start=self.log.rel(ev["t_start"]), t=self.log.rel(t),
                         kind=kind, duration_ms=ev["duration_ms"], peak_score=round(self._ep_peak, 3),
                         outcome="click" if kind == "tap" else "drag", state=self.state)
            self.frozen_since = None
            self._prev = None

    def _release(self, why, t=None):
        if self.pressed:
            self.out.release("left")
            self.pressed = False
            self._log_action(t if t is not None else self.clock(), "release", why)
        self.dragging = False
        self.frozen_since = None
        self.notify("status")

    def _log_action(self, t, action, detail=""):
        x, y = self.out.position()
        self.log.row("actions", t=self.log.rel(t), action=action, x=x, y=y, state=self.state,
                     detail=detail)

    # ------------------------------------------------------------ cursor
    def _move_cursor(self, smp, t):
        palm = smp.palm_xy
        if palm is None:
            # Hand gone: like lifting a mouse. Forget the smoothing filter's
            # memory too, otherwise its output would glide from the old hand
            # position to the new one when the hand comes back, and that
            # glide would move the cursor (caught by a test in v1.5).
            self._prev = None
            self._fx.reset(); self._fy.reset()
            self._palm_lengths.clear()        # it may come back at a different distance
            return
        x = self._fx(t, float(palm[0])); y = self._fy(t, float(palm[1]))
        size = smp.palm_length_px
        if size and size > 3:
            self._palm_lengths.append(size)       # median of recent frames: steady hand size
        # Frozen while the hand is closing or the button is down (but not
        # while dragging), and briefly after a click, so reopening the hand
        # can't nudge the cursor and a double click lands on the same spot.
        frozen = (not self.dragging and (self.frozen_since is not None or self.pressed)) \
            or t < self._still_until
        if self._prev is None or frozen:
            self._prev, self._prev_t = (x, y), t
            return
        fw, fh = smp.frame_size or (1920, 1080)
        dx, dy = (x - self._prev[0]) * fw, (y - self._prev[1]) * fh      # camera pixels
        dt = max(t - self._prev_t, 1e-3)
        self._prev, self._prev_t = (x, y), t
        if not self.s.camera_mirrored:
            dx = -dx                              # unmirrored camera: your right is the image's left
        # Measure the movement in HAND-LENGTHS: the same arm movement then gives
        # the same cursor movement whether you sit close to the camera or far
        # away (where your hand, and every movement, looks smaller).
        hand = float(np.median(self._palm_lengths)) if self._palm_lengths else DEFAULT_PALM_FRACTION * fw
        dx, dy = dx / hand, dy / hand
        speed = math.hypot(dx, dy) / dt           # hand-lengths per second
        # Pointer acceleration: slow movements are precise, fast ones cover distance.
        gain = self.s.cursor_speed * (1 + self.s.cursor_accel * min(speed / ACCEL_REF, 2.0))
        cur = self.out.position()
        if self._cursor is None or (self._last_set and math.dist(cur, self._last_set) > 3):
            self._cursor = [float(cur[0]), float(cur[1])]    # the real mouse moved: start from there
        left, top, right, bottom = self.desktop
        self._cursor[0] = float(np.clip(self._cursor[0] + dx * gain, left, right - 1))
        self._cursor[1] = float(np.clip(self._cursor[1] + dy * gain, top, bottom - 1))
        target = (round(self._cursor[0]), round(self._cursor[1]))
        if target != cur:
            self.out.move(*target)
        self._last_set = target
        # Usage bank: an open hand that's moving the cursor is the best
        # example of "not a fist" there is.
        if not self.pressed and speed > MOVING_SPEED and smp.extra.get("openness") is not None:
            self.bank.add_open(smp.extra["openness"])
