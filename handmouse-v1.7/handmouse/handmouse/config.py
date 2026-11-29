"""
Settings and file locations. Every tunable number lives here with a comment.
Stored as JSON in data/settings.json (edit via the Settings window or by hand
while the program is closed).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
MODEL_PATH = PROJECT_DIR / "models" / "hand_landmarker.task"
SETTINGS_PATH = DATA_DIR / "settings.json"
FIST_CAL_PATH = DATA_DIR / "fist_calibration.json"
USAGE_BANK_PATH = DATA_DIR / "usage_bank.json"
SESSIONS_DIR = DATA_DIR / "sessions"
APP_LOG_PATH = DATA_DIR / "handmouse.log"


@dataclass
class Settings:
    # ---- Camera -----------------------------------------------------------
    camera_index: int = 0
    # 1080p: a distant hand still covers enough pixels to be tracked. The
    # camera is asked for MJPG, the compressed mode most USB webcams need to
    # deliver 1080p at 30 fps (uncompressed 1080p is often only 5 fps).
    camera_width: int = 1920
    camera_height: int = 1080
    camera_fourcc: str = "MJPG"     # "" = let the camera choose
    # Camera area: the part of the frame where your hand works (x0, y0, x1, y1
    # as fractions of the frame). Only this part is searched for your hand, so
    # a distant hand looks bigger to the detector. Set it in "Camera area…".
    camera_zone: list = field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])
    camera_fps: int = 30
    camera_mirrored: bool = False   # True if your camera already shows a mirror image

    # ---- Startup and hotkeys ----------------------------------------------
    start_state: str = "off"                  # "off": nothing happens until the hotkey
    hotkey_toggle: str = "<ctrl>+<alt>+h"     # hard on/off switch, always works
    hotkey_mark_false: str = "<ctrl>+<alt>+f" # label: "that click was wrong"
    hotkey_mark_missed: str = "<ctrl>+<alt>+m"# label: "I made a fist and nothing happened"

    # ---- Fist -------------------------------------------------------------
    sensitivity: float = 0.5        # 0..1: higher = a looser fist counts
    stable_ms: int = 100            # fist must last this long to press the button
    release_ms: int = 80            # hand must be open this long to release it
    hold_ms: int = 450              # fist held this long = drag (cursor follows the fist)

    # ---- Cursor -----------------------------------------------------------
    # Cursor speed in pixels per HAND-LENGTH moved (wrist to knuckles, ~10 cm),
    # so it feels the same near the camera or far from it.
    cursor_speed: float = 320.0
    cursor_accel: float = 1.5       # extra gain for fast movements (0 = none)
    cursor_min_cutoff: float = 1.0  # One Euro filter: lower = smoother when still (more lag)
    cursor_beta: float = 0.02       # One Euro filter: higher = more responsive when moving fast
    abort_freeze_ms: int = 400      # if a fist never completes, unfreeze the cursor after this
    post_click_still_ms: int = 250  # cursor stays put briefly after a click (double clicks, reopening hand)

    # ---- Setup ------------------------------------------------------------
    setup_record_s: float = 4.0     # recording time per setup step
    setup_countdown_s: float = 3.0  # countdown after you press Space/Ready

    # ---- Overlay ----------------------------------------------------------
    overlay_status: bool = True
    # Hand view: a small always-on-top window with your live hand, the fist
    # meter and what HandMouse is doing. Toggle from the tray or the hotkey.
    hand_view_visible: bool = False
    hand_view_geometry: str = ""            # remembered position, e.g. "+1500+700"
    hotkey_hand_view: str = "<ctrl>+<alt>+v"

    @classmethod
    def load(cls, path: Path = SETTINGS_PATH) -> "Settings":
        s = cls()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                known = {f.name for f in fields(cls)}
                for k, v in raw.items():
                    if k in known:
                        setattr(s, k, type(getattr(s, k))(v))
                # Upgrade from v1.6 or earlier: the old default camera size was
                # 1280x720; move it to 1080p unless you'd chosen something else.
                if "camera_zone" not in raw and (s.camera_width, s.camera_height) == (1280, 720):
                    s.camera_width, s.camera_height = 1920, 1080
            except Exception as exc:
                print(f"[settings] could not read {path}: {exc}; using defaults")
        return s

    def save(self, path: Path = SETTINGS_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
