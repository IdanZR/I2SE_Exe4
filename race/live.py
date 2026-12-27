"""Live driving loop with safety: camera or simulator -> lane -> controller -> car, in a background thread.

Short reaction time: the command goes out right after the frame was processed. Drawing and saving happen in a second
thread, so a slow disk never delays the steering.

Safety (FR-11): Speed is forced to 0 on Stop, when no new camera frame arrives for `video_timeout_s`, after
`max_run_s`, and on any error. The car is always closed (stop sent) when the run ends.
"""
from __future__ import annotations

import queue
import threading
import time

import cv2

from .car import CarInterface
from .config import SafetyConfig, load_car, load_safety
from .driver import Driver
from .cruise import Cruise
from .logger import RunLogger
from .overlay import draw_line, draw_numbers
from .vision import LaneResult


class LiveDriver:
    def __init__(self, get_frame, car: CarInterface, cfg_path="configs/config.yaml", fps=25.0, size=(640, 360),
                 out_root="runs", name=None, safety: SafetyConfig | None = None, on_close=None, paced=True, manual=None,
                 end_if_lost_s=None):
        """get_frame() -> (frame or None, age_s); the same frame object is never processed twice.
        paced: wait 1/fps between frames (simulator). A real camera sets the pace itself: paced=False.
        end_if_lost_s: end the run when the camera was gone for so long, so the car never drives off by itself later.
        manual: a ManualControl; its commands drive the car and the detected line is only shown."""
        self.get_frame, self.car, self.fps, self.size = get_frame, car, float(fps), size
        self.cfg_path, self.out_root, self.name = cfg_path, out_root, name
        self.safety = safety or load_safety(cfg_path)
        self.on_close, self.paced, self.manual = on_close, paced, manual
        self.end_if_lost_s = end_if_lost_s
        self.released = threading.Event()        # set as soon as this run no longer touches the car
        self.tuner = self._tune_done = self._range = None       # auto tune, see start_tune
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self.state = {"status": "idle", "wheel": 50.0, "speed": 0.0, "frames": 0, "seconds": 0.0, "dir": None,
                      "lane_found": False, "process_ms": 0.0, "not_saved": 0, "error": None,
                      "mode": "manual" if manual else "auto"}
        self._jpeg = None

    def start(self):
        if self._thread and self._thread.is_alive():
            raise RuntimeError("already running")
        self._stop.clear()
        self.state.update(status="running", frames=0, seconds=0.0, not_saved=0, error=None)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self.state["status"] == "running":
            self.state["status"] = "stopping"

    def start_tune(self, tuner, on_done=None):
        """Let auto tune drive the car (manual runs only). on_done(tuner) is called when it has finished well."""
        if not (self.manual and self.running):
            raise RuntimeError("start a manual run first")
        if self.tuner and self.tuner.active:
            raise RuntimeError("auto tune is already running")
        self._tune_done, self.tuner = on_done, tuner

    def _tune_command(self):
        """Check that the person still agrees, then -> (wheel, speed) of auto tune."""
        if not self.manual.fresh():
            self.tuner.cancel("Stopped: the web page was closed or lost its connection.")
        elif self.manual.get() != (50.0, 0.0):
            self.tuner.cancel("Stopped: you took over.")
        wheel, power = self.tuner.command if self.tuner.active else (50.0, 0.0)
        return wheel, power / 127 * 100

    def _tune_range(self):
        """Auto tune needs the whole motor range; give the old range back afterwards."""
        if not hasattr(self.car, "set_range"):
            return
        if self.tuner.active and self._range is None:
            self._range = self.car.set_range(0x80, 0xFF), self.car.set_steer_range(127)
        elif not self.tuner.active and self._range is not None:
            self.car.stop()
            self.car.set_range(*self._range[0])
            self.car.set_steer_range(self._range[1])
            self._range = None

    def join(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def snapshot(self):
        with self._lock:
            return dict(self.state), self._jpeg

    def _set(self, **kw):
        with self._lock:
            self.state.update(kw)

    def _save_loop(self, jobs, log):
        """Second thread: overlay picture, web preview, video files and CSV."""
        while True:
            job = jobs.get()
            if job is None:
                return
            t, frame, lane, wheel, speed = job
            try:
                line = draw_line(frame, lane)
                small = cv2.resize(line, (854, int(854 * line.shape[0] / line.shape[1])), interpolation=cv2.INTER_AREA)
                over = draw_numbers(line, lane, wheel, speed)
                if (over.shape[1], over.shape[0]) != tuple(self.size):
                    frame, over = cv2.resize(frame, self.size), cv2.resize(over, self.size)
                log.write(frame, over, wheel, speed, t)
                ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if ok:
                    with self._lock:
                        self._jpeg = buf.tobytes()
            except Exception as e:                   # e.g. disk full: report it, the car keeps its safe loop
                self._set(error=f"saving failed: {type(e).__name__}: {e}")

    def _run(self):
        sf = self.safety
        dt, hb = 1.0 / self.fps, 1.0 / max(sf.heartbeat_hz, 1.0)
        status = "finished"
        log = saver = cruise = None
        jobs = queue.Queue(maxsize=100)              # about 4 seconds of video
        try:
            driver = Driver(self.cfg_path, self.fps, replay=self.manual is not None)
            cc = load_car(self.cfg_path)
            if cc.cruise and not self.manual and hasattr(self.car, "set_range"):
                cruise = Cruise(self.fps, max(cc.throttle_start - 0x80, 5))
                self.car.set_range(0x80, 0xFF)
            log = RunLogger(self.out_root, self.fps, self.size, self.name)
            self._set(dir=str(log.dir))
            saver = threading.Thread(target=self._save_loop, args=(jobs, log), daemon=True)
            saver.start()
            t_start = next_t = time.monotonic()
            last_frame, last_sent, t_first, seen, seen_at = None, 0.0, None, t_start, None
            self.car.open()
            while not self._stop.is_set():
                now = time.monotonic()
                if sf.max_run_s and now - t_start >= sf.max_run_s:
                    break
                frame, age = self.get_frame()
                tuning = self.tuner is not None and self.tuner.active
                if self.tuner is not None:
                    self._tune_range()
                if frame is None or age > sf.video_timeout_s:
                    if tuning:
                        self.tuner.cancel("Stopped: the camera picture was lost.")
                    if self.end_if_lost_s and now - seen > self.end_if_lost_s:
                        status = "video lost"
                        break
                    driver.reset()
                    if cruise:
                        cruise.reset()
                        seen_at = None
                    self.car.send(50, 0)
                    self._set(status="video lost - stopped", wheel=50.0, speed=0.0, seconds=now - t_start)
                    time.sleep(hb)
                    continue
                seen = now
                if frame is last_frame:              # nothing new yet: only keep the car's heartbeat alive
                    wheel, speed = (self._tune_command() if tuning else self.manual.get()) if self.manual else (self.car.last.wheel, self.car.last.speed)
                    back = speed < 0 if self.manual else self.car.last.reverse
                    if now - last_sent > hb or abs(speed) < self.car.last.speed:      # letting go of the gas never waits
                        self.car.send(wheel, abs(speed), back)
                        last_sent = now
                    time.sleep(0.002)
                    continue
                last_frame = frame
                if tuning:                           # no lane detection now: exact timing matters more
                    lane = LaneResult(False, source="tune")
                    self.tuner.step(frame, self.state["frames"] / self.fps if self.paced else now)
                    wheel, speed = self._tune_command()
                    if not self.tuner.active:
                        self._tune_range()
                        if self.tuner.result and self._tune_done:
                            self._tune_done(self.tuner)
                else:
                    if cruise:
                        driver.controller.measured = cruise.steady
                    lane, wheel, speed = driver.step(frame)
                    if self.manual:
                        wheel, speed = self.manual.get()
                power = cruise.power(speed / 100 * driver.controller.cfg.full_speed, wheel) / 127 * 100 if cruise else abs(speed)
                sent = self.car.send(wheel, power, self.manual is not None and speed < 0)   # first drive, then draw and save
                last_sent = time.monotonic()
                if cruise:                           # after the command: the steering never waits for the speed
                    cruise.see(frame, max(1, round((now - seen_at) * self.fps)) if seen_at else 1)
                    seen_at = now
                signed = speed if cruise else -sent.speed if sent.reverse else sent.speed
                t_first = now if t_first is None else t_first
                with self._lock:
                    self.state.update(status="running", wheel=sent.wheel, speed=signed, lane_found=bool(lane.found),
                                      frames=self.state["frames"] + 1, seconds=last_sent - t_start,
                                      process_ms=round(1000 * (last_sent - now), 1))
                try:
                    t = None if self.paced else now - t_first
                    jobs.put_nowait((t, frame, lane, sent.wheel, signed))
                except queue.Full:
                    self._set(not_saved=self.state["not_saved"] + 1)
                if self.paced:
                    next_t = max(next_t + dt, time.monotonic() - dt)
                    time.sleep(max(0.0, next_t - time.monotonic()))
            if self._stop.is_set():
                status = "stopped"
        except Exception as e:                       # any failure: stop the car, report it
            status = "error"
            self._set(error=f"{type(e).__name__}: {e}")
        finally:
            try:
                self.car.close()                     # first of all, stop the car
            finally:
                self._set(status=status, wheel=50.0, speed=0.0)
                self.released.set()
                if saver:
                    jobs.put(None)
                    saver.join(30)
                if log:
                    log.close()
                if self.on_close:
                    self.on_close()
                self._set(status=status, wheel=50.0, speed=0.0)
