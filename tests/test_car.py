import math

import pytest

from race.car import CarInterface, Command, NullCar, RecordingCar, SimCar, make_car, register_car
from race.car.udp import build_packet
from sim import FpvSim


def test_commands_are_clamped_to_0_100():
    car = RecordingCar()
    car.send(-20, 250)
    car.send(37.5, 12)
    assert [(c.wheel, c.speed) for c in car.sent] == [(0.0, 100.0), (37.5, 12.0)]


def test_non_finite_wheel_becomes_straight():
    car = RecordingCar()
    assert car.send(math.nan, 40).wheel == 50.0


def test_nan_speed_stops():
    car = RecordingCar()
    assert car.send(70, math.nan).speed == 0.0


def test_close_sends_stop_once_and_blocks_further_sends():
    car = RecordingCar()
    with car:
        car.send(80, 60)
    assert (car.sent[-1].wheel, car.sent[-1].speed) == (50.0, 0.0)
    n = len(car.sent)
    car.close()
    assert len(car.sent) == n
    with pytest.raises(RuntimeError):
        car.send(50, 10)


def test_close_without_use_sends_nothing():
    car = RecordingCar()
    car.close()
    assert car.sent == []


def test_factory_and_custom_registration():
    assert isinstance(make_car("null"), NullCar)
    with pytest.raises(ValueError):
        make_car("nope")

    class Fake(CarInterface):
        def _transmit(self, cmd):
            self.got = cmd

    register_car("fake", Fake)
    c = make_car("fake")
    c.send(10, 20)
    assert c.got.wheel == 10


def test_sim_car_steps_the_simulator():
    car = SimCar(FpvSim("mat", seed=0))
    car.open()
    f0 = car.frame
    car.send(50, 60)
    assert car.frame.shape == f0.shape and car.info["progress_m"] >= 0


def test_video_run_sends_every_command_then_stops(tmp_path):
    from race.run import process
    import glob
    clips = glob.glob("recordings/samples/*.mp4")
    if not clips:
        pytest.skip("no sample clip")
    car = RecordingCar()
    stats = process(clips[0], "configs/config.yaml", str(tmp_path), max_frames=10, car=car)
    assert len(car.sent) == stats["frames"] + 1
    assert car.sent[-1].speed == 0.0


def test_udp_packet_layout_and_checksum():
    from race.car.udp import build_packet
    p = build_packet(50, 0)
    assert len(p) == 16 and p[9] == 0x80 and p[10] == 0x80 and p[14] == 0x80 ^ 0x80 ^ 0x80
    assert build_packet(0, 0)[9] == 0x40 and build_packet(100, 0)[9] == 0xC0
    q = build_packet(75, 100, throttle_max=0x8A)
    r = build_packet(50, 1, throttle_max=0x90, throttle_start=0x86)
    assert r[10] == 0x86 and build_packet(50, 0, throttle_start=0x86)[10] == 0x80        # slowest real speed / full stop
    assert q[10] == 0x8A and q[14] == q[9] ^ q[10] ^ q[11]


def test_udp_car_sends_to_address_and_stops_on_close():
    from race.car.udp import UdpCar

    class S:
        sent = []
        def sendto(self, d, a): self.sent.append((d, a))
        def close(self): self.closed = True

    s = S()
    with UdpCar("1.2.3.4", 99, sock=s) as car:
        car.send(100, 100)
    assert s.sent[0][1] == ("1.2.3.4", 99) and s.sent[0][0][9] == 0xC0
    assert s.sent[-1][0][10] == 0x80 and s.sent[-1][0][9] == 0x80 and s.closed


def test_reverse_mirrors_the_throttle_and_is_off_by_default():
    fwd, back = build_packet(50, 50, throttle_max=0xC0), build_packet(50, 50, throttle_max=0xC0, reverse=True)
    assert (fwd[10], back[10]) == (0xA0, 0x60) and back[14] == back[9] ^ back[10] ^ back[11]
    assert build_packet(50, 0, reverse=True)[10] == 0x80
    assert build_packet(50, 100, throttle_max=0xFF, reverse=True)[10] == 0x01
    assert Command.make(50, -30).speed == 0 and not Command.make(50, 0, True).reverse
