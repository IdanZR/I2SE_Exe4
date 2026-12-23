"""Bench check for the real car, run BEFORE driving autonomously (car lifted off the ground or in open space).

    python -m scripts.car_check steer            # sweep wheel 50 -> 0 -> 100 -> 50 (watch which way the wheels turn)
    python -m scripts.car_check speed            # step Speed 0 -> 10 -> 20 ... up to --max-speed, 1 s each
    python -m scripts.car_check keys             # live keyboard: A/D wheel, W/S speed +/-, X stop, Q quit (needs a display)
    python -m scripts.car_check distance --speed 50   # drive straight 2 s, measure with a tape -> control.full_speed
    python -m scripts.car_check circle --speed 40     # full right circle, measure its diameter -> control.full_steer_deg
    add --dry-run to print the bytes instead of sending them.
"""
import argparse
import math
import time

from race.car import UdpCar
from race.car.udp import build_packet
from race.config import load_car
from sim.config import load_sim_config

HZ = 20


class PrintSock:
    def sendto(self, data, addr):
        print(data.hex(" "), "->", addr)

    def close(self):
        pass


def hold(car, wheel, speed, seconds):
    for _ in range(int(seconds * HZ)):
        car.send(wheel, speed)
        time.sleep(1 / HZ)


def steer(car):
    for w in (50, 25, 0, 25, 50, 75, 100, 75, 50):
        print(f"wheel {w}")
        hold(car, w, 0, 1.0)


def speed(car, top):
    for s in range(0, int(top) + 1, 10):
        print(f"speed {s}  (throttle byte 0x{build_packet(50, s, **car.kw)[10]:02X})")
        hold(car, 50, s, 1.0)


def full_speed(meters, seconds, speed_pct, cam_height_m):
    """Camera heights per second at Speed 100 %."""
    return meters / seconds / (speed_pct / 100) / cam_height_m


def full_steer_deg(diameter_m, wheelbase_m):
    """Wheel angle that drives a circle of this diameter (measured at the middle of the car)."""
    return math.degrees(math.atan(wheelbase_m / (diameter_m / 2)))


def distance(car, pct, sim):
    hold(car, 50, pct, 2.0)
    car.stop()
    m = float(input("Distance driven in cm: ")) / 100
    print(f"config:  control.full_speed: {full_speed(m, 2.0, pct, sim.cam_height_m):.1f}"
          f"    sim.max_speed_mps: {m / 2 / (pct / 100):.2f}")


def circle(car, pct, sim):
    hold(car, 100, pct, 4.0)
    car.stop()
    d = float(input("Diameter of the circle in cm (middle of the car): ")) / 100
    print(f"config:  control.full_steer_deg and sim.max_steer_deg: {full_steer_deg(d, sim.wheelbase_m):.1f}")


def keys(car):
    import cv2
    import numpy as np
    w, s = 50.0, 0.0
    win = np.zeros((80, 360, 3), np.uint8)
    while True:
        img = win.copy()
        cv2.putText(img, f"wheel {w:.0f}  speed {s:.0f}", (10, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        cv2.imshow("car check (A/D W/S X Q)", img)
        k = cv2.waitKey(int(1000 / HZ)) & 0xFF
        w = {ord("a"): w - 5, ord("d"): w + 5, ord("c"): 50}.get(k, w)
        s = {ord("w"): s + 5, ord("s"): s - 5, ord("x"): 0}.get(k, s)
        if k == ord("x"):
            w = 50
        if k in (ord("q"), 27):
            break
        w, s = min(100, max(0, w)), min(100, max(0, s))
        car.send(w, s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["steer", "speed", "keys", "distance", "circle"])
    ap.add_argument("--config", default="configs/config.yaml")
    ap.add_argument("--ip", default=None, help="default: car.ip in the config")
    ap.add_argument("--throttle-max", type=lambda x: int(x, 0), default=None, help="default: car.throttle_max in the config")
    ap.add_argument("--speed", type=float, default=50, help="Speed %% for distance / circle")
    ap.add_argument("--max-speed", type=float, default=30)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cc, sim = load_car(a.config), load_sim_config(a.config)
    car = UdpCar(a.ip or cc.ip, cc.port, throttle_max=a.throttle_max or cc.throttle_max, throttle_start=cc.throttle_start,
                 sock=PrintSock() if a.dry_run else None)
    with car:
        try:
            {"steer": steer, "speed": lambda c: speed(c, a.max_speed), "keys": keys,
             "distance": lambda c: distance(c, a.speed, sim), "circle": lambda c: circle(c, a.speed, sim)}[a.mode](car)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
