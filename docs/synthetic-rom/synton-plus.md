# SYNTON+ — 16K banked ROM and monitor (proposed)

The stock-compatible image is exactly 8 KB and now ends at the font
(`$1C00`).  The external corpus shows what is missing (`0>`, `VIS`,
`ASCII`, `IN`/`OUT`, `DNEGATE`, `I'`, `RETYPE`, floating point), and each
word needs bytes.  A 16 KB variant solves that without breaking the stock
memory map.

## Why not a linear 16 KB ROM

`$0000-$1FFF` is ROM, but `$2000-$3FFF` is screen/character RAM and system
variables.  A 16 KB image mapped linearly over `$0000-$3FFF` would collide
with every preserved program.  The variant must be **banked**.

## Banked design

- 8 KB window at `$0000-$1FFF`; a latch selects one of two 8 KB banks.
- Latch: a write-only port on a free address, e.g. `$1F`
  (`OUT ($1F),A` selects bank `A & 1`; `IN A,($1F)` reads it back for
  detection).  The keyboard/speaker/tape port `$FE` is untouched.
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

- `D addr` — hex/ASCII dump
- `E addr` — edit bytes
- `G addr` — call
- `R` — return to Forth (bank 0 warm start)
- optional: bank-0 dump via a common trampoline, tape load/save

Entry: a `MON` word in bank 0 (a few bytes: `OUT ($1F),1`; `JP $0000`,
where bank 1 has its entry jump), or a held key during boot.  The monitor
returns with `OUT ($1F),0` and `JP` to bank 0's QUERY loop.

Cross-bank calls are deliberately excluded from the first version; the
monitor duplicates its I/O.  A common trampoline at the same address in
both banks can be added later for cross-bank helpers.

## Work breakdown

1. Emulator: accept a 16 KB image, bank latch on port `$1F`, snapshot the
   bank, add tests (`tests/test_machine_bank.py`).
2. Build: assemble bank 1 separately, concatenate with bank 0, add
   `--bank1`/`--size 16384` support; keep `synthetic.rom` and the `--split`
   8K path unchanged.
3. 16K bank 0: move the font to bank 1, bank-switching copy routine, free
   `$1C00-$1FFF`; add `MON`.
4. Bank 1 monitor: keyboard scan, EMIT, hex I/O, dump/edit/go/return.
5. Spend the freed 1 KB on the corpus words, then floating point if time.
6. Regression: 198 tests, M6 audit, M7 batch, paired conformance; update
   md5/CI/docs.

**Status: proposed.**  The 8 KB image remains the stock-compatible release;
`synthetic-16k.rom` would be the development/SYNTON+ image.
