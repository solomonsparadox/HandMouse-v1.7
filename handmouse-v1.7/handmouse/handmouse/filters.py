"""
One Euro filter (Casiez, Roussel & Vogel, CHI 2012), the standard choice
for smoothing a pointer driven by a noisy tracker.

The dilemma: heavy smoothing kills jitter but adds lag; light smoothing is
responsive but jittery. The One Euro filter adapts: when the hand is nearly
still it smooths hard (jitter is what you'd notice), and when the hand moves
fast it smooths little (lag is what you'd notice). Two knobs:
  min_cutoff  smoothing at rest (lower = smoother, laggier)
  beta        how quickly smoothing relaxes with speed (higher = snappier)
"""
from __future__ import annotations

import math


class _LowPass:
    def __init__(self):
        self.y = None

    def __call__(self, x, alpha):
        self.y = x if self.y is None else alpha * x + (1 - alpha) * self.y
        return self.y


class OneEuro:
    def __init__(self, min_cutoff=1.0, beta=0.02, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.reset()

    def reset(self):
        self._x, self._dx, self._t = _LowPass(), _LowPass(), None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, t, x):
        if self._t is None:
            self._t = t
            self._dx(0.0, 1.0)
            return self._x(x, 1.0)
        dt = max(t - self._t, 1e-3)
        self._t = t
        dx = (x - self._x.y) / dt
        edx = self._dx(dx, self._alpha(self.d_cutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        return self._x(x, self._alpha(cutoff, dt))
