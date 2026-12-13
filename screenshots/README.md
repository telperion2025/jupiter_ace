# Screenshots

The captures of period software here (Bouncing Bill, the six games and
`paired/`) are kept for historical accuracy under `../resources/NOTICE.md`.

Headless captures of the emulator running the stock ROM
(`resources/ROM/ace.rom`, md5 `db6efdfd82cebdfbb493d85b1a5efc3c`), taken
with the generators in `scripts/`. The committed captures are pixel-exact SVG renders (one
rect per run of lit pixels, white on black like the real 32x24
display); `scripts/make_screenshots.py` can also emit PNGs locally.

## Bouncing Bill (acceptance target 4)

Bouncing Bill (Daniel Leonard, 1983; preserved .TAP in
`resources/BouncingBill-086/`) loading and running:

| File | Moment |
| --- | --- |
| `01-boot-signon.svg` | Cold boot to the Ace sign-on / Forth prompt |
| `02-load-bouncing-typed.svg` | `LOAD BOUNCING` typed (SHIFT-held uppercase) |
| `03-dict-bouncing-ok.svg` | First tape file loaded: `Dict: BOUNCING OK` |
| `04-dict-bill-ok.svg` | `FORGET D`, rewind, `LOAD BILL`: `Dict: BILL OK` |
| `05-bouncing-bill-level1.svg` | Game started (uppercase `P`): the LEVEL 1 screen |
| `06-bouncing-bill-playing.svg` | The playfield in full swing |
| `07-bouncing-bill-game-over.svg` | Play-out: `GAME OVER` |

## The other preserved games

Every preserved game tape in `resources/` loads and runs end to end:
instruction card on screen, then the game itself, played with its own
documented keys through to a genuine game-over screen. Captured with
`scripts/capture_tape.py` (six shots per tape: instruction-card load, the card,
game load, game start, gameplay, game over).

**Authentic load sequence [C, taken from the programs' own instruction
cards]:** each tape holds an instruction program (words `INS`, `A`-`E`)
and the game. `LOAD <instr>`, type `INS` then `B` to page the card onto
the screen; then `FORGET A` (frees the card program), `LOAD <game>`,
type `P`, and answer the `Speed? (0-40)` prompt where asked. Never
press SPACE in a game: it is BREAK and aborts with Error 3.

All six games are by Daniel Leonard, 1983 (same author as Bouncing
Bill). Keys per the cards: Fire One `Q`/`A` + `P` fire;
ClaustroPhobia `Z`/`X` left/right, `K`/`M` up/down; Road Toad `Z`/`X`
left/right, `K` jump; Shell Shock: any key drops a bomb.

| Tape | Captures (prefix) |
| --- | --- |
| FireOne-091 | `fireone-*` (card + the ONE sub/minefield game) |
| ClaustroPhobia-087 | `claustrophobia-*` (card + the PHOBIA maze/trail game) |
| RoadToad-092 | `roadtoad-*` (card + the TOAD road-crossing game) |
| ShellShock-093 | `shellshock-*` (card + the SHOCK landscape bombing game) |
| DeathRide-089 | `deathride-*` (card + the RIDE game) |
| DrunkDriver-088 | `drunkdriver-*` (card + the DRIVER road game) |

Regenerate with:

```
python3 scripts/make_screenshots.py resources/ROM/ace.rom resources/BouncingBill-086/BouncingBill-086.tap screenshots
python3 scripts/capture_tape.py resources/ROM/ace.rom <game.tap> <INSTR> <GAME> <prefix>
```

## In-house screen conformance references

`conformance/` holds the references for
`probes/synthetic-rom/inhouse_conformance.py`, the conformance check on
our own software: for each of the five in-house demos and seven of the
original in-house games, the stock ROM's character-code grid at the end
of a fixed run (`<name>-stock.codes`), that grid drawn with the program's
own glyphs and SYNTON's font (`<name>-stock.svg`), SYNTON's best-matching
frame (`<name>-synton.svg`) and the numbers (`<name>.json`).  See
`docs/synthetic-rom/conformance.md`.  Regenerate with:

```
python3 probes/synthetic-rom/inhouse_conformance.py \
        --stock-rom resources/ROM/ace.rom --write-refs screenshots/conformance
```

## Stage 6 — RAM packs

Expansion RAM (16/32/48K) is covered by `probes/stage6_packs.py`; the
evidence for "a larger program runs" is the CHIMPS screens below, captured
on a 16K pack (3.7 KB dictionary).

## Stage 3 — character RAM + PLOT

The stock ROM redefining a glyph from Forth, rendering it in normal and
inverse video, and drawing on the 64x48 chunky grid with `PLOT`:

| File | Moment |
| --- | --- |
| `stage3-char-ram-plot.svg` | `Z` redefined via `C!` with a solid top row (then emitted four times), plus a diagonal drawn with `PLOT` |

Regenerate with:

```
python3 probes/stage3_chars.py <rom.bin> --svg screenshots/stage3-char-ram-plot.svg
```

## CHIMPS

The in-house banana duel (`games/chimps.fth`), captured by
`games/play_games.py` on the stock ROM with a 16K pack after a cold
`LOAD` of `build/games/chimps.tap` through the emulated EAR line:

| File | Moment |
| --- | --- |
| `chimps-card.svg` | The instruction card (`LOAD CARD`, `CARD`) |
| `chimps-start.svg` | One player: the first banana in flight, angle 45, power 60 |
| `chimps-play.svg` | The computer's reply and the cratered skyline |

Regenerate with:

```
python3 games/build_games.py <rom.bin> chimps
python3 games/play_games.py <rom.bin> --only CHIMPS --svg-dir screenshots
```

## SYNTON (synthetic ROM)

The clean-room replacement ROM at M2 (boot skeleton), assembled from
`src/rom.asm` and run on the emulator:

| File | Moment |
| --- | --- |
| `synton-m2-boot.svg` | Cold boot: blank screen, inverse-space cursor at row 23 |
| `synton-m2-echo.svg` | `SYNTON` typed at the prompt; the cursor sits after the word |

Regenerate with:

```
python3 tools/make_font.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom --size 8192
python3 probes/synthetic-rom/m2_boot.py
```

The M3 kernel is exercised by `probes/synthetic-rom/m3_conformance.py`:

| File | Moment |
| --- | --- |
| `synton-m3-session.svg` | A Forth session on the synthetic ROM (the last lines of the 31-case conformance run) |

The M4 I/O words and editor are exercised by `probes/synthetic-rom/m4_io.py`:

| File | Moment |
| --- | --- |
| `synton-m4-session.svg` | PLOT quadrants, `AT`, `INKEY`, `BEEP`, a redefined glyph and the shifted editor keys in one session |

The M5 tape words are exercised by `probes/synthetic-rom/m5_tape.py`:

| File | Moment |
| --- | --- |
| `synton-m5-tape.svg` | Cold boot, `LOAD TEST` from the captured tape (`LOAD TEST OK`) and `21 DOUBLE .` -> 42 |
