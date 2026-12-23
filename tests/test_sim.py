import numpy as np
import pytest

from sim import TRACKS, FpvSim, SimConfig, build_track
from sim.__main__ import oracle


@pytest.fixture(scope="module")
def small_cfg():
    return SimConfig(width=160, height=90)


@pytest.mark.parametrize("name", list(TRACKS))
def test_track_is_drivable(name):
    t, c = build_track(name), SimConfig()
    turning_circle = c.wheelbase_m / np.tan(np.radians(c.max_steer_deg))
    room = (t.width - c.car_width_m) / 2                 # the car may cut a corner by this much
    assert 1 / np.percentile(np.abs(t.curvature), 98) + room > turning_circle
    assert 3 < t.length < 9


def test_frame_shape_and_dtype(small_cfg):
    sim = FpvSim("mat", small_cfg)
    frame, info = sim.step(50, 50)
    assert frame.shape == (90, 160, 3) and frame.dtype == np.uint8
    assert info["frame"] == 1


def test_inputs_are_clamped(small_cfg):
    sim = FpvSim("mat", small_cfg)
    for _ in range(60):
        sim.step(500, 500)
    assert 0 <= sim.v <= small_cfg.max_speed_mps + 1e-6
    assert abs(sim.steer) <= np.radians(small_cfg.max_steer_deg) + 1e-6


def test_right_wheel_turns_right(small_cfg):
    sim = FpvSim("mat", small_cfg)
    yaw0 = sim.yaw
    for _ in range(30):
        sim.step(70, 50)
    assert sim.yaw < yaw0


def test_same_seed_is_deterministic(small_cfg):
    a, b = FpvSim("mat", small_cfg, seed=1), FpvSim("mat", small_cfg, seed=1)
    for _ in range(10):
        fa, _ = a.step(55, 40)
        fb, _ = b.step(55, 40)
    assert np.array_equal(fa, fb)


def test_driving_straight_off_the_road_is_detected(small_cfg):
    sim = FpvSim("mat", small_cfg)
    for _ in range(300):
        _, info = sim.step(50, 60)
    assert info["off_track"] and info["departures"] >= 1


@pytest.mark.parametrize("name", list(TRACKS))
def test_oracle_completes_a_lap_in_lane(name, small_cfg):
    sim = FpvSim(name, small_cfg)
    info = {}
    for _ in range(45 * small_cfg.fps):
        _, info = sim.step(*oracle(sim))
        if info["laps"] >= 1:
            break
    assert info["laps"] >= 1 and info["lap_times"][0] < 60 and info["departures"] == 0
