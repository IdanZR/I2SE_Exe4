"""Closed tracks as a top-down floor picture + the true center line.

`mat` is traced from the photo of the class mat, `white` from the class demo video of the hand-drawn white board (its far
end is outside the video, so that part is a guess). The others are made-up layouts, to check we do not fit one track only.
Points are photo pixels: x right, y down, in driving direction. 52 px = the road width of the mat = 19 cm.
"""
from dataclasses import dataclass

import cv2
import numpy as np

M_PER_PX = 0.19 / 52
STEP = 0.004             # center-line sample spacing (m)
MAT = [(72, 195), (72, 250), (72, 300), (71, 350), (71, 400), (78, 422), (102, 433), (125, 425), (150, 413), (195, 407),
       (230, 414), (262, 427), (285, 420), (298, 398), (298, 350), (292, 333), (280, 320), (262, 316), (200, 317),
       (145, 319), (131, 312), (128, 295), (128, 275), (137, 265), (200, 263), (248, 260), (261, 250), (262, 215),
       (258, 198), (246, 193), (200, 194), (165, 194), (153, 185), (151, 150), (152, 125), (160, 117), (178, 116),
       (205, 120), (240, 131), (262, 141), (275, 143), (284, 135), (286, 120), (285, 95), (277, 75), (258, 65),
       (200, 66), (150, 66), (100, 67), (82, 75), (74, 90), (72, 130)]
BOARD = [(91, 181), (98, 224), (101, 269), (105, 330), (110, 366), (120, 384), (143, 390), (179, 387), (223, 384),
         (252, 381), (270, 371), (282, 353), (283, 328), (279, 305), (268, 288), (248, 276), (221, 274), (191, 272),
         (173, 260), (166, 244), (169, 223), (178, 204), (194, 193), (213, 190), (233, 186), (250, 175), (261, 161),
         (264, 146), (260, 115), (248, 85), (225, 68), (170, 62), (120, 64), (98, 80), (90, 120)]
# name -> (points, style). "dark": dark mat, white dashes. "light": white board, black dashes.
TRACKS = {
    "mat": (MAT, "dark"),
    "white": (BOARD, "light"),
    "mat_mirror": ([(370 - x, y) for x, y in MAT], "dark"),            # every left turn becomes a right turn
    "white_mirror": ([(370 - x, y) for x, y in BOARD], "light"),
    "oval": ([(100, 90), (180, 75), (260, 90), (300, 160), (300, 300), (260, 370), (180, 385), (100, 370), (60, 300),
              (60, 160)][::-1], "dark"),
}
STYLES = {               # BGR colors and sizes in m, measured on the class videos
    "dark": dict(road=(58, 45, 42), line=(225, 225, 225), outside=(78, 70, 50), inside=(95, 170, 220), floor=(150, 170, 190),
                 width=0.19, dash=0.027, gap=0.024, dash_w=0.0085, edge_w=0.008),
    "light": dict(road=(205, 208, 200), line=(22, 20, 20), outside=(205, 208, 200), inside=(205, 208, 200), floor=(62, 68, 78),
                  width=0.115, dash=0.022, gap=0.024, dash_w=0.010, edge_w=0.007),
}


@dataclass
class Track:
    name: str
    style: str
    center: np.ndarray       # (N, 2) world points (m, y up), spacing STEP
    heading: np.ndarray      # (N,) tangent angle, radians
    curvature: np.ndarray    # (N,) signed 1/m, + = turning left
    length: float
    width: float
    texture: np.ndarray      # top-down BGR floor image
    origin: tuple            # world (x_min, y_max) of the texture's top-left corner
    ppm: float

    def world_to_px(self, x, y):
        return (x - self.origin[0]) * self.ppm, (self.origin[1] - y) * self.ppm


def _catmull_rom(p, per_seg=60):
    p = np.asarray(p, float)
    t = np.linspace(0, 1, per_seg, endpoint=False)[:, None]
    return np.vstack([0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
                      for a, b, c, d in zip(np.roll(p, 1, 0), p, np.roll(p, -1, 0), np.roll(p, -2, 0))])


def _resample(poly, step):
    closed = np.vstack([poly, poly[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))])
    grid = np.linspace(0, s[-1], int(s[-1] / step), endpoint=False)
    return np.stack([np.interp(grid, s, closed[:, 0]), np.interp(grid, s, closed[:, 1])], 1), s[-1]


def build_track(name="mat", ppm=700, markings=True) -> Track:
    if name not in TRACKS:
        raise ValueError(f"unknown track '{name}', choose from {list(TRACKS)}")
    pts, style = TRACKS[name]
    world = np.array(pts, float) * [M_PER_PX, -M_PER_PX]
    center, length = _resample(_catmull_rom(world), STEP)
    d = np.roll(center, -2, 0) - np.roll(center, 2, 0)
    heading = np.arctan2(d[:, 1], d[:, 0])
    k = 6
    dh = np.roll(heading, -k) - np.roll(heading, k)
    curvature = ((dh + np.pi) % (2 * np.pi) - np.pi) / (2 * k * STEP)
    x0, y0 = center.min(0) - 0.45
    x1, y1 = center.max(0) + 0.45
    tex = np.zeros((int((y1 - y0) * ppm), int((x1 - x0) * ppm), 3), np.uint8)
    tr = Track(name, style, center, heading, curvature, length, STYLES[style]["width"], tex, (x0, y1), ppm)
    _paint(tr, markings)
    return tr


