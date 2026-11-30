# Synthetic ROM — Clean-Room Ace Forth ("Project SYNTON")

**Status (2026-11-30): implemented.**  The M0–M8 milestones are complete and
the optional banked 16 KB SYNTON+ image (v1.7) ships alongside the 8 KB
release.  This document is the original design rationale and stage plan;
`milestones.md` is the authoritative history, `build-process.md` is the
production process, and `synton-plus.md` covers the 16 KB variant.

Design spec for a from-scratch replacement ROM for the Jupiter Ace, written under the
house conventions (spec before code, [C]/[S]/[TBD] confidence marks, Python tooling,
macOS/Linux targets, our own code not wrappers). Lives alongside the emulator in this
repo as a sub-project; the emulator is its dev harness, oracle and acceptance rig.

## 1. Goal

Write an 8 KB Z80 ROM image (0x0000-0x1FFF) that boots the stock Jupiter Ace to a
working Forth system, with no code copied from the 1982 Jupiter Cantab ROM.
Two-tier goal:

- **T1 — Synthetic Ace Forth:** our own Forth kernel, our own dictionary layout,
  boots to `ok`, editor, tape SAVE/LOAD of our own definitions, char redefinition,
  PLOT, BEEP. Runs on our emulator and on real hardware.
- **T2 — Game compatibility:** preserved Ace tapes (Bouncing Bill etc.) load and
  run against the synthetic ROM.

## 2. The compatibility problem (the key design fact)

Saved Ace dictionaries are memory images: every compiled reference to a ROM word is
an **inline code-field address pointing directly into the ROM** (0x0000-0x1FFF).
There is no name-resolution at LOAD time. Consequence:

> T2 does not require our ROM to be functionally identical everywhere, only that
> every ROM address a given tape references behaves like the stock word at that
> address. The compatibility surface is **per-tape and extractable**.

The original "clean-room clone the whole ROM at fixed addresses" reading of T2 is
therefore wrong, and the task is much smaller than it first appears: we can load each
preserved tape on our emulator with the stock ROM, walk the loaded dictionary, and
record the exact set of ROM code-field addresses referenced. That set, intersected
across the whole preserved collection, is the address-contract we must honour at T2.

## 3. Method: extract the contract first (Phase 0)

1. Boot stock ROM, `LOAD` each preserved program (procedure already proven in the
   acceptance scripts).
2. Walk the loaded dictionary (VOCLNK/CONTEXT/CURRENT chain) and every word body,
   collecting all 16-bit values in the range 0x0000-0x1FFF that are executed as
   code fields or threaded references. Also collect any inline `CALL nn` targets
   into ROM inside CODE words in the loaded images.
3. Emit a table: address → stock ROM word name (we hold the annotated listing
   reference) → tape(s) referencing it.
4. That table is the T2 acceptance contract. Size it before writing any ROM code;
   if the referenced set is small (plausible: games mostly use a few dozen words),
   T2 becomes "implement those N words at those N addresses" and everything else in
   the ROM is free to be our own design.

## 4. Architecture

- 8 KB binary at 0x0000; Z80 machine code + our Forth. Assembled by an **in-repo
  Python assembler** (no external toolchain), same doctrine as the emulator core:
  stdlib-only, table-driven, testable headless.
- Hardware laws are already established in this repo's design spec and code
  ([C] throughout): memory map and mirrors, keyboard matrix and port law, video,
  speaker/tape port laws, IM1 single 50 Hz interrupt pulse per frame.
- Authoring source: a single annotated assembly file per ROM region (boot, kernel,
  dictionary, fonts), plus a build script `tools/build_rom.py` emitting
  `build/synthetic.rom` and an optional hex listing.

## 5. Stages

- **P0 — Contract extraction.** Dump the per-tape ROM reference tables (§3). Size
  the T2 contract. Acceptance: table committed, every tape in resources/ covered.
- **P1 — Assembler.** In-repo Z80 assembler with the subset needed for ROM code;
  golden tests assemble known byte sequences. [TBD: full instruction set vs.
  used-subset]
- **P2 — Minimal boot.** Hardware init, keyboard, screen, editor, QUERY loop;
  cold boot to a cursor that echoes. Acceptance: emulator screenshot parity with
  stock boot appearance (blank screen + cursor).
- **P3 — Forth kernel.** Inner interpreter (NEXT), stack discipline, dictionary
  headers, number/name parsing, arithmetic/comparison/stack words, `:` `;`
  `DEFINITIONS`, error handling. Acceptance: define and run words, prints `ok`.
- **P4 — Tape + I/O words.** SAVE/LOAD using our established tape laws, char
  redefinition, PLOT/UNPLOT, BEEP, EXPAND, keyboard capture words.
  Acceptance: SAVE on emulator → LOAD on emulator → word answers, all through the
  synthetic ROM's own routines.
- **P5 — Dictionary migration to T2 addresses.** Relocate/pin the contract words
  (P0 table) to their stock addresses, with aliasing or trampolines where needed;
  pad free space with our own utilities. Acceptance: each preserved tape loads and
  its entry word runs under the synthetic ROM.
- **P6 — Hardware shakedown + conformance.** Real-hardware notes, doc pass,
  ROM md5 recorded, license header stating clean-room authorship.

## 6. Clean-room discipline

- No bytes, strings or logic copied from the stock ROM; the annotated listing is
  used only as an address map (which word lives where), never as source to
  transliterate. Functional behaviour at contract addresses is re-derived from
  Forth semantics and the hardware laws in this repo.
- The source/implementation split is recorded in `research/sources.md` and
  `research/dossier.md`; the fig-Forth seed and its licence are in
  `resources/fig-forth/PROVENANCE.md`.

## 7. Open questions (resolved during implementation)

- **Dictionary-walk semantics.**  Implemented in `LOAD`'s FIX_DICT/FX_TLOOP:
  LIT/stk-data, branches, strings, `(DO)`/`(LOOP)`, CODE words and DOES>
  bodies.  `corpus.md` records the remaining cells, which are internal
  addresses and inline data, not words.
- **ROM data pointers.**  Unknown ROM-range cells are stubbed or skipped
  rather than executed; stock float literals (`$1064`) are relocated and
  their two data cells are left untouched.
- **Kernel design.**  Stock-style threading (thread cells are code-field
  addresses; `NEXT` dereferences them), implemented in `src/kernel.asm`.
- **ROM budget.**  The 8 KB image is full; the banked 16 KB variant moves
  extra code to bank 1 and ends bank 0 at `$1F30` (208 bytes free).
