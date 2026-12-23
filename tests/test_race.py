import csv

import cv2
import numpy as np
import pytest

from race.config import ControlConfig
from race.control import Controller
from race.logger import RunLogger
from race.overlay import YELLOW, draw_overlay
from race.run import process
from race.vision import LaneDetector, LaneResult
from scripts.eval_vision_sim import evaluate
from sim import FpvSim, SimConfig
from sim.__main__ import oracle

CFG = SimConfig(width=424, height=238)


@pytest.mark.parametrize("track,light", [("mat", 1.0), ("white", 1.0), ("mat", 0.55), ("white", 0.55)])
def test_vision_center_line_matches_ground_truth(track, light):
    r = evaluate(track, frames=150, brightness=light)
    assert r["err_px_median"] < 3 and r["err_px_p90"] < 10           # of a 640 px wide image
    assert r["lost_pct"] < 40                                        # a single picture; while driving the memory helps


def lane(bend=0.0, x=0.0, found=True):
    """Center line on the floor: starts at x, then bends to the right (+) or left (-)."""
    z = np.linspace(1, 8, 36)
    path = np.stack([x + bend * z**2 / 2, z], 1)
    return LaneResult(found, center=LaneDetector().to_image(path, 320, 180), path=path, frame_size=(320, 180), source="dashes")


def test_controller_steers_toward_the_line():
    right = Controller().update(lane(0.15))[0]
    left = Controller().update(lane(-0.15))[0]
    straight = Controller().update(lane())[0]
    assert right > 55 > 45 > left and abs(straight - 50) < 1
    assert Controller().update(lane(x=1.0))[0] > 55                  # the line is on our right: go right


def test_controller_clamps_and_slows_in_curves():
    w, s = Controller(ControlConfig(steer_gain=50, steer_smooth=0)).update(lane(0.3))
    assert w == 100 and 0 <= s <= 100
    fast, slow = Controller(), Controller()
    for _ in range(60):
        s_fast = fast.update(lane())[1]
        s_slow = slow.update(lane(0.2))[1]
    assert s_slow < s_fast


def test_controller_drives_on_from_memory_then_stops():
    c = Controller()
    for _ in range(20):
        c.update(lane())
    speeds = [c.update(LaneResult(False))[1] for _ in range(60)]
    assert speeds[3] > 0 and speeds[-1] == 0.0


def test_memory_moves_with_the_car():
    c = Controller(ControlConfig(delay_s=0.04))
    for _ in range(30):
        c.update(lane())
    seen = c.path[-1, 1]
    c.update(LaneResult(False))
    assert c.path[-1, 1] < seen - 0.1                                # the same floor point is closer one frame later


def test_wheel_offset_is_learned_on_a_straight():
    """If the car always needs some steering to follow a straight line, its wheels are crooked."""
    c = Controller()
    for _ in range(100):
        c.update(lane(x=0.3))
    assert c.trim > 1


def test_overlay_draws_yellow_line_and_hud():
    frame = np.full((180, 320, 3), 60, np.uint8)
    img = draw_overlay(frame, lane(0.1), 55, 60)
    yellow = np.all(img == YELLOW, axis=2)
    assert yellow[50:].any() and not np.array_equal(img[:44], frame[:44])


def test_logger_csv_schema(tmp_path):
    fr = np.zeros((90, 160, 3), np.uint8)
    with RunLogger(tmp_path, fps=25, size=(160, 90), name="r") as log:
        for i in range(10):
            log.write(fr, fr, 50 + i, 40.0)
    rows = list(csv.reader(open(tmp_path / "r" / "log.csv")))
    assert rows[0] == ["time", "frame", "wheel", "speed"] and len(rows) == 11
    assert rows[3] == ["0.080", "2", "52.0", "40.0"]
    assert (tmp_path / "r" / "original.mp4").exists() and (tmp_path / "r" / "overlay.mp4").exists()


def test_end_to_end_video_to_artifacts(tmp_path):
    path = str(tmp_path / "in.mp4")
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30, (CFG.width, CFG.height))
    sim = FpvSim("mat", CFG)
    sim.reset()
    for _ in range(90):
        vw.write(sim.step(*oracle(sim))[0])
    vw.release()
    s = process(path, "configs/config.yaml", str(tmp_path), name="run")
    rows = list(csv.reader(open(s["dir"] / "log.csv")))[1:]
    n_over = int(cv2.VideoCapture(str(s["dir"] / "overlay.mp4")).get(cv2.CAP_PROP_FRAME_COUNT))
    assert s["frames"] == len(rows) == n_over == 90
    assert all(0 <= float(r[2]) <= 100 and 0 <= float(r[3]) <= 100 for r in rows)
    assert s["mean_ms"] < 100                # generous: tests run in parallel. Real numbers: race.benchmark


def test_logger_never_overwrites_a_previous_run(tmp_path):
    a, b = RunLogger(tmp_path, size=(16, 16)), RunLogger(tmp_path, size=(16, 16))
    a.close(); b.close()
    assert a.dir != b.dir
