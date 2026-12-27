"""Cruise control: the same speed whatever the motor does, and safe when the camera cannot measure."""
import numpy as np
import pytest

from race.car import UdpCar
from race.car.udp import build_packet
from race.cruise import Cruise
from race.session import Borrowed
from sim import FpvSim, SimConfig


@pytest.mark.parametrize("gain,zero", [(0.5, 20), (1.0, 12), (2.0, 18)])
def test_speed_is_kept_with_a_weak_and_a_strong_motor(gain, zero):
    """gain: cm/s per power step. The real car showed 0.5 to 2, a quarter second of delay and slow acceleration."""
    sim = FpvSim("oval", SimConfig(width=424, height=238, max_speed_mps=1.0, speed_tau_s=0.4, cmd_delay_frames=5))
    cruise, frame, v = Cruise(25.0, 15), sim.render(), []
    for i in range(110):
        cruise.see(frame)
        frame, info = sim.step(50, max(0.0, cruise.power(4.0) - zero) * gain)
        v.append(info["speed_mps"] * 100)
    assert np.mean(v[60:]) == pytest.approx(4.0 * 3.8, rel=0.25)
    assert max(v) < 30


def test_power_goes_down_when_the_floor_is_a_blur():
    cruise = Cruise(25.0, 20)
    for _ in range(10):
        cruise.note((0.16, 0.0))                       # 4 camera heights per second: as wanted
        steady = cruise.power(4.0)
    for _ in range(12):
        cruise.note((np.nan, np.nan))
        blind = cruise.power(4.0)
    assert blind < steady - 3 and cruise.power(0) == 0


def test_steering_range_reaches_the_car_through_a_borrowed_car():
    car = UdpCar()
    assert Borrowed(car).set_steer_range(127) == 64
    assert build_packet(0, 0, **car.kw)[9] == 1 and build_packet(100, 0, **car.kw)[9] == 255
    car.set_steering(True)
    car.set_steer_range(100)
    assert build_packet(0, 0, **car.kw)[9] == 228      # still reversed
