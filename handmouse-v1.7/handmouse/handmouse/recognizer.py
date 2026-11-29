"""
From per-frame labels to gestures: START, HOLD and END events.

Something labels every frame (in v1.5: "fist" or nothing). Raw frame labels
are messy: a shape can flicker for a frame or two while your hand moves.
Rules (written generally, so future gestures can reuse them):

  * A symbol becomes ACTIVE only after it has been the label for stable_ms.
  * While active, short flickers of other labels are ignored.
  * The gesture ENDS when REST/none has lasted release_ms, or a different
    symbol has been stable for stable_ms (you went straight to another shape).
  * If the symbol stays active for hold_ms, a HOLD event fires right then
    (immediate feedback); at the end it's reported as a hold. Otherwise the
    end is reported as a TAP.

Events (dicts):
  {"type": "start", "symbol", "t"}            symbol became active
  {"type": "hold",  "symbol", "t"}            reached hold_ms (still held)
  {"type": "end",   "symbol", "t_start", "t", "duration_ms", "held", "mean_prob"}
"""
from __future__ import annotations

QUIET = {None, "rest", "none"}     # labels meaning "no gesture"


class Recognizer:
    def __init__(self, stable_ms=150, release_ms=120, hold_ms=600):
        self.configure(stable_ms, release_ms, hold_ms)
        self.reset()

    def configure(self, stable_ms, release_ms, hold_ms):
        self.stable = stable_ms / 1000.0
        self.release = release_ms / 1000.0
        self.hold = hold_ms / 1000.0

    def reset(self):
        self.cand = None          # label of the current run of identical frames
        self.cand_since = 0.0
        self.active = None        # active symbol, or None
        self.start = 0.0
        self.held = False
        self._probs: list[float] = []

    @property
    def hold_progress(self) -> float:
        """0..1 progress towards HOLD for the active symbol (for the overlay)."""
        if self.active is None or self.held:
            return 1.0 if self.held else 0.0
        return 0.0 if self._last_t is None else min(1.0, (self._last_t - self.start) / self.hold)

    _last_t = None

    def update(self, t: float, label: str | None, prob: float = 1.0) -> list[dict]:
        self._last_t = t
        ev: list[dict] = []
        lab = None if label in QUIET else label
        if lab != self.cand:
            self.cand, self.cand_since = lab, t
        run = t - self.cand_since

        if self.active is None:
            if self.cand is not None and run >= self.stable:
                self._activate(self.cand, self.cand_since, ev)
            return ev

        if self.cand == self.active:
            self._probs.append(prob)
            if not self.held and t - self.start >= self.hold:
                self.held = True
                ev.append({"type": "hold", "symbol": self.active, "t": t})
            return ev

        # Something else is showing. Is it a real change or just a flicker?
        needed = self.release if self.cand is None else self.stable
        if run >= needed:
            ev.append(self._end(self.cand_since))
            if self.cand is not None:            # went straight into another shape
                self._activate(self.cand, self.cand_since, ev)
        return ev

    def _activate(self, sym, since, ev):
        self.active, self.start, self.held, self._probs = sym, since, False, []
        ev.append({"type": "start", "symbol": sym, "t": since})

    def _end(self, t_end) -> dict:
        e = {"type": "end", "symbol": self.active, "t_start": self.start, "t": t_end,
             "duration_ms": round((t_end - self.start) * 1000), "held": self.held,
             "mean_prob": round(sum(self._probs) / len(self._probs), 3) if self._probs else None}
        self.active, self.held, self._probs = None, False, []
        return e

    def force_end(self, t) -> list[dict]:
        """End any active gesture now (pause, hand lost for a long time, quit)."""
        return [self._end(t)] if self.active is not None else []
