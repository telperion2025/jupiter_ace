# Jupiter Ace Emulator — Design Specification

**Project:** Jupiter Ace emulator (standard machine, Jupiter Cantab, 1982)
**Status:** Draft spec, before any code (house doctrine: spec before code)
**Confidence marks:** [C] confirmed from multiple sources, [S] single-source/strong inference, [TBD] to settle before or during implementation
**Language doctrine:** Python first (per pre-1990 campaign); the existing TRS-80 `z80/core.py` is the intended CPU core. Go is the documented fallback if speed demands it. macOS and Linux are the targets.
**Sources:** Wikipedia (Jupiter Ace), jupiteraceemulator.com system-architecture page, Paul Robson's Jupiter Ace FAQ, plus general Jupiter Cantab documentation. Source collection to be curated in-repo before Stage 0 (per TRS-80 house pattern).

---

## 1. Machine identity and scope

The Jupiter Ace (Jupiter Cantab, released 22 September 1982) is a Z80A-based British home computer designed by Richard Altwasser and Steven Vickers (ex-Sinclair ZX81/Spectrum team). Its distinguishing features versus its contemporaries:

- Boots directly into **Ace Forth** (a FORTH dialect serving as OS, CLI and language) rather than BASIC. [C]
- **No ULA**: video is built from Z80, SRAM and discrete TTL logic. [C] (Good news for emulation: no Ferranti-custom-chip timing puzzles, but the CPU/video RAM arbitration still matters, see §3.)
- **Ram-resident font**: the character generator is 1 KB of SRAM, so all 128 glyphs are user-redefinable at runtime. [C]
- Monochrome 32×24 text display, 64×48 "chunky" plotting graphics, 40-key rubber keyboard, single CPU-driven speaker, 1500-baud cassette storage. [C]

**Scope:** emulate a *standard* Ace — the stock 1982 machine with 8 KB ROM, 3 KB internal RAM (1 KB user RAM, 2 KB video RAM), keyboard, buzzer, cassette interface and TV video output, plus the common documented expansion states (16K and later RAM packs from 0x4000 up). Not in scope for v1: the unreleased colour board, ZX81 RAM-pack adapters, rare peripherals.

**Acceptance targets (house pattern):**
1. Boot the real ROM to the Ace Forth `ok` prompt; type Forth words at the keyboard.
2. Redefine a character via Forth and see the glyph change on screen (proves char-RAM model).
3. Save a Forth dictionary block to tape and load it back (proves cassette codec).
4. Run a commercially-released Ace game or utility from a preserved tape image. **ACHIEVED 2026-11:** Bouncing Bill
(Daniel Leonard, 1983; preserved .TAP in resources/) loads through the emulated EAR line and runs:
boot, type LOAD BOUNCING (SHIFT for uppercase, case-sensitive compare), play the .TAP back via
bus.set_tape_input(tape.tap_to_pulses(...)), the kernel answers Dict: BOUNCING OK; FORGET D,
rewind, LOAD BILL; the game shows LEVEL 1 on screen. All .tap files in resources/ (Bouncing Bill,
Fire One, ClaustroPhobia, Road Toad, Shell Shock, Death Ride, Drunk Driver, wrd, AceDemoTape)
parse with valid checksums.

---

## 2. CPU

- **Zilog Z80A at 3.25 MHz** [C] — the Ace places no exotic demands on the core.
- **Reuse the TRS-80 Stage 0 core** (`z80/core.py`): table-driven, base/CB/ED/DD/FD decode, virtual HL, DDCB/FDCB semantics, undocumented flags and half-registers, two-stage EI delay, IM0/1/2 + NMI. The shared core is ZEXDOC/ZEXALL clean (TRS-80 commit `a710dfb`); the Ace re-bases on it verbatim and adapts only the `Bus` docstring. [C]
- Timing unit: T-states at 3.25 MHz, one scanline burst (§6) per scheduler tick. The core is fully ZEXDOC/ZEXALL clean, including M1-accurate R, WZ/MEMPTR-backed `BIT (HL)` X/Y, and the INI/OUTI flags; only per-M-cycle bus alignment (video wait states) remains deferred. [C]

