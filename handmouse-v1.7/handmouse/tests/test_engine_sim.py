"""
End-to-end: a synthetic hand (camera-like, smoothly changing frames) drives
the engine and a fake mouse. Checks cursor movement, clicks, double clicks,
drags, click stability, safety, learning from use, logs and the summary.
"""
import numpy as np
import pytest

from handmouse import engine as E
from handmouse.config import Settings
from handmouse.features import openness
from handmouse.fist import calibrate
from handmouse.logger import SessionLogger
from handmouse.output import FakeOutput

import summarize_session
from synth_hand import pose, sample

W, H = 1920, 1080


def make_cal():
    rng = np.random.default_rng(0)
    relaxed = [openness(pose(rng.uniform(0.1, 0.4), rng, 0.05)) for _ in range(120)]
    open_h = [openness(pose(rng.uniform(0, 0.05), rng, 0.03)) for _ in range(90)]
    fist = [openness(pose(rng.uniform(0.9, 1.0), rng, 0.05)) for _ in range(90)]
    return calibrate(relaxed, open_h, fist)[0]


class Sim:
    def __init__(self, tmp_path, **over):
        self.t, self.wall = 0.0, 1000.0
        self.rng = np.random.default_rng(1)
        s = Settings()
        for k, v in over.items():
            setattr(s, k, v)
        self.out = FakeOutput(960, 540)
        self.log = SessionLogger(tmp_path, {"screen": [W, H]}, clock=lambda: self.t)
        self.e = E.Engine(s, self.out, self.log, W, H, calibration=make_cal(),
                          clock=lambda: self.t, wall=lambda: self.wall + self.t)
        self.palm = np.array([0.5, 0.5])
        self.closure = 0.25          # relaxed
        self.hand_frac = 0.1         # hand size in the picture (smaller = further away)

    def run(self, secs, move=(0.0, 0.0), closure=None, present=True, palm_shift_on_close=0.0):
        """Animate for `secs`: move the palm by `move` (image units) and blend
        the hand's closure towards `closure` over ~120 ms, like a real hand."""
        n = max(1, int(round(secs * 30)))
        target = self.closure if closure is None else closure
        for _ in range(n):
            self.closure += np.clip(target - self.closure, -0.25, 0.25)     # ~4 frames to close
            self.palm = self.palm + np.array(move) / n
            shown = self.palm + np.array([palm_shift_on_close * self.closure, 0])
            w = pose(self.closure, self.rng, 0.01)
            self.e.on_sample(sample(self.t, w, tuple(shown), present, hand_frac=self.hand_frac))
            self.t += 1 / 30

    def click(self):
        self.run(0.3, closure=1.0); self.run(0.3, closure=0.25)


@pytest.fixture
def sim(tmp_path):
    return Sim(tmp_path)


def test_off_by_default_then_hotkey(sim):
    sim.run(0.5, move=(-0.1, 0)); sim.click()
    assert sim.out.actions == []
    sim.e.on_hotkey_toggle()
    sim.run(0.5, move=(-0.1, 0))
    assert sim.out.pos[0] > 960 + 100


def test_open_hand_moves_cursor_in_the_right_direction(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.6, move=(-0.08, 0.05))      # image-left = your right (unmirrored camera); down
    x, y = sim.out.pos
    assert x > 960 + 150 and y > 540 + 50
    n = len(sim.out.of("move"))
    sim.run(0.5, present=False)           # hand out of view: no movement...
    sim.run(0.3, move=(0, 0))             # ...and no jump when it comes back
    assert abs(sim.out.pos[0] - x) < 30


def test_fist_clicks_where_the_hand_was_pointing(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.5, move=(-0.05, 0))
    before = sim.out.pos
    # closing the hand shifts the tracked palm a little: the cursor must not follow
    sim.run(0.3, closure=1.0, palm_shift_on_close=0.03)
    sim.run(0.3, closure=0.25, palm_shift_on_close=0.03)
    presses = sim.out.of("press"); releases = sim.out.of("release")
    assert len(presses) == 1 and len(releases) == 1
    assert presses[0][2] == before and releases[0][2] == before     # click landed on target


