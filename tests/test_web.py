import time

import pytest

from race.car import RecordingCar
from race.session import Session
from web.app import create_app


def wait_for(condition, seconds=15):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timeout"
        time.sleep(0.05)


class Page:
    """What web/page.html does, without a browser."""

    def __init__(self, source):
        self.app = create_app()
        self.c, self.seq, self.key = self.app.test_client(), 0, None
        assert self.post("/api/connect", source=source).status_code == 200
        wait_for(lambda: self.hub.session.frame()[0] is not None)

    hub = property(lambda self: self.app.config["hub"])
    status = property(lambda self: self.c.get("/api/status").get_json())

    def post(self, url, **body):
        return self.c.post(url, json=body)

    def mode(self, mode, **kw):
        r = self.post("/api/mode", mode=mode, **kw)
        assert r.status_code == 200, r.get_json()
        self.key = r.get_json()["key"]

    def drive(self, wheel, speed):
        self.seq += 1
        return self.post("/api/drive", key=self.key, wheel=wheel, speed=speed, seq=self.seq)


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = Page("sim:oval")
    yield p
    run = p.hub.session.run
    p.hub.close()
    if run:
        run.join(20)


def test_modes_can_be_changed_while_the_connection_stays(page):
    session = page.hub.session
    assert "Wheel" in page.c.get("/").get_data(as_text=True)
    page.mode("auto", seconds=20)
    wait_for(lambda: page.status["speed"] > 0)
    assert page.status["mode"] == "auto" and page.status["limit"] == 20
    page.mode("manual")                                  # straight from autonomous to manual
    wait_for(lambda: page.drive(70, 40).status_code == 200 and (page.status["wheel"], page.status["speed"]) == (70, 40))
    assert page.post("/api/stop").status_code == 200
    st = page.status
    assert (st["mode"], st["speed"], st["link"]["state"]) == ("idle", 0, "connected")
    assert page.hub.session is session and page.drive(50, 40).status_code == 409


def test_live_picture_without_a_run(page):
    wait_for(lambda: page.hub.session.snapshot()[1] is not None)
    assert page.status["mode"] == "idle"
    wait_for(lambda: page.status["lane_found"])          # the line is already shown before the start


def test_manual_needs_the_key_and_stops_when_the_page_is_silent(page):
    page.mode("manual")
    assert page.post("/api/drive", key="wrong", wheel=50, speed=40, seq=1).status_code == 409
    assert page.post("/api/drive", key=page.key, wheel="x", speed=40, seq=1).status_code == 400
    wait_for(lambda: page.drive(50, -40).status_code == 200 and page.status["speed"] == -40)       # backwards
    wait_for(lambda: page.hub.session.car.sim.v < -0.05 or page.drive(50, -40).status_code != 200)
    wait_for(lambda: page.status["speed"] == 0, 3)
    assert page.status["mode"] == "manual"


def test_a_short_tap_ends_auto_tune(page):
    page.mode("manual")
    assert page.post("/api/tune", key="wrong").status_code == 409
    page.drive(50, 0)
    assert page.post("/api/tune", key=page.key).status_code == 200
    wait_for(lambda: page.drive(50, 0).status_code == 200 and page.status["tune"]["percent"] > 0)
    page.post("/api/tune", key=page.key, stop=True)
    assert not page.status["tune"]["active"] and "took over" in page.status["tune"]["error"]


def test_wrong_requests_are_refused():
    c = create_app().test_client()
    assert c.post("/api/stop", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/api/connect", json={"source": "nope"}).status_code == 400
    assert c.post("/api/connect", json={"source": "real car", "throttle_max": "0x300"}).status_code == 400
    assert c.post("/api/mode", json={"mode": "auto"}).status_code == 400
    assert c.get("/api/status").get_json()["link"]["state"] == "none"


def test_late_manual_command_cannot_undo_a_release():
    from race.manual import ManualControl
    m = ManualControl()
    m.set(50, 40, 1)
    m.set(50, 0, 3)
    m.set(50, 40, 2)                                   # overtaken on the way
    assert m.get() == (50, 0)


class FakeCamera:
    """A real-car camera whose picture can be switched off."""
    fps, state, measured_fps, reconnects = 25.0, "connected", 25.0, 0

    def __init__(self):
        from sim import FpvSim, SimConfig
        self.pictures = [FpvSim("mat", SimConfig(width=424, height=238), seed=i).render() for i in range(2)]
        self.on, self.last = True, time.monotonic()

    def get(self):
        if self.on:
            self.last = time.monotonic()
        return self.pictures[int(time.monotonic() * 25) % 2], time.monotonic() - self.last

    def close(self):
        pass


def test_real_car_hears_stop_between_runs_and_does_not_drive_off_after_a_lost_picture(tmp_path):
    import shutil
    shutil.copy("configs/config.yaml", tmp_path / "config.yaml")
    cam, car = FakeCamera(), RecordingCar()
    s = Session("real car", str(tmp_path / "config.yaml"), out_root=str(tmp_path), camera=cam, car=car)
    try:
        wait_for(lambda: len(car.sent) > 5)
        assert all(c.speed == 0 for c in car.sent)
        s.drive("auto", 30)
        wait_for(lambda: car.last.speed > 0)
        cam.on = False
        wait_for(lambda: car.last.speed == 0, 2)
        wait_for(lambda: s.snapshot()[0]["mode"] == "idle", 6)
        assert s.snapshot()[0]["status"] == "video lost"
        cam.on, n = True, len(car.sent)                 # the picture is back: the car waits for a person
        time.sleep(0.5)
        assert len(car.sent) > n + 3 and all(c.speed == 0 for c in car.sent[n:])
        s.drive("auto", 30)
        wait_for(lambda: car.last.speed > 0)
    finally:
        s.close()
        s.run.join(20)
    assert car.last.speed == 0


def test_pictures_come_one_by_one_before_during_and_after_a_run(page):
    def newer(n):
        r = page.c.get(f"/picture.jpg?after={n}")
        assert r.status_code == 200 and r.data[:2] == b"\xff\xd8"
        assert int(r.headers["X-Number"]) > n
        return int(r.headers["X-Number"])
    wait_for(lambda: page.c.get("/picture.jpg").status_code == 200)
    n = newer(newer(0))
    page.mode("auto", seconds=20)
    for _ in range(5):
        n = newer(n)
    page.post("/api/stop")
    newer(newer(n))
