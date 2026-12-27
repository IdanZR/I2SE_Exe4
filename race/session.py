"""A lasting connection to a car (or the simulator). Choose how to drive while it stays connected.

Between runs the session shows the live picture with the detected line and keeps telling the car to stand still. A run
(manual or autonomous) is a LiveDriver that borrows the camera and the car, records its own folder and gives them back.
"""
import secrets
import subprocess
import sys
import threading
import time

import cv2

from . import autotune
from .car import CarInterface, SimCar, UdpCar
from .car.udp import THROTTLE, build_packet
from .config import load_car, load_control, load_run, load_safety, load_vision
from .live import LiveDriver
from .manual import ManualControl
from .overlay import draw_line
from .sources import CameraLink
from .vision import LaneDetector

MANUAL_LIMIT_S = 600.0


class Borrowed(CarInterface):
    """The session's car, lent to one run: closing it stops the car but keeps the connection."""

    def __init__(self, car):
        super().__init__()
        self._car = car
        if hasattr(car, "set_range"):
            self.set_range, self.set_steer_range = car.set_range, car.set_steer_range

    def _transmit(self, cmd):
        self._car.send(cmd.wheel, cmd.speed, cmd.reverse)


def wifi_name():
    """Name of the WiFi this laptop is on, or None if unknown (only Windows is supported)."""
    if sys.platform != "win32":
        return None
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, timeout=3,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return None
    names = [line.split(":", 1)[1].strip() for line in out.splitlines() if line.strip().startswith("SSID")]
    return names[0] if names else None


