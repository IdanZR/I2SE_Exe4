# Software Requirements Specification - The Amazing Race

## 1. Purpose and scope
Autonomous control of a mini FPV RC car from live/recorded FPV video. Goal: maximize laps in 1 minute, staying in the lane.
Minimum: one full lap < 60 s. Track layout may change. No human in the loop during a race.

## 2. Definitions
- **FPV**: first-person-view camera mounted on the car. **Lane**: the road between its two edge lines (or red-white curbs), with a dashed line in the middle.
- **Center line**: the dashed line in the middle of the road. The car drives along it. **Lap**: one full circuit of the track.

## 3. Functional requirements

| ID | Requirement |
|----|-------------|
| FR-1 | **Ingest** FPV frames from a video file, a live stream/camera, or the simulator, through one common "frame source" interface. |
| FR-2 | **Detect** the dashed center line in every frame, on dark and on light tracks, tolerant to lighting. |
| FR-3 | If no dash is visible, **fall back** to the road edge or to the remembered line, for at most 1 s; then stop. |
| FR-4 | **Control**: from the center line compute `Wheel` (steering) and `Speed` (slower on curves / large error, faster on straights), fully automatically. |
| FR-5 | **Output** commands every frame to the active sink: overlay only (video), simulator, or the real car. |
| FR-6 | **Overlay**: draw the center line in **yellow** and a HUD text `Wheel: XX%`, `Speed: XX%` on each frame. |
| FR-7 | **Log**: save `original` video, `overlay` video and a CSV, per run, at the original video frame rate. |
| FR-8 | **Simulation**: provide an FPV simulation that accepts the same commands and produces frames through FR-1. |
| FR-9 | **Web UI**: a simple phone-friendly page to start/stop a run, see the overlay live, and read Wheel/Speed. |
| FR-10 | **Config**: all tunable values in one `config.yaml`. |
| FR-11 | **Safety**: Stop button / timeout / lost-video watchdog sets `Speed = 0`. |

## 4. Non-functional requirements

| ID | Requirement |
|----|-------------|
| NFR-1 | **Real time**: >= 25 FPS end to end, per-frame processing latency <= 40 ms on a normal laptop CPU (no GPU). |
| NFR-2 | **Generalization**: works on unseen tracks and lighting changes by changing at most `config.yaml`, never code. |
| NFR-3 | **Usability / KISS**: install = `pip install -r requirements.txt`; one command per task; README quick-start works for non-CS students. |
| NFR-4 | **Reliability**: no crash on a dropped/blank frame; a full 60 s run completes; outputs always saved even on abort. |
| NFR-5 | **Determinism**: simulation and benchmarks are reproducible with a fixed seed. |
| NFR-6 | **Portability**: Python 3.10+, Windows / macOS / Linux. |

## 5. Interfaces and data schemas

**Command** (one per frame): `wheel` in [0, 100] (50 = straight, 0 = full left, 100 = full right), `speed` in [0, 100] (0 = stop, no reverse).
Values are clamped; the sink maps them to the car's/simulator's native range.

**Frame source**: returns `(frame_bgr, timestamp_s)`; reports `fps`.

**CSV** (`log.csv`, header required, one row per video frame, sampled at the original frame rate):

```
time,frame,wheel,speed
0.000,0,50.0,40.0
0.033,1,52.5,40.0
```
`time` seconds from run start (frame / fps), `frame` 0-based integer, `wheel` and `speed` percent with 1 decimal.

**Run folder**: `runs/<YYYYmmdd_HHMMSS>/{original.mp4, overlay.mp4, log.csv}`; same frame count and FPS in all three.

## 6. Constraints and assumptions
- Camera is low and fixed on the car; the track is flat and has a dashed center line that contrasts with the road (dark mat with white dashes, or white board with black dashes).
- The car has its own WiFi: RTSP video, UDP commands ([05-car-interface.md](05-car-interface.md)). Its speed, steering angle and delay are estimates until measured.
- Python + OpenCV only; no GPU or cloud.

## 7. Acceptance
Defined per sprint in [ROADMAP.md](ROADMAP.md). Overall pass: one full lap < 60 s in the lane with the artifact trio saved.
