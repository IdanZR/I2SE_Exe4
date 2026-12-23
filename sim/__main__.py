"""python -m sim --track mat             # watch the oracle demo drive and save a video + snapshot
python -m sim --track mat --manual     # drive it yourself to get a feel (W/S speed, A/D steer, Q quit)
"""
import argparse
import time
from pathlib import Path

import cv2
import numpy as np

from .config import load_sim_config
from .env import FpvSim
from .track import STEP, TRACKS


def oracle(sim: FpvSim):
    """Cheating driver that reads ground truth (pure pursuit). Only used to prove the simulator works.
    The real driver uses nothing but camera frames."""
    c, n = sim.track.center, len(sim.track.center)
    look = 0.11
    tgt = c[(sim.idx + int(look / STEP)) % n]
    dx, dy = tgt[0] - sim.x, tgt[1] - sim.y
    alpha = np.arctan2(dy, dx) - sim.yaw
    alpha = (alpha + np.pi) % (2 * np.pi) - np.pi
    delta = np.arctan2(2 * sim.cfg.wheelbase_m * np.sin(alpha), look)  # + = left
    wheel = 50 - np.degrees(delta) / sim.cfg.max_steer_deg * 50
    ahead = np.abs(sim.track.curvature[(sim.idx + np.arange(0, int(0.3 / STEP), 5)) % n]).max()
    speed = float(np.clip(45 - 2.5 * ahead, 20, 45))
    return wheel, speed


def main():
    ap = argparse.ArgumentParser(prog="python -m sim")
    ap.add_argument("--track", default="mat", choices=list(TRACKS))
    ap.add_argument("--config", default="configs/config.yaml")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--out", default="runs/sim_demo")
    ap.add_argument("--manual", action="store_true")
    ap.add_argument("--show", action="store_true", help="open a window (needs a display)")
    a = ap.parse_args()
    sim = FpvSim(a.track, load_sim_config(a.config))
    frame = sim.reset()
    if a.manual:
        return manual(sim, frame)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    vw = cv2.VideoWriter(str(out / f"{a.track}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), sim.cfg.fps,
                         (sim.cfg.width, sim.cfg.height))
    for _ in range(int(a.seconds * sim.cfg.fps)):
        frame, info = sim.step(*oracle(sim))
        vw.write(frame)
        if a.show:
            cv2.imshow("sim", frame)
            cv2.waitKey(1)
        if _ == 150:
            cv2.imwrite(str(out / f"{a.track}.png"), frame)
    vw.release()
    print(f"track={a.track} laps={info['laps']} lap_times={[round(t, 1) for t in info['lap_times']]} "
          f"departures={info['departures']} -> {out}")


def manual(sim, frame):
    wheel, speed = 50.0, 0.0
    while True:
        cv2.imshow("sim (A/D steer, W/S speed, Q quit)", frame)
        k = cv2.waitKey(int(1000 / sim.cfg.fps)) & 0xFF
        wheel = {ord("a"): wheel - 10, ord("d"): wheel + 10}.get(k, 50 + (wheel - 50) * 0.8)
        speed = {ord("w"): speed + 5, ord("s"): speed - 5}.get(k, speed)
        wheel, speed = float(np.clip(wheel, 0, 100)), float(np.clip(speed, 0, 100))
        if k == ord("q"):
            break
        frame, info = sim.step(wheel, speed)
        if info["off_track"]:
            cv2.putText(frame, "OFF TRACK", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)


if __name__ == "__main__":
    main()
