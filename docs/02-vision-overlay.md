# Finding the center line (vision) and the overlay

`race/vision.py` gets one picture and returns the center line. It works on both class tracks without changing any setting:
dark mat with white dashes, and white board with black dashes.

![mat](img/overlay_mat.png) ![white](img/overlay_white.png)

(Simulator pictures. The class videos show people, so no frames from them are stored here.)

## Steps
1. **Dark or light road?** Decided from the road's brightness and from which color is the thin one (paint is thin). Remembered over time.
2. **Paint pixels.** A pixel is paint if it differs from the road *around it*. That is why a shadow does not hide the line.
3. **Dashes.** With the camera model every blob gets a real place and size on the floor. Only blobs as big as a dash are kept.
   Blobs next to something colorful are pieces of the red-white curb and are thrown away.
4. **Chain.** Starting near the car, each dash is connected to the next: right distance, no sharp turn, no zigzag. The connection may
   not cross an edge line, curb or grass. That keeps the car from following the line of the neighbouring lane.
5. **Road edge as backup.** In a sharp turn the dashes leave the picture. The outer edge is still visible, so the line is drawn half a
   road width inside it. The road width is learned while driving.
6. **Overlay.** Yellow line, `Wheel: 55%`, `Speed: 40%`.

## Run on a video
```bash
python -m race.run --video clip.mp4        # -> runs/<time>/original.mp4, overlay.mp4, log.csv
python -m race.benchmark --video clip.mp4  # numbers
```

## Results
**Class videos** (six clips, 713-1501 frames each). "Line found" only means that a line was reported; there is no true line to compare with,
so we looked at 16 sample frames from every clip. In most of them the yellow line lies on the dashes. In some it starts only at the second or third
dash, and in a few it is wrong (for example on the line of another part of the track).

| Clips | Line found |
|---|---|
| white board, 3 clips | 96-100 % of the frames |
| dark mat, 3 clips | 94-96 % |

**Simulator** (true line known, single pictures without memory, 640 px wide):

| Track | Median error | 90 % of points below | No line in the picture |
|---|---|---|---|
| mat, mat_mirror | 1 px | 3.1 px | 26 % |
| white, white_mirror | 1 px | 2.9 px | 12 % |
| oval | 0.6 px | 1.5 px | 0.2 % |

The missing pictures are sharp corners where no dash is in view. While driving, memory and the road edge fill most of them (about 5 % left on the mat).

**Speed:** 12 ms per 1080p frame on an idle laptop. The same laptop needed 20-35 ms at other moments (busy, hot or saving power).
The limit is 40 ms, so close other programs and use mains power.

## Pink boards
Two boards in class are pink. The code first took them for a dark road and looked for white dashes. Now the road's own color is removed first,
and everything around the board (the room's floor) counts as "not road". Checked by driving the simulated car on straightened photos of both boards
(27 Dec, 3 runs per direction, 60 s each): board "He" 6 of 6 runs clean with 5 laps, board "Alef" 4 of 6. With the values auto tune measured
on our car it is harder: 1 clean run of 2 on each board. Not driven on the real boards yet.

## Known limits
- Board "Alef" has two smudged dashes in one corner and shiny scratches near a bend. The car sometimes loses the line there.
- Very dark shadows with sharp edges (`hard_shadow`) can still confuse it.
- It follows dashes. On a track without a dashed center line it reports "LANE LOST" and the car stops.
- On the real clips the far end of the line sometimes bends to a wrong dash. The near part, which steers the car, is steadier.
