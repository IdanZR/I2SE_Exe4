"""Auto tune: the car makes short test moves, watches the floor with its own camera and measures itself.

1. Short pushes forward and back, each a little stronger -> which motor values move the car, and how fast.
2. A slow weave forward and back -> how far the wheels turn, whether they are centered, and the total delay.

The person stays in charge: any key, STOP or a closed page ends it at once (see race/live.py).
Motor power is counted in steps from standstill: 0..127, added to (or taken from) the throttle byte 0x80.
"""
from pathlib import Path

import numpy as np
import yaml

from .config import ControlConfig, load_car, load_control
from .motion import FloorMotion

STEPS = [4, 6, 8, 11, 15, 20, 27, 36, 48, 64, 85, 110, 127]
ENOUGH_SPEED = 5.5        # camera heights per second (21 cm/s). Much faster than this the floor can no longer be tracked
WEAVE_SPEED = 2.5
WEAVE = [(20, 0.5), (80, 1.0), (20, 0.5)]
NO_FLOOR = "The camera cannot measure the floor here. Use the track or a floor with a pattern, and more light."


class TuneError(Exception):
    pass


class AutoTuner:
    def __init__(self, wheelbase=1.1, motion=None):
        self.motion, self.wheelbase = motion or FloorMotion(), wheelbase
        self.rows, self.sent = [], []            # (time, duration, forward, turn) per picture; (time, wheel, power)
        self.active, self.text, self.percent, self.error, self.result = True, "Starting", 0, None, None
        self.command = (50.0, 0.0)               # wheel %, power -127..127
        self._plan = self._moves()
        self._t = None

    def cancel(self, reason):
        if self.active:
            self.active, self.error, self.command = False, reason, (50.0, 0.0)

    def step(self, frame, t):
        """One camera picture -> the next (wheel %, power)."""
        m = self.motion.update(frame)
        if self._t is not None and t > self._t:
            self.rows.append((t, t - self._t, *(m or (np.nan, np.nan))))
        self._t = t
        try:
            command = next(self._plan)
            if self.active:                      # cancel() may come from another thread at any time
                self.command = command
        except StopIteration:
            self.active, self.text, self.percent, self.command = False, "Done", 100, (50.0, 0.0)
        except TuneError as e:
            self.cancel(str(e))
        self.sent.append((t, *self.command))
        return self.command

    # -- the moves ---------------------------------------------------------------
    def _hold(self, wheel, power, seconds):
        end = self._t + seconds
        while self._t < end - 1e-6:
            yield wheel, power

    def _moves(self):
        yield from self._hold(50, 0, 0.8)
        speeds = []
        for i, power in enumerate(STEPS):
            self.text, self.percent = f"Finding the motor power (step {i + 1})", 5 + 5 * i
            t0 = self._t
            yield from self._hold(50, power, 0.8)
            yield from self._hold(50, 0, 0.7)
            yield from self._hold(50, -power, 0.8)       # back to where it came from
            yield from self._hold(50, 0, 0.7)
            speed = self._speed(t0, self._t)
            if speed is None or (speeds and speed < 1.1 * speeds[-1][1] and speeds[-1][1] > 1.5):
                break                                    # too fast for the camera: this push does not count
            speeds.append((power, speed))
            if speed >= ENOUGH_SPEED:
                break
        if not speeds:
            raise TuneError(NO_FLOOR)
        motor = self._fit_motor(speeds)
        self.text, self.percent = "Measuring the steering", 75
        power = min(motor["zero"] + WEAVE_SPEED / motor["gain"], speeds[-1][0])
        t0 = self._t
        for sign in (1, -1):
            yield from self._hold(20, 0, 0.3)            # let the wheels turn before the car starts
            for wheel, seconds in WEAVE:
                yield from self._hold(wheel, sign * power, seconds)
            yield from self._hold(50, 0, 0.7)
            self.percent += 10
        self.result = {**motor, **self._fit_steering(t0, motor)}

    # -- the sums ------------------------------------------------------------------
    def _speed(self, t0, t1):
        """Steady speed of a push forward and back, or None if it could not be seen."""
        r = np.array([x for x in self.rows if t0 < x[0] <= t1])
        if len(r) < 8 or np.isnan(r[:, 2]).mean() > 0.25:
            return None
        r = r[~np.isnan(r[:, 2])]
        v = np.abs(r[:, 2] / r[:, 1])
        return float(np.median(v[v > 0.8 * np.percentile(v, 90)]))

    @staticmethod
    def _fit_motor(speeds):
        """speed = gain * (power - zero), from the pushes that really moved the car."""
        s = np.array(speeds, float)
        top = s[:, 1].max()
        if top < 1.0:
            raise TuneError("The car did not move, or far too slowly. Is it on the floor with a full battery?")
        s = s[s[:, 1] > 0.15 * top]
        if len(s) < 2:
            raise TuneError("The motor reacts too suddenly to be measured. Try again with a full battery.")
        gain, shift = np.polyfit(s[:, 0], s[:, 1], 1)
        if gain <= 0:
            raise TuneError("More power did not make the car faster. Did it hit something?")
        return {"gain": float(gain), "zero": float(np.clip(-shift / gain, 0, s[0, 0]))}

    def _fit_steering(self, t0, motor):
        """wheel angle = full * (wheel % - 50 - trim) / 50, seen `delay` seconds after the command."""
        r = np.array([x for x in self.rows if x[0] > t0])
        t, wheel, power = np.array(self.sent).T
        area = np.r_[0, np.cumsum(wheel[:-1] * np.diff(t))]                       # integral of the wheel command
        forward = np.sign(power) * np.maximum(np.abs(power) - motor["zero"], 0) * motor["gain"]
        way = np.r_[0, np.cumsum(forward[:-1] * np.diff(t))]                      # integral of the expected speed
        all_rows = r[~np.isnan(r[:, 3])]
        best = None
        for delay in np.arange(0.0, 1.0, 0.01):
            a, b = all_rows[:, 0] - all_rows[:, 1] - delay, all_rows[:, 0] - delay
            drive = (np.interp(b, t, way) - np.interp(a, t, way)) / all_rows[:, 1]
            on = np.abs(drive) > 0.5 * WEAVE_SPEED                                # only while the car should be driving
            if on.sum() < 35:
                continue
            r, a, b = all_rows[on], a[on], b[on]
            # The floor is noisy at single pictures; the expected speed of the measured motor is smoother.
            angle = np.degrees(np.arctan(self.wheelbase * r[:, 3] / r[:, 1] / drive[on]))
            u = (np.interp(b, t, area) - np.interp(a, t, area)) / r[:, 1] - 50
            w = np.ones(len(u))
            for _ in range(4):                                                    # wrong pictures count little
                k, shift = np.polyfit(u, angle, 1, w=w)
                e = angle - k * u - shift
                w = 1 / (1 + (e / 4) ** 2)
            cost = np.minimum(np.abs(e), 15).mean()
            if best is None or cost < best[0]:
                best = cost, delay, k, shift, abs(np.corrcoef(u, angle)[0, 1])
        if best is None:
            raise TuneError(NO_FLOOR)
        _, delay, k, shift, fit = best
        full = abs(k) * 50
        if fit < 0.7 or not 5 < full < 60:
            raise TuneError("The steering could not be measured clearly. Try again with more free floor.")
        return {"delay": float(delay), "full_steer": float(full), "trim": float(-shift / k), "reversed": bool(k < 0)}


