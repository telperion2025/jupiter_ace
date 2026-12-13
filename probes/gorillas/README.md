# Headless harness and Phase 1 probes

This directory began as the home of GORILLAS, an artillery duel written
from scratch in Ace Forth (design and implementation record:
`docs/gorillas/design-spec.md`).  The game itself has been replaced by
**CHIMPS** (`games/chimps.fth`, built with the other in-house games; see
`games/README.md`), which has its own chimp sprites, a computer opponent,
`FAST` and frame-counter timing.  What stays here is the shared headless
harness (`ace_drive.py`) and the Phase 1 probes that pinned down the ROM
laws every in-house game relies on.

Everything here runs headless against the stock ROM (md5
`db6efdfd82cebdfbb493d85b1a5efc3c`), kept at `resources/ROM/ace.rom` for
historical accuracy (`resources/NOTICE.md`).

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
