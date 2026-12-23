import csv

import cv2
import numpy as np

from race.benchmark import COLUMNS, SCENARIOS, fast_sim_config, metrics_row, sim_benchmark, video_benchmark
from race.calibrate import calibrate
from race.logger import RunLogger
from race.tune import SPACE, evaluate
from race.config import ControlConfig
from sim import SimConfig


def test_metrics_row_math():
    info = {"laps": 3, "lap_times": [10.0, 9.0, 11.0], "departures": 1}
    stats = {"ms": np.array([1.0, 2.0, 3.0]), "lateral": np.array([0.01, 0.02, 0.03]), "lost_frames": 1}
    r = metrics_row("oval", "ideal", info, stats, 30)
    assert r["laps_per_min"] == 6.0 and r["best_lap_s"] == 9.0 and r["mean_lap_s"] == 10.0
    assert r["lat_err_mean_cm"] == 2.0 and abs(r["lane_lost_pct"] - 33.33) < 0.01 and r["proc_fps"] == 500
    assert set(r) == set(COLUMNS)


def test_every_scenario_is_a_valid_sim_config():
    for name, over in SCENARIOS.items():
        assert all(hasattr(SimConfig(), k) for k in over), name
    assert fast_sim_config(SimConfig(), brightness=0.5).brightness == 0.5


def test_sim_benchmark_runs_and_reports():
    r = sim_benchmark(("mat", "ideal", 8, "configs/config.yaml", 0, False))
    assert r["departures"] == 0 and r["proc_fps"] > 5 and r["lane_lost_pct"] < 30


def test_tuner_evaluation_scores_distance_minus_penalties():
    params = {k: getattr(ControlConfig(), k) for k in SPACE}
    _, score, dist, dep = evaluate((params, ["ideal"], ["mat"], 6, "configs/config.yaml", [0]))
    assert dep == 0 and score == dist > 1


def make_clip(path, fps, n=60):
    from sim import FpvSim
    from sim.__main__ import oracle
    sim = FpvSim("white", SimConfig(width=424, height=238))
    sim.reset()
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (424, 238))
    for _ in range(n):
        vw.write(sim.step(*oracle(sim))[0])
    vw.release()


def test_video_benchmark_and_calibration(tmp_path):
    make_clip(tmp_path / "c.mp4", 30, n=100)
    r = video_benchmark(tmp_path / "c.mp4", "configs/config.yaml")
    assert r["frames"] == 100 and r["lane_found_pct"] > 90
    cal = calibrate(str(tmp_path / "c.mp4"), "configs/config.yaml")
    assert cal["found_pct"] > 75 and abs(cal["horizon"] - 0.49) < 0.04 and cal["sample"] is not None


def test_csv_time_column_follows_video_frame_rate(tmp_path):
    """The CSV is sampled at the original frame rate: time of row i is i / fps, for any fps."""
    from race.run import process
    for fps in (15, 24, 30, 60):
        make_clip(tmp_path / f"{fps}.mp4", fps, n=30)
        s = process(str(tmp_path / f"{fps}.mp4"), "configs/config.yaml", str(tmp_path), name=f"r{fps}")
        rows = list(csv.DictReader(open(s["dir"] / "log.csv")))
        assert len(rows) == 30
        assert all(abs(float(r["time"]) - int(r["frame"]) / fps) < 1e-3 for r in rows)
        cap = cv2.VideoCapture(str(s["dir"] / "overlay.mp4"))
        assert abs(cap.get(cv2.CAP_PROP_FPS) - fps) < 0.5
