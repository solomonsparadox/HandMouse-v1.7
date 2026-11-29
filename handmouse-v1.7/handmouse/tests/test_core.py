import math

import numpy as np
import pytest

from handmouse.features import openness
from handmouse.filters import OneEuro
from handmouse.fist import CalibrationError, FistState, calibrate
from handmouse.learning import MIN_FISTS, MIN_OPEN, UsageBank
from handmouse.recognizer import Recognizer

from synth_hand import pose


# ---------------------------------------------------------------- openness
def test_openness_falls_as_hand_closes_and_ignores_size_and_rotation():
    vals = [openness(pose(c)) for c in np.linspace(0, 1, 6)]
    assert all(a > b for a, b in zip(vals, vals[1:]))
    print("openness open..fist:", [round(v, 2) for v in vals])
    assert vals[0] > 1.7 and vals[-1] < 1.3
    w = pose(0.3)
    a = math.radians(40)
    R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    assert openness(w * 1.4 @ R.T + 0.2) == pytest.approx(openness(w), rel=1e-6)


# ------------------------------------------------------------- calibration
def _setup_recordings(rng, relaxed_range=(0.1, 0.4)):
    relaxed = [openness(pose(rng.uniform(*relaxed_range), rng, 0.05)) for _ in range(120)]
    open_h = [openness(pose(rng.uniform(0, 0.05), rng, 0.03)) for _ in range(90)]
    fist = [openness(pose(rng.uniform(0.9, 1.0), rng, 0.05)) for _ in range(90)]
    return relaxed, open_h, fist


def test_calibration_thresholds_sit_between_relaxed_and_fist():
    cal, warn = calibrate(*_setup_recordings(np.random.default_rng(0)))
    thr = cal.thresholds(0.5)
    assert cal.relaxed_max < thr["onset"] < thr["release"] < thr["close"] < cal.fist_min
    assert not warn
    assert cal.score(cal.open_r) == pytest.approx(0) and cal.score(cal.fist_r) == pytest.approx(1)


def test_sensitivity_moves_the_fist_threshold():
    cal, _ = calibrate(*_setup_recordings(np.random.default_rng(1)))
    assert cal.thresholds(0.8)["close"] < cal.thresholds(0.2)["close"]


def test_calibration_rejects_a_fist_that_isnt_one():
    rng = np.random.default_rng(2)
    relaxed, open_h, _ = _setup_recordings(rng)
    lazy_fist = [openness(pose(rng.uniform(0.2, 0.35), rng, 0.05)) for _ in range(90)]
    with pytest.raises(CalibrationError):
        calibrate(relaxed, open_h, lazy_fist)


def test_fist_state_hysteresis():
    cal, _ = calibrate(*_setup_recordings(np.random.default_rng(3)))
    fs = FistState(cal)
    thr = fs.thr
    assert fs.update(thr["close"] + 0.01) == (True, True)
    assert fs.update(thr["close"] - 0.01)[0] is True          # stays a fist above release
    assert fs.update(thr["release"] - 0.01)[0] is False
    assert fs.update(thr["onset"] + 0.01) == (False, True)     # closing has begun
    assert fs.update(None) == (False, False)


# ------------------------------------------------------------ usage bank
def test_reservoir_keeps_a_fixed_size_uniform_sample():
    b = UsageBank()
    for i in range(20000):
        b.add_open(float(i))
    assert len(b.open) == 6000 and b.n_open_seen == 20000
    assert 7000 < np.mean(b.open) < 13000              # not just the first or last values


def test_labels_and_tuning_follow_real_use():
    rng = np.random.default_rng(4)
    cal, _ = calibrate(*_setup_recordings(rng))
    b = UsageBank()
    ok, why = b.ready()
    assert not ok and str(MIN_OPEN) in why
    # In real use the relaxed hand curls more than during setup, and fists are looser.
    for _ in range(800):
        b.add_open(openness(pose(rng.uniform(0.2, 0.55), rng, 0.05)))
    for i in range(25):
        b.add_episode(i, "fist", [openness(pose(rng.uniform(0.75, 0.9), rng, 0.05))], 1.0)
    b.add_episode(99, "near", [openness(pose(0.72, rng, 0.02))], 0.6)
    assert b.label_last("missed")["kind"] == "near"
    assert b.label_last("false")["kind"] == "fist"
    rep = b.tune(cal, 0.5)
    print("before", rep["before"], "after", rep["after"])
    assert rep["after"]["fists_missed"] <= rep["before"]["fists_missed"]
    assert rep["after"]["open_frames_as_fist"] <= 0.03
    assert rep["proposed"].source == "tuned from use"


def test_bank_roundtrip(tmp_path):
    b = UsageBank(); b.add_open(1.5); b.add_episode(1.0, "fist", [1.0, 1.1], 0.9)
    b.save(tmp_path / "b.json")
    c = UsageBank.load(tmp_path / "b.json")
    assert c.open == [1.5] and c.episodes[0]["kind"] == "fist"


# -------------------------------------------------------------- recognizer
def run(rec, seq, fps=30):
    t, ev = 0.0, []
    for secs, lab in seq:
        for _ in range(int(round(secs * fps))):
            ev += rec.update(t, lab, 0.9); t += 1 / fps
    return ev


def kinds(ev):
    return [(e["type"], e["symbol"]) + ((e["held"],) if e["type"] == "end" else ()) for e in ev]


def test_recognizer_tap_hold_and_flicker():
    assert kinds(run(Recognizer(), [(0.3, None), (0.35, "fist"), (0.3, None)])) == \
        [("start", "fist"), ("end", "fist", False)]
    assert kinds(run(Recognizer(hold_ms=450), [(0.3, None), (1.0, "fist"), (0.3, None)])) == \
        [("start", "fist"), ("hold", "fist"), ("end", "fist", True)]
    assert run(Recognizer(stable_ms=150), [(0.3, None), (0.1, "fist"), (0.3, None)]) == []
    ev = run(Recognizer(), [(0.3, None), (0.5, "fist"), (0.066, None), (0.5, "fist"), (0.3, None)])
    assert kinds(ev) == [("start", "fist"), ("hold", "fist"), ("end", "fist", True)]


def test_one_euro_smooths_jitter_but_follows_motion():
    rng = np.random.default_rng(6)
    f = OneEuro(1.0, 0.02)
    still = [f(i / 30, 0.5 + rng.normal(0, 0.005)) for i in range(60)]
    assert np.std(still[20:]) < 0.002
    f.reset()
    ramp = [f(i / 30, i / 30) for i in range(60)]
    assert abs(ramp[-1] - 59 / 30) < 0.15


def test_netguard_blocks_network_but_allows_local():
    import pathlib, subprocess, sys
    code = ("import socket, handmouse.netguard as g; g.install()\n"
            "try:\n socket.create_connection(('example.com', 80)); print('LEAK')\n"
            "except g.NetworkBlockedError: print('BLOCKED')\n"
            "a, b = socket.socketpair(); print('LOCAL_OK')\n")
    root = pathlib.Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=root)
    assert out.stdout.split() == ["BLOCKED", "LOCAL_OK"], out.stderr
