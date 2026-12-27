"""Cruise control for the real car: the camera measures the speed, and the motor power is corrected all the time.

The same power moves this car at 8 or at 27 cm/s (battery, floor), so a fixed power is either too weak or far too fast.
Speeds: camera heights (3.8 cm) per second. Power: steps 0..127 added to the throttle byte 0x80.
"""
from collections import deque

import numpy as np

from .motion import FloorMotion


class Cruise:
    KP, BRAKE = 1.6, 3.0          # power steps per camera height/s: too slow, too fast
    UP, DOWN = 1.0, 3.5           # the learned power rises slowly and falls fast (steps per second, per camera height/s)
    TURN = 5.0                    # extra power at full steering (the front wheels brake), measured with videos from above
    LEAST, MOST = 3.0, 12.0       # the learned power stays this far above what just starts the motor: 16-25 on our car
    AHEAD = 0.15                  # the car reacts this much later, so look at where the speed is going
    TOP = 40                      # never more power than this
    READS = 0.76                  # the camera reads this share of the true speed (compared with videos from above)
    BLIND = 1.6                   # the floor is a blur: assume at least this many times the wanted speed

    def __init__(self, fps=25.0, start=15.0, motion=None):
        self.dt, self.start, self.motion = 1.0 / fps, float(start), motion or FloorMotion()
        self.reset()

    def reset(self):
        self.motion.prev, self.motion.guess = None, np.zeros(3)
        self.speed, self.base = 0.0, self.start + self.LEAST               # measured speed; slowly learned power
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
            self.base, self.push, self._still = min(self.base, self.start), 0.0, 0
            return 0.0
        v = self.speed + max(0.0, self.speed - self._speeds[0] - 1.0) / (5 * self.dt) * self.AHEAD      # speeding up: it will be faster still
        if self._blind > 1:
            v = max(v, self.BLIND * target)
        error = float(np.clip(target - v, -5.0, 2.5))
        # Stuck: a clear push that grows until the car moves, and is gone at once when it does.
        self._still = self._still + 1 if self.standing and not self._blind else 0
        if self._still * self.dt > 0.25:
            self.push = min(max(self.push, 5.0) + 15 * self.dt, 22.0)
        else:
            self.push = 0.0
            self.base = float(np.clip(self.base + (self.UP if error > 0 else self.DOWN) * error * self.dt, self.start + self.LEAST, self.start + self.MOST))
        turn = self.TURN * min(abs(wheel - 50) / 50, 1.0) ** 2
        return float(np.clip(self.base + turn + self.push + (self.KP if error > 0 else self.BRAKE) * error, 0, self.TOP))
