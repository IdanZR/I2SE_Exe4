"""python -m race.run --video recordings/samples/fpv.mp4 [--show] [--config configs/config.yaml]

Reads a video (or camera), finds the lane, draws the yellow center line + Wheel/Speed HUD,
and saves original.mp4, overlay.mp4 and log.csv into runs/<timestamp>/.
"""
import argparse
import time

import cv2
import numpy as np

from .car import CarInterface, NullCar, UdpCar, make_car
from .config import load_run
from .driver import Driver
from .logger import RunLogger
from .overlay import draw_overlay
from .sources import VideoSource


def process(source, cfg_path, out_root=None, name=None, show=False, max_frames=None, car: CarInterface | None = None):
    run_cfg = load_run(cfg_path)
    src = VideoSource(source, run_cfg.fps)
    driver = Driver(cfg_path, src.fps, replay=not isinstance(car, UdpCar))
    car = car or NullCar()
    times = []
    log = RunLogger(out_root or run_cfg.output_dir, src.fps, src.size, name)
    try:
        for i, frame in enumerate(src):
            if max_frames and i >= max_frames:
                break
            t0 = time.perf_counter()
            lane, wheel, speed = driver.step(frame)
            car.send(wheel, speed)
            over = draw_overlay(frame, lane, wheel, speed)
            times.append(time.perf_counter() - t0)
            log.write(frame, over, wheel, speed)
            if show:
                cv2.imshow("overlay (Q to quit)", over)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        car.close()
        log.close()
        src.close()
    ms = np.array(times) * 1000
    stats = {"frames": log.frame, "dir": log.dir, "mean_ms": float(ms.mean()) if ms.size else 0.0,
             "p95_ms": float(np.percentile(ms, 95)) if ms.size else 0.0}
    return stats


def main():
    ap = argparse.ArgumentParser(prog="python -m race.run")
    ap.add_argument("--video", required=True, help="video file, camera index or stream URL")
    ap.add_argument("--config", default="configs/config.yaml")
    ap.add_argument("--out", default=None, help="output root (default: runs/)")
    ap.add_argument("--car", default="null", help="null (default, video only) or udp (drives the real car)")
    ap.add_argument("--car-ip", default="172.16.11.1")
    ap.add_argument("--car-port", type=int, default=23458)
    ap.add_argument("--throttle-max", type=lambda x: int(x, 0), default=0x8A, help="UDP byte for Speed 100 %%")
    ap.add_argument("--show", action="store_true", help="live window (needs a display)")
    a = ap.parse_args()
    opts = {"ip": a.car_ip, "port": a.car_port, "throttle_max": a.throttle_max} if a.car == "udp" else {}
    s = process(a.video, a.config, a.out, show=a.show, car=make_car(a.car, **opts))
    print(f"{s['frames']} frames | processing {s['mean_ms']:.1f} ms/frame mean, {s['p95_ms']:.1f} ms p95 "
          f"(~{1000 / max(s['mean_ms'], 1e-9):.0f} FPS) | saved to {s['dir']}")


if __name__ == "__main__":
    main()
