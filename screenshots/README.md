# Screenshots

Headless captures of the emulator running the real ROM (user-supplied,
md5 `db6efdfd82cebdfbb493d85b1a5efc3c`), taken with the generators at
the repo root. The committed captures are pixel-exact SVG renders (one
rect per run of lit pixels, white on black like the real 32x24
display); `make_screenshots.py` can also emit PNGs locally.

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
`capture_tape.py` (six shots per tape: instruction-card load, the card,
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
python3 make_screenshots.py <rom.bin> resources/BouncingBill-086/BouncingBill-086.tap screenshots
python3 capture_tape.py <rom.bin> <game.tap> <INSTR> <GAME> <prefix>
```

## Stage 6 — RAM packs

Expansion RAM (16/32/48K) is covered by `probes/stage6_packs.py`; the
evidence for "a larger program runs" is the Gorillas start screen already
captured on a 16K pack (`gorillas-01-start.svg`, 2.9 KB dictionary).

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

## Gorillas

The from-scratch Ace Forth game (`probes/gorillas/gorillas.fth`), captured
by `play_game.py` on a 16K machine after a cold `LOAD` of
`build/gorillas.tap` through the emulated EAR line:

| File | Moment |
| --- | --- |
| `gorillas-01-start.svg` | Round 1: skyline, sun, both gorillas, `P1 0  P2 0  W1  A?` |
| `gorillas-02-flight.svg` | A shot in flight, trail arcing over the skyline |
| `gorillas-03-hit.svg` | `HIT!` — the crater punched in the target gorilla |
| `gorillas-04-gameover.svg` | `GAME OVER / PLAYER 1 WINS` |

Regenerate with:

```
python3 probes/gorillas/build_game.py <rom.bin> 16
python3 probes/gorillas/play_game.py <rom.bin>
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
