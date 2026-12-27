"""Center-line detection from one FPV frame. Works on both class tracks: dark mat / white dashes, white board / black dashes.

1. Is the road dark or light? Mark the pixels that stand out from it and have no color (paint, not grass or curbs).
2. Every small blob is projected onto the floor (flat-floor camera model). Blobs the size of a dash are kept.
3. Dashes are chained, one after the other, into the center line that starts in front of the car. A chain may not cross
   anything that is not road (edge line, curb, grass), so the line of a neighbouring lane is not taken by mistake.
4. In a sharp turn the dashes leave the picture. Then the outer road edge, which stays visible in front of the car, gives
   the line: half a road width inside it. That width is learned while driving.

Floor units: 1 = camera height above the floor (about 3-4 cm). x = right, z = forward. No real-world scale is needed.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np

from .config import VisionConfig


K3, K5 = np.ones((3, 3), np.uint8), np.ones((5, 5), np.uint8)


@dataclass
class LaneResult:
    found: bool
    center: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))  # (N,2) x,y in full-res pixels, near -> far
    path: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))    # (N,2) x,z on the floor, near -> far
    frame_size: tuple = (0, 0)
    source: str = "none"             # dashes / edge / none


class LaneDetector:
    def __init__(self, cfg: VisionConfig | None = None):
        self.cfg = cfg or VisionConfig()
        self.reset()

    def reset(self):
        self.dark_road = None            # True: dark road with light paint
        self._votes = 0.0
        self.color = None                # color of the road (BGR), remembered while driving
        self.tinted = False              # a board with a color of its own (pink)
        self.off_road = 0.0
        self.half_road = None            # learned distance from the center line to the road edge
        self.dashes = np.empty((0, 2))   # dashes of the last line, on the floor (used by race.calibrate)
        self.prev = None                 # where the line is expected, on the floor

    # -- camera model ----------------------------------------------------
    def to_floor(self, px, w, h):
        c = self.cfg
        d = np.maximum(px[:, 1] - c.horizon * h, 1e-3)
        return np.stack([(px[:, 0] - w / 2) / d, c.focal * w / d], 1)

    def to_image(self, pts, w, h):
        c = self.cfg
        d = c.focal * w / np.maximum(pts[:, 1], 1e-3)
        return np.stack([w / 2 + pts[:, 0] * d, c.horizon * h + d], 1)

    # -- step 1: paint pixels ----------------------------------------------
    def white_balance(self, roi):
        """The class boards are pink: with that color removed they look like the white one."""
        w = roi.shape[1]
        now = np.maximum(np.median(roi[len(roi) // 3:, w // 6:-w // 6].reshape(-1, 3), axis=0), 1)
        if self.color is None:
            self.color = now
        elif np.abs(now / self.color - 1).max() < 0.25:        # else the floor or a curb fills the picture: keep the color we know
            self.color = 0.95 * self.color + 0.05 * now
        road = self.color
        much = np.clip((road.max() - 90) / 30, 0, 1)          # bright roads only: the dark mat (about 55) works without it
        gain = 1 + much * (np.minimum(road.max() / road, 2.5) - 1)
        self.tinted = gain.max() > 1.4
        return np.clip(roi * gain, 0, 255).astype(np.uint8)

    def paint_mask(self, small):
        c = self.cfg
        h, w = small.shape[:2]
        top = int(c.horizon * h + c.focal * w / c.max_z)
        roi = small[top:]
        if self._votes < 5:                                   # surely the dark mat: in its turns grass and curbs fill the picture
            roi = self.white_balance(roi)
        lo, hi = roi.min(2), roi.max(2)
        near = lo[len(lo) // 3:, w // 6:-w // 6]
        p2, med, p98 = np.percentile(near, (2, 50, 98))
        # Dark or light road? Three hints: its brightness, paint is the minority color, paint is thin (a shadow is not)
        k = np.ones((1, w // 6), np.uint8)
        light, dark = (float(cv2.morphologyEx(near, op, k).mean()) for op in (cv2.MORPH_TOPHAT, cv2.MORPH_BLACKHAT))
        hint = np.tanh((95 - med) / 30) + (0.2 if p98 - med > med - p2 else -0.2) + 0.5 * (light - dark) / max(light + dark, 1.0)
        self._votes = 0.9 * self._votes + hint
        self.dark_road = bool(self._votes > 0)
        if self.dark_road:                                    # light, colorless paint: even its darkest channel is bright
            v, road, line = lo, med, max(np.percentile(lo, 98), p98)
        else:                                                 # black paint: even its brightest channel is dark
            v = 255 - hi
            road, line = np.percentile(v[len(v) // 3:], (50, 99.7))      # a few thin pen lines are enough
        if line - road < c.min_contrast:
            return np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        # road level around every pixel: thin bright things are erased, shadows stay
        local = np.minimum(cv2.morphologyEx(v, cv2.MORPH_OPEN, np.ones((1, w // 6), np.uint8), borderType=cv2.BORDER_REPLICATE),
                           cv2.morphologyEx(v, cv2.MORPH_OPEN, np.ones((h // 6, 1), np.uint8), borderType=cv2.BORDER_REPLICATE)).astype(float)
        m = v > local + np.maximum(c.paint_level * (line - local), 0.6 * c.min_contrast)
        if not self.dark_road:                                # hand-drawn edge lines are faint in places: close the small breaks
            m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((1, 7), np.uint8)) > 0
        out, barrier = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        out[top:] = m
        self.off_road = 0.0                                   # how much of the ground right in front of the car is not road
        # not road: paint, and on the dark mat also anything bright and colorful (grass, sand, yellow blocks, curbs)
        barrier[top:] = m
        if self.dark_road:
            bright = hi > road + 0.6 * (line - road)
            barrier[top:][bright] = 1
            barrier[top:][bright & (hi - lo > 70)] = 2            # 2 = colorful
        else:                                                     # around the board: the darker floor of the room, never road
            floor = v > road + (0.45 if self.tinted else 0.6) * (line - road)
            if self.tinted:                                       # on a pink board everything that is not pink
                floor |= (hi > 40) & (hi.astype(int) - lo > 0.25 * hi)
            floor &= cv2.dilate(cv2.erode(m.astype(np.uint8), K3), np.ones((7, 7), np.uint8)) == 0      # paint is dark too
            floor = cv2.morphologyEx(floor.astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
            floor = cv2.morphologyEx(floor, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
            floor = np.maximum.accumulate(floor[::-1], axis=0)[::-1]                    # behind the floor there is no road either
            barrier[top:][(floor > 0) & ~m] = 3                   # 3 = floor of the room
            self.off_road = floor[-len(floor) // 4:, w // 4:-w // 4].mean()
        return out, barrier

    # -- step 2: blobs -> dashes ------------------------------
    def find_marks(self, mask, barrier):
        """dashes: (N,5) x, z, dir_x, dir_z, length. Dashes are erased from `barrier`."""
        c = self.cfg
        h, w = mask.shape
        dashes = []
        shortest = c.dash_min * (1 if self.dark_road else 0.75)      # black on white is cleaner: smaller dashes are safe
        widest = c.dash_width + (0 if self.dark_road else 0.25)      # smudged pen marks
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for ct in contours:
            if len(ct) < 4:
                continue
            x, y, bw, bh = cv2.boundingRect(ct)
            if bw > 2 * (y + bh - c.horizon * h):               # quick check: far too wide for a dash
                continue
            px = ct[:, 0, :].astype(float)
            fl = self.to_floor(px + 0.5, w, h)
            (cx, cz), (a, b), ang = cv2.minAreaRect(fl.astype(np.float32))
            length, width = max(a, b), min(a, b)
            blur = 1.5 * cz * cz / (c.focal * w)               # one pixel far away covers this much floor
            if not shortest < length < c.dash_max or width > widest + blur or cz > c.max_z:
                continue
            t = np.radians(ang if a >= b else ang + 90)
            d = np.array([np.cos(t), np.sin(t)])
            cut = px[:, 1].max() >= h - 2 or px[:, 0].min() <= 1 or px[:, 0].max() >= w - 2
            if not self.dark_road and length > 0.9 and (px[:, 0].min() <= 1 or px[:, 0].max() >= w - 2) and cz > 3:
                continue                                       # leaves the picture at the side: a piece of a broken edge line
            sure = length > 1.6 * width and not cut and cz < 0.6 * c.max_z
            x0, y0, own = max(0, x - 3), max(0, y - 3), np.zeros((bh + 6, bw + 6), np.uint8)
            cv2.drawContours(own, [ct - [x0, y0]], -1, 1, -1)
            around = barrier[y0:y + bh + 3, x0:x + bw + 3]
            own = own[:around.shape[0], :around.shape[1]]
            wide = cv2.dilate(own, K3)
            ring = cv2.dilate(own, K5) - wide
            if (around * ring > 0).sum() > 0.15 * ring.sum() or self._between_blocks(barrier, px):
                continue                                       # touches grass or a red block: a piece of curb, not a dash
            around[wide > 0] = 0
            dashes.append((cx, cz, *(d if sure else (0, 0)), length))
        dashes = np.array(dashes, float).reshape(-1, 5)
        if not self.dark_road:                                 # the boards have no start-line tiles or arrows, but small close dashes
            return dashes
        gap = np.linalg.norm(dashes[:, None, :2] - dashes[None, :, :2], axis=2)
        return dashes[(gap < c.crowded).sum(1) < 3]           # start-line tiles and arrows come in groups, dashes do not

    @staticmethod
    def _between_blocks(barrier, px):
        """Is there a colorful block (curb) right behind one of the two ends of this blob?"""
        h, w = barrier.shape
        (x0, y0), (x1, y1) = px.min(0).astype(int) - 7, px.max(0).astype(int) + 8
        if barrier[max(y0, 0):y1, max(x0, 0):x1].max() < 2:       # nothing colorful near it
            return False
        mid = px.mean(0)
        axis = cv2.PCACompute(px, mean=mid[None])[1][0]
        along = (px - mid) @ axis
        for end in (along.min(), along.max()):
            q = mid + axis * (end + np.sign(end) * np.arange(1, 7)[:, None])
            q = q[(q[:, 0] >= 0) & (q[:, 0] < w - 0.5) & (q[:, 1] >= 0) & (q[:, 1] < h - 0.5)].round().astype(int)
            if (barrier[q[:, 1], q[:, 0]] == 2).sum() >= 2:
                return True
        return False

    # -- step 3: chain dashes --------------------------------------------------
    def crosses(self, a, b, barrier):
        """Does the straight floor segment a -> b cross something that is not road?"""
        h, w = barrier.shape
        if self.dark_road:
            px = self.to_image(np.linspace(a, b, 24)[2:-2], w, h)
        else:                                                     # every pixel on the way: a pen line far away is only 1-2 pixels thick
            (ax, ay), (bx, by) = self.to_image(np.stack([a, b]).astype(float), w, h)
            n = int(max(abs(ax - bx), abs(ay - by))) + 2
            px = np.stack([np.linspace(ax, bx, n), np.linspace(ay, by, n)], 1)[2:max(n - 2, 3)]
        px = px[(px[:, 0] >= 0) & (px[:, 0] < w) & (px[:, 1] < h)].astype(int)
        return bool(len(px)) and bool(barrier[px[:, 1], px[:, 0]].any())

    def chain(self, dashes, barrier):
        c = self.cfg
        if not len(dashes):
            return None
        pos, ori = dashes[:, :2], dashes[:, 2:4]
        from_car = np.hypot(pos[:, 0], pos[:, 1])
        off = None if self.prev is None else np.array([point_to_path(p, self.prev) for p in pos])
        best, best_score = None, -1.5
        for s in np.flatnonzero(pos[:, 1] < c.start_z):
            start_cost = self._start_cost(pos[s])
            behind = self.crosses(np.array([0.0, 1.5]), pos[s], barrier)
            if behind:
                if self.prev is None:
                    start_cost += c.cross_cost
                elif off[s] > 0.6 or not self.dark_road:                            # we know our line: never jump to another lane
                    continue
            if start_cost > c.max_start:
                continue
            # Far from where we remember the line. No edge lies between it and the car, so it can still be ours (the memory drifts
            # when only the road edge was in view), but then we want to see at least three dashes, and near.
            strange = not self.dark_road and self.prev is not None and off[s] > 1.0
            if strange and pos[s, 1] > 2.9:
                continue
            ids, used = [s], {s}
            head = self._direction(pos[s])
            if ori[s].any():
                own_dir = ori[s] * (1 if ori[s] @ head >= 0 else -1)
                start_cost += 0.5 * np.arccos(np.clip(own_dir @ head, -1, 1))      # painted arrows lie across the road
                head = own_dir
            bend = 0.0                                        # signed turn at the last dash
            score = 1.0 - start_cost - 0.25 * np.hypot(*pos[s])      # prefer the dash nearest to the car
            while len(ids) < 14:
                d = pos - pos[ids[-1]]
                dist = np.hypot(d[:, 0], d[:, 1])
                u = d / np.maximum(dist, 1e-6)[:, None]
                turn = np.arccos(np.clip(u @ head, -1, 1))
                signed = turn * np.where(head[0] * u[:, 1] - head[1] * u[:, 0] < 0, 1, -1)
                change = np.abs(signed - bend) if len(ids) > 1 else 0 * turn      # a road does not zigzag
                own = np.where(ori.any(1), np.arccos(np.clip(np.abs((ori * u).sum(1)), 0, 1)), 0.4)
                ok = (dist > c.step_min) & (dist < c.step_max) & (turn < c.max_turn) & (own < 0.9) & (change < c.max_zigzag)
                ok &= from_car > from_car[s] - 0.3            # the first dash is the one nearest to the car
                ok[list(used)] = False
                if not ok.any():
                    break
                away = 0.0 if off is None else 0.3 * np.minimum(off, 2)
                cost = np.where(ok, away + 0.35 * dist / c.step + 0.6 * turn + 0.4 * own + 0.4 * change, np.inf)
                j = next((int(k) for k in np.argsort(cost)[:3]
                          if np.isfinite(cost[k]) and not self.crosses(pos[ids[-1]], pos[k], barrier)), None)
                if j is None:
                    break
                if turn[j] > 0.5 and pos[j, 1] > 0.6 * c.max_z:   # far away a sharp turn is usually another lane
                    break
                if len(ids) < 4:                              # a longer chain is not a better one
                    score += 1.0 - 0.6 * cost[j]
                bend = signed[j]
                head = u[j]
                ids.append(j)
                used.add(j)
            if strange and len(ids) < 3:
                continue
            if not self.dark_road and self.prev is not None and len(ids) < 3:      # one or two marks must lead the way we are going
                way = pos[ids[-1]] - pos[s] if len(ids) > 1 else ori[s] * (1 if ori[s] @ self._direction(pos[s]) >= 0 else -1)
                if np.linalg.norm(self.prev - pos[s], axis=1).min() > 1.0:
                    continue
                if way.any() and way @ self._direction(pos[s]) < 0.7 * np.hypot(*way):
                    continue
            if len(ids) < 2 and (self.prev is None or start_cost > 0.5 or behind and not self.dark_road):
                continue
            if score > best_score:
                best, best_score = ids, score
        if best is None:
            return None
        if not self.dark_road:                                # the memory may begin later: take the dashes between it and the car too
            while len(best) < 14:
                a, b = pos[best[0]], pos[best[1]] - pos[best[0]] if len(best) > 1 else self._direction(pos[best[0]])
                back = a - pos
                dist = np.hypot(back[:, 0], back[:, 1])
                turn = np.arccos(np.clip(back @ b / np.maximum(dist * np.hypot(*b), 1e-6), -1, 1))
                ok = (dist > c.step_min) & (dist < c.step_max) & (turn < c.max_turn) & (from_car < from_car[best[0]] - 0.3)
                ok[best] = False
                near = next((int(k) for k in np.argsort(np.where(ok, dist + turn, np.inf))[:2]
                             if ok[k] and not self.crosses(pos[k], a, barrier) and not self.crosses(np.array([0.0, 1.5]), pos[k], barrier)), None)
                if near is None:
                    break
                best = [near, *best]
        pts = self.dashes = pos[best]
        if len(best) == 1:                                    # a single dash: use its own direction
            d = self._direction(pts[0])
            if ori[best[0]].any():
                d = ori[best[0]] * (1 if ori[best[0]] @ d >= 0 else -1)
            pts = np.array([pts[0] - 0.4 * d, pts[0] + 0.6 * d])
        return pts

    def _direction(self, p):
        """Driving direction of the expected line near p; straight ahead if nothing is expected."""
        if self.prev is None:
            return np.array([0.0, 1.0])
        i = min(int(np.argmin(np.linalg.norm(self.prev - p, axis=1))), len(self.prev) - 2)
        if np.linalg.norm(self.prev[i] - p) > 1.5:
            return np.array([0.0, 1.0])
        d = self.prev[min(i + 2, len(self.prev) - 1)] - self.prev[max(i - 1, 0)]
        return d / max(np.linalg.norm(d), 1e-6)

    def _start_cost(self, p):
        """How surprising is it that the center line passes through p? Compares with the last path, else with straight ahead."""
        free = 0.35 * abs(p[0])
        if self.prev is None:
            return free
        return min(0.7 * float(point_to_path(p, self.prev)), free + 0.5)      # the memory can be wrong

    # -- step 4: road edge -------------------------------------------------------
    def road_edge(self, barrier):
        """First thing that is not road in every few image columns, seen from the car: (N,2) floor points, left to right."""
        h, w = barrier.shape
        cols = np.arange(4, w - 4, 6)
        up = barrier[::-1, cols] > 0                                  # bottom row first
        hit = up.any(0)
        row = h - 1 - up.argmax(0)
        hit &= barrier[row, cols] != 3                                # the end of the board is no edge line
        return self.to_floor(np.stack([cols[hit] + 0.5, row[hit] + 1.0], 1), w, h)

    def _learn_width(self, path, edge):
        near = path[path[:, 1] < 5]
        if len(near) < 5 or len(edge) < 10:
            return
        for side in (-1, 1):                                      # the closer of the two edges is the better seen one
            e = edge[(np.sign(edge[:, 0] - np.interp(edge[:, 1], near[:, 1], near[:, 0])) == side) & (edge[:, 1] > near[0, 1]) & (edge[:, 1] < near[-1, 1] + 1)]
            if len(e) < 8:
                continue
            d = float(np.median(np.linalg.norm(e[:, None] - near[None], axis=2).min(1)))
            if 1.0 < d < 4.0:
                if not self.dark_road:
                    d = min(d, 1.8)                                # the lanes of all class boards are 12 cm wide (1.6)
                self.half_road = d if self.half_road is None else 0.95 * self.half_road + 0.05 * d

    def follow_edge(self, edge, turn):
        """Line half a road inside the outer edge of a turn. turn: +1 right, -1 left."""
        half = self.half_road or (2.5 if self.dark_road else 1.6)
        edge = edge[(edge[:, 1] < 9) & (np.abs(edge[:, 0]) < 7)]
        if len(edge) < 10:
            return None
        e = edge if turn > 0 else edge[::-1]                      # in driving direction
        parts = np.split(e, np.flatnonzero(np.linalg.norm(np.diff(e, axis=0), axis=1) > 1.0) + 1)
        if self.dark_road or self.prev is None:
            return self._inside(max(parts, key=len), half, turn)  # the longest unbroken piece of the edge
        best = None                                               # boards: the piece that fits the line we remember, not the next lane's
        for part in parts:
            p = self._inside(part, half, turn)
            if p is not None and (p[-1] - p[0]) @ self._direction(p[len(p) // 2]) > 0:      # and that leads the same way
                far = np.median([point_to_path(q, self.prev) for q in p])
                if far < 1.5 and (best is None or far < best[0]):
                    best = far, p
        return best and best[1]

    @staticmethod
    def _inside(e, half, turn):
        """The line `half` a road inside one piece of the edge, or None."""
        if len(e) < 10:
            return None
        e = smooth(np.stack([cv2.blur(e[:, i:i + 1], (1, 7), borderType=cv2.BORDER_REPLICATE)[:, 0] for i in (0, 1)], 1)[::3])
        if len(e) < 5:
            return None
        t = np.gradient(e, axis=0)
        t /= np.maximum(np.linalg.norm(t, axis=1), 1e-6)[:, None]
        p = e + half * turn * np.stack([t[:, 1], -t[:, 0]], 1)    # towards the inside of the turn
        p = p[np.linalg.norm(p[:, None] - e[None], axis=2).min(1) > 0.9 * half]
        if len(p) < 4 or np.linalg.norm(np.diff(p, axis=0), axis=1).max() > 2.5:      # (a sharp corner leaves a gap)
            return None
        return smooth(np.vstack([p[:-1:3], p[-1:]]))

    # -- public ----------------------------------------------------------------------
    def detect(self, frame, expected=None, turn=0) -> LaneResult:
        """expected: floor path where the line should be now (from the controller), or None to search freely.
        turn: the direction the car is turning now (+1 right, -1 left, 0 straight), for the road-edge fallback."""
        c = self.cfg
        self.prev = expected if expected is not None and len(expected) > 1 else None
        H, W = frame.shape[:2]
        w = c.proc_width
        h = int(round(H * w / W))
        small = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        mask, barrier = self.paint_mask(small)
        if self.off_road > 0.6:                               # the car has left the board: nothing here is a line
            return LaneResult(False, frame_size=(W, H))
        dashes = self.find_marks(mask, barrier)
        pts, source = self.chain(dashes, barrier), "dashes"
        edge = self.road_edge(barrier)
        if pts is not None:
            self._learn_width(smooth(pts), edge)
        few = pts is None or len(pts) == 2 and np.linalg.norm(pts[1] - pts[0]) < 1.01       # at most one dash in view
        if few and turn and self.prev is not None and (pts is not None or not self.dark_road or np.hypot(*self.prev[-1]) < c.edge_below):
            by_edge = self.follow_edge(edge, turn)
            if by_edge is not None and (pts is None or point_to_path(pts.mean(0), by_edge) < 0.7):     # must fit the dash
                pts, source = by_edge, "edge"
        if pts is None:
            return LaneResult(False, frame_size=(W, H))
        path = smooth(pts) if source == "dashes" else pts
        px = self.to_image(path, w, h) * [W / w, H / h]
        return LaneResult(True, px, path, (W, H), source)


def point_to_path(p, path):
    """Distance from p to a polyline whose first segment is extended back to the car."""
    first = path[0] - (path[1] - path[0]) / max(np.linalg.norm(path[1] - path[0]), 1e-6) * 2
    a = np.vstack([first, path])
    d = np.diff(a, axis=0)
    t = np.clip(((p - a[:-1]) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
    return np.min(np.linalg.norm(a[:-1] + t[:, None] * d - p, axis=1))


def smooth(pts, step=0.2):
    """Catmull-Rom curve through the points, evenly spaced."""
    if len(pts) > 2:
        p = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
        t = np.linspace(0, 1, 8, endpoint=False)[:, None]
        pts = np.vstack([0.5 * (2 * b + (e - a) * t + (2 * a - 5 * b + 4 * e - f) * t**2 + (3 * b - a - 3 * e + f) * t**3)
                         for a, b, e, f in zip(p, p[1:], p[2:], p[3:])] + [pts[-1:]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    g = np.linspace(0, s[-1], max(int(s[-1] / step), 2) + 1)
    return np.stack([np.interp(g, s, pts[:, 0]), np.interp(g, s, pts[:, 1])], 1)
