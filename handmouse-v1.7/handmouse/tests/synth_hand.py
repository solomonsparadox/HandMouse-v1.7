"""
Synthetic hands for testing without a camera: a simple kinematic hand whose
fingers can be open, relaxed or curled into a fist, with frames that change
smoothly like a real camera's (consecutive frames are near-duplicates).
"""
from __future__ import annotations

import numpy as np

from handmouse.features import HandSample

BASES = np.array([[-0.025, 0.025, 0], [-0.022, 0.09, 0], [0.0, 0.095, 0],
                  [0.02, 0.09, 0], [0.038, 0.08, 0]])
SEGS = np.array([[0.035, 0.03, 0.025], [0.04, 0.025, 0.02], [0.045, 0.028, 0.022],
                 [0.042, 0.026, 0.02], [0.033, 0.02, 0.018]])
START_DIR = [np.array([-0.8, 0.6, 0]), *[np.array([0, 1.0, 0])] * 4]
OPEN_BENDS = np.full((5, 3), 0.05)
FIST_BENDS = np.array([[0.4, 0.5, 0.4]] + [[1.55, 1.7, 1.1]] * 4)


def _rot(axis, ang):
    axis = axis / np.linalg.norm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K


def hand_points(bends, spreads=np.zeros(5), orient=(0.0, 0.0, 0.0)):
    pts = np.zeros((21, 3))
    for f in range(5):
        d = _rot(np.array([0, 0, 1.0]), spreads[f]) @ START_DIR[f]
        d /= np.linalg.norm(d)
        p = BASES[f].copy()
        idx = 1 + 4 * f
        pts[idx] = p
        side = np.cross(d, [0, 0, 1.0]); side /= np.linalg.norm(side) + 1e-9
        for j in range(3):
            d = _rot(side, bends[f, j]) @ d
            p = p + d * SEGS[f, j]
            pts[idx + 1 + j] = p
    R = _rot(np.array([0, 0, 1.0]), orient[0]) @ _rot(np.array([1.0, 0, 0]), orient[1]) \
        @ _rot(np.array([0, 1.0, 0]), orient[2])
    return pts @ R.T


def pose(closure: float, rng=None, jitter=0.0, orient=(0.0, 0.0, 0.0)):
    """closure 0 = open hand, ~0.25 = relaxed, 1 = fist."""
    bends = OPEN_BENDS + closure * (FIST_BENDS - OPEN_BENDS)
    if rng is not None and jitter:
        bends = bends + rng.normal(0, jitter, bends.shape)
    return hand_points(bends, orient=orient)


def sample(t, world, palm=(0.5, 0.5), present=True, hand_frac=0.1, frame=(1920, 1080)):
    """A camera frame. hand_frac = hand size (wrist to middle knuckle) as a
    fraction of the frame width: ~0.1 close to the camera, smaller far away."""
    s = HandSample(t=t, present=present, handedness="Right", frame_size=frame)
    if present:
        s.world = world
        w, h = frame
        xy = np.asarray(world, float)[:, :2] * [1, -1]                 # image y points down
        xy = xy / (np.linalg.norm(xy[9] - xy[0]) + 1e-9) * hand_frac   # hand_frac of the width
        xy[:, 1] *= w / h                                              # back to height-normalised y
        xy += np.asarray(palm) - xy[[0, 5, 9, 13, 17]].mean(0)          # palm centre where asked
        s.image = np.column_stack([xy, np.zeros(21)])
    return s
