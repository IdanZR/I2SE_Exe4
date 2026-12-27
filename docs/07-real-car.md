# Setting up the real car

Everything runs on the laptop. The car only needs its own WiFi: video comes in, drive commands go out.

```
car camera --RTSP video over WiFi--> laptop: find line -> Wheel, Speed --UDP over WiFi--> car
                                       phone: opens the laptop's web page (Start / STOP, live picture)
```

**The separate ESP32 board is not needed.** The car already has a WiFi receiver. Putting the ESP32 in between would only add
delay, and it is too weak for the vision. (Optional extra: a physical START / STOP button over USB.)

## The easy way: Auto tune

1. `python -m web.app`, open the page, choose **Real car** and wait for the picture.
2. Put the car on the track (or a floor with a clear pattern) with 1 m free on every side. Press **Start auto tune**.
3. For about a minute the car makes short pushes forward and back, then a slow weave, small and with full steering. **Any driving key, `Space`, STOP or closing
   the page ends it at once.**
4. The page shows the measured values. They are saved in `configs/real_car.yaml` and used only for the real car, by the web page and by
   `scripts.drive_real`, right away. Delete the file to go back.

It measures: where the motor starts to move, how strong it is, how far the wheels turn, whether they are crooked or reversed, and the delay.
The speed is measured up to about 20-25 cm/s, because the camera cannot follow the floor much faster. Higher speeds are **calculated** from
that, so drive the first autonomous lap with a hand near the car. How it works: `race/autotune.py`, `race/motion.py`.

It was tested with simulated cars (slow, fast, reversed, crooked, late): the values were right within about 15 %, and cars that left the lane
before it drove clean laps afterwards. On the real car a first version ran on shiny home tiles and could not measure the steering, because the picture was 0.8 s old
and the floor nearly empty. Both were improved afterwards (the turn is now taken from the background). Since 27 Dec it works on
the pink boards. **Its values change a little from run to run, and one run gave a far too high speed.** So if the car drives well, keep `configs/real_car.yaml`
and do not tune again. `git checkout configs/real_car.yaml` brings the good values back.

## Measuring by hand, in this order

Not needed for our car: `configs/real_car.yaml` has its values. For another car, the numbers marked with a star are only *estimates*.
Wrong values cost speed, and very wrong values make the car leave the lane. This takes about 15 minutes.

| Step | Command | Put into `configs/config.yaml` |
|---|---|---|
| 1. Laptop on the car's WiFi, open `rtsp://172.16.11.1/live/ch00_1` in VLC | - | - |
| 2. Wheels in the air: do they turn left at Wheel 0, right at 100? | `python -m scripts.car_check steer` | - |
| 3. On the floor: at which printed byte does the car start to move? | `python -m scripts.car_check speed --max-speed 100` | `car.throttle_start` |
| 4. Too slow at 100? Raise in small steps (`0x8E`, `0x92`, ...) and repeat step 3 | `--throttle-max 0x8E` | `car.throttle_max` |
| or: find both values while driving by hand: the web page shows the motor value | `python -m web.app`, **Drive manually** | `car.throttle_start`, `car.throttle_max` |
| 5. Real speed * | `python -m scripts.car_check distance` | `control.full_speed`, `sim.max_speed_mps` |
| 6. Real steering * | `python -m scripts.car_check circle` | `control.full_steer_deg`, `sim.max_steer_deg` |
| 7. Real delay * | `python -m scripts.latency drive` | `control.delay_s`, `sim.cmd_delay_frames` |
| 8. Camera angle (only if the camera moved) | `python -m race.calibrate --video clip.mp4` | `vision.horizon` |

Steps 5-7 print the lines to copy. Changing the throttle bytes changes the speed, so do steps 3-4 before 5.
Then tune again for the measured car: `python -m race.tune`, and check with `python -m race.benchmark --config configs/tuned.yaml`.

## First runs

1. `python -m scripts.drive_real --seconds 10 --dry-run` - live video, but the commands are only printed.
2. Set `control.speed_max` to about 30 and drive 20 s with a hand near the car: `python -m scripts.drive_real --seconds 20`.
3. Look at `runs/real_<time>/overlay.mp4`. The yellow line must lie on the dashes. Raise `speed_max` step by step.

| What you see | Change |
|---|---|
| Car swings left and right | larger `control.look`, or `delay_s` is too small |
| Car cuts corners | smaller `control.look` |
| Car is far too fast | run Auto tune again; it turns on `car.cruise`, which holds the speed with the camera (`race/cruise.py`) |
| Car runs wide in turns | lower `speed_max` (it comes in too fast), then `speed_min` |
| Car stops and jumps | raise `throttle_start` by 2-3; clean the wheels |
| Car stops in the middle of the track | the line was lost for 1 s: look at the overlay video at that moment |
| `ms/frame` above 40 | close other programs; the laptop must be on mains power |
| "Picture lost. Connecting again" | It repairs itself. If it happens often: laptop closer to the track, other WiFi devices off, car battery full |
