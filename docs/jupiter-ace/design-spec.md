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
4. Run a commercially-released Ace game or utility from a preserved tape image.

---

## 2. CPU

- **Zilog Z80A at 3.25 MHz** [C] — the Ace places no exotic demands on the core.
- **Reuse the TRS-80 Stage 0 core** (`z80/core.py`): table-driven, base/CB/ED/DD/FD decode, virtual HL, DDCB/FDCB semantics, undocumented flags and half-registers, two-stage EI delay, IM0/1/2 + NMI. It already exists and passed ZEXDOC smoke testing. [C]
- Timing unit: T-states at 3.25 MHz, one scanline burst (§6) per scheduler tick. ZEXDOC/ZEXALL conformance status carries over as-is; remaining known approximations (R increment, BIT (HL) Y/X flags, INI/OUTI N-flag) are already logged in the core and settle against real-Ace behaviour only if software proves sensitive. [S]

**TBDs (CPU/scheduler):**
- [TBD] Cycle-exactness target: is scanline-granular scheduling sufficient, or does any Ace software depend on sub-scanline write timing into the video mirrors? Default: scanline granularity, tightened only if a test program proves it wrong.
- [TBD] Whether the stock machine raises CPU interrupts at all (documented consensus: video logic does not; verify from ROM listings and whether cassette/keyboard rely on polling). [S]

---

## 3. Memory map

The headline "3 KB RAM" hides a partially-decoded 16 KB space with mirrors. The map that matters: [C]

| Range | Contents |
| --- | --- |
| 0x0000–0x1FFF | 8 KB ROM: Ace Forth kernel, editor, built-in dictionary (~5 KB of words), floating-point library, character definitions, tape access, decompiler |
| 0x2000–0x23FF | **Screen RAM (CPU-priority mirror)**, 1 KB; visible screen map is 32×24 = 768 bytes, remainder is system workspace |
| 0x2400–0x27FF | Screen RAM (video-priority mirror): same underlying bytes; CPU accesses here are briefly stalled on interference; lower mirror shows momentary pixel noise instead |
| 0x2800–0x2BFF | **Character generator RAM**, 1 KB: 128 glyphs × 8 bytes, all redefinable |
| 0x2C00–0x2FFF | Character RAM mirror with CPU/video priority semantics as above |
| 0x3000–0x3BBF | Unused/echoes in the standard machine (partial decoding) [S] |
| 0x3C00–0x3FFF | **User RAM**, 1 KB echoed up to 4 times across the partially decoded region; the canonical view. Layout: system variables, user dictionary, 12-byte safety gap, ascending data stack and descending return stack |
| 0x4000–0xFFFF | Expansion: 16 K and later 32/48 K RAM packs; second 16 KB free by design, top 32 KB undefined in the standard machine |

Emulator model: a single backing store per physical RAM (user RAM 1 KB, screen 1 KB, char 1 KB, expansion per pack size) with decode/alias logic in the memory controller, mirroring the partial-decoding behaviour precisely:
- Reads/writes to any echo range alias to the physical store.
- Screen and char accesses through the *lower* mirror set a "CPU-priority" cycle flag (video sees stale/interleaved data → optional snow emulation); the *upper* mirror set a "video-priority" cycle flag (CPU stalls a small number of T-states occasionally). [C] for the mirror/priority distinction itself.

**TBDs (memory):**
- [TBD] Exact aliasing law for 0x3000–0x3BBF and the exact number/positions of the user-RAM echoes (masking law of the partial decoder). Derive from schematic + ROM listings; test with ROM code that touches those addresses.
- [TBD] Stall penalty model for video-priority access (a few T-states vs a fixed wait state) — synthetic experiment plus observed period software timing.
- [TBD] Snow/noise emulation depth: visible noise on CPU-priority collisions is a real-hardware artefact; make it a config option (snow on/off) rather than mandatory.

---

## 4. Video subsystem

