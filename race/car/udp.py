"""The WiFi "Tech FPV Car": 16-byte UDP drive packets (protocol from https://github.com/naomital/my-car-control).

Byte 9 = steering, byte 10 = throttle, byte 14 = XOR of bytes 9, 10, 11. 0x80 is centered / stopped.
Steering 0x40..0xC0 is full left..full right ('A' lowers it, 'D' raises it in the reference script).
Throttle above 0x80 drives forward, below 0x80 backward. The reference script used 0x8A and 0x76, both "gentle"; on our car
that is very slow. `throttle_max` (the byte for Speed 100 %) must be raised step by step while testing.
Small throttle values may not move the motor at all. `throttle_start` is the byte for the slowest speed that does.
"""
import socket

from .base import CarInterface, Command

BASE_PACKET = bytes.fromhex("ca 47 d5 00 00 00 00 00 66 80 80 80 00 00 80 99")
STEERING, THROTTLE, CHECKSUM = 9, 10, 14
CENTER = 0x80


def build_packet(wheel: float, speed: float, steer_min=0x40, steer_max=0xC0, throttle_max=0x8A, throttle_start=CENTER, reverse=False) -> bytes:
    """Wheel/Speed in % -> packet. wheel 0/50/100 -> steer_min/0x80/steer_max, speed 0 -> 0x80,
    speed 0+..100 -> throttle_start..throttle_max. reverse mirrors the throttle to the other side of 0x80."""
    w = min(100.0, max(0.0, wheel)) / 100.0
    steer = round(steer_min + (steer_max - steer_min) * w) if abs(w - 0.5) > 1e-9 else CENTER
    thr = round(throttle_start + (throttle_max - throttle_start) * min(100.0, speed) / 100.0) if speed > 0 else CENTER
    if reverse:
        thr = max(0, 2 * CENTER - thr)
    p = bytearray(BASE_PACKET)
    p[STEERING], p[THROTTLE] = steer, thr
    p[CHECKSUM] = p[9] ^ p[10] ^ p[11]
    return bytes(p)


class UdpCar(CarInterface):
    """Real car over WiFi. Re-send at least ~20 times a second: the car expects a heartbeat."""

    def __init__(self, ip="172.16.11.1", port=23458, throttle_max=0x8A, steer_min=0x40, steer_max=0xC0,
                 throttle_start=CENTER, steer_reversed=False, sock: socket.socket | None = None):
        super().__init__()
        self.addr = (ip, int(port))
        self.kw = dict(steer_min=int(steer_min), steer_max=int(steer_max), throttle_max=int(throttle_max),
                       throttle_start=int(throttle_start))
        self.set_steering(steer_reversed)
        self.sock = sock

    def set_range(self, start, top):
        """Change the throttle bytes of Speed 0+ and 100 %. -> the old ones."""
        old = self.kw["throttle_start"], self.kw["throttle_max"]
        self.kw.update(throttle_start=int(start), throttle_max=int(top))
        return old

    def set_steer_range(self, steps):
        """Wheel 0 / 100 % = 0x80 -+ steps. -> the old number."""
        old, back = abs(self.kw["steer_max"] - CENTER), self.kw["steer_min"] > self.kw["steer_max"]
        self.kw.update(steer_min=CENTER - int(steps), steer_max=CENTER + int(steps))
        self.set_steering(back)
        return old

    def set_steering(self, reversed_):
        low, high = sorted((self.kw["steer_min"], self.kw["steer_max"]))
        self.kw.update(steer_min=high if reversed_ else low, steer_max=low if reversed_ else high)

    def _open(self):
        self.sock = self.sock or socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def _transmit(self, cmd: Command):
        try:
            self.sock.sendto(build_packet(cmd.wheel, cmd.speed, reverse=cmd.reverse, **self.kw), self.addr)
        except OSError:                                      # no network right now: the picture is gone too, which stops
            pass                                             # the run (see race/live.py). Keep trying.

    def _close(self):
        for _ in range(9):                                   # UDP may drop packets: repeat the stop (close sent one)
            self._transmit(Command())
        self.sock.close()
