# Benchmark, tuning and calibration

## Commands
```bash
python -m race.benchmark                          # 5 tracks x 9 scenarios, 60 s each -> runs/bench_<time>/results.csv
python -m race.benchmark --video clip.mp4         # real video: line found %, steering jitter, speed, ms per frame
python -m race.tune --trials 40                   # automatic tuning in the simulator -> configs/tuned.yaml
python -m race.calibrate --video clip.mp4 --out configs/calibrated.yaml   # camera angle from a real clip
```
All numbers live in `configs/config.yaml`. Every tool takes `--config <file>`. A typo in a setting name gives an error.

## Scenarios
| Name | What is different |
|---|---|
| `ideal` | nothing |
| `latency` | 80 ms more delay, more camera noise |
| `dim` | half the light |
| `shadow` / `hard_shadow` | soft / very dark shadow bands on the floor |
| `glare` | a bright reflection on the road |
| `crooked_wheels` | wheels are 4 degrees off at Wheel 50 % |
| `fast_car` | the car is 38 % faster than the driver thinks |
| `weak_steering` | the car turns less than the driver thinks (22 instead of 27 degrees) |

The last three are there because the real car had not been measured when this was written (23 Dec).

## Results (60 s per run)
Two full sets of 45 runs. Seed 0 was used while fixing problems; **seed 3 was run once, afterwards**, so it is the fairer number.

| | Seed 0 | Seed 3 |
|---|---|---|
| Runs without `hard_shadow` that never left the lane | 40 of 40 | **39 of 40** |
| Runs with `hard_shadow` that never left the lane | 1 of 5 | 1 of 5 |

- The one failure in seed 3 is `mat_mirror` with `glare`: it left the lane in the first lap.
- All other runs without `hard_shadow` finished at least two laps; the slowest best lap is 25.4 s (limit: 60 s).
- In those runs the mean distance from the center line is 0.5-1.6 cm.

Full tables: [benchmark_default.csv](data/benchmark_default.csv) (seed 0), [benchmark_seed3.csv](data/benchmark_seed3.csv).
The times per frame in these tables are high because 11 runs shared one laptop.

## Problems the benchmark found
| Problem | Fix |
|---|---|
| Tiles of the checkered start line were taken for dashes | dashes stand alone, tiles come in groups: groups are ignored |
| In very sharp corners the road-edge backup gave up, and the car stopped | a gap at the corner point is allowed |
| The remembered line was nearly used up and the car steered to its last point | hold the wheel when too little line is left |
| Wheel offset was "learned" inside a bend | learn only when the visible line is really straight |

## Tuning ("training")
`race.tune` tries random values for six driving settings and then varies the best ones.
Score = meters driven - 50 per lane departure, on both class tracks, ideal and with extra delay.

48 trials were run ([tuning_trials.csv](data/tuning_trials.csv)). The winner drove 34.1 m, but on the edge of what works. The settings in
`config.yaml` are deliberately between the old ones and the winner: a little slower, and safer when the car differs from our estimate.
The trials were run before the fixes above, and before the real car was measured. The real car uses its own values: `configs/real_car.yaml`.

## Calibration
`race.calibrate` looks for the horizon that makes the dashes evenly spaced. It keeps the current value unless another one is clearly better.
It is needed only if the camera was moved.

## Known limits
- **Very dark shadows with sharp edges** are not solved. Light the track evenly.
- Strong glare can still fail in some corners.
- All driving results come from the simulator. It has no tire slip and a perfectly flat floor.
