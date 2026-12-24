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
1. [ ] Car charged, powered on, camera on the roof; computer joined the car's WiFi.
2. [ ] `rtsp://172.16.11.1/live/ch00_1` shows live video in VLC.
3. [ ] `python -m scripts.car_check steer` - wheels turn left at Wheel 0 and right at 100 (if they are swapped, the steering byte in `race/car/udp.py` must be mirrored).
4. [ ] `python -m scripts.car_check speed --max-speed 30` - car moves forward, stops at the end. Raise `--throttle-max` in small steps until the speed is usable.
5. [ ] Measure speed, steering and delay and put them into the config: steps 5-7 in [07-real-car.md](07-real-car.md).
6. [ ] `python -m scripts.drive_real --seconds 20 --dry-run` prints sane packets; then without `--dry-run` on a clear track, car in reach.
7. [ ] Lower `control.speed_max` first, raise it between runs. Per run keep the folder in `runs/real_<time>/` (the artifact trio).
8. [ ] One full lap in under 60 s: record the lap time below. Repeat for the structured set (1 min each, different start positions / lighting).
9. [ ] Web page: `python -m web.app`, open `http://<computer-ip>:8765`, choose **Real car**, then **Drive by itself** / **STOP**.

Emergency: STOP button, Ctrl+C, closing the program, a frozen camera (> 0.5 s without a frame) or 60 s elapsed all set Speed 0.

## Real-car results (fill in after testing)
| Run | Date | Lighting | Laps | Best lap (s) | Departures | Notes |
|---|---|---|---|---|---|---|
| | | | | | | |

## Sim vs real (to complete)
| | Assumed in the simulator | Measured on the car |
|---|---|---|
| Speed at 100 % | 0.8 m/s | |
| Largest wheel angle | 27 degrees | |
| Delay from picture to wheels | 0.16 s | |
| Best lap, mat | 22.2 s | |
| Best lap, white board | 14.4 s | |

After measuring: put the values into the config, run `python -m race.tune`, and confirm on the car with a lower `speed_max` first.

## Conclusion (to complete after the real laps)
What we know so far: in the simulator the driver finishes a lap well under 60 s on both class tracks, also with wrong car values, dim light
and soft shadows. On the class videos it finds the line in 94-100 % of the frames. Very dark shadows remain a weak spot.
What we do not know yet: how the real car behaves. Write here what was different and what had to be changed.
