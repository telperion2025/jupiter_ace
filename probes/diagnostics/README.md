# DIAG – diagnostics and demo tape

`diag.fth` is a menu-driven, in-house diagnostics/demonstration program
written in ordinary Ace Forth.  It is compiled through the stock ROM by
`build_diag.py` and committed as `build/diagnostics.tap` (with a `.tzx`
twin) so it can be loaded like any other tape.

```
LOAD DIAG
DIAG
```

The compiled dictionary is about 2 KB, so it needs the **16K RAM pack**
(the stock 3K machine reports Error 10 while loading).  The source is our
own code and may be shipped in the public release; the stock ROM used to
compile it is `resources/ROM/ace.rom`, kept for historical accuracy
(`resources/NOTICE.md`).

## Menu

| Key | Test | What it does |
| --- | ---- | ------------ |
| `1` | MEMORY | writes/reads 256 bytes at `$2800`, prints `OK`/`FAIL` and the RAM size |
| `2` | SCREEN | draws both PLOT diagonals, `AT` corners, and the glyph ranges |
| `3` | KEYBOARD | displays the INKEY code and character; `Q` returns |
| `4` | SOUND | plays a scale through `BEEP`, then a short siren |
| `5` | TIMING | measures `FRAMES` over 10 frames (0.2 s) and counts loop iterations |
| `6` | DEMO | bouncing-ball PLOT demo; `Q` returns |
| `Q` | QUIT | clears the screen and returns to the interpreter |

Every test ends at a `PRESS A KEY` prompt except KEYBOARD and DEMO, which
exit on `Q`.

## Build and check

```
python3 probes/diagnostics/build_diag.py /path/to/ace.rom
```

The script compiles the source line by line (each line must fit the Ace's
30-character input buffer), verifies that every word survived and that
`DIAG` is the final definition, `SAVE`s the dictionary, writes both tape
containers, and runs a smoke test: `LOAD DIAG` → `DIAG` → menu → MEMORY
→ menu → `Q`.

The committed tape is exercised by:

```
python3 -m unittest -v tests.test_diagnostics_tap
```

The end-to-end test runs on `resources/ROM/ace.rom` (or the image named by
`ACE_ROM`).  If the stock ROM is ever removed it is skipped; the
tape-header and TZX checks still run.

## Forth gotchas found while writing this

- `."` takes the following character as its delimiter: write `." TEXT"`,
  not `."TEXT"`.  A line with the string must not also contain `THEN`; put
  `THEN` on its own line.
- The ROM dictionary has `=` and `0=`, but **not** `<>`; use `= 0=`.
- `INKEY` returns the lowercase letter codes (`Q` is 113, `A` is 97), not
  the ASCII uppercase codes; digits are normal (`1` is 49).
- `BEGIN ... UNTIL` exits when the flag is **true**, so a "wait for N
  frames" loop needs `elapsed N < 0=` (not `elapsed N <`).
- PLOT works through the 2×2 mosaic character cells, so plotting after
  text overwrites the text.  Draw the PLOT pattern first, then the labels.
- KEYBOARD and DEMO use their own `DONE` flag; the menu uses `STOP`, so
  quitting a sub-test does not also quit the menu.
- `MENU` ends with `GETK REL` so the selection key is released before the
  test starts; otherwise a quick test can consume the still-held key.
