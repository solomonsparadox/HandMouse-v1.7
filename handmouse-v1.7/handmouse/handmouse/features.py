"""
Hand landmarks -> the numbers HandMouse uses.

MediaPipe Hand Landmarker gives 21 points per hand:

    0 wrist
    thumb  1 2 3 4      index  5 6 7 8      middle 9 10 11 12
    ring  13 14 15 16   pinky 17 18 19 20   (base knuckle ... fingertip)

twice: in image coordinates (where the hand is in the picture) and as "world"
coordinates in metres around the hand's centre (its 3-D shape). We use:

  * the image coordinates of the PALM BASE to move the cursor, and
  * the world coordinates for OPENNESS, the fist measure.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

FINGERS = [(1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20)]
FINGERTIPS = [8, 12, 16, 20]      # index, middle, ring, little (thumb left out: it varies a lot)
# The cursor follows the PALM BASE: wrist + the four finger base knuckles.
# These points barely move when you close your hand, so making a fist
# doesn't drag the cursor away from what you're clicking.
PALM = [0, 5, 9, 13, 17]


@dataclass
class HandSample:
    """One camera frame, as numbers. No pixels are kept."""
    t: float
    present: bool = False
    handedness: str = ""                    # "Left" / "Right" as reported by MediaPipe
    world: np.ndarray | None = None         # (21, 3) metres, hand-centred
    image: np.ndarray | None = None         # (21, 3) normalised image coords (x, y in 0..1)
    frame_size: tuple | None = None         # (width, height) in pixels of the FULL camera frame
    extra: dict = field(default_factory=dict)

    @property
    def palm_length_px(self):
        """Wrist to middle-finger knuckle, in camera pixels: the hand's size in
        the picture. It shrinks as you move away from the camera, so dividing
        movements by it makes the cursor speed independent of distance. (It
        also barely changes when you make a fist: the knuckles don't move.)"""
        if self.image is None:
            return None
        w, h = self.frame_size or (1920, 1080)
        d = (self.image[9, :2] - self.image[0, :2]) * (w, h)
        return float(np.hypot(*d))

    @property
    def palm_xy(self):
        """Palm centre in normalised image coordinates (cursor control)."""
        if self.image is None:
            return None
        return self.image[PALM, :2].mean(axis=0)


def openness(world: np.ndarray) -> float:
    """How open the hand is: average fingertip-to-wrist distance divided by
    palm length (wrist to middle-finger knuckle). Around 2 for a flat open
    hand, about 1 or less for a fist (your exact levels come from setup). Independent of hand size, distance to the
    camera and rotation, because it's a ratio of distances in 3-D."""
    P = np.asarray(world, float)
    palm = np.linalg.norm(P[9] - P[0]) + 1e-9
    return float(np.mean([np.linalg.norm(P[t] - P[0]) for t in FINGERTIPS]) / palm)
