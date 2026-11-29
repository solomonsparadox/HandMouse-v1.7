"""
Fist detection: personal calibration and the per-frame fist state.

Score
-----
`openness` (features.py) is ~2 for an open hand and ~1 for a fist, but the
exact numbers differ per person and camera. Calibration records your relaxed
hand (as it is while you move the cursor), your open hand and your fist, and
maps openness to a FIST SCORE: 0 = your open hand, 1 = your fist.

Three thresholds on the score, placed between your most-closed relaxed hand
and your least-closed fist (like the eyelid thresholds in GazeMouse):

    onset    the hand has started closing: freeze the cursor, so the click
             lands where you were pointing when you began to close
    close    it's a fist (with hysteresis: it stays a fist until...)
    release  the score drops back below this

Sensitivity (0..1) slides `close` between those two levels: higher means a
looser fist counts.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


class CalibrationError(ValueError):
    pass


@dataclass
class FistCalibration:
    open_r: float          # openness of your open hand (median)
    fist_r: float          # openness of your fist (median)
    relaxed_max: float     # fist score of your most-closed relaxed hand (97th percentile)
    fist_min: float        # fist score of your least-closed fist (5th percentile)
    source: str = "setup"  # "setup" or "tuned from use"

    def score(self, r: float) -> float:
        return float((self.open_r - r) / max(self.open_r - self.fist_r, 1e-6))

    @property
    def margin(self) -> float:
        """Gap between relaxed and fist, in score units. Below ~0.15 = unreliable."""
        return self.fist_min - self.relaxed_max

    def thresholds(self, sensitivity: float = 0.5) -> dict:
        sens = float(np.clip(sensitivity, 0.05, 0.95))
        lo, hi = self.relaxed_max, self.fist_min
        close = hi - sens * (hi - lo)
        return {"close": close,
                "release": lo + 0.5 * (close - lo),
                "onset": lo + 0.25 * (close - lo)}

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**d)


def calibrate(relaxed: np.ndarray, open_hand: np.ndarray, fist: np.ndarray,
              source: str = "setup") -> tuple[FistCalibration, list[str]]:
    """Arrays of openness values recorded during setup (or collected in use)."""
    relaxed, open_hand, fist = (np.asarray(a, float) for a in (relaxed, open_hand, fist))
    for name, a in (("relaxed", relaxed), ("open", open_hand), ("fist", fist)):
        if len(a) < 15:
            raise CalibrationError(f"Too few samples for '{name}' ({len(a)}). Is your hand in view?")
    open_r = float(np.median(open_hand))
    fist_r = float(np.median(fist))
    if open_r - fist_r < 0.2:
        raise CalibrationError("Your fist and open hand look almost the same to the camera. "
                               "Close the fist fully and spread the open hand, facing the camera.")
    tmp = FistCalibration(open_r, fist_r, 0.0, 1.0, source)
    not_fist = np.concatenate([relaxed, open_hand])
    relaxed_max = float(np.percentile([tmp.score(r) for r in not_fist], 97))
    fist_min = float(np.percentile([tmp.score(r) for r in fist], 5))
    cal = FistCalibration(open_r, fist_r, relaxed_max, fist_min, source)
    warnings = []
    if cal.margin < 0.05:
        raise CalibrationError(
            f"Your relaxed hand sometimes closes as far as your fist (gap {cal.margin:.2f}). "
            "Make the fist tighter, or keep the relaxed hand looser.")
    if cal.margin < 0.15:
        warnings.append(f"The gap between your relaxed hand and your fist is small ({cal.margin:.2f}); "
                        "expect some missed or accidental clicks. A firmer fist helps.")
    return cal, warnings


class FistState:
    """Per-frame state with hysteresis: is it a fist, has closing begun?"""

    def __init__(self, cal: FistCalibration, sensitivity: float = 0.5):
        self.cal = cal
        self.set_sensitivity(sensitivity)
        self.fist = False

    def set_sensitivity(self, sensitivity):
        self.thr = self.cal.thresholds(sensitivity)

    def update(self, score: float | None) -> tuple[bool, bool]:
        """Returns (is_fist, closing_started)."""
        if score is None:
            self.fist = False
            return False, False
        if not self.fist and score >= self.thr["close"]:
            self.fist = True
        elif self.fist and score < self.thr["release"]:
            self.fist = False
        return self.fist, self.fist or score >= self.thr["onset"]
