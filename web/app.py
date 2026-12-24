"""Phone-friendly control page (FR-9):  python -m web.app [--port 8765] [--host 0.0.0.0]

Autonomous or manual driving (keyboard or touch), live overlay, Wheel and Speed. The page itself is web/page.html. Sources: the simulator (any track) or the real car
(its RTSP camera + UDP control). Stop, a lost camera and the 60 s limit all set Speed to 0.
"""
import argparse
import secrets
import threading
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request

from race import autotune
from race.car import UdpCar, SimCar
from race.car.udp import THROTTLE, build_packet
from race.config import load_car, load_control, load_run, load_safety
from race.live import LiveDriver
from race.manual import ManualControl
from race.sources import LatestFrame
from sim import FpvSim, TRACKS
from sim.config import load_sim_config

PAGE = Path(__file__).with_name("page.html")
MANUAL_LIMIT_S = 600.0


class Runner:
    """Holds the one active run."""

    def __init__(self, cfg_path):
        self.cfg_path = cfg_path
        self.driver = self.car = self.manual = self.key = None
        self._starting = threading.Lock()
        self._stops = 0
        self.tuned = None                                    # result of the last auto tune, for the page

    def start(self, source, ip=None, throttle_max=None, seconds=60.0, mode="auto"):
        """-> key: only the page that started a manual run may drive it."""
        if mode not in ("auto", "manual"):
            raise ValueError(f"unknown mode {mode}")
        if not self._starting.acquire(blocking=False):
            raise RuntimeError("already starting")
        try:
            if self.driver and self.driver.running:
                raise RuntimeError("a run is already active - press STOP first")
            stops = self._stops
            safety = load_safety(self.cfg_path)
            safety.max_run_s = MANUAL_LIMIT_S if mode == "manual" else min(600.0, max(1.0, float(seconds)))
            manual = ManualControl() if mode == "manual" else None
            name = time.strftime("%Y%m%d_%H%M%S") + ("_manual_" if manual else "_web_")
            if source.startswith("sim:"):
                track = source[4:]
                if track not in TRACKS:
                    raise ValueError(f"unknown track {track}")
                cfg = load_sim_config(self.cfg_path)
                car = SimCar(FpvSim(track, cfg, seed=0))
                car.open()
                driver = LiveDriver(lambda: (car.frame, 0.0), car, self.cfg_path, cfg.fps, (cfg.width, cfg.height),
                                    name=name + track, safety=safety, manual=manual)
            elif source == "real car":
                cfg_path = autotune.real_car_config(self.cfg_path)
                cc = load_car(cfg_path)
                ip = ip or cc.ip
                top = int(str(throttle_max), 0) if throttle_max else (cc.manual_throttle_max if manual else cc.throttle_max)
                if not 0x80 < top <= 0xFF:
                    raise ValueError("The largest throttle byte must be between 0x81 and 0xFF.")
                try:
                    cam = LatestFrame(f"rtsp://{ip}/live/ch00_1", load_run(self.cfg_path).fps)
                except IOError:
                    raise RuntimeError(f"No camera picture from {ip}. Is the car on, and is the laptop on the car's WiFi?") from None
                if self._stops != stops:                     # STOP was pressed while the camera was connecting
                    cam.close()
                    raise RuntimeError("stopped before the start")
                car = UdpCar(ip, cc.port, throttle_start=cc.throttle_start, throttle_max=top,
                             steer_reversed=cc.steer_reversed)
                driver = LiveDriver(cam.get, car, cfg_path, cam.fps, cam.size, name=name + "realcar", safety=safety,
                                    on_close=cam.close, paced=False, manual=manual)
            else:
                raise ValueError(f"unknown source {source}")
            self.tuned = None
            self.driver, self.car, self.manual, self.key = driver, car, manual, secrets.token_hex(8)
            driver.start()
            return self.key
        finally:
            self._starting.release()

    def _throttle(self):
        """The motor byte sent last to the real car: the number to put into the config."""
        if not isinstance(self.car, UdpCar):
            return None
        c = self.car.last
        return f"0x{build_packet(c.wheel, c.speed, reverse=c.reverse, **self.car.kw)[THROTTLE]:02X}"

    def drive(self, key, wheel, speed, seq):
        if not (self.manual and self.driver.running and key == self.key):
            raise RuntimeError("no manual run of this page is active")
        self.manual.set(wheel, speed, seq)

    def tune(self, key, stop=False):
        if not (self.manual and self.driver.running and key == self.key):
            raise RuntimeError("no manual run of this page is active")
        if stop:
            if self.driver.tuner:
                self.driver.tuner.cancel("Stopped: you took over.")
            return
        real = isinstance(self.car, UdpCar)
        path = autotune.real_car_config(self.cfg_path) if real else self.cfg_path
        self.tuned = None

        def done(tuner):
            values = autotune.to_config(tuner.result, load_car(path))
            rows = autotune.compare(values, path)
            self.tuned = {"rows": rows, "saved": autotune.save(values, self.cfg_path) if real else None}
        self.driver.start_tune(autotune.AutoTuner(load_control(path).wheelbase), done)

    def stop(self):
        self._stops += 1
        if self.driver:
            self.driver.stop()

    def snapshot(self):
        if not self.driver:
            return {"status": "idle", "mode": "auto", "wheel": 50.0, "speed": 0.0, "frames": 0, "seconds": 0.0, "dir": None,
                    "lane_found": False, "process_ms": 0.0, "error": None, "laps": None, "departures": None, "throttle": None, "tune": None}, None
        st, jpg = self.driver.snapshot()
        t = self.driver.tuner
        tune = t and {"active": t.active, "text": t.text, "percent": t.percent, "error": t.error, "result": self.tuned}
        info = getattr(self.car, "info", None) or {}         # only the simulator knows laps and departures
        return {**st, "laps": info.get("laps"), "departures": info.get("departures"), "throttle": self._throttle(),
                "tune": tune}, jpg


