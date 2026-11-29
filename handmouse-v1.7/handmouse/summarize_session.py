"""
Summarise one HandMouse session.

    python summarize_session.py                 # latest session
    python summarize_session.py data/sessions/2026-11-28_14-03-12

Prints a report and writes summary.json into the session folder.

Reading it
----------
* tracking: frames per second and how often your hand was visible.
* fist: the score levels of your open hand and of your fists in THIS
  session, next to the thresholds. If open-hand frames often exceed the
  onset level, the cursor freezes while you move: run "Tune from my use".
* gestures: clicks (tap), drags (hold) and near misses (hand closed part-way
  but didn't reach the fist threshold: possibly missed clicks).
* labels: your Ctrl+Alt+F ("wrong click") and Ctrl+Alt+M ("missed fist")
  presses, the ground truth for error rates.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SESSIONS = HERE / "data" / "sessions"


def _read(d: Path, name: str) -> list[dict]:
    p = d / f"{name}.csv"
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _median(xs):
    xs = [x for x in xs if x is not None]
    return float(np.median(xs)) if xs else None


def summarize(d: Path) -> dict:
    d = Path(d)
    out: dict = {"session": d.name}
    meta = json.loads((d / "session.json").read_text()) if (d / "session.json").exists() else {}
    out["started"] = meta.get("started")
    out["version"] = meta.get("version")

    hs = _read(d, "hand_samples")
    if hs:
        ts = [_f(r["t"]) for r in hs]
        dur = ts[-1] - ts[0] if len(ts) > 1 else 0
        out["tracking"] = {
            "duration_s": round(dur, 1), "frames": len(hs),
            "fps": round(len(hs) / dur, 1) if dur else None,
            "hand_visible_pct": round(100 * np.mean([r["hand"] == "1" for r in hs]), 1),
            "time_on_pct": round(100 * np.mean([r["state"] == "on" for r in hs]), 1),
        }
        on = [r for r in hs if r["state"] == "on" and r["fist_score"] not in ("", None)]
        if on:
            open_s = [_f(r["fist_score"]) for r in on if r["fist"] == "0" and r["frozen"] == "0"]
            fist_s = [_f(r["fist_score"]) for r in on if r["fist"] == "1"]
            out["fist"] = {
                "open_score_median": _median(open_s),
                "open_score_p97": float(np.percentile(open_s, 97)) if open_s else None,
                "fist_score_median": _median(fist_s),
                "frames_frozen_pct": round(100 * np.mean([r["frozen"] == "1" for r in on]), 1),
            }
            cal = meta.get("calibration")
            if cal:
                out["fist"]["calibration_source"] = cal.get("source")
        xs = [(_f(r["cursor_x"]), _f(r["cursor_y"])) for r in hs]
        moved = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(xs, xs[1:])
                    if None not in a + b)
        out["cursor"] = {"moved_px": round(float(moved))}

    g = _read(d, "gestures")
    if g:
        out["gestures"] = {
            "by_kind": dict(Counter(r["kind"] for r in g)),
            "median_click_ms": _median([_f(r["duration_ms"]) for r in g if r["kind"] == "tap"]),
            "median_near_miss_peak": _median([_f(r["peak_score"]) for r in g if r["kind"] == "near_miss"]),
        }
    lb = _read(d, "labels")
    taps = out.get("gestures", {}).get("by_kind", {}).get("tap", 0)
    if lb or g:
        c = Counter(r["label"] for r in lb)
        out["labels"] = {"false_click": c.get("false_click", 0), "missed_fist": c.get("missed_fist", 0),
                         "click_precision_from_labels":
                             round(1 - c.get("false_click", 0) / taps, 3) if taps else None}
    for p in sorted(d.glob("tuning_*.json")):
        t = json.loads(p.read_text())
        out.setdefault("tuning", []).append({"applied": t.get("applied"), "before": t.get("before"),
                                             "after": t.get("after")})

    (d / "summary.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def print_report(s: dict):
    ver = f"v{s['version']}, " if s.get("version") else ""
    print(f"\nHandMouse session {s['session']}  ({ver}started {s.get('started')})")
    for section, body in s.items():
        if section in ("session", "started", "version"):
            continue
        print(f"\n[{section}]")
        items = body.items() if isinstance(body, dict) else enumerate(body, 1)
        for k, v in items:
            if isinstance(v, float):
                v = f"{v:.3g}" if abs(v) < 1 else round(v, 1)
            print(f"  {str(k):<32} {v}")
    print()


def main(argv):
    if len(argv) > 1:
        d = Path(argv[1])
    else:
        runs = sorted(p for p in SESSIONS.glob("*") if p.is_dir()) if SESSIONS.exists() else []
        if not runs:
            print("No sessions found in", SESSIONS)
            return 1
        d = runs[-1]
    print_report(summarize(d))
    print(f"(written to {d / 'summary.json'})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
