import time
from pathlib import Path

import numpy as np

from race.car import RecordingCar, SimCar
from race.config import SafetyConfig
from race.live import LiveDriver
from sim import FpvSim


def _sim_driver(tmp_path, safety=None, car=None):
    car = car or SimCar(FpvSim("mat", seed=0))
    car.open()
    return LiveDriver(lambda: (car.frame, 0.0), car, fps=60, out_root=str(tmp_path), safety=safety), car


def test_run_stops_itself_and_leaves_car_stopped(tmp_path):
    d, car = _sim_driver(tmp_path, SafetyConfig(max_run_s=2))
    d.start()
    d.join(20)
    st, jpg = d.snapshot()
    assert st["status"] == "finished" and st["frames"] > 5 and jpg
    assert (car.last.wheel, car.last.speed) == (50.0, 0.0)
    assert (d.state["dir"] and (tmp_path / Path(d.state["dir"]).name / "log.csv").exists())


def test_stop_button(tmp_path):
    d, _ = _sim_driver(tmp_path, SafetyConfig(max_run_s=0))
    d.start()
    time.sleep(0.4)
    d.stop()
    d.join(10)
    assert d.state["status"] == "stopped" and not d.running


def test_lost_video_watchdog_stops_the_car(tmp_path):
    car = RecordingCar()
    frame = np.zeros((360, 640, 3), np.uint8)
    age = {"v": 0.0}
    d = LiveDriver(lambda: (frame, age["v"]), car, fps=60, out_root=str(tmp_path),
                   safety=SafetyConfig(video_timeout_s=0.2, max_run_s=0))
    d.start()
    time.sleep(0.3)
    age["v"] = 5.0                                     # the camera froze
    time.sleep(0.4)
    assert "video lost" in d.state["status"]
    assert car.sent[-1].speed == 0.0 and car.sent[-1].wheel == 50.0
    d.stop()
    d.join(10)


def test_error_in_the_loop_stops_the_car(tmp_path):
    car = RecordingCar()

    def boom():
        raise RuntimeError("camera exploded")

    d = LiveDriver(boom, car, fps=60, out_root=str(tmp_path))
    d.start()
    d.join(10)
    assert d.state["status"] == "error" and "camera exploded" in d.state["error"]
    assert car.last.speed == 0.0


def test_a_frame_is_processed_once_and_the_heartbeat_goes_on(tmp_path):
    car, frame = RecordingCar(), np.zeros((360, 640, 3), np.uint8)
    d = LiveDriver(lambda: (frame, 0.0), car, fps=25, out_root=str(tmp_path), safety=SafetyConfig(max_run_s=0.6), paced=False)
    d.start()
    d.join(10)
    assert d.state["frames"] == 1 and len(car.sent) > 5


def test_slow_saving_does_not_slow_down_driving(tmp_path, monkeypatch):
    """Commands must keep going out even if the disk needs 0.2 s per frame."""
    from race.logger import RunLogger
    write = RunLogger.write
    monkeypatch.setattr(RunLogger, "write", lambda *a: (time.sleep(0.2), write(*a)))
    car = RecordingCar()
    d = LiveDriver(lambda: (np.zeros((120, 160, 3), np.uint8), 0.0), car, fps=25, size=(160, 120), out_root=str(tmp_path),
                   safety=SafetyConfig(max_run_s=1.0))
    d.start()
    time.sleep(1.0)
    assert len(car.sent) > 12
    d.join(20)
    assert d.state["status"] == "finished"


def test_manual_commands_reach_the_car_between_frames_and_run_out(tmp_path):
    from race.manual import ManualControl
    car, frame, man = RecordingCar(), np.zeros((120, 160, 3), np.uint8), ManualControl(timeout_s=0.3)
    d = LiveDriver(lambda: (frame, 0.0), car, size=(160, 120), out_root=str(tmp_path), safety=SafetyConfig(max_run_s=1.2),
                   paced=False, manual=man)
    d.start()
    time.sleep(0.4)
    man.set(80, 30, 1)
    d.join(10)
    speeds = [c.speed for c in car.sent]
    assert 30 in speeds and speeds[-1] == 0
    assert speeds[len(speeds) - speeds[::-1].index(30)] == 0 and sum(s == 30 for s in speeds) < 12      # stopped after 0.3 s
