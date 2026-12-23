"""Pinhole camera low over the floor: maps every image pixel to a point on the ground (computed once)."""
import numpy as np


class GroundCamera:
    """Car frame: X forward, Y left. The camera looks straight ahead, so the horizon is one image row."""

    def __init__(self, cfg):
        W, H = cfg.width, cfg.height
        self.f = cfg.focal * W
        u, v = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
        below = v - cfg.horizon * H
        self.ground = below > 1
        d = np.where(self.ground, below, 1)
        ahead = self.f * cfg.cam_height_m / d
        self.X = cfg.cam_forward_m + ahead
        self.Y = -(u - W / 2) * cfg.cam_height_m / d
        self.ground &= ahead < cfg.view_range_m
        self.first_row = int(np.argmax(self.ground.any(1)))       # the room is above this row
