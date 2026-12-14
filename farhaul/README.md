# Farhaul on the Ace: engine spike

A feasibility test for porting Farhaul, the open-world space trading game
from the Commodore 900 project, to the Jupiter Ace. It answers one
question: can a 3.25 MHz Z80 with no bitmap screen draw Farhaul's
hidden-line wireframe ships fast enough for a game?

It is not the game. There is no flying, trading or combat, only Farhaul's
ships tumbling in front of a fixed camera, with a frame counter.

## Running it

You need the 16K RAM pack. Load `build/fhspike.tap` and type:

```
LOAD FHSPIKE
FHSPIKE
```

| Key | |
|---|---|
| 1 to 4 | Scene: one ship far, one ship near, three ships, five ships |
| D | Double buffering (2 x 32 glyphs) or single buffering (64 glyphs) |
| Q | Back to Forth |

The screen shows the frames drawn in the last second, the glyphs the
frame needed and the cells that had to be left out when the pool ran out.

It runs on the stock ROM and on SYNTON, from the same tape. After Q,
character codes $60-$7F are blank (the Ace's character RAM can't be read
back, so the spike can't save them); on the stock ROM that means lower-case
letters show as blanks until you reset.

## How it draws

* **Screen.** The Ace has no bitmap, only 128 redefinable 8x8 characters.
  Ships are drawn into an off-screen 192x96 bitmap, 24 x 12 cells, laid
  out cell by cell so that each cell is one glyph. Each frame, only the
  cells with pixels in them get a glyph, copied into the character RAM
  from a pool of 64 codes ($00-$1F and $60-$7F). Upper-case letters,
  digits and punctuation stay on screen for the text.
* **Double buffering.** The pool is split into two halves used on
  alternate frames, so the glyphs being shown are never rewritten. All
  screen and glyph writes go through the video-priority addresses, so
  there is no snow on a real Ace (the CPU waits for the border instead,
  and the emulator counts those waits).
* **Maths.** 7-bit fixed point. Multiplies use a quarter-square table
  (a times b = sq(a+b) - sq(a-b)), about 90 T-states each. The rotation
  matrix has 1.0 = 64, model coordinates are within +-63, and projection
  is an 8-step divide.
* **Hidden lines.** As in Farhaul: a face is visible when the camera,
  taken into the ship's own frame, is in front of the face's plane, and
  an edge is drawn when either of its faces is. Only the vertices of
  visible edges are transformed.
* **Ships.** Kestrel, Mule, Wasp, Lancer and Corsair, generated from
  Farhaul's own hull definitions by `mkmodels.py`.
* **Not done yet.** No clipping (an edge with an end outside the window
  is left out), no dust, no planets.

## Results

Measured in the emulator (`python3 farhaul/measure.py`, SYNTON, 16K pack,
4 seconds a scene, video wait states on). Full output in
[`measure-results.txt`](measure-results.txt), screenshots in
[`screenshots/`](screenshots/).

| Scene | Frames a second | Glyphs needed | Cells lost, double / single |
|---|---|---|---|
| 1 ship, far (Kestrel, ~50 px) | 21.7 | 23 | 0 / 0 |
| 1 ship, near (Kestrel, ~150 px) | 16.2 | 61 | 29 / 0 |
| 3 ships | 8.5 | 33 | 1 / 0 |
| 5 ships | 5.8 | 55 | 23 / 0 |

Where the time goes (share of each frame):

| | 1 ship, far | 5 ships |
|---|---|---|
| Line drawing | 22% | 22% |
| Multiplies | 18% | 20% |
| Projection (divides) | 17% | 20% |
| Glyph compose and flip | 18% | 11% |
| Rotation and matrix | 7% | 8% |
| Face visibility | 6% | 7% |
| Other (loops, bookkeeping) | 11% | 11% |

For comparison, Farhaul on the Commodore 900 runs at 30 frames a second in
light scenes and 13 in its heaviest one.

## What this says about a port

* **It works.** One or two ships at 15 to 20 frames a second looks like a
  game; five at 6 is sluggish but readable. This is first-pass code with
  no tuning.
* **Speed headroom.** Inlining the multiplies, a reciprocal table for
  projection instead of divides, unrolled line loops and drawing distant
  ships as dots (Farhaul already does this past its far range) should give
  roughly 1.5 to 2 times. That puts three ships at about 12 to 15 frames a
  second and five at 9 to 10. A cap of three or four ships on screen would
  keep combat playable.
* **Glyphs are the tighter limit.** 32 glyphs per buffer is not enough for
  a ship up close or for five ships. 64 single-buffered covers every scene
  here but can flicker. The likely answer for the game is about 90 to 100
  glyphs double-buffered, by giving up most letters while in flight (a
  dashboard of digits and symbols) and restoring the full character set
  when docked.
* **Memory is fine.** The spike is 4.5 KB on tape including a 512-byte
  table and five ship models. The full game should fit the 16K pack, with
  32K comfortable.

## Files

```
farhaul/fhspike.asm          the spike (Z80)
farhaul/models.asm           ship models and multiply table (generated)
farhaul/mkmodels.py          makes models.asm from Farhaul's hulls
farhaul/measure.py           frame-rate measurement in the emulator
tools/build_farspike_tape.py makes build/fhspike.tap and .tzx
tests/test_fhspike_tape.py   tape drift, LOAD-run-quit on SYNTON and stock
```

The ship designs are Farhaul's own, from the Commodore 900 version (house
software, same author). Everything here is original MIT-licensed work.
