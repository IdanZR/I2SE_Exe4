from dataclasses import dataclass, fields
from pathlib import Path

import yaml


@dataclass
class SimConfig:
    """All simulator numbers in one place (meters, seconds, degrees). Override via configs/config.yaml -> `sim:`."""

    # camera, measured on the class FPV videos (horizon, focal). The height sets the scale: a 19 cm road looks 5 heights wide
    width: int = 640
    height: int = 360
    focal: float = 0.55              # fraction of the image width (0.55 = 85 degrees field of view)
    horizon: float = 0.49            # image row of the horizon, fraction of the height
    cam_height_m: float = 0.038
    cam_forward_m: float = 0.03      # camera ahead of the rear axle
    view_range_m: float = 3.0
    noise_sigma: float = 4.0         # sensor noise (0 = off)
    motion_blur: float = 0.6         # part of the frame time the shutter is open; the real videos blur a lot in turns
    vignette: float = 0.25           # darker image corners
    brightness: float = 1.0          # global light level (0.5 = dim room)
    shadow_strength: float = 0.0     # 0..1: dark diagonal shadow bands lying on the floor
    glare_strength: float = 0.0      # 0..1: bright light reflection blob on the floor
    markings: bool = True            # False = no center dashes
    # car (kinematic bicycle with actuator lag). ESTIMATES for a 7 cm toy car: measure and update
    wheelbase_m: float = 0.042
    max_steer_deg: float = 27.0
    max_speed_mps: float = 0.8       # speed 100 %
    steer_tau_s: float = 0.06        # servo lag
    speed_tau_s: float = 0.15        # motor lag
    steer_bias_deg: float = 0.0      # wheels not straight at 50 %
    car_width_m: float = 0.03        # the whole car has to stay between the edge lines
    px_per_m: int = 700              # resolution of the floor picture
    fps: int = 25                    # same as the real camera
    cmd_delay_frames: int = 3        # video + WiFi delay: 3 frames = 120 ms. Measure with scripts/latency.py
    substeps: int = 4                # physics steps per rendered frame


def load_sim_config(path=None) -> SimConfig:
    cfg = SimConfig()
    if path and Path(path).exists():
        data = (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("sim", {})
        names = {f.name for f in fields(SimConfig)}
        for k, v in data.items():
            if k not in names:
                raise ValueError(f"unknown sim option: {k}")
            setattr(cfg, k, type(getattr(cfg, k))(v))
    return cfg
