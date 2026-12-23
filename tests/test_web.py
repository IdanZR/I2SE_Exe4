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
