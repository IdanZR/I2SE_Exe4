import os
import threading
import time

# Live streams: we want the newest frame, not a smooth video, so FFmpeg must not buffer.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "fflags;nobuffer|flags;low_delay")
import cv2  # noqa: E402  (must come after the line above)


class VideoSource:
    """A video file, a camera index (0, 1, ...) or a stream URL. Yields BGR frames."""

    def __init__(self, source, default_fps=25.0):
        if "://" in str(source):               # a stream: give up after 8 s instead of 30 s if nobody answers
            self.cap = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000])
        else:
            self.cap = cv2.VideoCapture(int(source) if str(source).isdigit() else str(source))
        if not self.cap.isOpened():
            raise IOError(f"cannot open video source: {source}")
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if fps and 1 < fps < 121 else default_fps       # some streams report nonsense
        self.size = (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def __iter__(self):
        while True:
            ok, frame = self.cap.read()
            if not ok:
                return
            yield frame

    def close(self):
        self.cap.release()


class LatestFrame:
    """Reads a live stream in a background thread and keeps only the newest frame, so a slow loop never
    works on old video, and a frozen stream can be detected by the age of the last frame."""

    def __init__(self, source, default_fps=25.0):
        self.src = VideoSource(source, default_fps)
        # the car's camera reports 30 frames per second but sends 25, so for streams the config value counts
        self.fps, self.size = default_fps if "://" in str(source) else self.src.fps, self.src.size
        self._lock = threading.Lock()
        self._frame, self._stamp, self._stop = None, None, False
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        for frame in self.src:
            if self._stop:
                return
            with self._lock:
                self._frame, self._stamp = frame, time.monotonic()

    def get(self):
        """(frame, age in seconds) of the newest frame, or (None, inf) if none has arrived."""
        with self._lock:
            if self._frame is None:
                return None, float("inf")
            return self._frame, time.monotonic() - self._stamp

    def close(self):
        self._stop = True
        self._t.join(timeout=3)
        if not self._t.is_alive():             # releasing a stream that is being read can crash
            self.src.close()
