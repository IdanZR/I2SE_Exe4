"""Auto tune must find the true values of a simulated car it knows nothing about."""
import time

import numpy as np
import pytest

from race import autotune
from race.car import RecordingCar, SimCar
from race.config import CarConfig, SafetyConfig, load_car, load_control
from race.live import LiveDriver
from race.manual import ManualControl
from sim import FpvSim, SimConfig


def tune(track, dead_zone, reverse_steering=False, **car):
    cfg = SimConfig(width=424, height=238, **car)
    sim = FpvSim(track, cfg)
    frame, tuner, i = sim.render(), autotune.AutoTuner(), 0
    while tuner.active and i < 2000:
        wheel, power = tuner.step(frame, i / 25)
        i += 1
        speed = max(0, abs(power) - dead_zone) / (127 - dead_zone) * 100
        frame, _ = sim.step(100 - wheel if reverse_steering else wheel, speed, power < 0)
    return tuner


@pytest.mark.parametrize("track", ["mat", "white"])
def test_true_values_are_found(track):
    t = tune(track, 15, max_speed_mps=0.6, max_steer_deg=23.0, steer_bias_deg=2.0)
    assert t.error is None
    r = t.result
    assert abs(r["zero"] - 15) < 3
    assert r["gain"] == pytest.approx(0.6 / 0.038 / 112, rel=0.15)
    assert abs(r["full_steer"] - 23) < 2.5
    assert abs(r["trim"] + 2 / 23 * 50) < 2
    assert 0.12 < r["delay"] < 0.21                    # 0.12 s video delay + servo
    assert not r["reversed"]


def test_a_very_late_car_is_measured():
    t = tune("mat", 10, cmd_delay_frames=15)            # 0.6 s, as bad as the first recordings of the real car
    assert t.error is None and 0.58 < t.result["delay"] < 0.70


def test_reversed_steering_is_noticed():
    t = tune("mat", 0, reverse_steering=True)
    assert t.error is None and t.result["reversed"]


def test_a_car_that_does_not_move_gives_a_clear_message():
    t = tune("mat", 126.9)
    assert t.result is None and "did not move" in t.error


def test_saved_values_are_used_only_for_the_real_car(tmp_path):
    base = tmp_path / "config.yaml"
    base.write_text("control:\n  brake_look: 7.5\ncar:\n  port: 7\n")
    assert autotune.real_car_config(base) == str(base)
    result = {"gain": 0.3, "zero": 12.4, "delay": 0.21, "full_steer": 24.0, "trim": 3.0, "reversed": True}
    path = autotune.save(autotune.to_config(result, CarConfig()), base)
    assert autotune.real_car_config(base) == path
    car, ctl = load_car(path), load_control(path)
    assert (car.port, ctl.brake_look, ctl.look) == (7, 7.5, 2.0)            # the rest still comes from config.yaml
    assert car.throttle_start == 0x80 + 12 and car.throttle_max == 0x80 + 83 and car.steer_reversed
    assert ctl.steer_trim == -3.0                      # reversed steering mirrors the offset
    assert ctl.delay_s == 0.21 and ctl.full_speed == pytest.approx(21, abs=0.5)
    assert load_control(base).delay_s == 0.16
    assert not autotune.to_config(result, car)["car"]["steer_reversed"]          # measured again as reversed: turn it back


def test_a_slow_car_drives_as_fast_as_it_can():
    v = autotune.to_config({"gain": 0.05, "zero": 20, "delay": 0.2, "full_steer": 25, "trim": 0, "reversed": False}, CarConfig())
    assert v["car"]["throttle_max"] == 0xFF and v["control"]["speed_max"] == 100


@pytest.mark.parametrize("why", ["took over", "web page"])
def test_the_person_can_end_it_at_any_time(tmp_path, why):
    class Car(RecordingCar):
        range = (0x80, 0x99)

        def set_range(self, *new):
            old, self.range = self.range, new
            return old

        def set_steer_range(self, steps):
            return 64
    car, man, noise = Car(), ManualControl(timeout_s=0.3), np.random.default_rng(0)
    d = LiveDriver(lambda: (noise.integers(0, 255, (120, 160, 3), np.uint8), 0.0), car, fps=25, size=(160, 120),
                   out_root=str(tmp_path), safety=SafetyConfig(max_run_s=0), manual=man).start()
    seq = iter(range(1, 10000))

    def talk(seconds, speed=0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            man.set(50, speed, next(seq))
            time.sleep(0.03)
    try:
        talk(0.3)
        d.start_tune(autotune.AutoTuner())
        end = time.monotonic() + 10
        while car.last.speed == 0:
            assert time.monotonic() < end
            talk(0.05)
        if why == "took over":
            talk(0.3, speed=10)
            assert car.last.speed == 10                # the person drives now
        else:
            time.sleep(0.8)
            assert car.last.speed == 0
        assert not d.tuner.active and why in d.tuner.error
        assert car.range == (0x80, 0x99)               # full motor power is only for auto tune
    finally:
        d.stop()
        d.join(10)
