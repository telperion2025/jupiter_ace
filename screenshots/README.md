# Screenshots

Headless captures of the emulator running the real ROM (user-supplied,
md5 `db6efdfd82cebdfbb493d85b1a5efc3c`) and Bouncing Bill (Daniel Leonard,
1983; preserved .TAP in `resources/BouncingBill-086/`), the acceptance
target 4 proof.

The committed captures are pixel-exact SVG renders (one rect per run of
lit pixels, black on white like the real 32x24 display); the generator
(`make_screenshots.py` at the repo root) can also emit PNGs locally.

| File | Moment |
| --- | --- |
| `01-boot-signon.svg` | Cold boot to the Ace sign-on / Forth prompt |
| `02-load-bouncing-typed.svg` | `LOAD BOUNCING` typed (SHIFT-held uppercase) |
| `03-dict-bouncing-ok.svg` | First tape file loaded: `Dict: BOUNCING OK` |
| `04-dict-bill-ok.svg` | `FORGET D`, rewind, `LOAD BILL`: `Dict: BILL OK` |
| `05-bouncing-bill-level1.svg` | Game started (uppercase `P`): the LEVEL 1 screen |
| `06-bouncing-bill-playing.svg` | The playfield in full swing |
| `07-bouncing-bill-game-over.svg` | Play-out: `GAME OVER` |

Regenerate with:

```
python3 make_screenshots.py <rom.bin> resources/BouncingBill-086/BouncingBill-086.tap screenshots
```