def test_two_quick_fists_are_two_clicks_at_the_same_spot(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.4, move=(-0.03, 0))
    sim.click(); sim.click()
    p = sim.out.of("press"); r = sim.out.of("release")
    assert len(p) == 2 and len(r) == 2 and p[0][2] == p[1][2]
    gaps = [a for a in sim.out.actions if a[0] in ("press", "release")]
    assert [a[0] for a in gaps] == ["press", "release", "press", "release"]


def test_held_fist_drags(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.3)
    start = sim.out.pos
    sim.run(0.7, closure=1.0)                         # past hold_ms: drag mode
    sim.run(0.6, move=(-0.06, 0), closure=1.0)        # move while holding
    assert sim.out.down == {"left"} and sim.out.pos[0] > start[0] + 80
    sim.run(0.4, closure=0.25)
    assert sim.out.down == set()
    kinds = [a[0] for a in sim.out.actions]
    assert kinds.index("press") < kinds.index("move", kinds.index("press")) < kinds.index("release")


def test_no_tiny_drag_during_a_normal_click(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.3)
    sim.run(0.3, move=(-0.02, 0), closure=1.0)        # hand drifts a bit during a quick fist
    sim.run(0.3, closure=0.25)
    p, r = sim.out.of("press")[0], sim.out.of("release")[0]
    assert p[2] == r[2]                               # no movement between press and release


def test_safety_releases(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.3); sim.run(0.8, closure=1.0)
    assert sim.out.down == {"left"}
    sim.run(0.5, closure=1.0, present=False)          # hand leaves while holding
    assert sim.out.down == set()
    sim.run(0.3, closure=0.25); sim.run(0.8, closure=1.0)
    assert sim.out.down == {"left"}
    sim.e.on_hotkey_toggle()                          # hotkey off while holding
    assert sim.out.down == set() and sim.e.state == E.OFF


def test_relaxed_hand_never_clicks(sim):
    sim.e.on_hotkey_toggle()
    for _ in range(10):
        sim.run(0.4, move=tuple(sim.rng.uniform(-0.05, 0.05, 2)), closure=sim.rng.uniform(0.1, 0.4))
    assert sim.out.of("press") == []


def test_near_miss_and_labels_feed_learning(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.3)
    sim.run(0.6, closure=0.52); sim.run(0.4, closure=0.25)   # half-closed: freezes, no click
    assert sim.out.of("press") == []
    sim.e.on_label("missed_fist")
    sim.click()
    sim.e.on_label("false_click")
    st = sim.e.bank.stats()
    assert st["near_misses"] == 1 and st["missed_labelled"] == 1
    assert st["fists"] == 1 and st["false_labelled"] == 1
    sim.run(1.0, move=(-0.2, 0.1))
    assert sim.e.bank.stats()["open_samples"] > 10            # moving open hand is banked


def test_logs_and_summary(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.4, move=(-0.05, 0))
    sim.click(); sim.click()
    sim.run(0.3); sim.run(0.8, closure=1.0); sim.run(0.3, move=(-0.03, 0), closure=1.0); sim.run(0.3, closure=0.25)
    sim.run(0.6, closure=0.52); sim.run(0.4, closure=0.25)
    sim.e.on_label("false_click")
    sim.log.close()
    s = summarize_session.summarize(sim.log.dir)
    summarize_session.print_report(s)
    g = s["gestures"]
    assert g["by_kind"] == {"tap": 2, "hold": 1, "near_miss": 1}
    assert s["labels"]["false_click"] == 1
    assert s["tracking"]["fps"] == pytest.approx(30, abs=1)
    assert s["cursor"]["moved_px"] > 50


def test_half_closed_hand_unfreezes_after_timeout(sim):
    sim.e.on_hotkey_toggle()
    sim.run(0.3)
    sim.run(0.2, closure=0.52)                        # starts closing: cursor freezes
    x0 = sim.out.pos[0]
    sim.run(0.3, closure=0.52)                        # still half-closed, past abort_freeze_ms
    sim.run(0.6, move=(-0.06, 0), closure=0.52)       # keep the half-closed hand, move it
    assert sim.out.pos[0] > x0 + 60                   # the cursor follows again
    assert sim.out.of("press") == []


