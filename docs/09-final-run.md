# The final run: whole video and numbers of every lap

27 Dec 2026, 19:54, version `final-27dec`, pink board "He". The car drives by itself, no human control.

## The whole run (78 s, real speed)

![The whole run, from above and through the car's camera](media/final_run_full.webp)

It starts by itself and repeats. Left: filmed from above. Right: what the car sees, with the detected line, Wheel and Speed.
Sharper version to download: [final_run_side_by_side.mp4](media/final_run_side_by_side.mp4) (8.5 MB).

## Every lap

| | Lap 1 | Lap 2 | Lap 3 | Lap 4 |
|---|---|---|---|---|
| **Lap time** | **19.5 s** | **19.6 s** | **19.6 s** | **18.9 s** |
| Distance | 3.06 m | 3.06 m | 3.06 m | 3.06 m |
| Average speed | 15.7 cm/s | 15.6 cm/s | 15.6 cm/s | 16.2 cm/s |
| Left the lane | 0 | 0 | 0 | 0 |
| Usual distance from the line (median) | 2.0 cm | 1.3 cm | 1.3 cm | 1.8 cm |
| `Speed`, average | 20 % | 20 % | 20 % | 20 % |
| `Wheel`, average (50 = straight) | 61 % | 61 % | 60 % | 61 % |
| Time with the wheel fully right (95 % or more) | 15 % | 11 % | 8 % | 10 % |

**4 laps finished, 19.4 s on average.** The fastest was lap 4 with 18.9 s. After 60 s the car had finished 3 laps (needed: 1).

## Where the time goes

Every lap cut into 4 parts of 77 cm, starting where the car stood at the start (in the middle of the long straight):

| Part of the lap | Lap 1 | Lap 2 | Lap 3 | Lap 4 |
|---|---|---|---|---|
| 1 | 4.0 s | 3.7 s | 3.7 s | 4.3 s |
| 2 | 5.2 s | 4.8 s | 5.1 s | 5.1 s |
| 3 | 4.8 s | 5.1 s | 4.8 s | 4.7 s |
| 4 | 5.5 s | 6.0 s | 6.0 s | 4.8 s |

Part 1 is the fastest in every lap, and part 4 the slowest in laps 1-3. Lap 4 was faster because of its last part.

## How it was measured

- Lap times, distance and place: from the video filmed from above, about 7 positions per second. Single positions can be wrong by some
  centimetres, so we give the median and not the largest distance. The times of the parts are good to about 0.3 s.
- Lap 4 ends together with the video: its finish is taken from the last positions, less than 1 cm before the line.
- `Wheel` and `Speed`: from the car's own `log.csv`, about 25 rows per second.
