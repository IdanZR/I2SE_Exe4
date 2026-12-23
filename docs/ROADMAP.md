# Roadmap, milestones and acceptance criteria

| Sprint | Milestone | Acceptance criteria |
|--------|-----------|---------------------|
| 0 | Repo, README, SRS | Structure exists; README states problem/scope/quick-start; SRS reviewed and approved. |
| 1 | Simulation chosen & built | Technical review written with a justified choice; sim shows a low FPV view of a dark road, white dashed lines, red/white curbs, sharp curves; runs with one command; accepts `wheel, speed`. |
| 2 | **Gate A**: vision + overlay | On >= 2 real FPV videos: yellow center line + `Wheel: XX%` / `Speed: XX%` HUD, >= 25 FPS processing, `original`, `overlay`, `log.csv` saved; CSV row count == video frame count. |
| 3 | **Gate B**: control + sim | Fully autonomous (no keyboard input); sim car completes a lap < 60 s with zero lane departures on 3 different tracks; artifact trio saved. |
| 4 | Benchmarks, config, tests | `config.yaml` drives all tuning; benchmark script reports lap time, laps/min, departures, lateral error, FPS/latency; `TESTING.md` + passing pytest suite. |
| 5 | Real car & demo pack | Real car completes >= 1 lap < 60 s on the given track; structured set of 1-min runs each with the artifact trio; demo checklist; results & conclusion (sim vs real). |

Status: Sprints 0-4 done, checked on class videos of both tracks and in a simulator built from them. Sprint 5 software is done.

Still open, and possible only with the car:
1. Measure speed, steering and delay ([07-real-car.md](07-real-car.md)).
2. One real lap under 60 s, then a set of recorded 1-minute runs.
3. Record the class demo; fill in the results and the conclusion ([06-demo-results.md](06-demo-results.md)); add the team names to the README.
