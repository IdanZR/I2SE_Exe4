# Sprint 5 - car control interface

The driver talks to any car through one small interface, `race.car.CarInterface`. Vision and control never know
whether they drive the simulator, a test double or the real RC car.

| Signal | Range | Meaning |
|--------|-------|---------|
| `wheel` | 0-100 % | 50 = straight, <50 = left, >50 = right |
| `speed` | 0-100 % | 0 = stop, 100 = full throttle, no reverse |

## Contract

- `send(wheel, speed)` clamps both to 0-100, turns a non-finite value into straight / stop, transmits, and returns the `Command` actually sent.
- `close()` (or leaving a `with` block) always sends `wheel=50, speed=0` first, and is safe to call twice. A closed car refuses further commands.
- A new car implements only `_transmit(cmd)` (and optionally `_open` / `_close`).

## Included cars

| Name | Class | Use |
|------|-------|-----|
| `null` | `NullCar` | discard commands (video replay) |
| `recording` | `RecordingCar` | keep every command (tests) |
| `sim` | `SimCar` | the FPV simulator; `send` advances one frame |
| `udp` | `UdpCar` | the real WiFi FPV car (protocol from [naomital/my-car-control](https://github.com/naomital/my-car-control)) |

## Adding the real car

```python
from race.car import CarInterface, register_car

class HttpCar(CarInterface):
    def __init__(self, url): super().__init__(); self.url = url
    def _transmit(self, cmd): requests.get(self.url, params={"wheel": cmd.wheel, "speed": cmd.speed}, timeout=0.2)

register_car("http", HttpCar)
car = make_car("http", url="http://192.168.4.1/drive")
```

## Real car (UDP)

`python -m scripts.drive_real` reads the car's camera, drives it, and always sends stop on exit. The packet is 16 bytes:

| Byte | Meaning |
|---|---|
| 9 | steering: Wheel 0 / 50 / 100 = 0x40 / 0x80 / 0xC0 |
| 10 | throttle: 0x80 = stop, Speed 0+..100 = `car.throttle_start` .. `car.throttle_max`; below 0x80 = backwards (manual driving only) |
| 14 | check byte: byte 9 XOR byte 10 XOR byte 11 |

## Manual driving from the web page

`python -m web.app`, choose **Manual**, then Start. Arrow keys or `WASD` drive (`S` = reverse), `Space` brakes,
`Esc` is STOP; a phone gets touch buttons. In the CSV of a manual run a negative speed means backwards.
It is meant for testing the car and bringing it back to the track. Races use **Autonomous**: no human in the loop.

- The page sends Wheel and Speed 20 times a second. If the laptop hears nothing for 0.4 s, it sends stop.
- Here Speed 100 % is `car.manual_throttle_max` (0xC0), much more than in autonomous driving. Start low. The page shows the motor value being sent.
- Letting go of the gas, switching to another window or losing the camera picture also stops the car.
- Only the page that pressed Start can drive. Any page can press STOP.
- Manual runs are saved in `runs/<time>_manual_<track>/`, so they are not mixed up with autonomous runs. They end after 10 minutes.

## Throttle safety

Autonomous driving starts with `throttle_max` = 0x8A (on our car: works, but very slow). Small values may not
move the motor at all; `throttle_start` is the smallest one that does. The steering direction follows the course's reference
script and still has to be confirmed on the car. All measuring steps: [07-real-car.md](07-real-car.md).
