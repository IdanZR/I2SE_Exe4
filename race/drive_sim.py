"""python -m race.drive_sim --track mat [--seconds 60] [--show]

Fully autonomous run in the simulator: camera frame -> lane detection -> controller -> Wheel/Speed -> simulator.
Saves original.mp4 (what the car sees), overlay.mp4, log.csv, and metrics.json in runs/<timestamp>/.
"""
import argparse
import json
import time

import cv2
import numpy as np

from sim import FpvSim, TRACKS
from sim.config import load_sim_config

from .car import SimCar
from .driver import Driver
from .logger import RunLogger
from .overlay import draw_overlay


def drive(sim: FpvSim, driver: Driver, seconds=60.0, logger=None, show=False, stats=None):
    """Drive for `seconds` of simulated time. The only input to the driver is the camera frame.
    If `stats` is a dict it is filled with per-frame processing times (ms), |lateral error| (m) and lane-lost count."""
    ms, lat, lost = [], [], 0
    driver.reset()
    car = SimCar(sim).open()
    frame, info = car.frame, car.info
    for _ in range(int(seconds * sim.cfg.fps)):
        t0 = time.perf_counter()
        lane, wheel, speed = driver.step(frame)
        ms.append((time.perf_counter() - t0) * 1000)
        lost += not lane.found
        if logger or show:
            over = draw_overlay(frame, lane, wheel, speed)
            if logger:
                logger.write(frame, over, wheel, speed)
            if show:
                cv2.imshow("sim race (Q to quit)", over)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        car.send(wheel, speed)
        frame, info = car.frame, car.info
        lat.append(abs(info["lateral_error_m"]))
    if stats is not None:
        stats.update(ms=np.array(ms), lateral=np.array(lat), lost_frames=lost)
    return info


def summary(info, seconds):
    return {"laps": info["laps"], "lap_times_s": [round(t, 2) for t in info["lap_times"]],
            "departures": info["departures"], "distance_m": round(info["progress_m"], 1), "seconds": seconds}


def main():
    ap = argparse.ArgumentParser(prog="python -m race.drive_sim")
    ap.add_argument("--track", default="mat", choices=list(TRACKS))
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--config", default="configs/config.yaml")
    ap.add_argument("--out", default="runs")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    cfg = load_sim_config(a.config)
    sim = FpvSim(a.track, cfg, seed=a.seed)
    with RunLogger(a.out, cfg.fps, (cfg.width, cfg.height),
                   name=time.strftime("%Y%m%d_%H%M%S") + f"_sim_{a.track}") as log:
        info = drive(sim, Driver(a.config, cfg.fps), a.seconds, log, a.show)
        res = summary(info, a.seconds)
        (log.dir / "metrics.json").write_text(json.dumps({"track": a.track, **res}, indent=2))
    print(f"{a.track}: {res['laps']} laps in {a.seconds:.0f} s, lap times {res['lap_times_s']}, "
          f"lane departures {res['departures']} -> {log.dir}")


if __name__ == "__main__":
    main()
