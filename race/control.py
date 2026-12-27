"""Autonomous control: center line -> Wheel and Speed (percentages). No human input anywhere.

Steering is pure pursuit: aim at the point of the center line a fixed distance ahead and drive the arc that reaches it.
What we see is old (video + WiFi delay), so the line is first moved to where the car will be when the command arrives.
The same trick carries the last line on for a moment when no dash is visible. Speed drops before and inside curves.

Floor units: 1 = camera height above the floor; x = right, z = forward.
"""
from collections import deque

import numpy as np

from .config import ControlConfig
from .vision import LaneResult


class Controller:
    def __init__(self, cfg: ControlConfig | None = None, fps: float = 25.0):
        self.cfg = cfg or ControlConfig()
        self.dt = 1.0 / fps
        self.replay = False                                          # see Driver
        self.reset()

    def reset(self):
        self.wheel, self.speed = 50.0, 0.0
        self.path = None
        self.trim = self.cfg.steer_trim                              # wheel offset that drives straight; learned while driving
        self.lost_s = 0.0
        self.seen = 0.0                                              # how far the dashes were visible in this picture
        self.measured = None                                         # speed seen by the camera (race/cruise.py), if there is one
        delay = max(1, int(round(self.cfg.delay_s / self.dt)))
        self._sent = deque([(50.0, 0.0)] * delay, maxlen=delay)      # commands the camera image does not show yet

    def _move(self, path, commands):
        """Floor points as seen after driving `commands` (one frame each)."""
        c = self.cfg
        for wheel, speed in commands:
            ds = (speed / 100 * c.full_speed if self.measured is None else self.measured) * self.dt
            turn = ds * np.tan((wheel - 50 - self.trim) / 50 * np.radians(c.full_steer_deg)) / c.wheelbase    # + = right
            p = path + [0, c.camera_ahead]                                                      # from the rear axle
            s, k = np.sin(turn), np.cos(turn)
            x, z = p[:, 0], p[:, 1] - ds
            path = np.stack([k * x - s * z, s * x + k * z - c.camera_ahead], 1)
        return path

    def expect(self):
        """Where the remembered line should appear in the next camera image (None = no idea)."""
        if self.path is None or self.lost_s > self.cfg.lost_stop_s:
            return None
        if self.replay:                                              # we do not know how the car moved
            return self.path if self.lost_s < 0.3 else None
        return self._move(self.path, [self._sent[0]])                # the seen world moves by the oldest command

    def _merge(self, new, old):
        """The new line, continued by the part of the remembered line that has left the picture."""
        if old is None or self.replay:
            return new
        gap = np.linalg.norm(old - new[-1], axis=1)
        i = int(np.argmin(gap))
        if gap[i] > 0.8 or i >= len(old) - 3:
            return new
        return np.vstack([new, old[i + 2:]])[:60]

    def update(self, lane: LaneResult):
        c = self.cfg
        old = self.expect()
        if lane.found:
            self.path = self._merge(lane.path, old) if lane.source == "dashes" else lane.path
            self.lost_s = 0.0
            self.seen = float(np.hypot(*lane.path[-1])) if lane.source == "dashes" else 0.0
        else:
            self.seen = 0.0
            self.lost_s += self.dt
            self.path = old
        if self.path is None:
            self.speed = 0.0
        else:
            self._steer(self.path if self.replay else self._move(self.path, self._sent))
        self._sent.append((self.wheel, self.speed))
        return self.wheel, self.speed

    def _steer(self, path):
        c = self.cfg
        p = path + [-c.camera_side, c.camera_ahead]                  # pure pursuit works from the rear axle
        dist = np.hypot(p[:, 0], p[:, 1])
        near = int(np.argmin(dist))
        ahead = np.flatnonzero(dist[near:] >= c.look)
        i = near + int(ahead[0]) if len(ahead) else len(p) - 1
        if dist[i] < 0.5 * c.look or p[i, 1] < 0.5:                   # too little line left to aim at: hold the wheel
            self.speed = min(self.speed, c.speed_min)
            return
        aim = p[i, 0]
        if c.outside:                                                 # a bend is coming: go to its outer side first
            j = min(i + 10, len(p) - 1)
            u, v = p[i] - p[max(i - 5, 0)], p[j] - p[i]
            ahead_bend = np.arctan2(u[1] * v[0] - u[0] * v[1], u @ v) if j > i else 0.0       # + = right
            aim -= c.outside * float(np.clip(ahead_bend / 0.8, -1, 1))
        curve = 2 * aim / max(dist[i], 1.0) ** 2                  # 1 / radius of the arc through that point
        steer = np.degrees(np.arctan(curve * c.wheelbase)) / c.full_steer_deg
        target = float(np.clip(50 + self.trim + 50 * c.steer_gain * steer, 0, 100))
        old = self.wheel
        self.wheel = c.steer_smooth * self.wheel + (1 - c.steer_smooth) * target
        if c.steer_rate:
            self.wheel = float(np.clip(self.wheel, old - c.steer_rate * self.dt, old + c.steer_rate * self.dt))

        far = min(near + max(int((c.brake_look - dist[near]) / 0.2), 0), len(p) - 1)   # path points are 0.2 apart
        a, b = p[i] - p[max(i - 3, 0)], p[far] - p[max(far - 3, 0)]
        bend = abs(np.arctan2(a[0] * b[1] - a[1] * b[0], a @ b)) if far > i else 0.0
        if self.lost_s == 0 and not self.replay and far - near > 20 and abs(steer) < 0.3:
            chord = p[far] - p[near]                                  # is the visible line straight? Then no steering should be needed
            off = np.abs((p[near:far, 0] - p[near, 0]) * chord[1] - (p[near:far, 1] - p[near, 1]) * chord[0]).max() / np.hypot(*chord)
            if off < 0.12:
                self.trim = float(np.clip(self.trim + c.trim_rate * self.dt * 50 * steer, -c.trim_max, c.trim_max))
        load = max(abs(self.wheel - 50 - self.trim) / 50, c.brake_gain * bend)    # 0 = straight ahead, 1 = hard turn
        want = c.speed_max - (c.speed_max - c.speed_min) * float(np.clip(load, 0, 1))
        if self.seen < c.sight:
            want = min(want, c.speed_min + 0.25 * (c.speed_max - c.speed_min))
        if self.lost_s > 0:
            want = min(want, c.speed_min)
        self.speed = min(want, self.speed + c.accel_per_s * self.dt)
