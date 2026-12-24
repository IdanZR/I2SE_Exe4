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
            # One decoder thread! With the default (one per CPU core) FFmpeg holds back a picture per thread: measured
            # 0.61 s old pictures on a 14-core laptop instead of 0.09 s.
            self.cap = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000,
                                                                      cv2.CAP_PROP_READ_TIMEOUT_MSEC, 2500, cv2.CAP_PROP_N_THREADS, 1])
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


class CameraLink:
    """A lasting connection to a live camera. Reads in a background thread, keeps only the newest frame, and connects
    again by itself, for ever, when the stream ends or freezes. `get` works like LatestFrame.get."""

    def __init__(self, source, fps=25.0, open_source=VideoSource, retry_s=0.7):
        self.source, self.fps, self.size = source, fps, None
        self.state, self.reconnects, self.measured_fps = "connecting", 0, 0.0      # state: connecting / connected / lost
        self._open, self._retry_s = open_source, retry_s
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._frame, self._stamp = None, None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self._stop.is_set():
            try:
                src = self._open(self.source, self.fps)
            except Exception:                                # nobody answers (yet)
                self._stop.wait(self._retry_s)
                continue
            try:
                t0, n = time.monotonic(), 0
                for frame in src:
                    if self._stop.is_set():
                        break
                    now = time.monotonic()
                    with self._lock:
                        self._frame, self._stamp = frame, now
                    self.size, self.state, n = (frame.shape[1], frame.shape[0]), "connected", n + 1
                    if now - t0 > 2:
                        self.measured_fps, t0, n = n / (now - t0), now, 0
            except Exception:
                pass
            finally:
                src.close()
            if self.state == "connected":
                self.state, self.reconnects, self.measured_fps = "lost", self.reconnects + 1, 0.0
            self._stop.wait(self._retry_s)

    def get(self):
        with self._lock:
            if self._frame is None:
                return None, float("inf")
            return self._frame, time.monotonic() - self._stamp

    def close(self):
        self._stop.set()