**TBDs (CPU/scheduler):**
- [TBD] Cycle-exactness target: is scanline-granular scheduling sufficient, or does any Ace software depend on sub-scanline write timing into the video mirrors? Default: scanline granularity, tightened only if a test program proves it wrong.
- ~~Whether the stock machine raises CPU interrupts at all~~ **RESOLVED [C]:** the video logic drives one maskable interrupt per 50 Hz frame. The ROM sets IM 1 during cold start (opcode `ED 56` at 0x008E); vector 0x0038 → `JP 0x013A` (frame counter, ~800 T DJNZ delay, keyboard scan). The kernel's stack discipline *requires* the interrupt: without it, cold start leaks the stack and crashes. Golden reference: xAce (SIGALRM at 50 Hz, `push PC; PC=0x38`). Implemented as one INT pulse per `AceMachine.run_frame`.

**Core fix (2026-11):** `LD (nn),HL` (0x22, and DD/FD variants) wrote the full 16-bit register through one 8-bit bus call, silently dropping the high byte. This is what broke cold-start: the boot's `LD (0x3C18),HL` (SP save) lost its high byte, and the wrap-up's `LD SP,(0x3C18)` at 0x009B loaded SP=0x0000. Fixed as two byte writes, little-endian.

---

## 3. Memory map

The headline "3 KB RAM" hides a partially-decoded 16 KB space with mirrors. The map that matters: [C]

| Range | Contents |
| --- | --- |
| 0x0000–0x1FFF | 8 KB ROM: Ace Forth kernel, editor, built-in dictionary (~5 KB of words), floating-point library, character definitions, tape access, decompiler |
| 0x2000–0x23FF | **Screen RAM (CPU-priority mirror)**, 1 KB; visible screen map is 32×24 = 768 bytes, remainder is system workspace |
| 0x2400–0x27FF | Screen RAM (video-priority mirror): same underlying bytes; CPU accesses here are held in WAIT until the beam leaves the display part of the line (0–128 T); lower mirror never waits but shows momentary pixel noise instead |
| 0x2800–0x2BFF | **Character generator RAM**, 1 KB: 128 glyphs × 8 bytes, all redefinable |
| 0x2C00–0x2FFF | Character RAM mirror with CPU/video priority semantics as above |
| 0x3000–0x3BBF | User-RAM echo windows of the partial decoder [C — law below] |
| 0x3C00–0x3FFF | **User RAM**, 1 KB echoed 4× across the partially decoded region; the canonical view. Layout: system variables, user dictionary, 12-byte safety gap, ascending data stack and descending return stack |
| 0x4000–0xFFFF | Expansion: 16 K and later 32/48 K RAM packs; without a pack, open bus (reads 0xFF, writes discarded). xAce instead models flat RAM everywhere; the real standard machine boots fine either way because the stack never climbs above 0x4000. [S] |

Emulator model: a single backing store per physical RAM (user RAM 1 KB, screen 1 KB, char 1 KB, expansion per pack size) with decode/alias logic in the memory controller, mirroring the partial-decoding behaviour precisely:
- Reads/writes to any echo range alias to the physical store.
- Screen and char accesses through the *lower* mirror set a "CPU-priority" cycle flag (video sees stale/interleaved data → optional snow emulation); the *upper* mirror set a "video-priority" cycle flag (CPU held in WAIT while the beam is in the display window; law below). [C]

**Echo law [C], golden source xAce `store()` macro plus real-ROM boot verification:** within 0x2000–0x3FFF, writes to a 1 KB window also land in its mirror pair (0x2000↔0x2400 screen, 0x2800↔0x2C00 char), and writes anywhere in 0x3000–0x3FFF land in all four 1 KB user-RAM windows (0x3000/0x3400/0x3800/0x3C00 at `addr & 0x3FF`). Reads are flat from the store in our model — equivalent to xAce's flat-memory reads because every write updates all aliases, and verified to boot the real ROM to stable idle. The RAM-top wrap routine at 0x0070–0x009B (descending overlapping `LDDR` chunks) exercises exactly this law and settles SP=0x4000 in system variable 0x3C18.

