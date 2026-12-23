"""Accuracy of the detected center line in simulator video, compared with the true one: python -m scripts.eval_vision_sim

The perfect "oracle" drives, so the camera sees the whole track; the detector only gets the pictures.
"""
import time

import numpy as np

from race.vision import LaneDetector
from sim import TRACKS, FpvSim, SimConfig
from sim.__main__ import oracle


def center_errors(lane, truth):
    """Distance (px) of every detected point to the true line. Points beyond the end of the known truth are skipped."""
    if not lane.found or len(truth) < 5:
        return []
    c = lane.center[lane.center[:, 1] > truth[:, 1].min()]
    return [float(np.linalg.norm(truth - p, axis=1).min()) for p in c]


def evaluate(track, frames=500, **sim_options):
    sim, det = FpvSim(track, SimConfig(width=640, height=360, **sim_options)), LaneDetector()
    errs, lost, ms, frame = [], 0, [], sim.reset()
    for _ in range(frames):
        t = time.perf_counter()
        lane = det.detect(frame)
        ms.append(1000 * (time.perf_counter() - t))
        lost += not lane.found
        errs += center_errors(lane, sim.center_in_image())
        frame, _ = sim.step(*oracle(sim))
    return {"track": track, "lost_pct": round(100 * lost / frames, 1), "err_px_median": round(float(np.median(errs)), 1),
            "err_px_p90": round(float(np.percentile(errs, 90)), 1), "ms": round(float(np.mean(ms)), 1)}


if __name__ == "__main__":
    for name in TRACKS:
        print(evaluate(name))
