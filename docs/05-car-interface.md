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
| 9 | steering: Wheel 0 / 50 / 100 = 0x40 / 0x80 / 0xC0 (`car.steer_range` 64). Auto tune tries the whole byte, 0x01..0xFF |
| 10 | throttle: 0x80 = stop, Speed 0+..100 = `car.throttle_start` .. `car.throttle_max`; below 0x80 = backwards (manual driving only) |
| 14 | check byte: byte 9 XOR byte 10 XOR byte 11 |

## The web page: one lasting connection

`python -m web.app`, then open the page and choose **Real car**. The page connects once and stays connected (`race/session.py`).
Meanwhile you choose what the car does:

- **Drive manually** (testing, bringing the car back): arrow keys or `WASD`, `S` = reverse; a phone gets touch buttons.
- **Drive by itself**: follows the center line for the chosen time. Any driving key takes over at once.
- **STOP**, `Space` or `Esc`: stop. The connection and the live picture stay.
- **Auto tune**: see [07-real-car.md](07-real-car.md).

Every run gets its own folder: `runs/<time>_auto_...` or `runs/<time>_manual_...`. In the CSV of a manual run a negative speed means backwards.

**If the picture is lost** the car gets speed 0 after 0.5 s, and the program connects again by itself (measured: about 1 s after a cut,
2-4 s after a freeze). An autonomous run ends if the picture is gone for 2 s, so the car never drives off while somebody holds it.
The page shows which WiFi the laptop is on: Windows likes to go back to the home WiFi.

**Why no video stream in the page.** The car's WiFi has no internet. Windows notices that after a while and changes its network state, and
at that moment browsers cut long downloads, even from the same laptop. An endless MJPEG stream then stays black without any error, while the
laptop still receives 25 pictures per second. So the page asks for every picture separately (`/picture.jpg`).

**Safety of manual driving**
- The page sends Wheel and Speed 20 times a second. If the laptop hears nothing for 0.4 s, it sends stop.
- Letting go of the keys or switching to another window stops the car.
- Only the page that started a manual run can steer. Any page can press STOP.
- Speed 100 % is `car.manual_throttle_max`, much more than in autonomous driving before auto tune. Start low.

**Old pictures.** FFmpeg decodes with one thread per CPU core and holds back one picture per thread. On a 14-core laptop the picture was
0.61 s old; with one thread it is 0.09 s old (`race/sources.py`). In the first recordings of the real car it moved about 0.8 s after the
command. Measure the new delay with auto tune.

## Throttle safety

Without `car.cruise`, autonomous driving uses `throttle_max` = 0x8A (on our car: works, but very slow). With `car.cruise` (our real car) the power
follows the measured speed and never goes above 45 steps (0xAD). Small values may not move the motor at all; `throttle_start` is the smallest one
that does. The steering direction is confirmed: a higher byte turns right. All measuring steps: [07-real-car.md](07-real-car.md).
