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
- **Stage 0/1 complete:** z80 core (reused from the TRS-80 Model III
  project, with the `LD (nn),HL` 16-bit store bug fixed), Ace memory
  controller with the golden mirror/echo law, 50 Hz IM1 interrupt
  scheduler, **keyboard matrix** (40 keys, empirically recovered from the
  real ROM's scan routine), headless machine, snapshot support, and a
  ROM-independent test suite.
- **Verified against the real ROM:** boots to the Ace sign-on (cleared
  screen, © glyph, cursor at row 23) and idles with a healthy stack
  (PC=0x059D, SP=0x3FFE) within 120 frames. Keyboard input echoes
  correctly through the kernel's debounce scanner.
- **Stage 2 (logic complete):** video renderer (`ace/video.py`: 256x192
  8bpp frames straight from the screen store + RAM glyphs, inverse video)
  and the frontend (`ace/frontend.py`, lazy pygame): host-key map onto the
  matrix incl. the SYMBOL-shift layer recovered from the ROM, injectable
  display backend so everything is testable headless. Verified against the
  real ROM: types on the Forth prompt and the kernel answers `ok`.
  (The actual pygame window needs a machine with pygame installed.)
- **Next:** visual pass on real hardware-in-front, then S4 cassette (OUT
  0x8FE/0xFE tones) and S5 buzzer (OUT 0xFE law TBD from ROM listings).

## Layout

```
z80/core.py           Z80 CPU core (bus-agnostic, shared with TRS-80 project)
ace/memory.py         AceBus: partially-decoded map, mirrors, echoes, packs,
                      keyboard matrix + port law
ace/machine.py        AceMachine: CPU + bus + 50 Hz frame scheduler w/
                      interrupt pulse, snapshots
run_headless.py       Boot a ROM image headless, dump state/screen
ace/video.py          32x24 -> 256x192 pixel renderer (inverse video)
ace/frontend.py       pygame frontend (lazy import; testable loop)
tests/                unittest suite (no ROM required)
docs/jupiter-ace/     design spec with TBD ledger
resources/            curated source archive
```

## Running

```
python -m unittest discover -s tests -v          # tests
python run_headless.py <rom.bin> --frames 120 --screen
python -m ace.frontend <rom.bin> --scale 2     # window (needs pygame)
```

The ROM image must be exactly 8192 bytes (the 2×4 KB EPROM pair
concatenated) and match md5 `db6efdfd82cebdfbb493d85b1a5efc3c` (the
standard ROM set). Sample period software must come from your own legally
obtained tape collection.
