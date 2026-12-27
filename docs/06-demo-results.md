# Sprint 5 - demo pack, checklist and results

## Demo pack (simulator, reproducible)
```bash
python -m scripts.demo_pack          # 60 s on every track -> runs/demo_<time>/<track>/{original.mp4,overlay.mp4,log.csv,metrics.json} + results.md
```
Results with the default config (seed 0, 60 s, zero human input). Each run saved 1500 frames in both videos and 1500 CSV rows at 25 FPS:

| Track | Laps in 60 s | Best lap (s) | Lane departures | Mean lateral error (cm) |
|---|---|---|---|---|
| mat | 2 | 22.2 | 0 | 0.7 |
| white | 4 | 14.4 | 0 | 0.9 |
| mat_mirror | 2 | 22.2 | 0 | 0.7 |
| white_mirror | 4 | 14.4 | 0 | 1.1 |
| oval | 5 | 11.0 | 0 | 1.3 |

## Real-car demo checklist
1. [ ] Car charged, wheels and board free of dust, camera clean.
2. [ ] Laptop on mains power, other programs closed, and on the car's WiFi (`WL_FPV_CAR...`).
3. [ ] `python -m web.app --host 127.0.0.1`, open `http://127.0.0.1:8765` and choose **Real car**: the live picture appears.
       (For a phone: without `--host`, and open `http://<laptop-ip>:8765` on the phone, which must be on the same WiFi.)
4. [ ] Put the car in the middle of the long straight, along the line. The yellow line must lie on the dashes.
5. [ ] No auto tune before the demo: `configs/real_car.yaml` has the values of the final run.
6. [ ] Set the time to 60 s, press **Drive by itself**, one hand near `Space` (STOP).
7. [ ] Afterwards: `runs/<time>_auto_realcar/` has `original.mp4`, `overlay.mp4` and `log.csv`.

Emergency: STOP button, Ctrl+C, closing the program, a frozen camera (> 0.5 s without a frame) or 60 s elapsed all set Speed 0.

## Real-car results
Pink board "He", one lap = 3.06 m, classroom light. Lap times and distances were measured from videos taken from above.

| Run (27 Dec 2026) | Version | Laps in a row | Lap time (s) | Left the lane | Usual distance from the line |
|---|---|---|---|---|---|
| 17:17, 142 s | `good-27dec` | 5 | 27-29 | 0 | 2.3 cm |
| 17:22, 113 s | `good-27dec`, after auto tune | 4 | 27-31 | 0 | 1.7 cm |
| 18:18, 120 s | `fast-27dec` | 6 | 19-21 | 0 | 1.7 cm |
| 18:21, 104 s | `fast-27dec`, after auto tune | 5 | 19-22 | 1 (came back by itself) | 1.7 cm |
| **19:54, 78 s** | **`final-27dec`** | **4 (the last one just about)** | **19.5, 19.6, 19.6** | **0** | **1.6 cm** |

**In one minute: 3 laps.** Required was one lap in under 60 s.

Every run has its `original.mp4`, `overlay.mp4` and `log.csv` on our laptop. They are too big for this repository.

**Video of the final run:** [from above and through the car's camera, side by side](media/final_run_side_by_side.mp4) (78 s).

![One lap, twice the real speed](media/final_lap.gif)

Not tested: the other pink board, the white board and the dark mat with the final version, other light, and a nearly empty battery.

## Sim vs real
| | Assumed in the simulator | Measured on the car |
|---|---|---|
| Speed | 0.8 m/s at 100 % | 10-28 cm/s while driving; the same power gives very different speeds |
| Largest wheel angle | 27 degrees | about 20 degrees (auto tune), only with the whole range of the steering byte |
| Delay from picture to wheels | 0.16 s | about 0.22 s |
| Best lap, mat | 22.2 s | not driven with the final version |
| Best lap, white board | 14.4 s | not driven with the final version |
| Best lap, pink board | not in the simulator | 19 s |

## What went wrong on the real car, and the fix
| Problem | Fix |
|---|---|
| The pink board was taken for a dark road, no line was found | the color of the road is removed before looking for paint |
| The car flew off the board | cruise control: the camera measures the speed |
| It cut into the next lane after a bend | a pen line between car and dashes means: not our lane; dashes in plain view beat the memory |
| It stopped before bends and then jumped forward | a short push when it stands still, power for steering only while it steers |
| Laps of 28 s | more power out of bends, faster on the straights ([08-faster-laps.md](08-faster-laps.md)) |

## Conclusion
The goal is reached: the car drives without any human input, stays in the lane and needs about 19.6 s per lap, a third of the allowed time.

What we learned:
- **The simulator was good for the first version, but too kind.** Runs that were always clean there stopped or left the lane on the real board. The real motor
  sticks and lets go, the floor is reflecting, and the pictures blur.
- **Videos from above were the best measuring tool.** They showed the true speed and place of the car, which its own camera could not.
- **One change per drive.** When we changed several things at once, the car got slower and we could not tell why.
- **Auto tune helps, but its result changes from run to run.** Keep the settings of a good drive.

What still limits it: the turning radius in the hairpins, the delay of about 0.22 s, and blurred pictures in fast bends. A smaller camera picture would
save time, but the car offers only 1280x720 (tried on 27 Dec).
