# Testing strategy

Goal: be sure, before the car is on the floor, that (1) the numbers are right, (2) the whole chain works video -> commands -> files,
(3) odd conditions do not crash or fool it, (4) the hardware is ready. Run everything with `python -m pytest tests` (several minutes; add `-n 8` with `pytest-xdist` installed to run them in parallel).

## 1. Unit tests (fast, no video needed)

| What | File |
|------|------|
| Finding the line on small drawn pictures: both track types, all resolutions, start line, curbs, neighbour lane, shadow, road-edge backup | `test_edge_cases.py` |
| Center line against the true one in the simulator, also in dim light | `test_race.py` |
| Controller: steers to the line, 0-100 limits, slows in curves, memory, learns crooked wheels, stops when the line is lost | `test_race.py`, `test_edge_cases.py` |
| CSV: header `time,frame,wheel,speed`, one row per frame, `time` follows the video frame rate; no run overwrites another | `test_race.py`, `test_tools.py` |
| Config: the file equals the code defaults, typos are rejected | `test_config.py` |
| Simulator: limits, repeatable, off-road detection, every track can be driven | `test_sim.py` |
| Benchmark and tuner math, calibration | `test_tools.py` |
| Car link: packet bytes, limits, always stops on close | `test_car.py` |
| Live loop: timeout, STOP, lost video, error, slow disk | `test_live.py` |
| Web page and session: changing between manual and autonomous while connected, stop when the page is silent, no driving off after a lost picture, wrong input | `test_web.py` |
| Camera connection repairs itself | `test_camera_link.py` |
| Measuring tools: delay, speed, steering | `test_real_car_tools.py` |
| Auto tune: finds the true values of simulated cars, any key ends it, saved only for the real car | `test_autotune.py` |
| Cruise control: never much too fast, pushes a stuck car, notices a fast bend although the floor is a blur | `test_cruise.py` |

## 2. Whole system
- **Video in, files out:** `original.mp4`, `overlay.mp4` and `log.csv` have the same number of frames.
- **Closed loop:** the camera-only driver finishes a lap in < 60 s with zero departures on all five tracks: ideal, 200 ms delay with noise, crooked wheels, weak steering.
- **Benchmark:** `python -m race.benchmark` after every change to vision or control.

## 3. Edge cases

| Case | Covered by | Result now |
|------|------------|------------|
| Soft shadows, dim light | scenarios `shadow`, `dim` | no departures |
| Very dark shadows | scenario `hard_shadow` | **fails on 4 of 5 tracks**, known limit |
| Reflections | scenario `glare` | 9 of 10 runs clean |
| Delay, noisy picture | scenario `latency` | no departures |
| Car differs from our estimate | `fast_car`, `weak_steering`, `crooked_wheels` | no departures |
| No center dashes | `test_without_center_dashes_the_car_stops` | the car stops |
| Blank or noisy picture | `test_uniform_frames_*`, `test_random_noise_*` | no crash, speed 0 |
| Video stops | `test_lost_video_watchdog_stops_the_car` | speed 0 after 0.5 s |

Not covered by the tests: motor and servo response, WiFi delay, tire slip, folds in the mat. These were checked with real drives, filmed from above:
[06-demo-results.md](06-demo-results.md). The "result now" column is from 23 Dec, before the work on the real car.

## 4. What "good" means

| Metric | Pass | Target |
|--------|------|--------|
| Lane departures | 0 | 0 |
| Lap time | < 60 s | as small as possible |
| Line found (real video) | > 90 % | > 98 % |
| Time per frame | < 40 ms | < 20 ms |

## 5. Tuning and calibration loop (when the track or camera changes)
1. Record 30-60 s of FPV video on the new track.
2. `python -m race.run --video clip.mp4`, then watch `overlay.mp4`: the yellow line must lie on the dashes. If it does, no change is needed.
3. Only if the camera was moved: `python -m race.calibrate --video clip.mp4 --out configs/calibrated.yaml`.
4. Measured new car values? `python -m race.tune`, then `python -m race.benchmark --config configs/tuned.yaml`.
5. Lower `control.speed_max` for the first real runs; raise it step by step.

## 6. Pre-race hardware checklist
- [ ] Battery of car and controller charged; wheels spin freely; steering centered (small errors are learned while driving; larger ones: `control.steer_trim`).
- [ ] Camera clean, fixed, same angle as in the calibration clip; image not upside down.
- [ ] Video link works and has stable frame rate; measure the delay: `python -m scripts.latency video`.
- [ ] `python -m race.run --video <live source> --show` shows the yellow line on the dashes at standstill.
- [ ] Wheel 0 / 50 / 100 and Speed 0 command check with the car on a stand (wheels off the floor).
- [ ] Stop test: cover the camera; the speed must fall to 0 within a second.
- [ ] Output folder has space; clocks fine; a first low-speed lap is recorded (`original.mp4`, `overlay.mp4`, `log.csv` all present).
- [ ] Track is lit evenly; no glare spots; markings visible; floor clear of objects.
