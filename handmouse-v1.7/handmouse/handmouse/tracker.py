"""
Camera + MediaPipe Hand Landmarker in its own thread.

Each frame -> HandSample (numbers only) -> callback. The frame is dropped at
the end of the loop iteration; it is never written to disk.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Callable

import numpy as np

from .features import HandSample

log = logging.getLogger(__name__)


def zone_pixels(zone, w: int, h: int, min_frac: float = 0.15) -> tuple[int, int, int, int]:
    """Camera area (fractions) -> pixel box (x0, y0, x1, y1), sanitised:
    ordered, inside the frame, and at least min_frac of each side."""
    x0, y0, x1, y1 = [float(v) for v in zone]
    x0, x1 = sorted((min(max(x0, 0.0), 1.0), min(max(x1, 0.0), 1.0)))
    y0, y1 = sorted((min(max(y0, 0.0), 1.0), min(max(y1, 0.0), 1.0)))
    if x1 - x0 < min_frac:
        c = (x0 + x1) / 2; x0, x1 = max(0.0, c - min_frac / 2), min(1.0, c + min_frac / 2)
    if y1 - y0 < min_frac:
        c = (y0 + y1) / 2; y0, y1 = max(0.0, c - min_frac / 2), min(1.0, c + min_frac / 2)
    return int(round(x0 * w)), int(round(y0 * h)), int(round(x1 * w)), int(round(y1 * h))


def to_full_frame(points: np.ndarray, box, w: int, h: int) -> np.ndarray:
    """Landmarks found in the cropped camera area (normalised to the crop) ->
    normalised coordinates of the FULL frame, so the rest of the program never
    needs to know about the crop."""
    x0, y0, x1, y1 = box
    out = np.array(points, float).copy()
    out[:, 0] = (x0 + out[:, 0] * (x1 - x0)) / w
    out[:, 1] = (y0 + out[:, 1] * (y1 - y0)) / h
    out[:, 2] = out[:, 2] * (x1 - x0) / w          # MediaPipe's depth is relative to width
    return out


class Tracker(threading.Thread):
    def __init__(self, model_path, on_sample: Callable[[HandSample], None],
                 camera_index=0, width=1920, height=1080, fps=30, fourcc="MJPG",
                 zone=(0.0, 0.0, 1.0, 1.0)):
        super().__init__(daemon=True, name="tracker")
        self.model_path = str(model_path)
        self.on_sample = on_sample
        self.camera_index, self.width, self.height, self.fps = camera_index, width, height, fps
        self.fourcc = fourcc
        self.zone = list(zone)
        self._stop_event = threading.Event()
        self.measured_fps = 0.0
        self.actual_size: tuple | None = None     # what the camera really delivers
        self.error: str | None = None
        # Live preview for the "Camera area" window only: a small copy of the
        # frame, kept in memory while that window is open and never saved.
        self.preview_wanted = False
        self.preview: np.ndarray | None = None

    def set_zone(self, zone):
        self.zone = list(zone)

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            import cv2
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
            opts = vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=self.model_path),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=1,                     # one controlling hand
                min_hand_detection_confidence=0.5,
                min_hand_presence_confidence=0.5,
                min_tracking_confidence=0.5)
            landmarker = vision.HandLandmarker.create_from_options(opts)
            backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
            cap = cv2.VideoCapture(self.camera_index, backend)
            if not cap.isOpened():
                raise RuntimeError(
                    f"Could not open camera {self.camera_index}. Is another app using it, or is "
                    "camera access blocked in Windows Settings > Privacy > Camera?")
            if self.fourcc:      # must be set BEFORE the size for many webcams
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fourcc))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
            got = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
            log.info("camera asked for %dx%d %s, reports %dx%d at %.0f fps", self.width, self.height,
                     self.fourcc or "(default format)", got[0], got[1], cap.get(cv2.CAP_PROP_FPS))
        except Exception as exc:
            self.error = str(exc)
            log.exception("tracker failed to start")
            return

        last_ts, n, t_fps = -1, 0, time.perf_counter()
        try:
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.01)
                    continue
                t = time.perf_counter()
                ts = max(int(t * 1000), last_ts + 1)
                last_ts = ts
                h, w = frame.shape[:2]
                self.actual_size = (w, h)
                if self.preview_wanted:          # small copy for the Camera area window only
                    small = cv2.resize(frame, (480, int(480 * h / w)), interpolation=cv2.INTER_AREA)
                    self.preview = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                # Search for the hand only inside the camera area: a distant hand
                # covers more of the detector's (small) input that way.
                box = zone_pixels(self.zone, w, h)
                crop = np.ascontiguousarray(frame[box[1]:box[3], box[0]:box[2]])
                rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                res = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
                del frame, crop, rgb   # pixels gone from here on
                smp = HandSample(t=t, frame_size=(w, h))
                if res.hand_landmarks:
                    smp.present = True
                    smp.image = to_full_frame(np.array([(p.x, p.y, p.z) for p in res.hand_landmarks[0]]),
                                              box, w, h)
                    smp.world = (np.array([(p.x, p.y, p.z) for p in res.hand_world_landmarks[0]])
                                 if res.hand_world_landmarks else smp.image.copy())
                    if res.handedness:
                        smp.handedness = res.handedness[0][0].category_name
                try:
                    self.on_sample(smp)
                except Exception:
                    log.exception("error while processing a sample")
                n += 1
                if t - t_fps >= 2.0:
                    self.measured_fps, n, t_fps = n / (t - t_fps), 0, t
        finally:
            cap.release()
            landmarker.close()
