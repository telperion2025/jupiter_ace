# Farhaul on the Ace

Porting Farhaul, the open-world space trading game from the Commodore 900
project, to the Jupiter Ace, in stages:

1. **Engine** (this stage): draw Farhaul's hidden-line wireframe ships as
   fast as the Ace allows, with enough glyphs for a ship up close.
2. Flight and combat with three or four ships, and a cockpit dashboard.
3. Docking, trading and the galaxy charts, with the normal font on the
   docked screens.
4. Commander saves to tape and beeper sound effects.

What's here now is the engine test: Farhaul's ships tumbling in front of a
fixed camera, with a frame counter. There is no flying yet.

## Running it

You need the 16K RAM pack. Load `build/fhspike.tap` and type:

```
LOAD FHSPIKE
FHSPIKE
```

A help page comes first; press any key to start.

| Key | |
|---|---|
| 1 to 4 | Scene: one ship far, one ship near, three ships, five ships |
| Q | Back to Forth |

While it runs, the status lines show:

| | |
|---|---|
| SC, N | Scene and number of ships |
| FPS | Frames drawn in the last second |
| GLY | Glyphs the frame needed |
| TORN | Glyphs on screen that were rewritten before the next frame replaced them |
| LOST | Cells left out because the glyphs ran out |

It runs on the stock ROM and on SYNTON, from the same tape. Q puts the
character set back exactly as it was: on the stock ROM it unpacks the
font from the ROM the way the ROM's own start-up does, and on SYNTON it
copies SYNTON's font.

## How it draws

* **Screen.** The Ace has no bitmap, only 128 redefinable 8x8 characters.
  Ships are drawn into an off-screen 192x96 bitmap, 24 x 12 cells, laid
  out cell by cell so that each cell is one glyph. Each frame, only the
  cells with pixels in them get a glyph.
* **Glyph ring.** While flying, 106 of the 128 codes are glyphs. The other
  22 are kept for text: space, the digits and the letters C F G L N O P R
  S T Y. Each frame takes its glyphs in turn round the ring, after the
  last frame's, so a glyph on screen is not rewritten until two frames
  together need more than 106. Only then does a glyph tear. All screen and
  glyph writes go through the video-priority addresses, so there is no
  snow on a real Ace (the CPU waits for the border instead, and the
  emulator counts those waits).
* **Maths.** 7-bit fixed point. Multiplies use quarter-square tables
  (a times b = sq(a+b) - sq(a-b)) built at start-up. The rotation matrix
  (1.0 = 64) and the camera vector are patched into the multiply code once
  per ship per frame. A vertex and its mirror image (-x, y, z) share their
  products, which suits Farhaul's symmetric hulls.
* **Projection.** Z is scaled into 128-255 and its reciprocal read from a
  table, so x and y each take one 8-bit multiply instead of a divide.
* **Lines.** Bresenham, with the patched slope in the code and the pixels
  of a shallow line collected a byte at a time.
* **Hidden lines.** As in Farhaul: a face is visible when the camera, taken
  into the ship's own frame, is in front of the face's plane, and an edge
  is drawn when either of its faces is. Only the vertices of visible edges
  are transformed.
* **Ships.** Kestrel, Mule, Wasp, Lancer and Corsair, generated from
  Farhaul's own hull definitions by `mkmodels.py`.
* **Not done yet.** No clipping (an edge with an end outside the window
  is left out), no dust, no planets.

## Results

Measured in the emulator (`python3 farhaul/measure.py`, SYNTON, 16K pack,
4 seconds a scene, video wait states on). Full output in
[`measure-results.txt`](measure-results.txt), screenshots in
[`screenshots/`](screenshots/).

| Scene | Frames a second (first spike) | Glyphs needed | Torn | Lost |
|---|---|---|---|---|
| 1 ship, far (Kestrel, ~50 px) | 26.0 (21.7) | 22 | 0 | 0 |
| 1 ship, near (Kestrel, ~150 px) | 19.0 (16.2) | 60 | 14 | 0 |
| 3 ships | 11.0 (8.5) | 33 | 0 | 0 |
| 5 ships | 7.0 (5.8) | 54 | 1 | 0 |

The first spike, double-buffered with 32 glyphs a frame, lost 29 cells of
the near ship and 23 of the five ships. Now no cells are lost, and a near
ship tears 14 glyphs out of 60 at most.

Where the time goes now (share of each frame):

| | 1 ship, far | 5 ships |
|---|---|---|
| Line drawing | 28% | 27% |
| Projection | 16% | 18% |
| Face visibility | 14% | 16% |
| Glyph compose and flip | 16% | 13% |
| Transform (multiplies) | 12% | 14% |
| Edge loop and other | 10% | 9% |
| Rotation | 4% | 4% |

For comparison, Farhaul on the Commodore 900 runs at 30 frames a second in
light scenes and 13 in its heaviest one.

## What this means for the game

* **Speed.** This stage gained 17 to 29%, not the 1.5 to 2 times
  estimated after the first spike. The work is now spread evenly, with no
  single hot spot left. The next real gains have to come from drawing
  less rather than drawing faster:
  - Show distant ships as a dot or a few lines, as Farhaul does past its
    far range.
  - Only check the faces of a ship that has turned noticeably since the
    last frame.
  - Cap combat at three ships on screen, which runs at about 11 frames a
    second now.
* **Glyphs.** The ring is enough. A ship close up needs about 60 glyphs
  and tears only briefly. Docked screens get the full font back (the exit
  code already shows how).
* **Memory.** 6.2 KB on tape, about 12 KB in RAM with the bitmap, tables
  and screen copy. The full game should still fit the 16K pack, but 32K
  would leave room.

## Files

```
farhaul/fhspike.asm          the engine (Z80)
farhaul/models.asm           ship models, tables, generated code
farhaul/mkmodels.py          makes models.asm from Farhaul's hulls
farhaul/measure.py           frame-rate measurement in the emulator
tools/build_farspike_tape.py makes build/fhspike.tap and .tzx
tests/test_fhspike_tape.py   tape drift, LOAD-run-quit on SYNTON and stock
```

The ship designs are Farhaul's own, from the Commodore 900 version (house
software, same author). Everything here is original MIT-licensed work.
