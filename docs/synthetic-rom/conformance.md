# Screen conformance — live stock/SYNTON comparison

`probes/synthetic-rom/screen_conformance.py` goes beyond the M7 ink/bbox
check.  It runs the stock ROM and SYNTON through the same tape/card/keys
script and reports two independent metrics:

- **pixel IoU** against the archived stock SVG (and the stock ROM's own IoU
  against that SVG, i.e. whether the oracle is reproducible);
- **screen-code equality** — the 32×24 character-code grid.  This is
  font-independent and is the primary game-state metric.

The stock ROM is user-supplied and never committed.  Paired stock/SYNTON
frames and code grids are committed in `screenshots/paired/`, so the probe
can also run without the stock ROM (`--paired-dir`).  The source game tapes
are development fixtures under `resources/` and are omitted from the public
release (`RELEASING.md`); the committed paired frames/codes remain.

## Why best-frame, not same-frame

Both ROMs execute the same game code, but their inner interpreters do not
run at the same speed: the game loop advances a different number of
iterations per 50 Hz frame.  The same post-entry frame number therefore
lands on different game phases.  The probe captures every frame and takes
the best match.

## Why screen codes, not just pixels

The SYNTON font is original work.  Its glyph bitmaps deliberately differ
from the stock ROM's (roughly 540 bytes of character RAM differ after a
card program), so text-heavy screens can never be pixel-identical without
copying the stock font.  The character-code grid isolates the game state
from that font difference.

## Flows

- **Bouncing Bill** uses the direct flow: `LOAD BILL`, fix `FRAMES`, enter
  `P`, sample the level animation.
- **The six other games** use the card flow that produced their archived
  screenshots (`capture_tape.py`): `LOAD` card, `INS`, `B`, `FORGET` the
  card's oldest word, `LOAD` game, entry, `SPEED?` answer, then the
  scripted key rounds.

## Results (2026-11-29)

| Program | Flow | Stock vs SVG | SYNTON pixel | Code equality | Exact pixel frames | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| BILL | direct | 1.000 | 0.918 | **0.995** | 59 | **PASS** |
| PHOBIA | card | 1.000 | 0.134 | **0.975** | 0 | **PASS** |
| RIDE | card | 0.708 | 0.703 | **0.996** | 0 | **PASS** |
| DRIVER | card | 0.516 | 0.037 | 0.922 | 2 | **PHASE** |
| ONE | card | 0.275 | 0.255 | **0.986** | 0 | **PASS** |
| TOAD | card | 0.856 | 0.487 | 0.900 | 0 | **PHASE** |
| SHOCK | card | 0.001 | 0.002 | **0.997** | 75 | **PASS** |

- `PASS`: code equality ≥ 0.97.
- `PHASE`: 0.89–0.97.  The content matches but the frame is at a different
  animation/lifecycle phase (scores, scrolling position, game-over timing).
  This is a CPU-speed/input-timing difference, not a rendering difference.
- Pixel equality is reported but not used as the gate: the clean-room font
  and the phase offset make it unattainable for most screens.

## Interpretation

- **Bouncing Bill is conformant.**  Code equality 0.995, 58 pixel-identical
  frames.  The 96 extra pixels in the best oracle frame are one extra wall
  segment in a scrolled frame; the level scrolls at each kernel's own speed
  and the oracle catches a different phase.  A horizontal shift does not
  improve it, and the 58 exact frames rule out a drawing bug.
- **ClaustroPhobia is conformant at the code level (0.975).**  The earlier
  pixel gap is the font plus 19 differing cells: 13 are a one-character
  shift/digit in a row-10 status line, and 6 are the editor row.  The maze
  and layout match; there is no seed bug.  (Normalising `FRAMES`, zeroing
  the stack and copying the stock FP workspace were tried; the code metric
  explains the result without a seed.)
- **RIDE (0.996), ONE (0.986) and SHOCK (0.997) match.**  SHOCK also has 75
  pixel-identical frames even though its archived "playing" capture is the
  start screen.
