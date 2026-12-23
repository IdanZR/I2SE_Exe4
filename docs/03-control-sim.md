# Driving: from the center line to Wheel and Speed

```
camera frame -> LaneDetector -> center line on the floor -> Controller -> Wheel %, Speed % -> car or simulator
                     ^                                          |
                     '------ where the line should be now ------'
```
The whole loop is `race/driver.py` (20 lines). The camera picture is its only input. No human input anywhere.

## Steering
**Aim at a point.** Take the point of the yellow line that is `look` ahead (3 camera heights = 11 cm) and drive the arc that reaches it.
This is called *pure pursuit*. It has one main setting, which is easier to understand than the three gains of a PID.

**Correct the delay.** The wheels react about 0.16 s after the picture was taken (video, WiFi and servo; an estimate). The controller knows which commands it has sent in
that time, so it first moves the line to where it will be when the command arrives. Without this the car swings left and right.

**Remember the line.** In a sharp turn no dash is visible for a moment. The remembered line is moved along with the car, so the car
keeps turning. After 1 s without seeing anything it stops.

**Crooked wheels.** If the car needs steering on a straight, its wheels are not centered. The controller learns that offset by itself.

## Speed
Fast on straights (`speed_max`), slower before and in turns (`speed_min`). It looks `brake_look` ahead to brake in time.

## Results
Simulator, 60 s, camera only, no human input. Zero lane departures in all five:

| Track | Laps | Best lap | Mean distance from the center line |
|---|---|---|---|
| mat | 2 | 22.3 s | 0.7 cm |
| white | 4 | 14.4 s | 0.7 cm |
| mat_mirror | 2 | 22.2 s | 0.7 cm |
| white_mirror | 4 | 14.3 s | 0.8 cm |
| oval | 5 | 11.3 s | 1.2 cm |

Harder conditions: [04-benchmark-tuning.md](04-benchmark-tuning.md). The real car has not been driven yet.

## Safety (real car and web page)
Speed is set to 0 on STOP, on any error, after 60 s, when no new picture arrives for 0.5 s, and when the line is lost for 1 s.
The drive command is sent *before* the overlay is drawn and saved; saving runs in a second thread, so a slow disk cannot delay the steering.