class Session:
    def __init__(self, source, cfg_path="configs/config.yaml", ip=None, throttle_max=None, out_root="runs", camera=None, car=None):
        """source: "real car" or "sim:<track>". camera and car can be given for tests."""
        self.source, self.cfg_path, self.out_root = source, cfg_path, out_root
        self.real = source == "real car"
        self.top = int(str(throttle_max), 0) if throttle_max else None
        if self.top is not None and not 0x80 < self.top <= 0xFF:
            raise ValueError("The largest throttle byte must be between 0x81 and 0xFF.")
        self.mode, self.run, self.manual, self.key, self.tuned = "idle", None, None, None, None
        self.wifi, self._jpeg, self._line = None, None, False
        self._picture = (0, None)                            # (number, JPEG) handed out last, see picture()
        self._lock, self._picture_lock, self._closed = threading.RLock(), threading.Lock(), threading.Event()
        if self.real:
            cc = load_car(self.config)
            self.ip = ip or cc.ip
            self.camera = camera or CameraLink(f"rtsp://{self.ip}/live/ch00_1", load_run(cfg_path).fps)
            self.car = car or UdpCar(self.ip, cc.port)
        else:
            from sim import TRACKS, FpvSim
            from sim.config import load_sim_config
            if source[:4] != "sim:" or source[4:] not in TRACKS:
                raise ValueError(f"unknown source {source}")
            self.camera, self.car = None, SimCar(FpvSim(source[4:], load_sim_config(cfg_path), seed=0))
        self.car.open()
        threading.Thread(target=self._idle_loop, daemon=True).start()
        if self.real:
            threading.Thread(target=self._watch_wifi, daemon=True).start()

    @property
    def config(self):
        return autotune.real_car_config(self.cfg_path) if self.real else self.cfg_path

    # -- between the runs ------------------------------------------------------
    def frame(self):
        return self.camera.get() if self.camera else (self.car.frame, 0.0)

    def _driving(self):
        return self.run is not None and not self.run.released.is_set()

    def _idle_loop(self):
        detector, last, next_picture = LaneDetector(load_vision(self.config)), None, 0.0
        while not self._closed.wait(0.05):                   # 20 times a second: the car expects to hear from us
            frame = None
            with self._lock:
                if self._driving() or self._closed.is_set():
                    last = None
                    continue
                if self.mode != "idle":
                    self.mode = "idle"
                try:
                    if self.real:
                        self.car.stop()
                    elif time.monotonic() >= next_picture:
                        self.car.stop()                      # the simulator only moves on when it gets a command
                except OSError:                              # the laptop has no network at this moment
                    pass
                frame, age = self.frame()
            now = time.monotonic()
            if frame is None or frame is last or age > 1 or now < next_picture:
                continue
            last, next_picture = frame, now + 0.1
            small = cv2.resize(frame, (854, int(854 * frame.shape[0] / frame.shape[1])), interpolation=cv2.INTER_AREA)
            lane = detector.detect(small)
            ok, buf = cv2.imencode(".jpg", draw_line(small, lane), [cv2.IMWRITE_JPEG_QUALITY, 70])
            self._jpeg, self._line = buf.tobytes() if ok else None, bool(lane.found)

    def _watch_wifi(self):
        while not self._closed.is_set():
            self.wifi = wifi_name()
            self._closed.wait(4)

    # -- driving ---------------------------------------------------------------
    def _configure(self, manual):
        """Read the car's settings again: auto tune may have changed them."""
        if not isinstance(self.car, UdpCar):
            return
        cc = load_car(self.config)
        self.car.set_range(cc.throttle_start, self.top or (cc.manual_throttle_max if manual else cc.throttle_max))
        self.car.set_steer_range(cc.steer_range)
        self.car.set_steering(cc.steer_reversed)

    def drive(self, mode, seconds=60.0):
        """Start "auto" or "manual"; a run that is going on is ended first. -> key: only its owner can steer a manual run."""
        if mode not in ("auto", "manual"):
            raise ValueError(f"unknown mode {mode}")
        with self._lock:
            frame, age = self.frame()
            if frame is None or age > 1:
                raise RuntimeError("There is no camera picture yet. Wait until the car is connected.")
            self.stop()
            self._configure(mode == "manual")
            if mode == "auto" and not self.real:
                self.car.restart()
            safety = load_safety(self.cfg_path)
            safety.max_run_s = MANUAL_LIMIT_S if mode == "manual" else min(600.0, max(1.0, float(seconds)))
            self.manual = ManualControl() if mode == "manual" else None
            self.base = dict(getattr(self.car, "info", None) or {})
            size = (frame.shape[1], frame.shape[0])
            fps = self.camera.fps if self.camera else self.car.sim.cfg.fps
            name = time.strftime("%Y%m%d_%H%M%S") + f"_{mode}_" + self.source.replace("sim:", "").replace(" ", "")
            self.run = LiveDriver(self.frame, Borrowed(self.car), self.config, fps, size, self.out_root, name, safety,
                                  paced=not self.real, manual=self.manual, end_if_lost_s=None if self.manual else 2.0)
            self.mode, self.key, self.tuned = mode, secrets.token_hex(8), None
            self.run.start()
            return self.key

    def stop(self):
        """Stop the car now. The files of the run are finished in the background."""
        run = self.run
        if run:
            run.stop()
            if not run.released.wait(3):
                raise RuntimeError("The car does not react. Switch it off.")
        self.mode = "idle"

    def _owner(self, key):
        if not (self.manual and self._driving() and key == self.key):
            raise PermissionError("This page is not driving the car now.")

    def steer(self, key, wheel, speed, seq):
        self._owner(key)
        self.manual.set(wheel, speed, seq)

    def tune(self, key, stop=False):
        self._owner(key)
        if stop:
            if self.run.tuner:
                self.run.tuner.cancel("Stopped: you took over.")
            return
        self.tuned = None

        def done(tuner):
            path = self.config
            values = autotune.to_config(tuner.result, load_car(path))
            rows = autotune.compare(values, path)
            self.tuned = {"rows": rows, "saved": autotune.save(values, self.cfg_path) if self.real else None}
            self._configure(manual=True)                     # use the new values right away
        self.run.start_tune(autotune.AutoTuner(load_control(self.config).wheelbase), done)

    # -- for the page ------------------------------------------------------------
    def link(self):
        if not self.real:
            return {"state": "connected", "fps": self.car.sim.cfg.fps, "reconnects": 0, "wifi": None, "tuned": True}
        state, (_, age) = self.camera.state, self.camera.get()
        if state == "connected" and age > 1:
            state = "lost"
        return {"state": state, "fps": round(self.camera.measured_fps, 1), "reconnects": self.camera.reconnects, "wifi": self.wifi,
                "tuned": self.config != str(self.cfg_path)}

    def snapshot(self):
        """-> (state for the page, newest picture as JPEG)"""
        run, driving = self.run, self._driving()
        st, jpg = run.snapshot() if run else ({}, None)
        state = {"source": self.source, "mode": self.mode if driving else "idle", "link": self.link(),
                 "status": st.get("status", "idle"), "wheel": st.get("wheel", 50.0), "speed": st.get("speed", 0.0),
                 "seconds": st.get("seconds", 0.0), "limit": run.safety.max_run_s if run else 0, "frames": st.get("frames", 0),
                 "lane_found": st.get("lane_found", False) if driving else self._line, "process_ms": st.get("process_ms", 0.0),
                 "dir": st.get("dir"), "error": st.get("error"), "laps": None, "departures": None, "lap_times": [], "throttle": None, "tune": None}
        if not self.real and run:
            info = self.car.info
            n = self.base.get("laps", 0)
            state.update(laps=info["laps"] - n, lap_times=[round(x, 1) for x in info["lap_times"][n:]],
                         departures=info["departures"] - self.base.get("departures", 0))
        if isinstance(self.car, UdpCar):
            c = self.car.last                                # the motor byte sent last: the number for the config
            state["throttle"] = f"0x{build_packet(c.wheel, c.speed, reverse=c.reverse, **self.car.kw)[THROTTLE]:02X}"
        t = run and run.tuner
        if t:
            state["tune"] = {"active": t.active and driving, "text": t.text, "percent": t.percent, "error": t.error, "result": self.tuned}
        return state, (jpg if driving and jpg else self._jpeg)

    def picture(self, after=0, wait_s=1.0):
        """-> (number, JPEG) of the newest picture as soon as its number is not `after`, or None if nothing new comes."""
        end = time.monotonic() + wait_s
        while not self._closed.is_set():
            run = self.run
            jpg = (run.snapshot()[1] if run and self._driving() else None) or self._jpeg
            with self._picture_lock:
                if jpg is not None and jpg is not self._picture[1]:
                    self._picture = (self._picture[0] + 1, jpg)
                now = self._picture
            if now[1] is not None and now[0] != after:
                return now
            if time.monotonic() > end:
                return None
            time.sleep(0.005)

    def close(self):
        if self._closed.is_set():
            return
        try:
            self.stop()
        finally:
            self._closed.set()
            with self._lock:
                self.car.close()
            if self.camera:
                self.camera.close()
