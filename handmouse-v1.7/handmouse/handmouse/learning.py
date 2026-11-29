"""
Learning from use.

Setup records your hand for a few seconds, in a careful, deliberate state.
Real use is different: you get tired, your hand curls a little while
moving, you make quicker, sloppier fists. So while you work, HandMouse
quietly keeps a bank of what your hand actually does (numbers only):

  * OPEN samples: openness values from frames where the cursor was moving
    and no fist was forming. That's how your hand looks while it isn't clicking.
  * FIST episodes: the openness of every fist that produced a click.
  * NEAR MISSES: the hand started closing (cursor froze) but never reached
    the fist threshold. Possibly a fist the detector missed.

Your labels make it better:
  * Ctrl+Alt+F ("that click was wrong") marks the last fist episode FALSE;
    it's excluded from the fist data.
  * Ctrl+Alt+M ("I made a fist and nothing happened") promotes the last near
    miss to a real fist.

"Tune from my use" then recalibrates from this bank instead of the setup
recording, and shows the expected effect before you apply it. That's the
"well trained through my use" loop, and adding gestures later works the
same way: a detector, a calibration, and a bank of real use.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from .fist import CalibrationError, FistCalibration, calibrate

MAX_OPEN = 6000          # reservoir size: a representative sample of all open frames
MAX_EPISODES = 500
MIN_OPEN, MIN_FISTS = 300, 10


class UsageBank:
    def __init__(self):
        self.open: list[float] = []
        self.n_open_seen = 0
        self.episodes: list[dict] = []     # {"t", "r", "peak", "kind": "fist"|"near", "label": ""|"false"|"missed"}
        self._rng = random.Random(0)

    # ---------------------------------------------------------- collecting
    def add_open(self, r: float):
        """Reservoir sampling: keeps a uniform random sample of ALL open
        frames ever seen, in fixed memory, so old and new use count equally."""
        self.n_open_seen += 1
        if len(self.open) < MAX_OPEN:
            self.open.append(float(r))
        else:
            j = self._rng.randrange(self.n_open_seen)
            if j < MAX_OPEN:
                self.open[j] = float(r)

    def add_episode(self, t_wall: float, kind: str, r_values, peak: float):
        if len(r_values) == 0:
            return
        self.episodes.append({"t": t_wall, "kind": kind, "r": float(np.median(r_values)),
                              "peak": float(peak), "label": ""})
        self.episodes = self.episodes[-MAX_EPISODES:]

    def label_last(self, label: str) -> dict | None:
        """'false' -> last fist episode; 'missed' -> last near miss."""
        want = "fist" if label == "false" else "near"
        for ep in reversed(self.episodes):
            if ep["kind"] == want and not ep["label"]:
                ep["label"] = label
                return ep
        return None

    # ------------------------------------------------------------- tuning
    def fist_values(self) -> list[float]:
        return [e["r"] for e in self.episodes
                if (e["kind"] == "fist" and e["label"] != "false")
                or (e["kind"] == "near" and e["label"] == "missed")]

    def stats(self) -> dict:
        return {"open_samples": len(self.open), "open_seen": self.n_open_seen,
                "fists": sum(e["kind"] == "fist" for e in self.episodes),
                "false_labelled": sum(e["label"] == "false" for e in self.episodes),
                "near_misses": sum(e["kind"] == "near" for e in self.episodes),
                "missed_labelled": sum(e["label"] == "missed" for e in self.episodes)}

    def ready(self) -> tuple[bool, str]:
        n_f = len(self.fist_values())
        if len(self.open) < MIN_OPEN:
            return False, f"Need a bit more use: {len(self.open)}/{MIN_OPEN} open-hand samples."
        if n_f < MIN_FISTS:
            return False, f"Need a bit more use: {n_f}/{MIN_FISTS} clicks."
        return True, ""

    @staticmethod
    def risks(cal: FistCalibration, sensitivity, open_r, fist_r) -> dict:
        """Expected behaviour of a calibration on the banked data."""
        thr = cal.thresholds(sensitivity)
        s_open = np.array([cal.score(r) for r in open_r])
        s_fist = np.array([cal.score(r) for r in fist_r])
        return {"open_frames_freezing": float(np.mean(s_open >= thr["onset"])),
                "open_frames_as_fist": float(np.mean(s_open >= thr["close"])),
                "fists_missed": float(np.mean(s_fist < thr["close"])) if len(s_fist) else None}

    def tune(self, current: FistCalibration, sensitivity: float) -> dict:
        """Proposed calibration from real use + before/after on the same data."""
        ok, why = self.ready()
        if not ok:
            raise CalibrationError(why)
        open_r = np.array(self.open)
        fist_r = np.array(self.fist_values())
        # The open hand anchor stays from setup (a deliberately spread hand is
        # rare in use); relaxed and fist come from real use.
        new, warnings = calibrate(open_r, np.full(15, current.open_r), fist_r, source="tuned from use")
        return {"proposed": new, "warnings": warnings,
                "before": self.risks(current, sensitivity, open_r, fist_r),
                "after": self.risks(new, sensitivity, open_r, fist_r),
                "stats": self.stats()}

    # -------------------------------------------------------- persistence
    def save(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"open": [round(x, 4) for x in self.open],
                                          "n_open_seen": self.n_open_seen,
                                          "episodes": self.episodes}), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "UsageBank":
        b = cls()
        p = Path(path)
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                b.open, b.n_open_seen, b.episodes = d["open"], d["n_open_seen"], d["episodes"]
            except Exception as exc:
                print(f"[bank] could not read {p}: {exc}; starting empty")
        return b
