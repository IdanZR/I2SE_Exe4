# The Amazing Race - autonomous FPV RC car (I2SE Ex4)

A computer drives a mini RC car **by itself**. It watches the car's FPV (first-person) camera, finds the middle of the lane,
and outputs two numbers every frame: **Wheel** and **Speed**. No human in the loop.

> **Status: the real car drives by itself.** On the pink class board it drives lap after lap inside the lane, about **19.6 s per lap**
> (needed: under 60 s). Details: [docs/06-demo-results.md](docs/06-demo-results.md).

## Final run: from above and through the car's camera

[![One lap, twice the real speed. Click for the whole run](docs/media/final_lap.gif)](docs/09-final-run.md)

One lap at twice the real speed: on the left our phone, on the right what the car sees, with the detected line, Wheel and Speed.

**[Watch the whole run (78 s) and see the numbers of every lap](docs/09-final-run.md)**

| | Lap 1 | Lap 2 | Lap 3 | Lap 4 (video ends 4 cm before the finish) |
|---|---|---|---|---|
| Lap time | 19.5 s | 19.6 s | 19.6 s | 18.8 s so far |
| Average speed | 15.7 cm/s | 15.6 cm/s | 15.6 cm/s | 16.0 cm/s |
| Usual distance from the line | 2.0 cm | 1.3 cm | 1.3 cm | 1.8 cm |
| Left the lane | 0 | 0 | 0 | 0 |

Simulator:

![mat](docs/img/overlay_mat.png) ![white](docs/img/overlay_white.png)

| Result so far | |
|---|---|
| **Real car**, pink board, 27 Dec 2026 | 3 laps in under 60 s, 19.5-19.6 s per lap, 4 laps in 78 s without a stop |
| Laps in 60 s, simulator | 2 on the mat (22 s per lap), 4 on the white board (14 s per lap), no lane departures |
| Harder conditions, simulator | 39 of 40 new runs stayed in the lane; very dark shadows are not solved |
| Class videos | center line found in 94-100 % of the frames |

## The problem

Given an FPV video feed, run a real-time control loop so the car completes as many laps as possible in **1 minute** without leaving the lane.
Minimum to pass: **one full lap in under 1 minute**. The track may change, so nothing may be hard-coded to one track.

| Signal | Range | Meaning |
|--------|-------|---------|
| `Wheel` | 0-100 % | 50 = straight, <50 = left, >50 = right (55 = slightly right) |
| `Speed` | 0-100 % | 0 = stop, 100 = full throttle. No reverse. |

## Scope

In scope: lane / center-line detection, steering and speed control, yellow center-line + `Wheel`/`Speed` HUD overlay,
CSV logging, an FPV simulation, benchmarks, tests, a phone-friendly web UI, driving the real car.

Out of scope: reverse driving, obstacles / other cars, learning-heavy approaches (deep nets, GPUs), multi-car racing.

## How it works

```
camera picture -> find the dashed line -> aim at a point ahead -> Wheel, Speed -> car
```
Python, OpenCV and NumPy only. No GPU, no neural network. All settings are in `configs/config.yaml`.
Everything runs on a laptop that joins the car's WiFi. A phone opens the laptop's web page to start and stop.

## Repository layout

```
/
  race/         vision, control, HUD overlay, CSV logger (the actual driver)
  sim/          FPV car simulation
  web/          phone-friendly web UI
  configs/      config.yaml (all tunable numbers), real_car.yaml (what auto tune measured on our car)
  scripts/      tools: real car, measuring, demo pack
  docs/         requirements, how it works, results
  tests/        pytest unit + integration tests
  recordings/   input videos (samples/ is for small clips)
  runs/         output of every run (git-ignored): one folder per run
```

Every run writes to `runs/<timestamp>/`: `original.mp4`, `overlay.mp4`, `log.csv` (`time,frame,wheel,speed`).

## Quick start

```bash
pip install -r requirements.txt
python -m web.app                              # web page: autonomous or manual driving (http://<laptop-ip>:8765)
python -m race.drive_sim --track mat           # drives 60 s in the simulator -> runs/<time>_sim_mat/
python -m race.run --video clip.mp4            # yellow line + Wheel/Speed on a real video -> runs/<time>/
python -m scripts.drive_real --seconds 60      # the real car (first read docs/07-real-car.md)
```

More: `python -m race.benchmark` (all tracks and conditions), `python -m race.tune` (automatic tuning),
`python -m scripts.demo_pack` (1-minute runs on all tracks), `python -m pytest tests`.

**Versions:** `main` is the final version (tag `final-27dec`). Older good ones: `good-27dec` (slow, 28 s), `fast-27dec`, `stable-27dec`.

## Documents

| | |
|---|---|
| [SRS](docs/SRS.md), [ROADMAP](docs/ROADMAP.md) | requirements, milestones, what is still open |
| [01 Simulation](docs/01-simulation.md) | technical review and our simulator |
| [02 Vision](docs/02-vision-overlay.md), [03 Control](docs/03-control-sim.md) | how the line is found and followed |
| [04 Benchmark](docs/04-benchmark-tuning.md), [TESTING](docs/TESTING.md) | results, tuning, tests |
| [05 Car interface](docs/05-car-interface.md), [07 Real car](docs/07-real-car.md) | the car's protocol, setup and measuring |
| [06 Demo and results](docs/06-demo-results.md) | checklist, result tables, conclusion |
| [08 Faster laps](docs/08-faster-laps.md) | how the lap went from 28 s to 20 s |
| [09 Final run](docs/09-final-run.md) | the whole video and the numbers of every lap |

## Demo

Demo flow: (1) show the overlay on real FPV footage, (2) show the sim lap, (3) live race: open the web page on a phone,
choose **Real car**, press **Drive by itself**, the car runs for 60 s, the files are saved.
