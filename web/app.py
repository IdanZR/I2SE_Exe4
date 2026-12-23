"""Phone-friendly control page (FR-9):  python -m web.app [--port 8765] [--host 0.0.0.0]

Start / Stop a run, watch the live overlay, read Wheel and Speed. Sources: the simulator (any track) or the real car
(its RTSP camera + UDP control). Stop, a lost camera and the 60 s limit all set Speed to 0.
"""
import argparse
import time

from flask import Flask, Response, abort, jsonify, request

from race.car import UdpCar, SimCar
from race.config import load_car, load_run, load_safety
from race.live import LiveDriver
from race.sources import LatestFrame
from sim import FpvSim, TRACKS
from sim.config import load_sim_config

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Amazing Race</title>
<style>
 body{margin:0;font-family:system-ui,sans-serif;background:#111;color:#eee}
 main{max-width:720px;margin:auto;padding:12px}
 img{width:100%;background:#000;border-radius:8px;min-height:120px}
 .row{display:flex;gap:8px;margin:10px 0;flex-wrap:wrap}
 select,input,button{font-size:18px;padding:12px;border-radius:8px;border:0}
 select,input{flex:1;min-width:120px}
 button{flex:1;font-weight:700}
 #go{background:#2e9e4f;color:#fff} #stop{background:#d33;color:#fff}
 .big{display:flex;gap:8px} .big div{flex:1;background:#222;border-radius:8px;padding:10px;text-align:center}
 .big b{display:block;font-size:34px} #status{margin:8px 0;color:#9cf}
 #err{color:#f88}
</style></head><body><main>
<h2>The Amazing Race</h2>
<img id="v" alt="live overlay">
<div class="big"><div>Wheel<b id="w">-</b></div><div>Speed<b id="s">-</b></div><div>Time<b id="t">-</b></div></div>
<div id="status">idle</div><div id="err"></div>
<div class="row"><select id="src"></select><input id="ip" placeholder="car IP (from config)"></div>
<div class="row"><input id="tmax" placeholder="max throttle (from config)" title="throttle byte for Speed 100%, e.g. 0x8A"><input id="secs" type="number" value="60" title="seconds"></div>
<div class="row"><button id="go">Start</button><button id="stop">STOP</button></div>
<script>
const $=id=>document.getElementById(id);
fetch('/api/sources').then(r=>r.json()).then(l=>{$('src').innerHTML=l.map(x=>`<option>${x}</option>`).join('')});
async function post(u,b){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});return r.json()}
$('go').onclick=async()=>{const r=await post('/api/start',{source:$('src').value,ip:$('ip').value,throttle_max:$('tmax').value,seconds:+$('secs').value});$('err').textContent=r.error||'';$('v').src='/stream.mjpg?'+Date.now()};
$('stop').onclick=()=>post('/api/stop');
setInterval(async()=>{const s=await (await fetch('/api/status')).json();
 $('w').textContent=s.wheel.toFixed(0)+'%';$('s').textContent=s.speed.toFixed(0)+'%';$('t').textContent=s.seconds.toFixed(0)+'s';
 $('status').textContent=s.status+(s.dir?'  ('+s.dir+')':'');if(s.error)$('err').textContent=s.error},400);
</script></main></body></html>"""


class Runner:
    """Holds the one active run."""

    def __init__(self, cfg_path):
        self.cfg_path = cfg_path
        self.driver = None

    def start(self, source, ip=None, throttle_max=None, seconds=60.0):
        if self.driver and self.driver.running:
            raise RuntimeError("a run is already active - press STOP first")
        safety = load_safety(self.cfg_path)
        safety.max_run_s = float(seconds)
        if source.startswith("sim:"):
            track = source[4:]
            if track not in TRACKS:
                raise ValueError(f"unknown track {track}")
            cfg = load_sim_config(self.cfg_path)
            car = SimCar(FpvSim(track, cfg, seed=0))
            car.open()
            self.driver = LiveDriver(lambda: (car.frame, 0.0), car, self.cfg_path, cfg.fps, (cfg.width, cfg.height),
                                     name=time.strftime("%Y%m%d_%H%M%S") + f"_web_{track}", safety=safety)
        elif source == "real car":
            cc = load_car(self.cfg_path)
            ip = ip or cc.ip
            cam = LatestFrame(f"rtsp://{ip}/live/ch00_1", load_run(self.cfg_path).fps)
            car = UdpCar(ip, cc.port, throttle_start=cc.throttle_start,
                         throttle_max=int(str(throttle_max), 0) if throttle_max else cc.throttle_max)
            self.driver = LiveDriver(cam.get, car, self.cfg_path, cam.fps, cam.size,
                                     name=time.strftime("%Y%m%d_%H%M%S") + "_web_realcar", safety=safety,
                                     on_close=cam.close, paced=False)
        else:
            raise ValueError(f"unknown source {source}")
        self.driver.start()

    def stop(self):
        if self.driver:
            self.driver.stop()

    def snapshot(self):
        if not self.driver:
            return {"status": "idle", "wheel": 50.0, "speed": 0.0, "frames": 0, "seconds": 0.0, "dir": None,
                    "lane_found": False, "error": None}, None
        return self.driver.snapshot()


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
        return PAGE

    @app.get("/api/sources")
    def sources():
        return jsonify([f"sim:{t}" for t in TRACKS] + ["real car"])

    @app.post("/api/start")
    def start():
        b = request.get_json(silent=True) or {}
        try:
            run.start(b.get("source", "sim:mat"), b.get("ip"), b.get("throttle_max"), b.get("seconds", 60))
        except Exception as e:
            return jsonify(error=f"{type(e).__name__}: {e}"), 400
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
