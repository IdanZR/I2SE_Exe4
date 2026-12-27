"""Cruise control for the real car: the camera measures the speed, and the motor power is corrected all the time.

The same power moves this car at 8 or at 27 cm/s (battery, floor), so a fixed power is either too weak or far too fast.
Speeds: camera heights (3.8 cm) per second. Power: steps 0..127 added to the throttle byte 0x80.
"""
from collections import deque

import numpy as np

from .motion import FloorMotion


class Cruise:
    # Power = learned level + what the wanted speed needs + what the steering needs + a correction. Measured on the real car:
    # 20 steps give about 12 cm/s, every cm/s more needs 0.8 steps, full steering 5 steps.
    PER_SPEED, NORMAL = 3.0, 3.2  # power steps per camera height/s, counted from this speed (12 cm/s)
    TURN = 5.0
    KP, KI = 1.2, 1.5             # correction at once; learning (steps per second): the same up and down, so noise cancels out
    LEAST, FIRST, MOST = 2.0, 6.5, 10.0      # the learned level stays this far above what just starts the motor
    BRAKE = 3.0                   # extra when it is clearly too fast (more than 20 %)
    AHEAD = 0.15                  # the car reacts later, so look at where the speed is going
    TOP = 45                      # never more power than this
    READS = 0.76                  # the camera reads this share of the true speed (compared with videos from above)
    BLIND = 1.3                   # the floor is a blur for a while: it is probably this much faster than wanted

    def __init__(self, fps=25.0, start=15.0, motion=None):
        self.dt, self.start, self.motion = 1.0 / fps, max(float(start), 12.0), motion or FloorMotion()
        self.reset()

    def reset(self):
        self.motion.prev, self.motion.guess = None, np.zeros(3)
        self.speed, self.base = 0.0, self.start + self.FIRST               # measured speed; slowly learned power
        self._seen, self._blind = deque(maxlen=7), 0
        self._signed = deque(maxlen=8)                        # with sign: noise of a standing car adds up to nothing
        self._speeds = deque([0.0] * 6, maxlen=6)
        self._still, self.push = 0, 0.0                       # pictures without moving; extra power to get going again

    @property
    def standing(self):
        return len(self._signed) >= 5 and abs(np.mean(self._signed)) < 0.5

    def see(self, frame, pictures=1):
        """Measure the speed in a new picture. -> (forward, turn) of this picture, NaN if unknown."""
        return self.note(self.motion.update(frame) or (np.nan, np.nan), pictures)

    def note(self, m, pictures=1):
        """pictures: how many camera pictures this movement took (more than 1 if some were skipped)."""
        if np.isfinite(m[0]):
            self._seen.append(abs(m[0]) / self.dt / pictures)
            self._signed.append(m[0] / self.dt / pictures)
            self._blind = 0
            self.speed = 0.0 if self.standing else float(np.percentile(self._seen, 75)) / self.READS
        else:
            self._blind += 1
        self._speeds.append(self.speed)
        return m

    def power(self, target, wheel=50.0):
        """Motor power for the wanted speed, from what the last pictures showed. wheel: the steering that goes out with it, %."""
        if target <= 0:
            self.push, self._still = 0.0, 0
            return 0.0
        v = self.speed + max(0.0, self.speed - self._speeds[0] - 1.0) / (5 * self.dt) * self.AHEAD      # speeding up: it will be faster still
        if self._blind > 3:
            v = max(v, self.BLIND * target)
        error = float(np.clip(target - v, -3.0, 3.0))
        level = self.base + self.PER_SPEED * (target - self.NORMAL)
        # Stuck: a clear push that grows until the car moves, and is gone at once when it does.
        self._still = self._still + 1 if self.standing and not self._blind else 0
        if self._still * self.dt > 0.25:
            self.push = min(max(self.push, 5.0) + 15 * self.dt, 22.0)
        else:
            self.push = 0.0
            self.base = float(np.clip(self.base + self.KI * error * self.dt, self.start + self.LEAST, self.start + self.MOST))
        turn = self.TURN * min(abs(wheel - 50) / 50, 1.0) ** 2
        brake = self.BRAKE * max(0.0, v - 1.2 * target)
        return float(np.clip(level + turn + self.push + self.KP * error - brake, 0, self.TOP))
