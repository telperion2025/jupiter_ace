# Gorillas — probes, game source and acceptance

Artillery duel for the Jupiter Ace, written from scratch in Ace Forth
(the game in the QBasic `GORILLAS.BAS` sense: two gorillas, a skyline,
wind, thrown bananas). Design and results: `docs/gorillas/design-spec.md`
(§11 is the implementation record).

Everything here runs headless against a **user-supplied** ROM (md5
`db6efdfd82cebdfbb493d85b1a5efc3c`); no ROM is committed.

## Quick start

```
# Game needs the 16K RAM pack (stock 1K cannot hold the dictionary).
python3 build_game.py  /path/to/ace.rom 16   # compile, SAVE, write build/gorillas.tap
python3 play_game.py   /path/to/ace.rom      # cold LOAD + scripted game + screenshots
python3 run_game.py    /path/to/ace.rom      # live compile, P, ASCII/SVG dump
python3 run_game.py    /path/to/ace.rom --keys "4,5,ENTER,9,5,ENTER"
```

## Probes (Phase 1 of the design spec)

| File | Proves |
| --- | --- |
| `1_1_word_lifecycle.py` | define → run → SAVE → cold-boot LOAD → rerun |
| `1_2_plot.py` | PLOT geometry: 64 wide, y=0 bottom, 4×4 quadrant cells, unplot |
| `1_3_speed.py` | a physics-shaped step is ~0.9 frames (~56 steps/s) |
| `1_4_key.py` | `INKEY` is non-blocking (0 idle, digits 48–57, ENTER 13) |
| `1_5_random.py` | no ROM `RND`; the frames-seeded LCG is used |

Each script prints `PASS`/`FAIL` lines and a final `PASS=n | FAIL=m`.

## Driving the ROM quickly

`ace_drive.py` is the shared harness. Typing 32 keys per line is slow,
so it writes the line into the input buffer at `0x26E0` and presses only
ENTER, reproducing the editor state exactly (text, then the `0xA0`
cursor glyph at `CURSOR`, `ENDBUF` one past it). The ROM's own `LINE`
interpreter does the rest — no shortcuts in the compiler or tape code.

Useful discovered laws (details in the design spec §11):

- **Lines are ≤ 30 characters.** Longer Forth definitions continue on
  the next line; the compile state persists.
- **`VARIABLE` needs an initial value**: `0 VARIABLE X`.
- **`AT` is `(row col)`** and rejects row 23 with Error 9.
- **`PLOT`** is 64 wide; `y=0` is the bottom row (text row 22);
  `y=46,47` are stored in the PAD and never displayed.
- **`GETK`/`REL`** in the game use `BEGIN INKEY ?DUP UNTIL` (a plain
  `DUP` leaks a cell per poll and overflows the stack).

## The game

- 64×46 chunky playfield; score line on text row 0.
- Skyline of 32 buildings, two gorillas on a forced plateau, a sun.
- Prompt `A?` (angle 0–90), `P?` (power 1–99), wind shown as `W-1..W1`.
- First to 3 wins; the hit message, crater and win screen are captured
  in `screenshots/gorillas-0*.svg`.
- `P` starts the game after `LOAD GORILLAS`.
