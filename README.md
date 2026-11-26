# Jupiter Ace Emulator (Python)

From-scratch emulator of the standard Jupiter Ace (Jupiter Cantab, 1982):
Z80A @ 3.25 MHz, 8 KB ROM (Ace Forth), 3 KB internal RAM in a
partially-decoded map with CPU/video-priority mirrors, 32×24 monochrome
display with a RAM-resident (fully redefinable) 128-glyph character set,
40-key rubber keyboard, CPU-driven buzzer, 1500-baud cassette.

House conventions: spec before code, `[C]/[S]/[TBD]` confidence marks in
`docs/jupiter-ace/design-spec.md`, Python (stdlib-only core), macOS/Linux
targets, user-supplied md5-verified ROMs (never shipped in this repo).

Status:
- **Stage 0/1:** z80 core (reused from the TRS-80 Model III project),
  Ace memory controller with mirror/echo/expansion law, headless machine
  with a T-state scheduler, snapshot support, and a ROM-independent test
  suite.
- **Next (S0 exit to close in curation):** keyboard matrix + port tables,
  buzzer port, cassette block format, ROM md5 fingerprints, echo/alias law
  confirmation against ROM listings (TBD ledger in the design spec).

## Layout

```
z80/core.py           Z80 CPU core (bus-agnostic, shared with TRS-80 project)
ace/memory.py         AceBus: partially-decoded map, mirrors, echoes, packs
ace/machine.py        AceMachine: CPU + bus + 50 Hz frame scheduler, snapshots
run_headless.py       Boot a ROM image headless, dump state/screen
tests/                unittest suite (no ROM required)
```

## Running

```
python -m unittest discover -s tests -v          # tests
python run_headless.py <rom.bin> --frames 100 --screen --ram 16
```

The ROM image must be exactly 8192 bytes (the 2×4 KB EPROM pair
concatenated). Sample period software must come from your own legally
obtained tape collection.