- **Character-based, 32 columns × 24 rows**, monochrome, 8×8 glyphs: 256×192 pixels nominal through tile redefinition; the FORTH `PLOT`/`UNPLOT` words operate on a 64×48 chunky grid mapped into redefined tiles. [C]
- **Data path (colour-board reconstruction + reviews):** address counters drive screen RAM → each screen byte (7 bits select 1 of 128 glyphs, scanlines supply 3 more address bits) fetches one dot-row from character RAM → 8-bit shift register serialises the row into raw video → sync/blanking added by TTL. [C]
- **No ULA, no contention with the main buses for most accesses** — video fetches run off its own RAM banks in parallel with the CPU, which is why the Ace avoids the ZX81's display-slowdown problem. Only the mirror-priority behaviour of §3 applies. [C]
- Emulation model: render the visible screen per frame from screen RAM + char RAM. No per-scanline fetch calculations needed unless snow/stall emulation (§3 TBDs) is enabled. 50 Hz field rate assumed (UK PAL machine) [S]; exact line timing [TBD] — scanline-granular scheduler and frame-accurate rendering decouples us from that.

**TBDs (video):**
- [TBD] Exact blanking/sync line counts and border behaviour — cosmetic only.

---

## 5. Keyboard

- **40-key rubber keyboard** with auto-repeat; QWERTY-ish with a symbols-shift and an extra key for extended character access; character set based on ASCII-1967 with Spectrum-style extensions (↑, £, ©). [C]
- Emulation: polled matrix, SDL/pygame keymap with host keyboard → Ace key mapping; the ROM reads rows via port reads (exact port addresses and matrix layout [TBD], to be extracted from ROM listings into a port/bit table like the TRS-80 port-tables doc).

---

## 6. Sound

- **Single internal speaker, CPU-driven** — no dedicated sound chip; the FORTH `BEEP` word exercises pitch/duration directly. [C]
- Emulation model: a single output channel toggled by whatever port/bit the ROM drives ([TBD] exact port — same port-tables exercise). Simple square-wave synth, duration in host audio ticks; low fidelity by design, matching the hardware.

---

## 7. Cassette

- **1500 baud**, tape file format "almost identical to the Sinclair Spectrum" (Robson FAQ) — leader/pilot tone and block structure should map near 1:1 to the Spectrum's standard save format. [C] for the claim; [TBD] for the exact byte sequence.
- Two file types: compiled Forth dictionary images and raw memory dumps. [C]
- Emulation: audio-level codec (WAV in/out, house style) rather than snapshot-only, plus a "fastload" path that detects the pilot tone and injects bytes at host speed as an accelerator toggle. No .TAP-style container for v1; audio fidelity is the primary interface and snapshot files (`ace` state files) are handled separately (§9).

---

## 8. ROM and legal

- 8 KB ROM, 2×4 KB EPROMs. Contents: Ace Forth, built-in dictionary, FP library, character definitions, tape access, decompiler. [C]
- **User-supplied ROM policy** (universal house doctrine, same as TRS-80/QL): never ship ROMs. Config points at a user-supplied dump, verified by checksum/md5 against a canonical fingerprint to be recorded during Stage 0 curation. [TBD] md5 of the standard ROM set.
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
| S1 | memory controller with alias/echo law, ROM load, headless run | ROM boots headless and reaches a stable loop / prompt state, verified against golden disassembly trace |
| S2 | video render + pygame frontend + keyboard matrix | type at the Ace Forth `ok` prompt, echo visible on screen |
| S3 | char-RAM redefinition + PLOT/UNPLOT paths | redefine glyph from Forth; draw chunky graphics |
| S4 | cassette codec (WAV in/out) + tape words working | save/load round-trip survives emulator restart |
| S5 | speaker channel + BEEP | audible/pattern-correct beep |
| S6 | expansion RAM packs (16K/32K/48K), mirror-priority timing refinements | a larger period program runs |
| S7 | conformance/polish: snow and stall options, snapshot format, PyPy throughput pass | all four acceptance targets pass |

---

## 11. Consolidated TBD ledger (blocking review before Stage 0 exit)

1. User-RAM echo/alias law of the partial decoder in 0x2000–0x3FFF (including 0x3000–0x3BBF behaviour).
2. Exact stall penalty model for video-priority mirrors; whether scanline-granular timing suffices.
3. Keyboard matrix row/column layout and port addresses (→ port-tables.md).
4. BEEP/buzzer port and bit assignment.
5. Exact cassette ledger/block sequence ("nearly Spectrum-standard" is the current confidence level).
6. Whether any stock software depends on interrupts (affects scheduler design).
7. Char-RAM upper 256 bytes (128 glyphs × 8 bytes = 1 KB: fully used? or mirror-paged?) — resolve from ROM font-copy routine.
8. ROM md5 fingerprints for the standard 2×4 KB set.
9. Real-hardware video timing (line counts, border/snow behaviour) for cosmetic parity — non-blocking for S1–S4.
