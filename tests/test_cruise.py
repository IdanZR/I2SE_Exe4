"""Cruise control: never much faster than wanted whatever the motor does, and safe when the camera cannot measure."""
import numpy as np
import pytest

from race.car import UdpCar
from race.car.udp import build_packet
from race.cruise import Cruise
from race.session import Borrowed
from sim import FpvSim, SimConfig


@pytest.mark.parametrize("gain,zero", [(0.8, 20), (1.2, 9), (2.0, 18)])
def test_it_drives_but_never_too_fast_with_a_weak_and_a_strong_motor(gain, zero):
    """gain: cm/s per power step. Fitted to the real car: 1.2 (videos from above), a quarter second of delay and slow acceleration."""
    sim = FpvSim("oval", SimConfig(width=424, height=238, max_speed_mps=1.0, speed_tau_s=0.4, cmd_delay_frames=5))
    cruise, frame, v = Cruise(25.0, zero), sim.render(), []       # auto tune finds what just starts the motor
    for i in range(110):
        cruise.see(frame)
        frame, info = sim.step(50, max(0.0, cruise.power(4.0) - zero) * gain)
        v.append(info["speed_mps"] * 100)
    assert np.mean(v[60:]) > 6 and max(v) < 1.35 * 4.0 * 3.8                # wanted: 15 cm/s, reached slowly and from below


def test_power_goes_down_when_the_floor_is_a_blur():
    cruise = Cruise(25.0, 20)
    for _ in range(10):
        cruise.note((0.12, 0.0))                       # read as 3, really 4 camera heights per second: as wanted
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


def test_no_jump_when_the_wheels_are_straight_again():
    """Seen from above: after a slow full-lock turn the car shot off at 30 cm/s, because the power for the turn stayed on."""
    cruise = Cruise(25.0, 12)
    for _ in range(60):
        cruise.note((0.06, 0.1))                       # slow in the turn: 1.5 camera heights per second read
        turning = cruise.power(3.9, wheel=0)
    assert turning - cruise.power(3.9, wheel=50) > 3


def test_a_stuck_car_is_pushed_and_let_go_when_it_moves():
    cruise = Cruise(25.0, 12)
    for _ in range(60):
        cruise.note((0.0, 0.0))
        stuck = cruise.power(3.9)
    for _ in range(12):
        cruise.note((0.12, 0.0))
        moving = cruise.power(3.9)
    assert stuck > 28 and moving < stuck - 12


def test_a_fast_bend_is_noticed_although_the_floor_is_a_blur():
    """27 Dec 18:24: the car went out of a bend at 25 cm/s while the floor read 5 to 9, so the power stayed on."""
    def drive(turn):
        cruise = Cruise(25.0, 13)
        for _ in range(12):
            power = cruise.power(3.7, wheel=0)
            cruise.note((0.05, turn))                  # floor: 1.6 camera heights per second
        return cruise.speed, power
    slow, fast = drive(0.02), drive(0.08)              # radians per picture
    assert slow[0] < 2.5 and fast[0] > 6 and fast[1] < slow[1] - 6
