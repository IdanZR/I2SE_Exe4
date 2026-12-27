"""Cruise control for the real car: the camera measures the speed, and the motor power is corrected all the time.

The same power moves this car at 8 or at 27 cm/s (battery, floor), so a fixed power is either too weak or far too fast.
Speeds: camera heights (3.8 cm) per second. Power: steps 0..127 added to the throttle byte 0x80.
"""
from collections import deque

import numpy as np

from .motion import FloorMotion


class Cruise:
    KP = 1.2                      # power steps per camera height/s of error
    UP, DOWN = 1.0, 5.0           # the learned power rises slowly and falls fast (steps per second, per camera height/s)
    TURN = 9.0                    # extra power at full steering: the front wheels brake. Gone as soon as the wheels are straight again
    TOP = 40                      # never more power than this
    READS = 0.76                  # the camera reads this share of the true speed (compared with videos from above)
    BLIND = 1.4                   # the floor is a blur: assume at least this many times the wanted speed

    def __init__(self, fps=25.0, start=15.0, motion=None):
        self.dt, self.start, self.motion = 1.0 / fps, float(start), motion or FloorMotion()
        self.reset()

    def reset(self):
        self.motion.prev, self.motion.guess = None, np.zeros(3)
        self.speed, self.base = 0.0, self.start               # measured speed; slowly learned power
        self._seen, self._blind = deque(maxlen=7), 0
        self._still, self.push = 0, 0.0                       # pictures without moving; extra power to get going again

    def see(self, frame, pictures=1):
        """Measure the speed in a new picture. -> (forward, turn) of this picture, NaN if unknown."""
        return self.note(self.motion.update(frame) or (np.nan, np.nan), pictures)

    def note(self, m, pictures=1):
        """pictures: how many camera pictures this movement took (more than 1 if some were skipped)."""
        if np.isfinite(m[0]):
            self._seen.append(abs(m[0]) / self.dt / pictures)
            self._blind = 0
            self.speed = float(np.percentile(self._seen, 75)) / self.READS
        else:
            self._blind += 1
        return m

    def power(self, target, wheel=50.0):
        """Motor power for the wanted speed, from what the last pictures showed. wheel: the steering that goes out with it, %."""
        if target <= 0:
            self.base = min(self.base, self.start)
            return 0.0
        v = self.speed
        if self._blind > 1:
            v = max(v, self.BLIND * target)
        error = float(np.clip(target - v, -4.0, 2.0))
        self.base = float(np.clip(self.base + (self.UP if error > 0 else self.DOWN) * error * self.dt, 0.4 * self.start, self.TOP))
        turn = self.TURN * min(abs(wheel - 50) / 50, 1.0) ** 2
        # Stuck (it happens in slow full-lock turns): push harder and harder, and stop pushing as soon as it moves.
        self._still = self._still + 1 if self.speed < 0.8 and not self._blind else 0
        if self._still * self.dt > 0.4:
            self.push = min(self.push + 12 * self.dt, 20.0)
        elif self.push:                                       # half of it was really needed: remember that
            self.base, self.push = min(self.base + 0.5 * self.push, self.TOP), 0.0
        return float(np.clip(self.base + turn + self.push + self.KP * error, 0, self.TOP))
