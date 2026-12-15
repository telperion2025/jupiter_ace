# Farhaul on the Ace

Farhaul, the open-world space trading game from the Commodore 900
project, ported to the Jupiter Ace. It was done in stages:

1. **Engine**: Farhaul's hidden-line wireframe ships, drawn as fast as the
   Ace allows (`fhspike.tap`, below).
2. **Flight**: flying among the ships with clipping, a station, the
   dashboard and the scanner.
3. **Combat**: lasers, pirates, traders and police with Farhaul's AI,
   missiles, ECM, cargo canisters, hyperspace and the galactic drive.
4. **Docked**: the four galaxy charts, markets, equipment, refuelling, ranks,
   and commander saves to tape, with beeper sound effects.

The game is `build/farhaul.tap`. The engine test from stage 1 is still
built as `build/fhspike.tap`.

## Playing it

You need the **32K RAM pack**. The game is 15K on tape and needs about
another 8K for its bitmap, tables and objects, which doesn't fit beside
Forth in 16K. With only the 16K pack it says so and goes back to Forth.
Load `build/farhaul.tap` and type:

```
LOAD FARHAUL
FARHAUL
```

On the title page, N starts a new commander, L loads one from tape and
Q goes back to Forth.

Docked:

| Key | |
|---|---|
| 1 | Status: credits, fuel, cargo, rank, legal status, equipment |
| 2 | Market: S X choose, B buy a tonne, N sell one |
| 3 | Galaxy chart: 5 6 7 8 move to the nearest system that way |
| 4 | Equipment: S X choose, B buy |
| F | Refuel |
| S | Save the commander to tape |
| L | Launch |
| Q | Back to Forth |

Flying:

| Key | |
|---|---|
| K L | Roll |
| S X | Pitch |
| SPACE V | Faster, slower |
| A | Fire the laser |
| M | Fire a missile at the ship in the sights |
| E | ECM (if fitted) |
| H | Hyperspace to the chosen system |
| G | Galactic jump (if fitted) |
| SHIFT and Q | Back to Forth |

Dock by flying into the station's slot nose first, with the slot level.
Hitting the station anywhere else bounces you off it.

It runs on the stock ROM and on SYNTON, from the same tape. Q puts the
character set back exactly as it was.

## What is the same as Farhaul, and what is not

* The same: the galaxy generator, system names, economies, governments
  and tech levels; the twelve goods and their prices; the equipment and
  its prices; ranks; bounties and legal status; the pirate, trader,
  police and missile AI; damage, shields and energy; fuel and jump range.
  The tests check all four charts and the prices against a Python copy
  of Farhaul's rules.
* Different:
  - No planet or sun. You arrive near the station.
  - The galaxy chart is drawn in character cells, so close systems can
    share a cell.
  - Text is in capitals, and the flight messages use only the letters
    that stay out of the glyph ring.
  - Sound effects are short beeps on the Ace's speaker, and the game
    pauses while they play.
  - World units are twice Farhaul's, so that 16-bit positions cover the
    same space.

## Engine test (stage 1)

`build/fhspike.tap` shows Farhaul's ships tumbling in front of a fixed
camera, with a frame counter. It needs the 16K pack:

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
* **Clipping.** In the game, projection gives 16-bit screen coordinates
  and an edge that leaves the window is cut at its edge by halving it
  until the ends are inside. A ship far away is drawn as a dot.
* **Station.** The hub is a model at a quarter size whose coordinates are
  scaled up by the transform, so its slot can be read at close range.

## Results

In the game (SYNTON, 32K pack, frames drawn per second while flying):

| Scene | Frames a second |
|---|---|
| One ship | 22 |
| Three ships | 17 |
| The station, filling the window | 13 |

Screenshots of the game are in [`screenshots/game/`](screenshots/game/).

The engine test, stage 1:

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

## What stage 1 meant for the game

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
farhaul/farhaul.asm          the game: start, title, flight, drawing
farhaul/fhfight.asm          combat, AI, spawning, hyperspace, dashboard
farhaul/fhdock.asm           galaxy, market, equipment, the docked pages
farhaul/fhtape.asm           commander save and load, sound effects
farhaul/fhvars.asm           the game's RAM, with the saved commander
farhaul/engine.asm           the drawing engine, shared with the spike
farhaul/engvars.asm          the engine's RAM
farhaul/fhspike.asm          the stage 1 engine test
farhaul/models.asm           ship models, tables, generated code
farhaul/gamepool.asm         the glyph ring and kept letters, game
farhaul/spikepool.asm        the same for the engine test
farhaul/mkmodels.py          makes those three from Farhaul's hulls
farhaul/play.py              drives the game in the emulator for tests
farhaul/measure.py           engine test frame-rate measurement
tools/build_farhaul_tape.py  makes build/farhaul.tap and .tzx
tools/build_farspike_tape.py makes build/fhspike.tap and .tzx
tests/test_farhaul.py        galaxy, market, flight, combat, tape saves
tests/test_farhaul_tape.py   tape drift, LOAD-play-quit on SYNTON and stock
tests/test_fhspike_tape.py   the same for the engine test
```

The ship designs are Farhaul's own, from the Commodore 900 version (house
software, same author). Everything here is original MIT-licensed work.
