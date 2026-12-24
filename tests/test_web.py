import time

from web.app import create_app


def wait_for(condition, seconds=15):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timeout"
        time.sleep(0.05)


def test_web_run_in_sim(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import shutil, pathlib
    shutil.copy(pathlib.Path(__file__).parent.parent / "configs/config.yaml", tmp_path / "config.yaml")
    app = create_app(str(tmp_path / "config.yaml"))
    c = app.test_client()
    assert "Wheel" in c.get("/").get_data(as_text=True)
    assert "sim:mat" in c.get("/api/sources").get_json()
    assert c.post("/api/start", json={"source": "sim:mat", "seconds": 20}).status_code == 200
    assert c.post("/api/start", json={"source": "sim:mat"}).status_code == 400      # already running
    wait_for(lambda: c.get("/api/status").get_json()["frames"] > 3)
    c.post("/api/stop")
    wait_for(lambda: c.get("/api/status").get_json()["status"] == "stopped")


def test_cross_site_post_is_refused_and_bad_source_rejected(tmp_path):
    c = create_app().test_client()
    assert c.post("/api/stop", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/api/start", json={"source": "nope"}).status_code == 400


def test_manual_drive_moves_the_simulator_and_stops_when_the_page_is_silent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = create_app()
    c = app.test_client()
    key = c.post("/api/start", json={"source": "sim:oval", "mode": "manual"}).get_json()["key"]
    status = lambda: c.get("/api/status").get_json()
    try:
        assert c.post("/api/drive", json={"key": "wrong", "wheel": 50, "speed": 40, "seq": 1}).status_code == 409
        assert c.post("/api/drive", json={"key": key, "wheel": "x", "speed": 40, "seq": 1}).status_code == 400
        seq = iter(range(1, 10000))

        def gas():
            assert c.post("/api/drive", json={"key": key, "wheel": 70, "speed": 40, "seq": next(seq)}).status_code == 200
            return status()["speed"] == 40 and status()["wheel"] == 70
        wait_for(gas)
        assert status()["mode"] == "manual"
        wait_for(lambda: status()["speed"] == 0 and status()["wheel"] == 50, 3)      # no more messages: the car stops
        assert status()["status"] == "running"
    finally:
        c.post("/api/stop")
        app.config["runner"].driver.join(20)
    assert c.post("/api/drive", json={"key": key, "wheel": 50, "speed": 40, "seq": 99999}).status_code == 409


def test_late_manual_command_cannot_undo_a_release():
    from race.manual import ManualControl
    m = ManualControl()
    m.set(50, 40, 1)
    m.set(50, 0, 3)
    m.set(50, 40, 2)                                   # overtaken on the way
    assert m.get() == (50, 0)


def test_manual_reverse_drives_the_simulator_backwards(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = create_app()
    c, run = app.test_client(), app.config["runner"]
    key = c.post("/api/start", json={"source": "sim:oval", "mode": "manual"}).get_json()["key"]
    seq = iter(range(1, 10000))
    try:
        def back():
            c.post("/api/drive", json={"key": key, "wheel": 50, "speed": -40, "seq": next(seq)})
            return run.car.sim.v < -0.05 and c.get("/api/status").get_json()["speed"] == -40
        wait_for(back)
    finally:
        c.post("/api/stop")
        run.driver.join(20)


def test_a_short_tap_ends_auto_tune(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = create_app()
    c = app.test_client()
    key = c.post("/api/start", json={"source": "sim:mat", "mode": "manual"}).get_json()["key"]
    seq = iter(range(1, 10000))
    try:
        def tuning():
            c.post("/api/drive", json={"key": key, "wheel": 50, "speed": 0, "seq": next(seq)})
            return (c.get("/api/status").get_json()["tune"] or {}).get("percent", 0) > 0
        wait_for(lambda: c.get("/api/status").get_json()["frames"] > 0)
        assert c.post("/api/tune", json={"key": "wrong"}).status_code == 409
        assert c.post("/api/tune", json={"key": key}).status_code == 200
        wait_for(tuning)
        c.post("/api/tune", json={"key": key, "stop": True})
        tune = c.get("/api/status").get_json()["tune"]
        assert not tune["active"] and "took over" in tune["error"]
    finally:
        c.post("/api/stop")
        app.config["runner"].driver.join(20)
