# SYNTON — hardware and release notes

How to build, verify and burn the clean-room replacement ROM.  The source is
original work released under the MIT licence (`LICENSE`); the standard Ace ROM
is not included and is only used as a behavioural oracle.  Period tape
images are not part of the public release; the development tree keeps a small
acceptance set under `resources/` as fixtures (see `RELEASING.md`).

## Images

| File | Size | Address range | Use |
| --- | --- | --- | --- |
| `build/synthetic.rom` | 8192 | `$0000-$1FFF` | emulators, single 8 KB device |
| `build/synthetic-a.rom` | 4096 | `$0000-$0FFF` | low half, stock two-socket layout |
| `build/synthetic-b.rom` | 4096 | `$1000-$1FFF` | high half, stock two-socket layout |
| `build/synthetic-16k.rom` | 16384 | two 8 KB banks at `$0000-$1FFF` | optional SYNTON+ banked variant (port `$1F`) |

All images are raw binary: no header, no padding record, little-endian Z80
code.  The two halves are the low and high halves of the 8 KB image in that
order; the 16 KB file is bank 0 followed by bank 1.

Release fingerprint:

```
md5 42f909310c53378c503a54590c2e2dd8  build/synthetic.rom
```

## Building from source

Deterministic; stdlib Python only.  From a fresh clone:

```
python3 tools/make_dict.py
python3 tools/make_fixups.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --pad --pins src/pins.asm \
        --pinmap build/synthetic.pins --map build/synthetic.map \
        --lst build/synthetic.lst --sym build/synthetic.sym \
        --split --check
```

`--check` compares the committed image with the fresh build and fails on any
difference; `--split` writes `build/synthetic-a.rom` and
`build/synthetic-b.rom`.

Boot check (headless):

```
python3 run_headless.py build/synthetic.rom --frames 120 --screen
```

At the prompt: `1 2 + .` prints `3`, and `VLIST` lists the dictionary.

## Single 8 KB device

- A 2764-class 8K×8 EPROM fits a modified Ace that maps one 8 KB device over
  both stock sockets (the Searle-style single-ROM modification).
- A 28C256 (32K×8) EEPROM can hold the image in its first 8 KB; tie A13/A14
  low (or place the image in the bank selected by the board) and make sure no
  other bank is selected at reset.
- Emulators simply load `build/synthetic.rom`.

## Stock two-socket layout

- Two 2732-class 4K×8 EPROMs: program `synthetic-a.rom` into the low socket
  (`$0000-$0FFF`) and `synthetic-b.rom` into the high socket
  (`$1000-$1FFF`).
- Replace both devices together; do not mix a replacement half with a stock
  half.

## Machine requirements

- Stock ports and timing: IM 1 at 50 Hz, the normal keyboard/speaker/tape
  ports, and the 1 KB character set copied to RAM at boot.
- Base 3 KB RAM is enough for the ROM and the demos/games.  The in-house games
  need a 16 KB RAM pack (their 1.4-3.7 KB dictionaries do not fit the
  stock 1 KB).
- No other hardware modification is required beyond the ROM device(s).

## SYNTON+ 16 KB banked option

The standard image is 8 KB.  An optional banked 16 KB image maps two 8 KB
banks into `$0000-$1FFF`; a write to port `$1F` selects the bank
(`OUT ($1F),A`, bit 0), and reset leaves bank 0 selected so the
stock-compatible image boots unchanged.  Hardware: a 27C128/28C256 with A13
from a 74HC273/574 latch decoded from the port (the emulator's
`IN A,($1F)` returns `$FE | bank`; a real 74HC273 is write-only, so add a
read-back buffer if you need detection).  Bank 1 carries the monitor, the
floating-point/math and BSAVE/BLOAD code, and the 1 KB font (copied to RAM
at boot), freeing `$1C00-$1FFF` in bank 0 for extra words.  The design is in
`synton-plus.md`.

```
md5 dcb8c041f4496f1fd99abb33dc545aa5  build/synthetic-16k.rom
```

`build/synthetic-16k.rom` boots bank 0, copies the bank-1 font to RAM, and
enters the bank-1 monitor with the `MON` word (`D` dump, `R` return).  Bank 0
ends at `$1F30` (208 bytes free) and carries the extra corpus words;
`build/synthetic.rom` remains the stock-compatible release.  The 16 KB image
also provides `F+`…`F.`, `SQRT`/`SIN`/`COS`/`TAN`, float literals and
`BSAVE`/`BLOAD` (bytes files).

`build/synthetic-16k-dev.rom` is an **unpinned development variant** built
with `tools/build_16k.py --dev`.  It adds monitor `E`/`G`, the stock
`2LITERAL` (`$1108`) compatibility path and the dev editor (insert mode,
stock cursor tiles, caps/graphics/inverse, up/down).  `build/synthetic-dev.rom`
is the corresponding 8 KB dev image (`tools/build_8k_dev.py`); it stores an
RLE-compressed font at `$1D00` to make room.  Neither is a release artifact;
the release md5s above are unaffected.

## Licence and provenance

MIT (`LICENSE`).  The ROM is a functional reimplementation written from the
published behaviour and the M0 address contract; no stock code or disassembly
text is copied.  There is no affiliation with, or endorsement by, the Jupiter
Ace brand owner.  See `docs/synthetic-rom/build-process.md` (clean-room
method) and `docs/synthetic-rom/research/dossier.md` (sources and the
licensing note).
