"""Fast lap check of all tracks: python -m scripts.quick_laps [seconds] [key=value ...]   (control overrides, e.g. speed_max=60)"""
import sys

from race.config import load_control
from race.control import Controller
from race.drive_sim import drive, summary
from race.driver import Driver
from sim import TRACKS, FpvSim, SimConfig

CONFIG = "configs/config.yaml"


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 60
    control = load_control(CONFIG)
    for arg in sys.argv[2:]:
        key, value = arg.split("=")
        if not hasattr(control, key):
            raise SystemExit(f"unknown control option: {key}")
        setattr(control, key, float(value))
    cfg = SimConfig(width=424, height=238)
    for track in TRACKS:
        driver = Driver(CONFIG, cfg.fps, controller=Controller(control, cfg.fps))
        print(track, summary(drive(FpvSim(track, cfg), driver, seconds), seconds))


if __name__ == "__main__":
    main()