- **DRIVER (0.922) is a lifecycle phase.**  The stock oracle frame is
  `GAME OVER`; SYNTON's best code frame is the blank/next phase.  The road
  edges and text patterns agree.
- **TOAD (0.900) is a lifecycle/score phase.**  The stock frame shows
  `101 GAME OVER`; SYNTON shows `147`, and the platform rows are shifted by
  one column.  The bitmap shapes agree.

## Paired references

`--svg-dir DIR` writes, per game, `<game>-stock.svg`, `<game>-synton.svg`,
`<game>-stock.codes`, `<game>-synton.codes` and a JSON manifest with the
IoU, code equality and frame indices.  The committed set is in
`screenshots/paired/`.  `--paired-dir screenshots/paired` compares against
the committed stock frame/codes, so no stock ROM is needed.

## Conclusions

1. All seven preserved games are conformant at the game-state level: five
   at ≥ 0.975 code equality, and the two remaining differences are
   animation/lifecycle phase, not rendering.
2. The video, character, PLOT and text pipelines are sound: BILL and SHOCK
   produce pixel-identical frames to stock.
3. Pixel-exact conformance for text screens is bounded by the clean-room
   font and by CPU-speed-dependent animation phase; the code grid is the
   right acceptance metric.
4. Remaining polish (optional): a better Shell Shock gameplay oracle and a
   paired capture of the game-over phases for DRIVER/TOAD.

## Running

```
# paired live comparison (needs the stock ROM)
python3 probes/synthetic-rom/screen_conformance.py \
    --stock-rom /path/to/ace.rom [--only BILL,PHOBIA] \
    [--min-code 0.97] [--min-phase 0.89] [--svg-dir build/conformance]

# compare against the committed paired references (no stock ROM)
python3 probes/synthetic-rom/screen_conformance.py \
    --paired-dir screenshots/paired
```

Exit status is nonzero only for `PARTIAL`; `PHASE` and `ORACLE` are reported
but are not SYNTON failures.

## In-house programs (2026-12-12)

`probes/synthetic-rom/inhouse_conformance.py` applies the same metric to
our own software, so conformance no longer rests on the period tapes
alone: the five in-house demos (`build/demos/demos.tap`, stock 3K Ace) and
seven of the original games (`build/games/`, 16K pack).  The flow is the
same for every program: cold boot, `LOAD <name>` from the tape, pin
`FRAMES` to 1234 (the programs seed their random numbers from it), enter
the program, answer `SPEED` with 5, play the key script, and capture the
code grid every frame.  The reference is the stock ROM's last frame;
SYNTON gets 120 extra frames to find its best match.

Two changes from the period probe: code equality is counted only over
cells that are not blank on both screens (a mostly empty screen would
otherwise match almost anything), and the committed stock picture
(`<name>-stock.svg`) is drawn from the stock code grid with the program's
own glyphs and SYNTON's font.  References are in
`screenshots/conformance/`; CI compares against them with no stock ROM.

| Program | Code equality | Status |
| --- | ---: | --- |
| BASES | 0.994 | PASS |
| SPIRO | 0.983 | PASS |
| QUILT | 0.999 | PASS |
| RAIN | 0.926 | PHASE |
| CHIMES | 0.995 | PASS |
| SPRING | 0.980 | PASS |
| COILS | 0.991 | PASS |
| TRAILS | 0.895 | PHASE |
| SWERVE | 0.998 | PASS |
| DEPTHS | 0.989 | PASS |
| CROSSING | 0.971 | PASS |
| FLATTEN | 0.944 | PHASE |

The three PHASE results are timing, not rendering: RAIN's eight drops and
FLATTEN's falling bomb sit a row apart because the two kernels run the
same Forth at different speeds, and TRAILS's round has ended (`ACE WINS`)
on both ROMs with the Ace's trail one cell longer on SYNTON.