def create_app(cfg_path="configs/config.yaml", runner=None):
    app = Flask(__name__)
    run = runner or Runner(cfg_path)
    app.config["runner"] = run

    @app.before_request
    def _same_origin_only():
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            abort(403)

    @app.get("/")
    def index():
        return Response(PAGE.read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/api/sources")
    def sources():
        return jsonify([f"sim:{t}" for t in TRACKS] + ["real car"])

    @app.post("/api/start")
    def start():
        b = request.get_json(silent=True) or {}
        try:
            key = run.start(b.get("source", "sim:mat"), b.get("ip"), b.get("throttle_max"), b.get("seconds", 60), b.get("mode", "auto"))
        except Exception as e:
            return jsonify(error=str(e) or type(e).__name__), 400
        return jsonify(ok=True, key=key)

    @app.post("/api/drive")
    def drive():
        b = request.get_json(silent=True) or {}
        try:
            run.drive(b.get("key"), b["wheel"], b["speed"], b["seq"])
        except RuntimeError as e:
            return jsonify(error=str(e)), 409
        except (KeyError, TypeError, ValueError):
            return jsonify(error="wheel, speed and seq must be numbers"), 400
        return jsonify(ok=True)

    @app.post("/api/tune")
    def tune():
        b = request.get_json(silent=True) or {}
        try:
            run.tune(b.get("key"), bool(b.get("stop")))
        except RuntimeError as e:
            return jsonify(error=str(e)), 409
        return jsonify(ok=True)

    @app.post("/api/stop")
    def stop():
        run.stop()
        return jsonify(ok=True)

    @app.get("/api/status")
    def status():
        return jsonify(run.snapshot()[0])

    @app.get("/stream.mjpg")
    def stream():
        def gen():
            last = None
            while True:
                st, jpg = run.snapshot()
                if jpg is not None and jpg is not last:
                    last = jpg
                    yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                elif st["status"] not in ("running", "stopping", "video lost - stopped"):
                    return
                time.sleep(0.03)
        return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=f")

    return app


def main():
    ap = argparse.ArgumentParser(prog="python -m web.app")
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = phones on the same WiFi can open the page")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--config", default="configs/config.yaml")
    a = ap.parse_args()
    create_app(a.config).run(a.host, a.port, threaded=True)


if __name__ == "__main__":
    main()
