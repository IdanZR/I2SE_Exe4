"""One folder per run: original.mp4, overlay.mp4 and log.csv (time,frame,wheel,speed), one row per video frame."""
import csv
import time
from pathlib import Path

import cv2


class RunLogger:
    def __init__(self, root="runs", fps=25.0, size=(640, 360), name=None):
        self.fps = float(fps)
        base = Path(root) / (name or time.strftime("%Y%m%d_%H%M%S"))
        self.dir, n = base, 1
        while self.dir.exists() and name is None:       # never overwrite an earlier run
            n += 1
            self.dir = base.with_name(f"{base.name}_{n}")
        self.dir.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self._orig = cv2.VideoWriter(str(self.dir / "original.mp4"), fourcc, self.fps, size)
        self._over = cv2.VideoWriter(str(self.dir / "overlay.mp4"), fourcc, self.fps, size)
        self._file = open(self.dir / "log.csv", "w", newline="")
        self._csv = csv.writer(self._file)
        self._csv.writerow(["time", "frame", "wheel", "speed"])
        self.frame = 0

    def write(self, original, overlay, wheel, speed, t=None):
        """t: time in seconds; default is frame / fps."""
        t = self.frame / self.fps if t is None else t
        self._orig.write(original)
        self._over.write(overlay)
        self._csv.writerow([f"{t:.3f}", self.frame, f"{wheel:.1f}", f"{speed:.1f}"])
        self.frame += 1

    def close(self):
        self._orig.release()
        self._over.release()
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
