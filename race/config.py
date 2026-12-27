from dataclasses import dataclass, fields
from pathlib import Path

import yaml


@dataclass
class VisionConfig:
    # camera (measured on the class FPV videos); floor unit = camera height above the floor
    proc_width: int = 424            # frames are shrunk to this width for speed
    horizon: float = 0.49            # image row of the horizon (fraction of the height)
    focal: float = 0.55              # focal length as a fraction of the image width (0.55 = 85 degrees)
    max_z: float = 12.0              # look this far ahead (camera heights)
    # paint
    paint_level: float = 0.45        # how far a pixel must be from road color to paint color (0..1)
    min_contrast: int = 40           # less gray-level contrast than this = no paint visible
    # dashes of the center line (camera heights)
    dash_min: float = 0.2
    dash_max: float = 1.6
    dash_width: float = 0.45
    step: float = 1.3                # usual distance between two dashes
    step_min: float = 0.6
    step_max: float = 2.3
    crowded: float = 0.95            # two more blobs closer than this = start-line tiles or an arrow, not a dash
    max_turn: float = 0.9            # radians between two dashes
    max_zigzag: float = 0.8          # radians the turn may change from one dash to the next
    start_z: float = 7.0             # the first dash must be closer than this
    max_start: float = 1.6           # reject a first dash that is this unlikely
    edge_below: float = 4.0          # use the road edge when the remembered line ends closer than this
    cross_cost: float = 0.7          # extra when an edge line or curb lies between the car and the first dash


@dataclass
class ControlConfig:
    # the car, in camera heights (3.8 cm). Measure on the real car: docs/07-real-car.md
    delay_s: float = 0.16            # from the camera image to the wheels turning: video + WiFi + servo (scripts/latency.py)
    full_speed: float = 21.0         # camera heights per second at Speed 100 %
    full_steer_deg: float = 27.0     # wheel angle at Wheel 100 %
    wheelbase: float = 1.1
    camera_ahead: float = 0.8        # camera ahead of the rear axle
    # steering
    look: float = 3.2                # aim at the center line this far ahead. Shorter = tighter but nervous
    steer_gain: float = 1.0          # raise it if the car always turns too little
    steer_smooth: float = 0.2        # 0 = none, closer to 1 = slower
    camera_side: float = 0.0         # the camera looks past the middle: the line really is this much further to the left (camera heights)
    outside: float = 0.0             # enter a bend this much towards its outer side
    steer_rate: float = 0.0          # most % the wheel may move per second (0 = no limit): one wrong picture cannot throw it over
    steer_trim: float = 0.0          # wheel offset in % if the car does not drive straight at 50
    trim_rate: float = 0.8           # how fast that offset is learned on straights (0 = never)
    trim_max: float = 20.0
    # speed
    speed_max: float = 55.0          # % on straights
    speed_min: float = 22.0          # % in the sharpest curves
    brake_look: float = 8.2          # look this far ahead for curves
    brake_gain: float = 1.35         # how early and hard to slow down
    accel_per_s: float = 100.0       # max speed increase per second (braking is immediate)
    sight: float = 0.0               # seeing less of the line than this: no faster than in a bend (0 = off)
    lost_stop_s: float = 1.0         # keep driving on the remembered line this long, then stop


@dataclass
class CarConfig:
    ip: str = "172.16.11.1"
    port: int = 23458
    throttle_start: int = 0x80       # throttle byte of the slowest speed that really moves the car (find it: car_check speed)
    throttle_max: int = 0x8A         # throttle byte for Speed 100 %. Raise it step by step
    manual_throttle_max: int = 0xC0  # the same for manual driving on the web page (0x8A is very slow)
    steer_reversed: bool = False     # True if the wheels turn to the wrong side
    steer_range: int = 64            # steering byte = 0x80 -+ this at Wheel 0 / 100 %. The course's script used 64; 127 is all there is
    cruise: bool = False             # autonomous: measure the speed with the camera and correct the motor power (race/cruise.py)


@dataclass
class SafetyConfig:
    video_timeout_s: float = 0.5     # no new camera frame for this long -> Speed 0 (lost-video watchdog)
    max_run_s: float = 60.0          # a run ends by itself after this long; 0 = no limit
    heartbeat_hz: float = 20.0       # the car is re-sent the stop command at least this often while video is lost


@dataclass
class RunConfig:
    fps: float = 25.0                # used only if the source does not report a frame rate
    output_dir: str = "runs"


def _load(cls, section, path):
    cfg = cls()
    if path and Path(path).exists():
        content = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if "base" in content:                                # real_car.yaml: only the differences to another file
            cfg = _load(cls, section, Path(path).with_name(content["base"]))
        data = content.get(section, {})
        names = {f.name for f in fields(cls)}
        for k, v in data.items():
            if k not in names:
                raise ValueError(f"unknown option in '{section}': {k}")
            setattr(cfg, k, type(getattr(cfg, k))(v))
    return cfg


def load_vision(path=None):
    return _load(VisionConfig, "vision", path)


def load_control(path=None):
    return _load(ControlConfig, "control", path)


def load_run(path=None):
    return _load(RunConfig, "run", path)


def load_safety(path=None):
    return _load(SafetyConfig, "safety", path)


def load_car(path=None):
    return _load(CarConfig, "car", path)