def to_config(result, car):
    """Measured car -> settings. Real driving speeds stay those that were tuned in the simulator."""
    d = ControlConfig()
    start = 0x80 + int(np.floor(result["zero"]))
    top = min(0xFF, 0x80 + int(np.ceil(result["zero"] + d.full_speed / result["gain"])))
    top = max(top, start + 2)
    full = result["gain"] * (top - 0x80 - result["zero"])
    trim = -result["trim"] if result["reversed"] else result["trim"]      # turning the steering around mirrors the offset too
    percent = lambda p: round(float(np.clip(p * d.full_speed / full, 0, 100)), 1)
    return {
        "car": {"throttle_start": start, "throttle_max": top, "manual_throttle_max": top,
                "steer_reversed": car.steer_reversed != result["reversed"]},
        "control": {"delay_s": round(result["delay"], 2), "full_speed": round(full, 1),
                    "full_steer_deg": round(result["full_steer"], 1), "steer_trim": round(float(np.clip(trim, -d.trim_max, d.trim_max)), 1),
                    "speed_max": percent(d.speed_max), "speed_min": percent(d.speed_min),
                    "look": 2.6},                             # the real delay is longer: aim nearer, or the car cuts the hairpins
    }


def real_car_config(path="configs/config.yaml"):
    """The settings for the real car: real_car.yaml next to the config if auto tune has written one."""
    tuned = Path(path).with_name("real_car.yaml")
    return str(tuned) if tuned.exists() else str(path)


def save(values, path="configs/config.yaml"):
    """Write real_car.yaml: only the measured values; everything else still comes from the normal config."""
    out = Path(path).with_name("real_car.yaml")
    text = "# Written by Auto tune (web page, Manual). Used only for the real car. Delete this file to go back to config.yaml.\n"
    out.write_text(text + yaml.safe_dump({"base": Path(path).name, **values}, sort_keys=False), encoding="utf-8")
    return str(out)


def compare(values, path):
    """[(name, old, new)] for the web page."""
    old = {"car": load_car(path), "control": load_control(path)}
    show = lambda k, v: f"0x{v:02X}" if "throttle" in k else ("yes" if v else "no") if isinstance(v, bool) else str(v)
    return [(k, show(k, getattr(old[s], k)), show(k, v)) for s in values for k, v in values[s].items()]
