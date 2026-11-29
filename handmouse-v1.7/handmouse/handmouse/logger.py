"""
Session logging: one folder per run, CSV for streams, JSON for one-off results.

data/sessions/2026-11-28_14-03-12/
    session.json        version, settings, calibration, screen size, start time
    hand_samples.csv    every camera frame: openness, fist score, fist?, cursor frozen?,
                        palm position, cursor position, state
    gestures.csv        every fist (tap = click, hold = drag) and every near miss
    actions.csv         every press / drag start / release, with cursor position
    labels.csv          your hotkey labels: wrong click / missed fist
    events.csv          on/off, setup, calibration and tuning changes
    fist_setup_*.json   setup recordings and the calibration made from them
    tuning_*.json       "Tune from my use" proposals and whether you applied them

Time column `t` = seconds since the session started (monotonic clock), so
rows from different files line up exactly. (Same layout as GazeMouse, so the
two projects can be compared with the same analysis habits.) Wall-clock start is in session.json.
No images are ever written.
"""
from __future__ import annotations

import csv
import json
import threading
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import numpy as np

COLUMNS = {
    "hand_samples": ["t", "hand", "openness", "fist_score", "fist", "frozen", "palm_x", "palm_y",
                     "cursor_x", "cursor_y", "state", "phase"],
    "gestures": ["t_start", "t", "kind", "duration_ms", "peak_score", "outcome", "state"],
    "actions": ["t", "action", "x", "y", "state", "detail"],
    "labels": ["t", "label", "ref_t", "ref_kind"],
    "events": ["t", "event", "detail"],
}


def _jsonable(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if hasattr(o, "__dataclass_fields__"):
        return asdict(o)
    raise TypeError(type(o))


class SessionLogger:
    def __init__(self, root: Path, meta: dict | None = None, clock=time.perf_counter):
        self.t0 = clock()
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.dir = Path(root) / stamp
        self.dir.mkdir(parents=True, exist_ok=True)
        self._files, self._writers = {}, {}
        self._lock = threading.Lock()
        self._last_flush = time.perf_counter()
        self.write_json("session", {"started": datetime.now().isoformat(timespec="seconds"),
                                    **(meta or {})})

    def rel(self, t_perf: float) -> float:
        return round(t_perf - self.t0, 4)

    def row(self, stream: str, **values):
        with self._lock:
            w = self._writers.get(stream)
            if w is None:
                f = open(self.dir / f"{stream}.csv", "w", newline="", encoding="utf-8")
                w = csv.DictWriter(f, fieldnames=COLUMNS[stream], extrasaction="ignore")
                w.writeheader()
                self._files[stream], self._writers[stream] = f, w
            vals = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in values.items()}
            w.writerow(vals)
            if time.perf_counter() - self._last_flush > 1.0:
                for f in self._files.values():
                    f.flush()
                self._last_flush = time.perf_counter()

    def event(self, t_perf: float, event: str, detail: str = ""):
        self.row("events", t=self.rel(t_perf), event=event, detail=detail)

    def write_json(self, name: str, obj):
        path = self.dir / f"{name}.json"
        path.write_text(json.dumps(obj, indent=2, default=_jsonable), encoding="utf-8")
        return path

    def write_npz(self, name: str, **arrays):
        """Large numeric arrays (calibration features incl. eye-image numbers).
        Load with numpy.load(path)."""
        path = self.dir / f"{name}.npz"
        np.savez_compressed(path, **arrays)
        return path

    def close(self):
        with self._lock:
            for f in self._files.values():
                f.close()
            self._files.clear(); self._writers.clear()
