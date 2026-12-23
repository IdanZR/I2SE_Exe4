# The Amazing Race - autonomous FPV RC car (I2SE Ex4)

A computer drives a mini RC car **by itself**. It watches the car's FPV (first-person) camera, finds the middle of the lane,
and outputs two numbers every frame: **Wheel** and **Speed**. No human in the loop.

> **Status:** the software is complete and tested in the simulator and on the class videos. **It has not driven the real car yet.**
> Next step: [docs/07-real-car.md](docs/07-real-car.md).

![mat](docs/img/overlay_mat.png) ![white](docs/img/overlay_white.png)

| Result so far | |
|---|---|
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
  configs/      config.yaml (all tunable numbers)
  docs/         SRS.md, ROADMAP.md, later TESTING.md, results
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

## Documents

| | |
|---|---|
| [SRS](docs/SRS.md), [ROADMAP](docs/ROADMAP.md) | requirements, milestones, what is still open |
| [01 Simulation](docs/01-simulation.md) | technical review and our simulator |
| [02 Vision](docs/02-vision-overlay.md), [03 Control](docs/03-control-sim.md) | how the line is found and followed |
| [04 Benchmark](docs/04-benchmark-tuning.md), [TESTING](docs/TESTING.md) | results, tuning, tests |
| [05 Car interface](docs/05-car-interface.md), [07 Real car](docs/07-real-car.md) | the car's protocol, setup and measuring |
| [06 Demo and results](docs/06-demo-results.md) | checklist, result tables, conclusion |

## Team / demo overview

Demo flow: (1) show the overlay on real FPV footage, (2) show the sim lap, (3) live race: open the web page on a phone,
press Start, the car runs for 60 s, artifacts are saved. Team members: _to fill in_.
