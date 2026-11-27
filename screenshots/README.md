# Screenshots

Headless captures of the emulator running the real ROM (user-supplied,
md5 `db6efdfd82cebdfbb493d85b1a5efc3c`), taken with the generators at the
repo root. The committed captures are pixel-exact SVG renders (one rect
per run of lit pixels, black on white like the real 32x24 display);
`make_screenshots.py` can also emit PNGs locally.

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

Every preserved game tape in `resources/` loads and runs
(`run_game_shots.py`; two captures per program plus the load screen).
**Tape law learned here [C]:** each tape holds TWO standalone dictionary
programs (both saved from the same boot state, start `$3C51`); they are
alternative programs, not a chained pair. Loading the second with the
first still resident raises a genuine ROM `Error 10` — the loader's
free-space check at `$1ADB` (`($230C) < file length`), not an emulator
bug. Procedure: cold boot, `LOAD <name>`, run the entry word `P`
(uppercase, SHIFT held — the standard for this collection).

| Tape | Programs (load screen / start / playing) |
| --- | --- |
| FireOne-091 | `fireone-fire-*`, `fireone-one-*` |
| ClaustroPhobia-087 | `claustrophobia-claustro-*`, `claustrophobia-phobia-*` |
| RoadToad-092 | `roadtoad-road-*`, `roadtoad-toad-*` |
| ShellShock-093 | `shellshock-shell-*`, `shellshock-shock-*` |
| DeathRide-089 | `deathride-death-*`, `deathride-ride-*` |
| DrunkDriver-088 | `drunkdriver-drunk-*`, `drunkdriver-driver-*` |

Regenerate with:

```
python3 make_screenshots.py <rom.bin> resources/BouncingBill-086/BouncingBill-086.tap screenshots
python3 run_game_shots.py <rom.bin> <game.tap> <NAME> <prefix>   # e.g. TOAD roadtoad-toad
```
