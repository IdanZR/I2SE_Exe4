"""Manual driving from the web page: the last command of the person, valid only for a moment (dead man's switch)."""
import threading
import time


class ManualControl:
    def __init__(self, timeout_s=0.4):
        self.timeout_s = timeout_s
        self._lock = threading.Lock()
        self._wheel, self._speed, self._seq, self._time = 50.0, 0.0, -1, -1e9

    def set(self, wheel, speed, seq):
        """seq grows with every command. A command that was overtaken on the WiFi is ignored: it could undo a release."""
        wheel, speed, seq = float(wheel), float(speed), int(seq)
        with self._lock:
            if seq > self._seq:
                self._wheel, self._speed, self._seq, self._time = wheel, speed, seq, time.monotonic()

    def fresh(self):
        with self._lock:
            return time.monotonic() - self._time <= self.timeout_s

    def get(self):
        """-> (wheel, speed), speed below 0 = backwards; straight and stop when nothing was heard for timeout_s (closed page, lost WiFi)."""
        with self._lock:
            fresh = time.monotonic() - self._time <= self.timeout_s
            return (self._wheel, self._speed) if fresh else (50.0, 0.0)
