# Roadmap, milestones and acceptance criteria

| Sprint | Milestone | Acceptance criteria |
|--------|-----------|---------------------|
| 0 | Repo, README, SRS | Structure exists; README states problem/scope/quick-start; SRS reviewed and approved. |
| 1 | Simulation chosen & built | Technical review written with a justified choice; sim shows a low FPV view of a dark road, white dashed lines, red/white curbs, sharp curves; runs with one command; accepts `wheel, speed`. |
| 2 | **Gate A**: vision + overlay | On >= 2 real FPV videos: yellow center line + `Wheel: XX%` / `Speed: XX%` HUD, >= 25 FPS processing, `original`, `overlay`, `log.csv` saved; CSV row count == video frame count. |
| 3 | **Gate B**: control + sim | Fully autonomous (no keyboard input); sim car completes a lap < 60 s with zero lane departures on 3 different tracks; artifact trio saved. |
| 4 | Benchmarks, config, tests | `config.yaml` drives all tuning; benchmark script reports lap time, laps/min, departures, lateral error, FPS/latency; `TESTING.md` + passing pytest suite. |
| 5 | Real car & demo pack | Real car completes >= 1 lap < 60 s on the given track; structured set of 1-min runs each with the artifact trio; demo checklist; results & conclusion (sim vs real). |

Status: Sprints 0-4 done, checked on class videos of both tracks and in a simulator built from them. Sprint 5: the real car drives laps of about 19.6 s
on the pink board; results and conclusion are in [06-demo-results.md](06-demo-results.md).

Still open:
1. The class demo.
2. The team names in the README.
3. If there is time: the other boards with the final version, and less delay (a try is on the branch `latency`, not on GitHub).
