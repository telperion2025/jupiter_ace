# SYNTON — hardware and release notes

How to build, verify and burn the clean-room replacement ROM.  The source is
original work released under the MIT licence (`LICENSE`); the standard Ace ROM
is not included and is only used as a behavioural oracle.

## Images

| File | Size | Address range | Use |
| --- | --- | --- | --- |
| `build/synthetic.rom` | 8192 | `$0000-$1FFF` | emulators, single 8 KB device |
| `build/synthetic-a.rom` | 4096 | `$0000-$0FFF` | low half, stock two-socket layout |
| `build/synthetic-b.rom` | 4096 | `$1000-$1FFF` | high half, stock two-socket layout |

All three are raw binary: no header, no padding record, little-endian Z80 code.
The two halves are the low and high halves of the 8 KB image in that order.

Release fingerprint:

```
md5 92e9545d2d70537bac3825d6b18693bd  build/synthetic.rom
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
- Base 3 KB RAM is enough for the ROM and the demos/games.  Gorillas needs a
  16 KB RAM pack (a 32 KB dictionary does not fit the stock 1 KB).
- No other hardware modification is required beyond the ROM device(s).

## Licence and provenance

MIT (`LICENSE`).  The ROM is a functional reimplementation written from the
published behaviour and the M0 address contract; no stock code or disassembly
text is copied.  There is no affiliation with, or endorsement by, the Jupiter
Ace brand owner.  See `docs/synthetic-rom/build-process.md` (clean-room
method) and `docs/synthetic-rom/research/dossier.md` (sources and the
licensing note).
