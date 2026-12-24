"""FPV simulator: step(wheel, speed) -> camera frame + ground-truth info."""
from collections import deque

import cv2
import numpy as np

from .camera import GroundCamera
from .config import SimConfig
from .track import STEP, build_track


class FpvSim:
    """Wheel and speed are percentages (50 = straight, speed 0..100), exactly like the real car interface."""

    def __init__(self, track="mat", cfg: SimConfig | None = None, seed=0):
        self.cfg = cfg or SimConfig()
        self.track = build_track(track, self.cfg.px_per_m, self.cfg.markings)
        self.cam = GroundCamera(self.cfg)
        self.rng = np.random.default_rng(seed)
        self.dt = 1.0 / self.cfg.fps
        self.room = _room(self.cfg)
        h, w = self.cfg.height, self.cfg.width
        yy, xx = np.mgrid[0:h, 0:w]
        self._vignette = (1 - self.cfg.vignette * ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2) * 2)[..., None].astype(np.float32)
        self.reset()

    # -- state ---------------------------------------------------------
    def reset(self):
        c = self.track
        self.x, self.y = c.center[0]
        self.yaw = c.heading[0]
        self.v = 0.0
        self.steer = 0.0
        self.yaw_rate = 0.0
        self._pending = deque([(50.0, 0.0)] * self.cfg.cmd_delay_frames)
        self.frame_idx = 0
        self.t = 0.0
        self.idx = 0
        self.cum_s = 0.0
        self.laps = 0
        self.lap_times = []
        self._lap_start = 0.0
        self.off_track = False
        self.departures = 0
        return self.render()

    def step(self, wheel, speed, reverse=False):
        cfg = self.cfg
        self._pending.append((float(np.clip(wheel, 0, 100)), float(np.clip(speed, 0, 100)) * (-1 if reverse else 1)))
        wheel, speed = self._pending.popleft()
        steer_cmd = np.radians((wheel - 50) / 50 * cfg.max_steer_deg + cfg.steer_bias_deg)  # + = right
        v_cmd = speed / 100 * cfg.max_speed_mps
        h = self.dt / cfg.substeps
        for _ in range(cfg.substeps):
            self.steer += (steer_cmd - self.steer) * min(1, h / cfg.steer_tau_s)
            self.v += (v_cmd - self.v) * min(1, h / cfg.speed_tau_s)
            self.yaw_rate = -self.v / cfg.wheelbase_m * np.tan(self.steer)  # right steer -> yaw decreases
            self.yaw += self.yaw_rate * h
            self.x += self.v * np.cos(self.yaw) * h
            self.y += self.v * np.sin(self.yaw) * h
        self.t += self.dt
        self.frame_idx += 1
        self._update_progress()
        return self.render(), self.info()

    # -- ground truth --------------------------------------------------
    def _update_progress(self):
        c, n = self.track.center, len(self.track.center)
        window = (self.idx + np.arange(-40, 41)) % n
        d = np.hypot(c[window, 0] - self.x, c[window, 1] - self.y)
        j = int(np.argmin(d))
        new_idx = int(window[j])
        delta = (new_idx - self.idx + n // 2) % n - n // 2
        self.cum_s += delta * STEP
        self.idx = new_idx
        self.dist = float(d[j])
        was_off = self.off_track
        self.off_track = self.dist > (self.track.width - self.cfg.car_width_m) / 2   # part of the car is over the line
        if self.off_track and not was_off:
            self.departures += 1
        if self.cum_s >= (self.laps + 1) * self.track.length:
            self.laps += 1
            self.lap_times.append(self.t - self._lap_start)
            self._lap_start = self.t

    def info(self):
        c = self.track
        i = self.idx
        nx, ny = -np.sin(c.heading[i]), np.cos(c.heading[i])
        lateral = (self.x - c.center[i, 0]) * nx + (self.y - c.center[i, 1]) * ny  # + = left of center
        herr = (self.yaw - c.heading[i] + np.pi) % (2 * np.pi) - np.pi
        return {"time": self.t, "frame": self.frame_idx, "laps": self.laps, "lap_times": list(self.lap_times),
                "off_track": self.off_track, "departures": self.departures, "lateral_error_m": float(lateral),
                "heading_error_rad": float(herr), "speed_mps": self.v, "progress_m": self.cum_s}

    def center_in_image(self, z_max=0.45):
        """True center line in the camera image: (N,2) pixel x,y, nearest first. For benchmarks only."""
        c, cfg = self.track.center, self.cfg
        d = c[(self.idx + np.arange(0, int(z_max / STEP))) % len(c)] - [self.x, self.y]
        cy, sy = np.cos(self.yaw), np.sin(self.yaw)
        ahead = cy * d[:, 0] + sy * d[:, 1] - cfg.cam_forward_m
        left = -sy * d[:, 0] + cy * d[:, 1]
        keep = ahead > 0.02
        k = self.cam.f / ahead[keep]
        return np.stack([cfg.width / 2 - left[keep] * k, cfg.horizon * cfg.height + cfg.cam_height_m * k], 1)

    # -- rendering -----------------------------------------------------
    def render(self):
        cam, tr, cfg = self.cam, self.track, self.cfg
        cy, sy = np.cos(self.yaw), np.sin(self.yaw)
        wx = self.x + cy * cam.X - sy * cam.Y
        wy = self.y + sy * cam.X + cy * cam.Y
        mx, my = tr.world_to_px(wx, wy)
        img = cv2.remap(tr.texture, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR,
                        borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        if cfg.shadow_strength > 0:      # shadow bands are fixed on the floor, so they sweep past as the car drives
            band = ((wx * 0.8 + wy * 0.6) % 0.5) < 0.16
            img *= (1 - cfg.shadow_strength * band)[..., None]
        top = cam.first_row              # the room: a panorama that turns with the car
        # which direction does every column look at? (a real camera: more degrees per pixel in the middle than at the sides)
        look = np.arctan((np.arange(cfg.width) - cfg.width / 2) / (cfg.focal * cfg.width)) - self.yaw
        x = look / (2 * np.pi) * self.room.shape[1]
        i, part = np.floor(x).astype(int), (x % 1)[None, :, None].astype(np.float32)
        img[:top] = self.room[:top].take(i, 1, mode="wrap") * (1 - part) + self.room[:top].take(i + 1, 1, mode="wrap") * part
        if cfg.glare_strength > 0:       # a soft bright spot on the floor ahead (ceiling light reflection)
            h, w = img.shape[:2]
            yy, xx = np.mgrid[0:h, 0:w]
            blob = np.exp(-(((xx - 0.65 * w) / (0.12 * w)) ** 2 + ((yy - 0.75 * h) / (0.10 * h)) ** 2))
            img += (255 * cfg.glare_strength * blob)[..., None]
        img *= self._vignette * cfg.brightness
        blur = int(abs(self.yaw_rate) * self.dt * cfg.motion_blur * cam.f)
        img = cv2.blur(img, (max(3, blur | 1), 3))
        if cfg.noise_sigma > 0:
            img += self.rng.normal(0, cfg.noise_sigma, img.shape)
        return np.clip(img, 0, 255).astype(np.uint8)


def _room(cfg):
    """A made-up classroom (walls, tables, doors) as a 360 degree strip. Only there to distract the vision code."""
    rng = np.random.default_rng(3)
    h, w = int(cfg.height * cfg.horizon) + 12, int(2 * np.pi * cfg.focal * cfg.width)
    room = np.full((h, w, 3), (175, 190, 195), np.uint8)
    for _ in range(45):
        x, bw = int(rng.integers(w)), int(rng.integers(w // 80, w // 12))
        y = int(rng.integers(0, h - 10))
        color = [(60, 60, 65), (90, 140, 180), (235, 235, 235), (40, 40, 45), (110, 125, 135)][int(rng.integers(5))]
        cv2.rectangle(room, (x, y), (x + bw, h if rng.random() < 0.6 else y + h // 4), color, -1)
    return room.astype(np.float32)
