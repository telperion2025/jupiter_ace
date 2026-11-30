# ROM space and contract-pin feasibility

`tools/rom_space.py` reads the build listing and reports the gap between the
end of code/tables/dictionary and the fixed 1 KB font at `$1C00`.

## Current build

```
$ python3 tools/rom_space.py build/synthetic.lst --check 1BB1
pre-font end: $1C00
font region:  $1C00-$1FFF (128 listing lines)
free before font: 0 byte(s)
$1BB1: used (line $1BB0, 3 byte(s): $44,$CF)
```

The image is full.  The generated dictionary ends exactly at the font, so
any new word or table needs bytes freed first (trim code, remove a
dictionary word, or compress names).  `build_rom.py` fails if the image
crosses `$1C00`.

## Why the physical pin is inactive

The M6 hybrid contract pins a stock word only if a free ROM slot exists at
its stock address.  The last candidate is `F+` at `$1BB1`, but that byte is
inside the generated dictionary (line `$1BB0`).  Overwriting it would corrupt
a real word.

Freeing `$1BB1` specifically is not practical:

- The dictionary is contiguous; `$1BB1` is mid-image, not at the end.
  Removing words shifts later words *down*, but earlier words still cover
  `$1BB1` until roughly 30 words have been removed.
- Moving the font or splitting the dictionary is a much larger change than
  the one pin is worth.
- Relocating `F+` through `H_FPLUS` already gives the correct behaviour.

Conclusion: keep the hybrid relocation.  The pin mechanism and its test stay
in place for a future image with a free slot, but `pins.asm` remains empty.

## Freeing bytes (if needed)

1. Remove or merge rarely used dictionary entries (each word costs ~6–12
   bytes of header plus its code field).
2. Trim compatibility helpers that no preserved program references.
3. Move a table into unused gaps only if the linker layout allows it; the
   font is fixed at `$1C00` for stock video compatibility.
4. Re-run `tools/rom_space.py` after each change and keep `--check` clean.

## 16 KB variant

The 8 KB image stays full.  The optional banked 16 KB image
(`build/synthetic-16k.rom`) moves extra code to bank 1 and ends bank 0 at
`$1F30` (208 bytes free before `$2000`); bank 1 carries the monitor, the
float/math and BSAVE/BLOAD modules, and the font.  See `synton-plus.md` for
the layout and the port-`$1F` latch.