def _paint(tr, markings):
    st, tex, n = STYLES[tr.style], tr.texture, len(tr.center)
    rng = np.random.default_rng(1)
    normal = np.stack([-np.sin(tr.heading), np.cos(tr.heading)], 1)          # left of the driving direction
    px = lambda p: np.round(np.stack(tr.world_to_px(p[..., 0], p[..., 1]), -1)).astype(np.int32)
    thick = lambda m: max(1, int(round(m * tr.ppm)))

    # floor of the room with some wood grain, then the mat / board on it
    grain = cv2.resize(rng.normal(0, 10, (tex.shape[0] // 3, tex.shape[1] // 60 + 1)).astype(np.float32), tex.shape[1::-1])
    tex[:] = np.clip(np.array(st["floor"], float) + grain[..., None], 0, 255)
    margin = tr.width / 2 + 0.035
    a, b = px(tr.center.min(0) - margin), px(tr.center.max(0) + margin)
    cv2.rectangle(tex, (int(a[0]), int(b[1])), (int(b[0]), int(a[1])), st["outside"], -1)
    c = px(tr.center)
    cv2.fillPoly(tex, [c], st["inside"])
    if tr.style == "dark":                                                   # bushes and a pond around the road
        for _ in range(45):
            q = tr.center[rng.integers(n)] + rng.normal(0, 0.16, 2)
            color = (60, 180, 70) if rng.random() < 0.8 else (225, 150, 60)
            for _ in range(5):
                cv2.circle(tex, tuple(int(v) for v in px(q + rng.normal(0, 0.012, 2))), thick(0.014), color, -1)
    cv2.polylines(tex, [c], True, st["road"], thick(tr.width), cv2.LINE_AA)

    if tr.style == "dark":
        for i in range(0, n, int(0.9 / STEP)):                               # grey direction arrows
            t = np.array([np.cos(tr.heading[i]), np.sin(tr.heading[i])])
            for side in (-1, 1):
                for j in range(4):
                    q = tr.center[i] + side * 0.25 * tr.width * normal[i] + j * 0.012 * t
                    arrow = np.array([q + 0.017 * normal[i], q + 0.012 * t, q - 0.017 * normal[i]])
                    cv2.polylines(tex, [px(arrow)], False, (112, 100, 90), thick(0.004), cv2.LINE_AA)
    # road edges; points of a tight inside curve that fall back onto the road are skipped
    curb = np.abs(tr.curvature) > 5
    for side in (-1, 1):
        edge = tr.center + side * tr.width / 2 * normal
        near = np.arange(-int(tr.width / STEP), int(tr.width / STEP) + 1)
        gap = np.linalg.norm(edge[:, None] - tr.center[(np.arange(n)[:, None] + near) % n], axis=2).min(1)
        ok = gap > 0.97 * tr.width / 2
        e = px(edge)
        for i in range(n):
            j = (i + 1) % n
            if ok[i] and ok[j]:
                red = tr.style == "dark" and curb[i] and (i // 5) % 2
                cv2.line(tex, tuple(map(int, e[i])), tuple(map(int, e[j])), (45, 45, 215) if red else st["line"],
                         thick(st["edge_w"]), cv2.LINE_AA)
        if tr.style == "dark":                                               # yellow-black blocks on the edge
            for i in range(int((0.5 + 0.3 * side) / STEP), n, int(1.7 / STEP)):
                for j in range(0, 24, 4):
                    m = (i + j) % n
                    cv2.line(tex, tuple(map(int, px(edge[m] - 0.012 * normal[m]))),
                             tuple(map(int, px(edge[m] + 0.012 * normal[m]))), (40, 200, 240), thick(0.009))
    if tr.style == "dark":                                                   # start line: two rows of checkers
        for r in range(2):
            for j, off in enumerate(np.arange(-tr.width / 2 + 0.008, tr.width / 2, 0.015)):
                i = r * 4
                color = (235, 235, 235) if (j + r) % 2 else (25, 25, 25)
                p = tr.center[i] + off * normal[i]
                q = tr.center[i + 4] + off * normal[i]
                cv2.line(tex, tuple(map(int, px(p))), tuple(map(int, px(q))), color, thick(0.013))
    if markings:                                                             # the dashed center line, slightly irregular
        s = 0.05 if tr.style == "dark" else 0.0
        while s < tr.length - st["dash"]:
            wob = 1 if tr.style == "dark" else rng.uniform(0.75, 1.3)
            i, j = int(s / STEP), int((s + st["dash"] * wob) / STEP)
            seg = c[np.arange(i, j + 1) % n]
            for p, q in zip(seg[:-1], seg[1:]):
                _bar(tex, p, q, thick(st["dash_w"]), st["line"])
            s += (st["dash"] + st["gap"]) * wob


def _bar(tex, p, q, w, color):
    """A line with square ends."""
    d = (q - p).astype(float)
    k = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-6) * w / 2
    cv2.fillPoly(tex, [np.round(np.array([p + k, q + k, q - k, p - k])).astype(np.int32)], color, cv2.LINE_AA)
