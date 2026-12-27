# Driving: from the center line to Wheel and Speed

```
camera frame -> LaneDetector -> center line on the floor -> Controller -> Wheel %, Speed % -> car or simulator
                     ^                                          |
                     '------ where the line should be now ------'
```
The whole loop is `race/driver.py` (20 lines). The camera picture is its only input. No human input anywhere.

## Steering
**Aim at a point.** Take the point of the yellow line that is `look` ahead (3.2 camera heights = 12 cm; 2.6 on the real car) and drive the arc that reaches it.
This is called *pure pursuit*. It has one main setting, which is easier to understand than the three gains of a PID.

**Correct the delay.** The wheels react about 0.16 s after the picture was taken in the simulator, and about 0.22 s on the real car (video, WiFi and servo). The controller knows which commands it has sent in
that time, so it first moves the line to where it will be when the command arrives. Without this the car swings left and right.

**Remember the line.** In a sharp turn no dash is visible for a moment. The remembered line is moved along with the car, so the car
keeps turning. After 1 s without seeing anything it stops.

**Crooked wheels.** If the car needs steering on a straight, its wheels are not centered. The controller learns that offset by itself.

## Speed
Fast on straights (`speed_max`), slower before and in turns (`speed_min`). It looks `brake_look` ahead to brake in time.

## Only on the real car
The settings are in `configs/real_car.yaml`. All of them came from videos taken from above.

- **Cruise control** (`car.cruise`, `race/cruise.py`). The same motor power moves the car at 8 or at 27 cm/s. So the camera measures the speed and the
  power is corrected all the time. In sharp bends the floor is a blur; there the speed is calculated from how fast the car turns.
- **Slow in bends.** The car turns with a radius of 9 cm at 15 cm/s, but 13 cm at 23 cm/s. The hairpins need about 9 cm.
- **Calm wheel** (`steer_smooth`, `steer_rate`): one wrong picture cannot throw the wheel over.
- **Start of a bend** (`outside`): go a little to the outer side first. `camera_side` corrects a camera that looks past the middle.
- **Off the board = stop.** If the ground in front of the car is not road for 1 s, it stops.

## Results
Simulator, 60 s, camera only, no human input. Zero lane departures in all five:

| Track | Laps | Best lap | Mean distance from the center line |
|---|---|---|---|
| mat | 2 | 22.3 s | 0.7 cm |
| white | 4 | 14.4 s | 0.7 cm |
| mat_mirror | 2 | 22.2 s | 0.7 cm |
| white_mirror | 4 | 14.3 s | 0.8 cm |
| oval | 5 | 11.3 s | 1.2 cm |

Harder conditions: [04-benchmark-tuning.md](04-benchmark-tuning.md). Real car: [06-demo-results.md](06-demo-results.md).
These numbers are from 23 Dec. The final version still passes all simulator tests (`test_closed_loop.py`); its full benchmark was not run again.

## Safety (real car and web page)
Speed is set to 0 on STOP, on any error, after 60 s, when no new picture arrives for 0.5 s, and when the line is lost for 1 s.
The drive command is sent *before* the overlay is drawn and saved; saving runs in a second thread, so a slow disk cannot delay the steering.
