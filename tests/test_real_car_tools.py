"""The measuring tools for the real car, tested against a fake camera and car with a known delay."""
import time

import numpy as np

from race.car.base import CarInterface
from scripts.car_check import full_speed, full_steer_deg
from scripts.latency import Frames, drive_delay, video_delay

DELAY = 0.2


class FakeScene:
    """A camera that sees changes DELAY seconds late, 25 new frames per second."""

    def __init__(self):
        self.changes = [(-10.0, 0.0)]
        self.n, self.frame = -1, None

    def set(self, value):
        if value != self.changes[-1][1]:
            self.changes.append((time.monotonic(), float(value)))

    def get(self):
        now = time.monotonic()
        if int(now * 25) != self.n:
            self.n = int(now * 25)
            value = [v for t, v in self.changes if t <= now - DELAY][-1]
            self.frame = np.full((90, 160, 3), value, np.uint8)
        return self.frame, 0.0


def test_video_delay_is_measured():
    scene = FakeScene()
    times = video_delay(Frames(scene.get), scene.set, rounds=4, settle_s=0.4)
    assert len(times) == 4 and abs(np.median(times) - DELAY) < 0.08


def test_drive_delay_is_measured_and_the_car_ends_stopped():
    scene = FakeScene()

    class Car(CarInterface):
        def _transmit(self, cmd):
            scene.set(200 if cmd.speed > 0 else 0)

    car = Car()
    times = drive_delay(Frames(scene.get), car, rounds=2, rest_s=0.8)
    assert len(times) == 2 and abs(np.median(times) - DELAY) < 0.08
    assert car.last.speed == 0


def test_speed_and_steering_formulas():
    assert abs(full_speed(0.8, 2.0, 50, 0.038) - 21.05) < 0.1            # 0.8 m in 2 s at 50 % = 0.8 m/s at 100 %
    assert abs(full_steer_deg(0.165, 0.042) - 27.0) < 0.3
