# Plan: a lap in 20 seconds

Branch `faster-laps`. The good version (27-31 s per lap, stays in the lane) is the tag `good-27dec`.
**Goal: every lap in 20 s or less, still inside the lane.** Board "He", one lap = 3.06 m, so the average must rise from 11 to 15.3 cm/s.

## Where the time goes
Median of the laps in the two videos from above (27 Dec, 17:25 and 17:26). The planned times are estimates.

| Part of the lap | Now | cm/s | Plan | cm/s | Saves |
|---|---|---|---|---|---|
| Right hairpin | 3.7 s | 8 | 2.5 s | 12 | 1.2 s |
| Leg after the left hairpin | 3.6 s | 8 | 2.2 s | 14 | 1.4 s |
| Straight after the right hairpin | 3.1 s | 10 | 1.8 s | 17 | 1.3 s |
| Four corners | 10.2 s | 12 | 8.2 s | 15 | 2.0 s |
| Left hairpin | 2.8 s | 11 | 2.4 s | 13 | 0.4 s |
| Two long straights | 3.8 s | 16 | 2.6 s | 24 | 1.2 s |
| **Lap** | **27.2 s** | | **19.7 s** | | **7.5 s** |

Limit of the car: it turns with a radius of 9 cm at 15 cm/s, but 13 cm at 23 cm/s. The hairpins need about 9 cm.
So the time must come from leaving bends faster and from the straights, not from racing through the hairpins.

## Steps, in this order
[x] = written, waits for the first real drive. After every change: a real drive of 2 minutes, filmed from above. Keep it only if the car stays in the lane.

1. [x] **Drive in the middle of the line.** Now 1-4 cm to the right almost everywhere, and 2-3 cm wide after the hairpins. Speed needs this room. (no time saved)
2. [x] **Pick up speed after the hairpins.** The road is straight there, but the car crawls at 8-10 cm/s. Raise the power as soon as the wheels straighten, without the old jump. (about 2.7 s)
3. [x] **Do not crawl in the right hairpin.** Hold 12 cm/s at full steering. (about 1.2 s)
4. [x] **Real speed difference between straight and bend.** Now 20 % and 17 %, nearly the same. Straights up to 24 cm/s, braking before the bend. (about 1.2 s)
5. [x] **Corners at 15 cm/s**, entered from the outside of the lane. (about 2.4 s with the left hairpin)
6. [ ] **Better speed reading.** The camera reads fast speeds too low, so steps 4 and 5 need this first if the car overshoots.
7. [ ] **Same result every time.** Five laps in a row in 20 s or less, with a full and a half-empty battery.

## Rules
- Real drives only, no simulator.
- Change one thing per drive, otherwise we do not know what helped.
- Auto tune only between steps, never together with a change.
- Go back at any time: `git checkout good-27dec`.
