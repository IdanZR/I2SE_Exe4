"""The one interface between the driver and any car (simulator, real RC car, test double).

The driver only ever calls `send(wheel, speed)`. Everything transport-specific (HTTP, UDP, serial, BLE, simulator)
lives behind it, so swapping the car never touches vision or control.

Units, fixed by the assignment:
    wheel  0-100 %   50 = straight, <50 = left, >50 = right
    speed  0-100 %   0 = stop, 100 = full throttle
The autonomous driver never drives backwards. `reverse` exists only for manual driving.
"""
from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

WHEEL_STRAIGHT = 50.0
SPEED_STOP = 0.0


@dataclass(frozen=True)
class Command:
    wheel: float = WHEEL_STRAIGHT
    speed: float = SPEED_STOP
    reverse: bool = False

    @staticmethod
    def make(wheel: float, speed: float, reverse: bool = False) -> "Command":
        """Clamp to 0-100. A non-finite value is unsafe, so it becomes 'straight' / 'stop' instead of being sent."""
        w = float(wheel)
        s = float(speed)
        w = WHEEL_STRAIGHT if not math.isfinite(w) else min(100.0, max(0.0, w))
        s = SPEED_STOP if not math.isfinite(s) else min(100.0, max(0.0, s))
        return Command(w, s, bool(reverse) and s > 0)


STOP = Command(WHEEL_STRAIGHT, SPEED_STOP)


class CarInterface(ABC):
    """Subclasses implement `_transmit` (and optionally `_open` / `_close`); callers use the public methods."""

    def __init__(self):
        self.last = STOP
        self._opened = False
        self._closed = False

    def open(self) -> "CarInterface":
        if not self._opened:
            self._open()
            self._opened = True
        return self

    def send(self, wheel: float, speed: float, reverse: bool = False) -> Command:
        """Validate, clamp and transmit one command. Returns what was actually sent."""
        if self._closed:
            raise RuntimeError("car is closed")
        self.open()
        cmd = Command.make(wheel, speed, reverse)
        self._transmit(cmd)
        self.last = cmd
        return cmd

    def stop(self) -> Command:
        return self.send(STOP.wheel, STOP.speed)

    def close(self):
        """Always leave the car stopped. Safe to call more than once."""
        if self._closed:
            return
        try:
            if self._opened:
                self._transmit(STOP)
                self.last = STOP
        finally:
            self._closed = True
            if self._opened:
                self._close()

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()

    def _open(self):
        pass

    def _close(self):
        pass

    @abstractmethod
    def _transmit(self, cmd: Command):
        """Deliver an already-clamped command to the car."""
