"""How did the car move between two camera pictures? Measured from the floor, so it needs no tape measure.

Corners and spots on the floor are tracked from one picture to the next. The camera height and angle are known, so every
pixel on the floor has a real place, and one movement (forward, sideways, turn) must explain all of them.
Units: camera heights above the floor (3.8 cm) and radians; turn + = right.
"""
import cv2
import numpy as np

from .config import VisionConfig
from .vision import LaneDetector


class FloorMotion:
    WIDTH = 424

    def __init__(self, cfg: VisionConfig | None = None, min_points=9):
        self.lane = LaneDetector(cfg)                        # only for its camera model
        self.min_points = min_points
        self.prev = None
        self.guess = np.zeros(3)

    def update(self, frame):
        """-> (forward, turn) since the previous picture, or None if the floor shows too little to tell."""
        h = int(round(frame.shape[0] * self.WIDTH / frame.shape[1]))
        gray = cv2.cvtColor(cv2.resize(frame, (self.WIDTH, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        prev, self.prev = self.prev, gray
        if prev is None:
            return None
        c = self.lane.cfg
        mask = np.zeros_like(gray)
        mask[int(c.horizon * h + c.focal * self.WIDTH / 9):] = 255              # floor up to 9 camera heights away
        p = cv2.goodFeaturesToTrack(prev, 250, 0.01, 6, mask=mask)
        if p is None or len(p) < self.min_points:
            return None
        opt = dict(winSize=(17, 17), maxLevel=4)
        # look for every point where the last movement would have taken it: a fast car moves half the picture at once
        expected = self.lane.to_image(self._move(self.lane.to_floor(p[:, 0], self.WIDTH, h), self.guess), self.WIDTH, h)
        expected = np.clip(expected, -50, 500).astype(np.float32)[:, None]
        q, ok, _ = cv2.calcOpticalFlowPyrLK(prev, gray, p, expected.copy(), flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **opt)
        back, ok2, _ = cv2.calcOpticalFlowPyrLK(gray, prev, q, p.copy(), flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **opt)
        good = (ok & ok2).ravel().astype(bool) & (np.abs(back - p).max(2).ravel() < 0.7)
        if good.sum() < self.min_points:
            return None
        floor, seen = self.lane.to_floor(p[good, 0], self.WIDTH, h), q[good, 0]

        def error(m):
            return self.lane.to_image(self._move(floor, m), self.WIDTH, h) - seen
        fits = []
        for start in (self.guess, np.zeros(3)):              # the last movement is usually a good first guess
            m = start.copy()
            for i in range(12):
                e = error(m)
                w = 1 / (1 + (np.linalg.norm(e, axis=1) / (4.0 if i < 5 else 1.0)) ** 2)      # wrong matches count little
                jac = np.stack([(error(m + d) - e) / 1e-4 for d in np.eye(3) * 1e-4], 2)
                a = np.einsum("n,nki,nkj->ij", w, jac, jac) + np.eye(3) * 1e-3
                m = m - np.clip(np.linalg.solve(a, np.einsum("n,nki,nk->i", w, jac, e)), -0.3, 0.3)
            fits.append((np.mean(np.linalg.norm(error(m), axis=1) < 1.5), m))
        share, m = max(fits, key=lambda f: f[0])
        if share * len(floor) < self.min_points or share < 0.35:
            self.guess = np.zeros(3)
            return None
        self.guess = m
        return float(m[0]), float(m[2])

    @staticmethod
    def _move(p, m):
        """Floor points after the camera moved forward m[0], right m[1] and turned right by m[2]."""
        x, z = p[:, 0] - m[1], p[:, 1] - m[0]
        s, c = np.sin(m[2]), np.cos(m[2])
        return np.stack([c * x - s * z, np.maximum(s * x + c * z, 0.2)], 1)
