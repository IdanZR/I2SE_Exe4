"""Gate B regression: the camera-only driver must finish a lap in the lane on every track, also with a wrong delay and noise."""
import pytest

from race.drive_sim import drive
from race.driver import Driver
from sim import TRACKS, FpvSim, SimConfig

CONFIG = "configs/config.yaml"


@pytest.mark.parametrize("scenario", [{}, {"cmd_delay_frames": 5, "noise_sigma": 10}, {"steer_bias_deg": 4.0},
                                      {"max_steer_deg": 22.0}],
                         ids=["ideal", "200ms-delay+noise", "crooked-wheels", "weak-steering"])
@pytest.mark.parametrize("track", list(TRACKS))
def test_lap_under_60s_without_leaving_the_lane(track, scenario):
    cfg = SimConfig(width=424, height=238, **scenario)
    info = drive(FpvSim(track, cfg, seed=3), Driver(CONFIG, cfg.fps), 32)
    assert info["laps"] >= 1 and info["lap_times"][0] < 60
    assert info["departures"] == 0


def test_without_center_dashes_the_car_stops():
    cfg = SimConfig(width=424, height=238, markings=False)
    sim = FpvSim("white", cfg)
    drive(sim, Driver(CONFIG, cfg.fps), 6)
    assert sim.v < 0.01
