# Simulation: technical review and design

## 1. What we need
The simulator replaces the real car until the race. It must (a) look like the real FPV video, (b) take the same `Wheel` / `Speed`
percentages, (c) be fast and repeatable for benchmarks, (d) be easy to run for a non-CS student.

## 2. Options compared (1 = bad, 5 = good)

| Option | Looks like our video | Car behaviour | Setup | KISS | Notes |
|--------|:--:|:--:|:--:|:--:|-------|
| **Own Python renderer (chosen)** | 4 | 4 | 5 | 5 | `pip install` only; our own two tracks, camera and delays. |
| Donkey Car simulator (Unity) | 4 | 3 | 2 | 2 | Good low camera; big download, hard to change tracks. |
| AWS DeepRacer / Gazebo | 3 | 4 | 1 | 1 | Needs ROS + Gazebo; far too much for this project. |
| CARLA / AirSim | 2 | 5 | 1 | 1 | GPU and many GB; a real road, not a toy car. |
| Webots / PyBullet | 3 | 4 | 3 | 3 | Possible, but floor and camera need extra work. |
| Gym `CarRacing` | 1 | 3 | 4 | 4 | Seen from above; nothing like FPV. |

The scores are our own judgement from the documentation, not from installing every option.

**Decision:** a small simulator of our own. The driver only needs *pictures of a flat floor seen from 4 cm high*. A top-down floor
picture plus a camera model gives exactly that, and new tracks are just a list of points.

## 3. How it works
```
track points -> closed center line -> floor picture (road, dashes, edges, curbs, grass, start line)
car position + camera model -> which floor point does every pixel see? -> picture + room + blur + noise = FPV frame
Wheel, Speed -> delay -> servo and motor lag -> bicycle model -> new car position
```

### What was measured on the class videos
| | Value |
|---|---|
| Horizon | at 49 % of the picture height |
| Field of view | about 85 degrees (focal length 0.55 x picture width) |
| Mat road | about 5 camera heights wide = 19 cm; one dash every 1.35 heights |
| White board road | about 3.2 camera heights = 11.5 cm; one dash every 1.2 heights |
| Frame rate | 25 FPS, 1920x1080 |

### What is only an estimate
Top speed (0.8 m/s), largest wheel angle (27 degrees), wheelbase (4.2 cm), motor and servo lag, and the total delay (3 frames = 120 ms).
[07-real-car.md](07-real-car.md) explains how to measure them. The benchmark also drives with wrong values on purpose.

## 4. Tracks
| Name | What it is |
|---|---|
| `mat` | the dark class mat, traced from its photo |
| `white` | the hand-drawn white board, traced from the class demo video. Its far end is outside that video, so **that part is a guess** |
| `mat_mirror`, `white_mirror` | the same, with left and right swapped, so we do not fit one track only |
| `oval` | a made-up easy track |

![mat](img/sim_mat.png) ![white](img/sim_white.png)

## 5. Rules
A lap counts when the car has driven the whole center line. A **departure** is counted when any part of the car's body crosses the
edge line. The simulator reports the true position only for scoring; the driver never sees it.

## 6. Run
```bash
python -m sim --track mat                    # a cheating demo driver that knows the true position -> runs/sim_demo/mat.mp4
python -m sim --track white --manual         # drive yourself: A/D steer, W/S speed, Q quit
python -m race.drive_sim --track mat --show  # the real, camera-only driver
```

## 7. Differences from reality
No tire slip, the floor is perfectly flat (the real mat has folds), no lens distortion, and a made-up room in the background.