def test_reentering_elsewhere_does_not_move_cursor(sim):
    """Lifting the hand out of view and bringing it back somewhere else must
    work like lifting a mouse: the cursor stays where it was."""
    sim.e.on_hotkey_toggle()
    sim.run(0.6, move=(-0.08, 0))
    x, y = sim.out.pos
    sim.run(0.5, present=False)
    sim.palm = sim.palm + np.array([0.25, 0.15])       # hand comes back in a different place...
    sim.run(0.6, move=(0, 0))                          # ...and is held still there
    assert abs(sim.out.pos[0] - x) < 15 and abs(sim.out.pos[1] - y) < 15, (sim.out.pos, (x, y))


def test_switching_on_with_hand_elsewhere_does_not_move_cursor(sim):
    sim.run(0.5, move=(-0.2, 0.1))                     # hand moves around while OFF
    sim.e.on_hotkey_toggle()
    sim.run(0.6, move=(0, 0))                          # then held still after switching on
    assert abs(sim.out.pos[0] - 960) < 15 and abs(sim.out.pos[1] - 540) < 15, sim.out.pos


def test_hand_view_status_follows_the_engine(sim):
    pytest.importorskip("tkinter")
    from handmouse.ui.hand_view import describe
    snap = lambda: sim.e.snapshot()
    assert describe(snap()) == "off"
    sim.e.on_hotkey_toggle()
    sim.run(0.3, move=(-0.05, 0))
    assert describe(snap()) == "moving"
    sim.run(0.3, closure=1.0)
    assert describe(snap()) == "pressed"
    sim.run(0.8, closure=1.0, move=(-0.05, 0))
    assert describe(snap()) == "dragging"
    sim.run(0.3, closure=0.25)
    sim.run(0.3, present=False)
    assert describe(snap()) == "no_hand"


# ---------------- v1.7: distance, camera area, multiple monitors ----------------
def _cursor_shift(tmp_path, hand_frac, image_move, **kw):
    sim = Sim(tmp_path, **kw)
    sim.hand_frac = hand_frac
    sim.e.on_hotkey_toggle()
    sim.run(0.4)
    x0 = sim.out.pos[0]
    sim.run(0.8, move=(image_move, 0))
    return sim.out.pos[0] - x0


def test_same_arm_movement_same_cursor_movement_near_or_far(tmp_path):
    # Far away the hand looks half as big AND every movement looks half as big.
    near = _cursor_shift(tmp_path / "near", 0.10, -0.10)
    far = _cursor_shift(tmp_path / "far", 0.05, -0.05)
    print("near", near, "far", far)
    assert near > 100 and abs(near - far) < 0.1 * near


def test_cursor_reaches_a_second_monitor(tmp_path):
    # Second monitor to the LEFT of the main one: negative x coordinates.
    sim = Sim(tmp_path)
    sim.e.desktop = (-1920, 0, 1920, 1080)
    sim.e.on_hotkey_toggle()
    for _ in range(6):
        sim.run(0.5, move=(0.12, 0))                  # hand to the image's right = your left
    assert sim.out.pos[0] < -500                      # well onto the left monitor
    for _ in range(12):
        sim.run(0.5, move=(0.12, 0))
    assert sim.out.pos[0] == -1920                    # stops at the desktop's edge


def test_camera_area_maps_back_to_full_frame():
    from handmouse.tracker import to_full_frame, zone_pixels
    box = zone_pixels([0.25, 0.5, 0.75, 1.0], 1920, 1080)
    assert box == (480, 540, 1440, 1080)
    pts = np.array([[0.5, 0.5, 0.1], [0.0, 0.0, 0.0], [1.0, 1.0, 0.0]])
    full = to_full_frame(pts, box, 1920, 1080)
    assert np.allclose(full[:, :2], [[0.5, 0.75], [0.25, 0.5], [0.75, 1.0]])
    assert zone_pixels([0.9, 0.9, 0.2, 0.95], 1000, 1000) == (200, 850, 900, 1000)   # sanitised
    assert zone_pixels([0.5, 0.5, 0.51, 0.51], 1000, 1000)[2] - 425 >= 150 - 1        # min size


def test_old_settings_move_to_1080p(tmp_path):
    import json
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"camera_width": 1280, "camera_height": 720, "cursor_gain": 1.6}))
    s = Settings.load(p)
    assert (s.camera_width, s.camera_height) == (1920, 1080)
    p.write_text(json.dumps({"camera_width": 640, "camera_height": 480}))    # a deliberate choice is kept
    assert (Settings.load(p).camera_width, Settings.load(p).camera_height) == (640, 480)
