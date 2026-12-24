"""The control page:  python -m web.app [--port 8765] [--host 0.0.0.0]

The page connects to the car (or the simulator) once and stays connected (race/session.py). Meanwhile you choose:
drive by hand (keyboard or touch), let the car drive by itself, or auto tune. The page itself is web/page.html.
"""
import argparse
import atexit
import threading
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request

from race.session import Session
from sim import TRACKS

PAGE = Path(__file__).with_name("page.html")
NOTHING = {"source": None, "mode": "idle", "status": "idle", "link": {"state": "none"}, "wheel": 50.0, "speed": 0.0}


class Hub:
    """Holds the one session that all pages share."""

    def __init__(self, cfg_path):
        self.cfg_path, self.session = cfg_path, None
        self._lock = threading.Lock()

    def connect(self, source, ip=None, throttle_max=None):
        with self._lock:
            old, self.session = self.session, None
            if old:
                old.close()
            self.session = Session(source, self.cfg_path, ip or None, throttle_max or None)

    def need(self):
        if not self.session:
            raise RuntimeError("Not connected. Choose a car or a track first.")
        return self.session

    def close(self):
        if self.session:
            self.session.close()


def create_app(cfg_path="configs/config.yaml"):
    app = Flask(__name__)
    hub = Hub(cfg_path)
    app.config["hub"] = hub

    @app.before_request
    def _same_origin_only():
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            abort(403)

    def answer(action):
        """Run action(request body) and turn errors into a message for the page."""
        try:
            return jsonify(ok=True, **(action(request.get_json(silent=True) or {}) or {}))
        except PermissionError as e:
            return jsonify(error=str(e)), 409
        except KeyError as e:
            return jsonify(error=f"missing value: {e}"), 400
        except Exception as e:
            return jsonify(error=str(e) or type(e).__name__), 400

    @app.get("/")
    def index():
        return Response(PAGE.read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/api/sources")
    def sources():
        return jsonify(["real car"] + [f"sim:{t}" for t in TRACKS])

    @app.post("/api/connect")
    def connect():
        return answer(lambda b: hub.connect(b["source"], b.get("ip"), b.get("throttle_max")))

    @app.post("/api/mode")
    def mode():
        return answer(lambda b: {"key": hub.need().drive(b["mode"], b.get("seconds", 60))})

    @app.post("/api/stop")
    def stop():
        return answer(lambda b: hub.session and hub.session.stop())

    @app.post("/api/drive")
    def drive():
        return answer(lambda b: hub.need().steer(b.get("key"), b["wheel"], b["speed"], b["seq"]))

    @app.post("/api/tune")
    def tune():
        return answer(lambda b: hub.need().tune(b.get("key"), bool(b.get("stop"))))

    @app.get("/api/status")
    def status():
        s = hub.session
        return jsonify(s.snapshot()[0] if s else NOTHING)

    @app.get("/stream.mjpg")
    def stream():
        def pictures():
            last, sent = None, 0.0
            while True:
                s = hub.session
                jpg = s.snapshot()[1] if s else None
                # repeat an old picture now and then: that is how we notice that the page is gone
                if jpg is not None and (jpg is not last or time.monotonic() - sent > 1):
                    last, sent = jpg, time.monotonic()
                    yield b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg) + jpg + b"\r\n"
                time.sleep(0.02)
        return Response(pictures(), mimetype="multipart/x-mixed-replace; boundary=f")

    return app


def main():
    ap = argparse.ArgumentParser(prog="python -m web.app")
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = phones on the same WiFi can open the page")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--config", default="configs/config.yaml")
    a = ap.parse_args()
    app = create_app(a.config)
    atexit.register(app.config["hub"].close)                 # the last thing the car hears is "stop"
    app.run(a.host, a.port, threaded=True)


if __name__ == "__main__":
    main()
