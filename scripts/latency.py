"""Measure the delays of the real car. Join the car's WiFi first.

    python -m scripts.latency video     # video delay. Point the car's camera at this computer's screen, about 20 cm away
    python -m scripts.latency drive     # command -> motion seen in the video. Car on the floor, 1 m clear ahead!

`drive` is the whole loop (WiFi + motor + video): put its result in the config as control.delay_s (in seconds) and as
sim.cmd_delay_frames (in frames, without the 0.04 s of the motor), so the simulator is as late as the real car.
"""
import argparse
import statistics
import time

import cv2
import numpy as np

from race.car import UdpCar
from race.config import load_car
from race.sources import LatestFrame


class Frames:
    """Hands out every camera frame once."""

    def __init__(self, get, timeout=3.0):
        self.get, self.timeout, self.last = get, timeout, None

    def next(self):
        end = time.monotonic() + self.timeout
        while time.monotonic() < end:
            frame, _ = self.get()
            if frame is not None and frame is not self.last:
                self.last = frame
                return cv2.GaussianBlur(cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY), (5, 5), 0)
            time.sleep(0.001)
        raise SystemExit("The video stopped.")


def show_screen(value):
    cv2.imshow("latency", np.full((700, 1100), value, np.uint8))
    cv2.waitKey(1)


def video_delay(frames, show=show_screen, rounds=10, settle_s=1.0):
    """Flip the screen black / white and time how long until the camera sees it."""
    def level_after_settling(value):
        end, level = time.monotonic() + settle_s, 0.0
        while time.monotonic() < end:
            show(value)
            level = float(frames.next()[30:60, 53:107].mean())
        return level

    black, white = level_after_settling(0), level_after_settling(255)
    if white - black < 30:
        raise SystemExit("The camera does not see the screen change. Move it closer to the window.")
    times = []
    for i in range(rounds):
        target = 255 if i % 2 else 0
        level_after_settling(255 - target)
        start = time.monotonic()
        show(target)
        while time.monotonic() - start < 2:
            if (float(frames.next()[30:60, 53:107].mean()) > (black + white) / 2) == (target == 255):
                times.append(time.monotonic() - start)
                break
    return times


def drive_delay(frames, car, rounds=3, speed=100.0, rest_s=1.5):
    """Short push forward; time how long until the picture moves."""
    times = []
    for _ in range(rounds):
        end = time.monotonic() + rest_s
        while time.monotonic() < end:                    # stand still, and learn how much the picture flickers anyway
            car.stop()
            still = frames.next()
        limit = 2 * max(float(cv2.absdiff(frames.next(), still).mean()) for _ in range(15)) + 1
        start = time.monotonic()
        while time.monotonic() - start < 1:
            car.send(50, speed if time.monotonic() - start < 0.4 else 0)
            if float(cv2.absdiff(frames.next(), still).mean()) > limit:
                times.append(time.monotonic() - start)
                break
        car.stop()
    return times


def main():
    ap = argparse.ArgumentParser(prog="python -m scripts.latency", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["video", "drive"])
    ap.add_argument("--config", default="configs/config.yaml")
    ap.add_argument("--video", default=None, help="camera URL (default rtsp://<car ip>/live/ch00_1)")
    a = ap.parse_args()
    cc = load_car(a.config)
    cam = LatestFrame(a.video or f"rtsp://{cc.ip}/live/ch00_1")
    try:
        if a.mode == "video":
            times = video_delay(Frames(cam.get))
        else:
            if input("Is there 1 m clear ahead of the car? [y/N] ").strip().lower() != "y":
                return
            with UdpCar(cc.ip, cc.port, throttle_max=cc.throttle_max, throttle_start=cc.throttle_start) as car:
                times = drive_delay(Frames(cam.get), car)
    finally:
        cam.close()
        cv2.destroyAllWindows()
    if not times:
        raise SystemExit("No measurement succeeded.")
    mid = statistics.median(times)
    print(f"{a.mode} delay: median {1000 * mid:.0f} ms, worst {1000 * max(times):.0f} ms ({len(times)} measurements)")
    if a.mode == "drive":
        print(f"config:  control.delay_s: {mid:.2f}    sim.cmd_delay_frames: {max(0, round((mid - 0.04) * 25))}")


if __name__ == "__main__":
    main()