**TBDs (memory):**
- ~~Stall penalty model for video-priority access~~ **RESOLVED [C] 2026-12 (ledger #2), from the gate-level schematic, no hardware needed:** neither "a few T-states" nor a fixed wait state. `/WAIT = OR(/vram.mreq, NAND(A10, /blank))` (Z19C, Z26A): any CPU access to 0x2000–0x2FFF with A10 set (screen 0x2400, char 0x2C00) holds the Z80 in WAIT for as long as `/blank` (VIDEN) is high, i.e. while the beam is in the display window: the first 128 T (256 dots) of each of the first 192 lines. The penalty therefore depends on beam position: 0 in the border and blanking, up to 128 T at the left edge of a display line (mean over a random beam phase 24.4 T, worst case 128 T). The ETI 1984 colour-board article states the same in prose: in the higher range "processor accesses are confined to the blanking periods". Exact count: the Z80 samples /WAIT on the falling edge of T2 and each Tw, so for T1 starting at dot x of a display line the wait is ceil((256 − x − 3)/2) T. Implemented as `ace.machine.video_wait_states()`, on by default (`AceMachine(video_wait=False)` turns it off); tests in `tests/test_machine_stall.py`. With it on, the stock ROM passes the Stage 5 BEEP/SAVE/LOAD acceptance and the diagnostics tape end-to-end. SYNTON originally kept its `TAPE_*` variables at $2710–$274x (video-priority mirror) and touched them on every pulse, which would add 0–128 T of WAIT per pulse on a real Ace and broke its SAVE/LOAD under this model; they are now addressed through the CPU-priority alias $2310–$234x (same bytes, never waits). [S] residual: the sub-T phase between CLK (CNT0 via Q2) and the counter, and the 2n2 (C8) on /WAIT, are not modelled (±1 T); and the CPU core has no per-cycle bus timing, so accesses are placed in an instruction's last memory cycles (exact for operand/data accesses, approximate for code run from the mirror).
- [TBD] Snow/noise emulation depth: visible noise on CPU-priority collisions is a real-hardware artefact; make it a config option (snow on/off) rather than mandatory.

---

## 4. Video subsystem

- **Character-based, 32 columns × 24 rows**, monochrome, 8×8 glyphs: 256×192 pixels nominal through tile redefinition; the FORTH `PLOT`/`UNPLOT` words operate on a 64×48 chunky grid mapped into redefined tiles. [C]
- **Data path (colour-board reconstruction + reviews):** address counters drive screen RAM → each screen byte (7 bits select 1 of 128 glyphs, scanlines supply 3 more address bits) fetches one dot-row from character RAM → 8-bit shift register serialises the row into raw video → sync/blanking added by TTL. [C]
- **No ULA, no contention with the main buses for most accesses** — video fetches run off its own RAM banks in parallel with the CPU, which is why the Ace avoids the ZX81's display-slowdown problem. Only the mirror-priority behaviour of §3 applies. [C]
- Emulation model: render the visible screen per frame from screen RAM + char RAM. No per-scanline fetch calculations needed unless snow/stall emulation (§3 TBDs) is enabled. Frame structure now [C] (see ledger #9): 208 T (416 dots) per line, 312 lines = 64896 T per frame (50.08 Hz), display on the first 128 T of the first 192 lines, INT/VSYNC on lines 248–255 (constants in `ace/machine.py`); per-line border/snow behaviour remains Stage 7.

**Boot sign-on [C, verified in-emulator]:** cleared screen, glyph 127 loaded from the ROM's last 8 bytes (0x1FF4–0x1FFB, the © bitmap) by a descending `LDDR` at 0x0077, and a cursor cell (char 0x97, inverse) at row 23; kernel idles in the 0x059B/0x059D warm loop with SP=0x3FFE.

**TBDs (video):**
- [TBD] Exact blanking/sync line counts and border behaviour — cosmetic only.

---

## 5. Keyboard

- **40-key rubber keyboard** with auto-repeat; QWERTY-ish with a symbols-shift and an extra key for extended character access; character set based on ASCII-1967 with Spectrum-style extensions (↑, £, ©). [C]

**Resolved [C, empirically]:** the ROM reads the matrix via `IN r,(C)` with port low byte `0xFE`; the port high byte selects one of 8 half-rows (0xFE=0 … 0x7F=7); bits 0–4 carry the five keys, pressed = LOW; idle half-rows read 0xFF. Decode in ROM 0x0336–0x0375 (scanner) and 0x0310–0x0335 (debounce state machine, system var word 0x3C26); lookup tables at 0x0376 (plain), 0x0386 (shift), 0x039E (symbol).

Discovered matrix (verified by holding each of the 40 positions and reading what the kernel echoes; row = half-row address, bits 0–4):

```
0xFE: SHIFT  SYMBOL  Z  X  C
0xFD: A  S  D  F  G
0xFB: Q  W  E  R  T
0xF7: 1  2  3  4  5
0xEF: 0  9  8  7  6
0xDF: P  O  I  U  Y
0xBF: ENTER  L  K  J  H
0x7F: SPACE  M  N  B  V
```

Row 0xFE bit 0 is SHIFT (m→M), bit 1 is SYMBOL SHIFT (m→`.`); with both held, symbol wins.

Symbol-shift layer [C, empirically recovered, held SYMBOL + key and read the echo]: V→/ H→^ Y→[ 6→& 5→% T→> G→} C→? B→* J→- U→] 7→' 4→$ R→< F→{ X→\` N→, K→+ I→© 8→( 3→# D→\ Z→: M→. L→= O→; 9→) 2→@ S→| ; SYM+E and SYM+W are unassigned (letter passes through). Host map in `ace/frontend.py SYMBOL_KEYS`. The scanner is interrupt-driven: each 50 Hz interrupt calls the debounce/scan chain (0x0038 → 0x013A → 0x0310 → 0x0336), so a key needs several frames of hold before it echoes. Implemented in `AceBus.port_in` / `key_down` / `key_up` / `KEY_MATRIX`.

---

## 6. Sound

- **Single internal speaker, CPU-driven** — no dedicated sound chip; the FORTH `BEEP` word exercises pitch/duration directly. [C]
- Emulation model [C, ROM listing $0BAF-$0BC1]: the diaphragm is pushed OUT by any OUT with low byte 0xFE and IN by any IN from that block (BEEP alternates `IN A,($FE)` / `OUT ($FE),A`, data value irrelevant — the ROM writes register D; the interrupt keyboard scan's INs also tickle it, so the machine's faint 50 Hz buzz is authentic). `m n BEEP` → period 8·m µs, duration n ms; BREAK (SPACE, bit 0 of the $7FFE read) aborts with Error 3. Implemented as a level (`bus.speaker_level`) plus a `speaker_sink(bus)` fired on every 0xFE access; host audio synth is a frontend concern (low fidelity by design).

---

## 7. Cassette

- **Tape law fully cracked [C]** (measured from the ROM's write routine at $1820 and verified by decoding a ROM-driven SAVE): each block = pilot + 2 sync pulses + `[marker byte C][data][XOR checksum]` + tail(917T) + gap mark(1083T). Pilot = ~2011T pulses, 8192 for a header block (C=$00), 1024 for a data block (C=$FF); sync = 601T then 791T. Each bit MSB-first is TWO pulses (low half then high half): 0-bit ≈ 801T each, 1-bit ≈ 1591T each. Checksum = XOR of the data bytes only (marker and checksum excluded). Header body = 25-byte header (type, 10-char name, len LE, start LE, 5 system words: current-word/CURRENT/CONTEXT/VOCLNK/STKBOT). Decoder needs tight ±12% bit bands and an unconditional 2-pulse sync skip (the 791T sync sits inside a naive 0-bit band). Implemented in `ace/tape.py`; ROM-driven acceptance (`VARIABLE MINE` → `SAVE TEST`) decodes name TEST, len 13, start 15441, data `4d494ec50900493c04f00f0000`.
- Two file types: compiled Forth dictionary images and raw memory dumps. [C]
- Emulation: audio-level codec (WAV in/out, house style) rather than snapshot-only, plus a "fastload" path that detects the pilot tone and injects bytes at host speed as an accelerator toggle. The .TAP container IS supported [C, empirical from the preserved collection]: block = LE16 length + [data][XOR checksum], the checksum covering all data bytes; the on-tape marker byte is folded away (a header block's data starts with the file type itself, data blocks carry none) and is re-inflated from block parity (even = header $00, odd = data $FF); tap_to_pulses re-adds the 8192/1024-pulse pilots. TZX is parsed in `ace/tape.py` (`tzx_to_pulses`, standard/turbo data, tones, pulse sequences and metadata blocks) [implemented 2026-11-30]; .tap remains the primary form. Audio fidelity remains the primary interface and snapshot files (`ace` state files) are handled separately (§9).
- **LOAD / EAR law [C, ROM listing $1915-$192C]:** the tape-input signal is **bit 5** of the 0xFE-block port read (the edge loop does `RRA` before `XOR C / AND $10`, so it watches bit 4 of the rotated byte = bit 5 of the bus read; the kernel's key decoder masks with AND $1F so keys are unaffected); bit 0 (carry out of the RRA) = SPACE = BREAK during load. The loader searches for ≥256 consecutive "long" pulses, then a short sync, then reads each bit as two edge-measured half-pulses (thresholds via a B-register counter, ~59 T per count). Playback model: `bus.set_tape_input(pulses)` queues (duration_T, level) pulses consumed by `bus.tick(dt)` from the machine scheduler. Full SAVE→tape→LOAD round trip passes through the ROM's own routines (`acceptance_stage5.py`).

---

## 8. ROM and legal

- 8 KB ROM, 2×4 KB EPROMs. Contents: Ace Forth, built-in dictionary, FP library, character definitions, tape access, decompiler. [C]
- **User-supplied ROM policy** (universal house doctrine, same as TRS-80/QL): never ship ROMs. Config points at a user-supplied dump, verified by md5 against the canonical fingerprint: **`db6efdfd82cebdfbb493d85b1a5efc3c`** [C] (standard ROM set; a Reconstruction from Geoff Wearmouth's listing is available via monsonite/Jupiter-ACE `aceROM_1.hex`). `run_headless.py` carries the fingerprint. **Amended 2026-12-12:** the standard image is now kept at `resources/ROM/ace.rom` for historical accuracy, under `resources/NOTICE.md` (rights holders can ask for removal); the emulator does not need it, since SYNTON is built from `src/`.
- Software for acceptance testing: commercial/preserved Ace tapes exist on the usual archive sites; any legally-grey material stays out of the repo.

---

## 9. Architecture and frontend (house pattern)

- **Core, stdlib-only Python** — no emulation-relevant imports; the machine (CPU, memory controller, video model, ports) runs headless and deterministic with an injected clock/event stream. Same separation as the TRS-80 core so both machines can share the z80 core untouched.
- **Frontend:** pygame window, scanline scheduler, emulated keyboard → host keyboard, host audio via a small ring buffer, cassette via WAV files. A **headless conformance mode** (fixed T-state scripts, golden logs) for regression tests.
- **Snapshot format:** versioned JSON/binary state of all registers, RAM banks and scheduler counters.
- Performance: pure Python at 3.25 MHz Z80 is expected to land near tractable; PyPy documented as supported runtime; Numba/Cython on the hot loop, then Go (Ebitengine) per the campaign doctrine, only if profiling proves the need.

---

## 10. Staging plan

| Stage | Deliverable | Exit test |
| --- | --- | --- |
| S0 | curation: source list, port tables, ROM fingerprints, tape-format notes; project skeleton importing the existing z80 core | this spec + a `resources/jupiter-ace.md` curated source list, no TBDs blocking a memory map |
| S1 | memory controller with alias/echo law, ROM load, 50 Hz interrupt, headless run | ROM boots headless and reaches a stable loop / prompt state, verified against golden disassembly trace — **PASSED 2026-11: 120 frames → PC=0x059D idle, SP=0x3FFE, sign-on row drawn** |
| S2 | video render + pygame frontend + keyboard matrix | type at the Ace Forth `ok` prompt, echo visible on screen — **headless logic complete 2026-11: `ace/video.py` + `ace/frontend.py`; real-ROM test typed a word and the kernel returned `ok`; pygame window pass pending a machine with pygame |
| S3 | char-RAM redefinition + PLOT/UNPLOT paths | redefine glyph from Forth; draw chunky graphics — **PASSED 2026-11: `probes/stage3_chars.py` (10/10) redefines `Z` via `C!`, checks the `$2800/$2C00` mirror, renders normal and inverse, and verifies PLOT set/unset/quadrants/corners; screenshot `screenshots/stage3-char-ram-plot.svg`** |
| S4 | cassette codec (WAV in/out) + tape words working | save/load round-trip survives emulator restart — **PASSED 2026-11 (logic): ROM-driven `SAVE TEST` captured via `audio_sink`, decoded to header (type 0, name TEST, len 13, start 15441) + dictionary bytes; encode/decode and WAV round-trips pass; the fifth Z80 core bug (DD/FD `LD r,(IY+d)` writing IYL instead of the real L) was the culprit behind zeroed tape bytes** |
| S5 | speaker channel + BEEP | audible/pattern-correct beep — **PASSED 2026-11 (logic): `100 100 BEEP` toggles the speaker at a measured 1302 T half-period = 401 µs, the ROM's 8·m law exactly; the keyboard-scan buzz is modelled too; full SAVE→tape→LOAD round trip passes (`acceptance_stage5.py`)** |
| S6 | expansion RAM packs (16K/32K/48K), mirror-priority timing refinements | a larger period program runs — **PASSED 2026-11 (packs): `probes/stage6_packs.py` (14/14) checks the 0/16/32/48K decode, RAMTOP/SP, Forth access to expansion RAM, `ALLOT` growing HERE past $4000, and the 2.9 KB Gorillas dictionary loading/starting on 16K; the mirror-priority wait is modelled from the schematic (ledger #2, resolved 2026-12; on by default)** |
| S7 | conformance/polish: snow and stall options, snapshot format, PyPy throughput pass | all four acceptance targets pass |

---

## 11. Consolidated TBD ledger

1. ~~User-RAM echo/alias law of the partial decoder~~ **RESOLVED [C]:** four 1 KB echo windows in 0x3000–0x3FFF, writes fan out to all four, docstring law in `ace/memory.py`; golden source xAce `store()`; verified by the real ROM's RAM-top routine (0x0070–0x009B).
2. ~~Exact stall penalty model for video-priority mirrors~~ **RESOLVED [C] 2026-12:** beam-position-dependent WAIT, 0–128 T, released when the beam leaves the 128 T display part of a line; see §3 "TBDs (memory)" for the gate equation and residual ±1 T. Sources: Ace schematic (Bodo Wenzel redraw, annotated by nocash, on jupiter-ace.co.uk "Jupiter ACE 3K issue 1 & 2 schematics") and the ETI colour-board article (jupiter-ace.co.uk "Hardware Colour Board Project", ETI 1984). Cross-check: EightyOne 1.41 (`Source/Ace/ace.cpp`) does not model it at all (`ace_contend` returns its input unchanged, and it uses a 207 T line inherited from its ZX81 core), so established emulators give no competing value. A hardware run would only refine the ±1 T phase.
3. ~~Keyboard matrix layout and port addresses~~ **RESOLVED [C]:** see §5; matrix + law implemented in `ace/memory.py`, tests in `tests/test_keyboard.py`.
4. ~~BEEP/buzzer port and bit assignment~~ **RESOLVED [C]:** see §6 — IN A,($FE) pushes the diaphragm in, OUT ($FE),A pushes it out (ROM listing $0BAF); and the EAR/tape-input signal is bit 5 of the port read (§7, ROM listing $1915 — the RRA before the edge test was the trap; bit 4 of the raw read is the V key, not the tape).
5. ~~Exact cassette ledger/block sequence~~ **RESOLVED [C]:** see §7 — pilot 2011T (8192 header / 1024 data pulses), sync 601/791T, bits 801/1591T two pulses each MSB-first, tail 917T, mark 1083T, checksum = XOR of data bytes only; verified by decoding a ROM-driven SAVE. Port law: OUT 0x08FE = tone high, OUT 0x00FE = tone low (bit 3). Note: SAVE with an empty dictionary raises Error 10 (the ROM's length underflow), a real-hardware behaviour.
6. ~~Whether the stock machine depends on interrupts~~ **RESOLVED [C]:** 50 Hz IM1 interrupt is mandatory for kernel stack discipline; one pulse per frame implemented in `ace/machine.py`.
7. ~~Char-RAM upper 256 bytes~~ **RESOLVED [C]:** the store is a flat 128×8=1 KB; boot writes the © glyph into slots 0x3F8–0x3FF (glyph 127) via LDDR from ROM 0x1FF4–0x1FFB. No write-only/read-as-ROM quirk is needed: the ROM pre-copies the font, so flat store reads match hardware behaviour after boot.
8. ~~ROM md5 fingerprint~~ **RESOLVED [C]:** `db6efdfd82cebdfbb493d85b1a5efc3c`; enforced in `run_headless.py`.
9. ~~Real-hardware video timing~~ **PARTIALLY RESOLVED [C] 2026-11:** the 50 Hz TV frame is **312 lines**, the display is drawn on the **first 192 lines**, and the **vertical sync pulse is generated after line 248** (jupiter-ace.co.uk hardware index, "Modifying a 50 Hz Jupiter Ace to 60Hz" by Edwin Blink — the 60 Hz mod shrinks the frame to 262 lines with VSYNC at 223). **Corrected 2026-12 from the schematic:** the horizontal counter clears at 416 dots (Z21C: CNT5·CNT7·CNT8) and the CPU clock is CNT0, so a line is exactly 208 T and a frame 312 × 208 = **64896 T** (50.08 Hz), not 65000 T; the display window is X < 256 dots, Y < 192 lines, and INT is low on lines 248–255 (1664 T). Constants in `ace/machine.py`: LINE_T / FRAME_LINES / DISPLAY_LINES / DISPLAY_T / VSYNC_LINE / T_STATES_PER_FRAME; `run_frame` now anchors frames to that fixed grid and counts the INT acceptance T-states. Still [TBD]: per-line pixel/border behaviour and snow (cosmetic, Stage 7).
10. ~~Z80 core correctness against the Ace ROM~~ **RESOLVED [C] 2026-11-29:** the core is now the shared TRS-80 Model III core, which passes full ZEXDOC and ZEXALL (5.76 G instructions, zero CRC errors) and adds WZ/MEMPTR tracking, M1-accurate R, the correct ED 47/4F/57/5F and IM encodings, RLD/RRD, the ZEX block-instruction flags and the DAA subtract branch. The earlier Ace-specific fixes (ADD HL,rp clears N; CCF complements carry; JP/CALL and RET PO/PE/P/M; DD/FD `LD r,(IX+d)` / `LD (IX+d),r` real H/L; `LD (IX+d),n` displacement order; two-byte `LD (nn),HL`) are all retained in that core. The earlier CP "fix" (X/Y from the result) was backwards: ZEXALL and the undocumented-Z80 references copy F3/F5 from the operand, and the regression test was corrected in the same change. `tests/test_z80_regress.py` now has 25 tests including the ZEX cases.
