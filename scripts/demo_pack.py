"""Demo pack: 1-minute autonomous runs, each with the artifact trio (original.mp4, overlay.mp4, log.csv) + metrics.json.

    python -m scripts.demo_pack                       # simulator: every track, 60 s  -> runs/demo_<time>/<track>/
    python -m scripts.demo_pack --tracks mat --seconds 20
Real-car runs use `python -m scripts.drive_real` and land in the same layout; add their metrics by hand in docs/06-demo-results.md.
"""
import argparse
import json
import time
from pathlib import Path

from race.drive_sim import drive, summary
from race.driver import Driver
from race.logger import RunLogger
from sim import FpvSim, TRACKS
from sim.config import load_sim_config


def main():
    ap = argparse.ArgumentParser(prog="python -m scripts.demo_pack")
    ap.add_argument("--tracks", nargs="+", default=list(TRACKS), choices=list(TRACKS))
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--config", default="configs/config.yaml")
    ap.add_argument("--out", default="runs")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    root = Path(a.out) / time.strftime("demo_%Y%m%d_%H%M%S")
    cfg = load_sim_config(a.config)
    rows = []
    for track in a.tracks:
        sim = FpvSim(track, cfg, seed=a.seed)
        stats = {}
        with RunLogger(root, cfg.fps, (cfg.width, cfg.height), name=track) as log:
            info = drive(sim, Driver(a.config, cfg.fps), a.seconds, log, stats=stats)
            res = {"track": track, **summary(info, a.seconds), "mean_ms": round(float(stats["ms"].mean()), 2),
                   "mean_lateral_cm": round(float(stats["lateral"].mean()) * 100, 1)}
            (log.dir / "metrics.json").write_text(json.dumps(res, indent=2))
        rows.append(res)
        print(f"{track}: {res['laps']} laps, best {min(res['lap_times_s'], default=float('nan')):.1f} s, "
              f"{res['departures']} departures")
    lines = ["| Track | Laps in %d s | Best lap (s) | Lane departures | Mean lateral error (cm) | ms/frame |" % a.seconds,
             "|---|---|---|---|---|---|"]
    for r in rows:
        best = f"{min(r['lap_times_s']):.1f}" if r["lap_times_s"] else "-"
        lines.append(f"| {r['track']} | {r['laps']} | {best} | {r['departures']} | {r['mean_lateral_cm']} | {r['mean_ms']} |")
    (root / "results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines), f"\n-> {root}")


if __name__ == "__main__":
    main()
