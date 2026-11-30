# SYNTON+ — 16K banked ROM and monitor

The design proposal is retained below; the as-built status follows it
(v1.7, 2026-11-30).

The stock-compatible image is exactly 8 KB and ends at the font
(`$1C00`).  The external corpus identified the words that were missing
(`0>`, `VIS`, `ASCII`, `IN`/`OUT`, `DNEGATE`, `I'`, `RETYPE`, floating
point), and each word needs bytes.  A 16 KB variant solves that without
breaking the stock memory map; all of those words are now implemented.

## Why not a linear 16 KB ROM

`$0000-$1FFF` is ROM, but `$2000-$3FFF` is screen/character RAM and system
variables.  A 16 KB image mapped linearly over `$0000-$3FFF` would collide
with every preserved program.  The variant must be **banked**.

## Banked design

- 8 KB window at `$0000-$1FFF`; a latch selects one of two 8 KB banks.
- Latch: a port on a free address, e.g. `$1F` (`OUT ($1F),A` selects bank
  `A & 1`; the emulator's `IN A,($1F)` returns `$FE | bank` for detection).
  A real 74HC273 is write-only, so a read-back buffer is needed on hardware.
  The keyboard/speaker/tape port `$FE` is untouched.
- Reset clears the latch to bank 0, so the standard image boots unchanged.
- Hardware: 27C128/28C256 (or 28C64 pair) with A13 driven by the latch;
  a 74HC273/574 latch decoded from the port.  This is a small modification
  to a modified Ace, not a stock drop-in.

Image layout (`build/synthetic-16k.rom`):

```
$0000-$1FFF  bank 0: stock-compatible SYNTON image
$2000-$3FFF  bank 1: monitor + font + extra code/data
```

## Font in bank 1

The 1 KB font at `$1C00-$1FFF` is only read by the boot copy-up routine.
In the 16K build, place it in bank 1, switch banks in the copy routine,
copy it to `$2C00-$2FFF`, and switch back.  Bank 0 then gains the whole
`$1C00-$1FFF` window — enough for the missing corpus words and a monitor
entry, without moving the screen or sysvars.

## Monitor

A minimal monitor in bank 1, with its own small keyboard/display routines:

- `D` — hex dump `$3C00-$3C3F` (release + dev)
- `E addr` — edit bytes (dev image)
- `G addr` — call machine code (dev image)
- `R` — return to Forth (bank 0 warm start, release + dev)
- optional: bank-0 dump via a common trampoline, tape load/save

Entry: a `MON` word in bank 0 patches `RST $30` (`$0030`) with
`LD A,1 / OUT ($1F),A`; the next fetch at `$0034` in bank 1 is
`JP $0040` (the monitor entry).  The monitor returns with `OUT ($1F),0` and
`JP` to bank 0's QUERY loop.

The proposal avoided cross-bank calls; the as-built image uses RAM
trampolines for the monitor's bank-0 I/O, the float entry/return path and
the BSAVE/BLOAD tape helpers.

## Work breakdown

1. Emulator: accept a 16 KB image, bank latch on port `$1F`, snapshot the
   bank, add tests (`tests/test_machine_bank.py`).
2. Build: assemble bank 1 separately, concatenate with bank 0, add
   `--bank1`/`--size 16384` support; keep `synthetic.rom` and the `--split`
   8K path unchanged.
3. 16K bank 0: move the font to bank 1, bank-switching copy routine, free
   `$1C00-$1FFF`; add `MON`.
4. Bank 1 monitor: keyboard scan, EMIT, hex I/O, dump (edit/go planned),
   return.
5. Spend the freed 1 KB on the corpus words, then floating point
   (done: `F+`…`F.`, literals, `SQRT`/`SIN`/`COS`/`TAN`).
6. Regression: the full suite, M6 audit, M7 batch, paired
   conformance; update md5/CI/docs.

**Status: complete (v1.7, 2026-11-30).**  The emulator accepts a 16 KB
image, bank selection works, the font lives in bank 1, and the bank-1
monitor runs:

- bank-0 entry: the 16 KB build patches `RST $30` (`$0030`) with
  `LD A,1 / OUT ($1F),A`; the next fetch continues at `$0034` in bank 1
  (`JP MON`).  (Bank switching takes effect immediately, so the jump itself
  must be in bank 1.)
- the monitor copies two RAM trampolines to `$2710`/`$2720` (screen pad,
  visible in both banks) and calls bank-0 `CLS`/`EMIT`/`KEYSCAN` through
  them; `R` returns to the bank-0 Forth prompt with `SP=RAMTOP`.
- implemented commands: `D` dump `$3C00-$3C3F` in hex, `R` return to Forth.
  Keyboard interrupts are disabled in the monitor and re-enabled on return;
  the key is released before returning so it does not echo.  The development
  image adds `E addr` (hex edit) and `G addr` (call a machine-code routine
  that RETs); the release image keeps only `D`/`R`.
- the 1 KB font is in bank 1 at `$1C00`; the bank-0 boot copies a trampoline
  to the screen pad, switches banks, copies the font to `$2C00`, and switches
  back.  Bank 0 therefore uses `$1C00-$1FFF` for code/dictionary.
- bank 0 now carries `MON` (`P_MON` jumps to the patched `RST $30`), plus the
  corpus words `0>`, `VIS`, `ASCII` (no-op), `IN`, `OUT`, `DNEGATE`, `I'`
  and `RETYPE` (no-op), with stock code fields mapped to their helpers in
  `fixups16.asm`.
- bank 0 no longer carries `BSAVE`/`BLOAD`: their bodies moved to bank 1
  (`src/tape16.asm`, `$1500`), freeing about 250 bytes.  Bank 0 now ends at
  `$1F30` (208 bytes free) after `SQRT`, `SIN`, `COS` and `TAN` were added
  to the dictionary (94 words total); their code is in bank 1.
- bank-1 layout: monitor `$0040-$012D`, float/math `$0800-$1471`, tape
  `$1500-$16C9`, font `$1C00-$1FFF`.  The dev monitor ends at `$0237`.
- the 16 KB corpus audit: **128/169 loads** (the 41 failures are tape-side),
  **1 unknown header** (`$1108` `2LITERAL`) and **126 unknown cells**
  (down from 180 on 8 KB and 145 before the does-stub/float passes).  The
  remaining cells are internal-code addresses and inline data, not words.

### Development image

`build/synthetic-16k.rom` is the pinned release image and stays byte-identical
(`0110acd2…`).  A separate development image is built on demand:

```
python3 tools/build_16k.py --dev   # build/synthetic-16k-dev.rom (unpinned)
```

It uses `src/rom16dev.asm` + `src/monitor_dev.asm` and adds, without touching
the release:

- monitor `E addr` (hex edit, `ENTER` ends) and `G addr` (call a machine-code
  routine; it must `RET` to the monitor);
- `[` and `]` in the dev dictionary;
- a compatibility path for the stock `COMPILER` code value `$1108`: the one
  known corpus case, the manual's `2LITERAL`, is retargeted by
  `src/fixups16dev.asm` to `C_2LITERAL`, which compiles two inline literals.
  This is a targeted shim, not a full `COMPILER ... RUNS>` implementation;
  `tests/test_synton16_dev.py` loads a synthetic `2LITERAL` dictionary and
  checks `[ 10 20 ] 2LITERAL`.

The dev-image corpus audit is still 128/169 loads with **0 unknown headers**;
the 41 tape-side failures are unchanged.

The dev images also carry the editor work:

- `build/synthetic-dev.rom` is the **8 KB dev** image (`tools/build_8k_dev.py`);
  `build/synthetic-16k-dev.rom` is the 16 KB dev image.  Both release images
  keep the old editor and their pinned md5s.
- insert mode shifts the logical line right at the cursor; DEL shifts left.
- the cursor is the stock tile (`$97`, `$C3` caps, `$C7` graphics) with the
  hidden character saved/restored, not an inverse of the text.
- CAPS (`SHIFT`+2), GRAPHICS (`SHIFT`+9) and INVERSE (`SHIFT`+4) toggle
  `STATIN`; graphics masks with `$9F`, inverse sets bit 7.
- UP (`SHIFT`+6) and DOWN (`SHIFT`+7) move to the start/end of the current
  logical line.  Multi-line input is still not supported.
- the 8 KB dev image frees the editor's space by storing an RLE-compressed
  font at `$1D00` (`tools/make_font_rle.py`); the boot decompressor writes
  the same 1 KB to `$2C00`.  `tests/test_editor_dev.py` checks both images.

Build and test:

```
python3 tools/build_16k.py         # build/synthetic-16k.rom (16 KB, pinned)
python3 tools/build_16k.py --dev   # development image (monitor E/G, 2LITERAL)
python3 -m unittest tests.test_monitor16 tests.test_float16
python3 -m unittest tests.test_synton16_dev
```

Also implemented: **`BSAVE`/`BLOAD`** for bytes files (header type `$20`),
**TZX conversion** (`ace.tape.tzx_to_pulses`), and a multi-header
does-stub scan in `FIX_DICT` (16K only) so dictionaries ending in a
`DOES>` word relocate.

## Floating point

The 16 KB image implements the stock four-byte format **and stock stack
byte order**:

```
[M2] [M1] [M0] [exponent+sign]      (low address to high; exponent on top)
value = 0.d1..d6 x 10^(exponent&$7F-$40); zero is four zero bytes
```

- words: `F+`, `F-`, `F*`, `F/`, `FNEGATE`, `INT`, `UFLOAT` and `F.`
  (fixed/scientific printing, matching the stock thresholds `-3 <= k <= 9`),
  plus `SQRT`, `SIN`, `COS` and `TAN`.
- `SQRT` is Newton's iteration (12 steps, y0 = 1.0); `SIN`/`COS` are
  six-term Horner series in `x*x` (accurate to six digits for `|x| <= ~1.5`);
  `TAN = SIN/COS`.  There is no range reduction, so very large arguments are
  not meaningful.
- literals: `1.5`, `.001`, `-2.5`, `1.5E3`, `1.5E-3`; in compile mode the
  literal is emitted as an inline two-cell float (`F-LIT`).
- the package lives in bank 1 at `$0800`; bank-0 wrappers copy a five-byte
  trampoline over the token pad and jump through it.  Every float word
  returns through a fixed bank-1 stub at `$02FD` (`XOR A / OUT ($1F),A`)
  that falls straight into `NEXT` at `$0300` in bank 0.
- while bank 1 is visible, a minimal interrupt vector at `$0038`
  (`EI / RETI`) absorbs the 50 Hz interrupt; the real handler is not
  reachable from bank 1.
- divide by zero switches to bank 0 through the monitor's call trampoline
  and raises `ERROR 10`.
- stock-compiled float literals are an inline `$1064` ("stack two words")
  cell followed by the four float bytes.  `LOAD` relocates `$1064` to our
  `F-LIT` helper (`H_FLIT16`) and steps over the two data cells without
  rewriting them, so stock programs that carry floats run on SYNTON+.
- `BSAVE`/`BLOAD` (`src/tape16.asm`) call bank-0 tape helpers through a RAM
  call bridge at `$2780` (the control-stack area, empty while a word runs)
  and jump to `tape_err` through a bridge at `$2790`.  The marker byte and
  its payload are written by one bank-0 helper (`TAPE_MARK_PAYLOAD`) so the
  inter-byte gap stays stock-sized and tapes still decode.
- the float literal parser and the whole float package are bank-1 code, so
  bank 0 still fits in 8 KB.

The 8 KB image remains the stock-compatible release (md5
`9dc0b0fb…`); `synthetic-16k.rom` is the SYNTON+ image (md5
`0110acd2…`).  The full suite is **236 tests OK** (1 skipped);
`tests/test_monitor16.py` covers the monitor, `MON`, `0>` and `BLOAD`, and
`tests/test_float16.py` covers the literals, arithmetic, printing,
`SQRT`/`SIN`/`COS`/`TAN` and the divide-by-zero error.
