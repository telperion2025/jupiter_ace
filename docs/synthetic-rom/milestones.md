# Synthetic ROM — Milestone Map

Companion to design-spec.md; the end-to-end production process (inputs,
algorithms, commands, artifacts, gates) is in `build-process.md`.
Milestone numbering M0..M8; each has exit criteria and an acceptance rig
command (headless where possible). Effort in "sessions" = one focused
agent sitting like the emulator sessions of 2026-11-26..28.

## M0 — Environment restore + contract extraction (Phase 0 of spec)

Rebuild sandbox env (repo tarball + ROM from jupiter-ace.co.uk zip + tapes from
resources/), then for each preserved tape: cold boot stock ROM, LOAD, walk the loaded
dictionary, collect all ROM-address references (code fields, threaded literals that
look like ROM addrs, CALL nn into ROM inside CODE bodies, and any ROM data pointers
such as font 0x1D7A-0x1FFB).

- **Exit:** contract table committed at docs/synthetic-rom/contract.md: address ->
  stock word name -> referencing tapes; count of distinct addresses N; conservative
  vs confirmed-scan columns.
- **Acceptance:** extractor script `probes/synthetic-rom/m0_contract.py` runs clean
  over all 12 programs; spot-check 5 addresses by hand against the annotated listing.
- **Effort:** 1 session (dictionary walk for CODE bodies is the risk; conservative
  scan + manual review).
- **Decision gate:** N <= ~120 → T2 viable via pinning; N large → re-scope T2 to
  per-tape trampoline ROMs or drop to T1-only.

**Status: COMPLETE 2026-11-29.** `probes/synthetic-rom/m0_contract.py` cold-boots
the stock ROM and LOADs all 20 dictionary files on the 9 preserved tapes through
the emulated EAR line, walks each loaded dictionary, parses colon threads and
scans CODE words, then traces each program's entry. Results in
`docs/synthetic-rom/contract.md` + `contract.json`:

- 74 named ROM code-field addresses + 14 internal words confirmed against the
  listing's own code-field references = **N = 88** (gate PASS, limit 120).
- 39 internal candidates were triaged against the listing and all rejected
  (instruction operands, name/header bytes, threaded body cells, font data);
  118 apparent references were rejected as inline literal/branch/string data.
  The review set is empty and N stays 88.
- 5-address spot check passed (PLOT $0B4A, BEEP $0B98, DUP $086B, INKEY $0BDB,
  AT $0B19); RST vectors recorded separately (only the demo's `jupiter` uses
  RST $08/$18/$38 outside the interpreter).

Method notes worth keeping: the length byte's bit 6 is the immediate flag (mask
`0x3F`); RAM headers are `[name][2-byte][link][len][code]` while ROM headers are
compact; threads carry inline literal/branch/string operands that must be
skipped; and every colon word shares code `$0EC3` (docolon), so only code values
unique to one word are usable for dynamic tracing.

## M1 — In-repo Z80 assembler

Table-driven, stdlib-only, subset that grows with need; label/equs; emits binary +
optional annotated listing. Golden tests: assemble known byte sequences from the
annotated ROM listing (address map only, per clean-room discipline).

- **Exit:** `tools/asm.py` + `tests/test_asm.py`; assembles a self-test blob to exact
  bytes.
- **Effort:** 1 session. Can overlap M0.

**Status: COMPLETE 2026-11-29.** `tools/asm.py` is a two-pass, stdlib-only
assembler covering the documented Z80 set plus IXH/IXL/IYH/IYL and SLL;
`tools/build_rom.py` drives the image, listing, symbols, pin map and 2x4K
split with a deterministic `--check`. `tests/test_asm.py` holds golden
encodings for every addressing mode plus directives, expressions and error
cases, and also assembles programs and runs them on `z80/core.py`.
`src/selftest.asm` assembles to 41 bytes (md5 `a7de5c8f9440cd8ee9446c34b98207b9`)
and executes correctly. The cross-check found a real core bug: DD/FD
`LD (IX+d),n` fetched the immediate before the displacement, writing to
`(IX+n)` with value `d`; fixed with regression tests in
`tests/test_z80_regress.py`.

## M2 — Blank ROM skeleton + minimal boot

Hardware init (stack, RAMTOP 0x3C18 law, sysvar block, char store copy of font),
IM1 interrupt stub, keyboard scan, screen RAM, editor basics, QUERY wait loop.

- **Exit:** synthetic.rom boots the emulator to cursor; echoes typed chars.
- **Acceptance:** `probes/synthetic-rom/m2_boot.py`: boot 120 frames, type "hi",
  screen contains "hi"; stock-look parity (blank screen, cursor block).
- **Effort:** 1 session.

**Status: COMPLETE 2026-11-29.** `src/rom.asm` (with `src/font.asm` generated
by `tools/make_font.py`) builds to an 8192-byte image (md5
`9cb3c5ab76cd2eaebcacee928f4a7ff5`): fixed RST vectors, a 1 KB-page RAM probe
and `RAMTOP`/`SP`, the 40-byte sysvar block, CLS, the 1 KB font copy, IM1 + a
50 Hz handler (frame counter + keyboard scan) and a QUERY loop that echoes
keys. `probes/synthetic-rom/m2_boot.py` passes 8/8 (RAMTOP/SP
4000/8000/C000/0000 on 0/16/32/48K, inverse-space cursor at row 23, "SYNTON"
echoes, FRAMES advances); `tests/test_rom_m2.py` adds RST-vector, font,
newline and repeat-key cases (10 tests).

## M3 — Forth kernel

NEXT/inner interpreter, param + return stacks, dictionary headers + name search,
number parsing, core stack/arith/comparison words, : ; (, error handling to prompt.

- **Exit:** define and run words; 1 2 + . prints 3; errors return to ok, not crash.
- **Acceptance:** kernel conformance script of ~40 Forth one-liners.
- **Effort:** 2 sessions.

**Status: COMPLETE 2026-11-29.** `src/kernel.asm` + the generated
`src/dict.asm` (73 words) run on our own indirect-threaded NEXT/docolon/EXIT:
data and return stacks, headers with the stock layout, name search, number
conversion, stack/arith/comparison/memory/output words, `: ;`, `IF ELSE THEN`,
`BEGIN UNTIL`, `DO LOOP I`, `VARIABLE CONSTANT CREATE`, comments and `."`.
`probes/synthetic-rom/m3_conformance.py` passes 31/31 in one session, including
recursion (`5 FACT .` -> 120), `1 2 + .` -> 3 and a DO loop printing
0123456789. `tests/test_rom_m3.py` adds 17 tests (interpreter, compiler,
defining words, body layout, signed loop offsets). Suite total: 146 tests.

Bugs found on the way: the compiler control-stack pointer was uninitialised;
C_LOOP/C_UNTIL used BC after cpop clobbered it; P_DO did not skip its inline
exit offset; 16-bit reads in `@` and constants were big-endian; two temp words
overlapped; `print_num` never printed a zero; `P_DOTQ` used DE instead of the
thread pointer for inline strings; and the generator emitted an extra LIT cell
for colon words with literals.

## M4 — Editor + I/O words

**Status: COMPLETE 2026-11-29.** The editor uses the stock control codes for
delete/delete-line/cursor left/right on the shift layer, draws the cursor as
the inverse of the cell under it (so moving it restores text), and scrolls the
input row up *before* interpreting it, so output and PLOTs stay where the user
asked. New words `AT`, `PLOT`, `BEEP` and `INKEY`; glyphs are writable at
`$2C00` through `C!` and render immediately.

PLOT follows the stock grid: cell `(x/2, 22-y/2)`, four 4x4 quadrants, 16
mosaic codes in QUAD/CODE, and y=46/47 wrap to row 31 (`$27E0`) exactly as the
stock ROM does (checked against the oracle). BEEP trims its two delay loops per
half so `100 100 BEEP` measures 1303 T (401 us) per half, n ms total. INKEY
scans the matrix directly (0 idle), returns 53 for `5` and 13 for ENTER, and
consumes the interrupt latch so the editor does not echo a key it already
returned.

- **Exit:** redefine a glyph, PLOT a pixel, BEEP period law 8*m us holds. PASS.
- **Acceptance:** `probes/synthetic-rom/m4_io.py` (19/19),
  `tests/test_rom_m4.py` (17 tests). Suite total: 164 tests.
- **Bugs found:** `?DUP` dropped a zero instead of leaving one (so `BEGIN INKEY
  ?DUP UNTIL` underflowed the stack on the first idle poll); PLOT's QUAD/CODE
  inverse lost the mosaic's bit 7; the cursor overwrote the cell under it; the
  editor scrolled *after* interpreting (PLOT output moved up a row).
- **Limits:** the release image still overwrites rather than inserting; its
  cursor is an inverse cell, not the stock `$97` tile; up/down, caps,
  graphics and inverse are not handled.  The **development images**
  (`build/synthetic-dev.rom` and `build/synthetic-16k-dev.rom`) add insert
  mode, stock `$97`/`$C3`/`$C7` cursor tiles with save/restore, and
  caps/graphics/inverse.  Up/down move to the start/end of the single
  logical line (stock-equivalent for a one-line buffer); multi-line input
  is still not supported.  `tests/test_editor_dev.py` covers both images.
- **Effort:** 1 session.

## M5 — Tape words (synthetic-native)

**Status: COMPLETE 2026-11-29.** `SAVE <name>` and `LOAD <name>` write and
read the stock two-block tape law: an 8192-pulse header leader and a 1024-pulse
data leader at ~2011 T, 601/791 T sync, 801/1591 T bits as two equal pulses,
917 T tail and 1083 T gap, with the 25-byte header
`[type][name 10][length][start][current word][CURRENT][CONTEXT][VOCLNK]
[STKBOT]`. The payload is our dictionary from `$3C51` to `HERE`; the header
carries our word-list head and the four sysvars, so a cold `LOAD` restores the
chain, `STKBOT` and `SPARE` and the word answers.

- **Exit:** SAVE under the synthetic ROM → cold boot → LOAD → word answers.
  PASS.
- **Acceptance:** `probes/synthetic-rom/m5_tape.py` (6/6),
  `tests/test_rom_m5.py` (6 tests). Suite total: 182 tests.
- **Notes:** the loader disables interrupts during the transfer; the writer
  trims the second half of each bit (and the last bit of each byte, which
  carries the next-byte setup) so every pair lands in the stock decoder's
  bands. The captured tape also round-trips through the `.tap` container via
  `ace.tape.tap_to_pulses`.
- **Deferred:** `BSAVE`/`BLOAD`/`VERIFY` (not M5 gate conditions).
- **Effort:** 1 session.

## M6 — Contract pinning

Relocate/pin the M0 contract words to stock addresses (assembler ADDRESS pins +
trampolines), fill gaps with kernel/util words, keep a build-time link map.

- **Exit:** every contract address behaves as the stock word; link map committed.
- **Acceptance:** M0 extractor re-run in *audit mode*: same tapes, verify referenced
  addresses dispatch to pinned implementations.
- **Effort:** 2-3 sessions (sized by M0's N; risk: pinned neighbours crowd the 8 KB).

**Status: COMPLETE 2026-11-29, hybrid policy.** The ROM answers every live
contract reference two ways:

- **Relocation at LOAD (88 addresses).** `tools/make_fixups.py` turns
  `contract.json` into `src/fixups.asm`: stock code-field -> our code-field
  pairs plus three stock header-code translations (DOCOLON, body-address,
  does>). Our `LOAD` walks the loaded dictionary, rewrites header code fields
  and colon-thread cells, and skips the inline operands of LIT, BRANCH,
  ?BRANCH, STRING, (DO), (LOOP) and (LEAVE). Five M0 "internal" addresses are
  header/data noise and are deliberately not rewritten.
- **Physical pins (machinery present, none active).** `src/pins.asm` uses
  `PIN <stock>, <our code>`; `build_rom.py --pins` resolves the symbol,
  refuses any overlap with emitted code, and writes
  `build/synthetic.pins`. The M6 dictionary now fills the ROM to the font at
  `$1C00`, so the only named contract address above the dictionary, `F+` at
  `$1BB1`, falls inside a word body. The pin is left inactive and `F+` is
  relocated instead; a future layout pass can reserve a hole at a word
  boundary.

Supporting work: `LOAD` searches past non-matching tape blocks (games are the
second dictionary), `QUERY` is callable and returns after one line, and 23
stock words were implemented (CLS, QUERY, LINE, PICK, ROLL, U<, U*, D+, CALL,
LEAVE, BLOAD, F+, ABORT, FAST, SLOW, INVIS, VLIST, pictured numeric).  The
walker also understands the stock thread forms that a naive parser misses:
stk-data (a one-byte literal that flips alignment), `(DO)` with no inline
operand, and `(LOOP)`/`(LEAVE)` offsets relative one byte earlier than ours.
It detects our own tapes from the header code value and stubs unresolved
stock cells instead of executing an unrelated address.  The character ROM
gained the eight stock block patterns at `$00-$1F` (four copies), so PLOT and
game walls are visible.

**Acceptance:** `probes/synthetic-rom/m6_audit.py` loads every preserved
dictionary through the synthetic ROM and checks headers, thread cells, pins
and table coverage. **Gate PASS on all 20 dictionaries**; ClaustroPhobia runs from
`LOAD PHOBIA` through `P` to the Speed prompt and draws its full-screen maze
after `3`. The machine-code CODE words used by Bouncing Bill and FireOne
(five across the collection) remain the M7 compatibility frontier; they call
stock ROM entry points directly.


## M7 — Per-tape game acceptance

Each preserved program: cold boot synthetic ROM → LOAD → entry word → plays like the
stock-ROM run (compare against the existing 43 SVG screenshots as oracles).

- **Exit:** all 12 programs load and run; screenshot diffs vs stock runs pass.
- **Acceptance:** `probes/synthetic-rom/m7_games.py` batch runner.
- **Effort:** 1-2 sessions (expect per-game debugging).

**Status: STARTED 2026-11-29.** `probes/synthetic-rom/m7_games.py` is the
batch runner (load, entry, Speed prompt, keys, ink/bbox against the stock
SVGs). Stock semantics added on the way: `FORGET`; the `CALL $0FF0`
CODE-word stub (shim runs the machine-code body directly); stock `(DO)` with
no inline operand; stock `(LOOP)`/`(LEAVE)` and `BRANCH`/`?BRANCH` offset
bases; the `$104B` one-byte literal. Current game matrix: **2 PASS**
(ClaustroPhobia, RoadToad), **5 PARTIAL** (Bouncing Bill, Death Ride, Drunk
Driver, Fire One, Shell Shock), 0 FAIL. The `$129F`/`$12A4`
mapping conflict is resolved (stock one-pop = no-op). `?BRANCH` now always
consumes its inline offset; the not-taken path previously executed the
offset as a cell and jumped to 0, which was Bouncing Bill's reset. Headerless branch operands
($1271/$1288/$128D) were stubbed as unknown cells; the walker now treats the
$1271-$128D cfa range as branch-like, and both Bouncing Bill and
ClaustroPhobia stay running and draw. Game matrix now: **7 PASS**
(Bouncing Bill, ClaustroPhobia, Death Ride, Drunk Driver, Fire One, Road
Toad, Shell Shock), 0 FAIL. `$133C` is stock `(+LOOP)`, not LEAVE; the
signed +LOOP fixed Fire One's descending loop and lifted Death Ride/Drunk
Driver. Stock `$1316` LEAVE has no inline offset: it sets the counter to
the limit so the next LOOP crosses it, and `J` (`$1302`) was added as a
headerless helper. Shell Shock now draws its landscape and survives the
bomb/quit path (7921 px vs the stock start-screen capture). The demo tape
then exposed a loader bug: a `DOES>` word's inline `CALL $0FF0` stub is
three machine bytes inside its `DEFINER` word's body. The loader
retargeted it to the CODE-word fast path instead of `DOBODY` and never
walked the action thread, so executing `JUPITER` jumped into a thread as
machine code. The loader now walks `DEFINER` bodies, recognises the
three-byte stub, retargets it to `P_DOBODY` and relocates the action
thread. The M7 batch is **12 PASS** (5 demos + 7 games), 0 PARTIAL,
0 FAIL; demos are judged on running/changing the screen, games against
their stock captures.  Each game also runs the authentic card path (LOAD
the instruction card, `INS`/`B`, `FORGET` its oldest word, LOAD the game);
the ink metric uses a separate direct reference load because the card
leaves custom glyphs and advances FRAMES, which changes the startup
animation.

## M8 — Conformance, packaging, hardware notes

ROM md5 recorded, clean-room authorship header, docs pass, README, optional
real-hardware flash notes (EPROM/flash cart).

- **Exit:** docs current; repo fresh-clone: build_rom.py → emulator boots it.
- **Effort:** 1 session.

**Status: COMPLETE 2026-11-29.** The ROM and repo are MIT-licensed
(`LICENSE`) with a clean-room authorship header in `src/rom.asm` and
`src/kernel.asm`.  Release image `build/synthetic.rom`: 8192 bytes, md5
`9dc0b0fb6ed6fd19fc93b4f5bf36154f`; `build/synthetic-a.rom`/`-b.rom` are
the 4 KB halves for the stock two-socket layout.  `hardware.md` covers
EPROM/EEPROM choices, socket order, programming and the boot check.  A
fresh clone rebuilds byte-identically (`--check`) and boots in
`run_headless.py`; the M6 audit and the full test suite pass (220 tests at
the time of writing).

## Post-release — screen conformance

`probes/synthetic-rom/screen_conformance.py` runs the stock ROM and SYNTON
through the same script and compares rendered pixels and the 32×24
character-code grid.  The code grid is font-independent: the clean-room font
deliberately differs from the stock glyphs, so text screens cannot be
pixel-identical without copying it.

Results: BILL 0.995 (58 pixel-identical frames), RIDE 0.996, SHOCK 0.997,
ONE 0.986, PHOBIA 0.975 — all **PASS**; DRIVER 0.922 and TOAD 0.900 are
**PHASE** (game-over timing, scores and a one-column scroll phase, not
rendering).  The old pixel-only 0.918/0.134 results were dominated by the
font and a scroll phase.  Paired stock/SYNTON frames and code grids are in
`screenshots/paired/`; `--paired-dir` runs without the stock ROM.  Details
in `conformance.md`.

The emulator's TBD #2 video-priority wait is settled from the schematic
(beam-position-dependent, 0-128 T, opt-in via `AceMachine(video_wait=True)`;
tested in `tests/test_machine_stall.py`).  With it on, SYNTON's SAVE/LOAD
breaks because `TAPE_LVL`/`TAPE_BYTE` live at `$2710`/`$2711`.  `tools/rom_space.py`
reports zero free bytes before the font and confirms `$1BB1` is occupied, so
the physical contract pin stays inactive (`rom-space.md`).

## Post-release — external corpus and SYNTON+ (complete)

The jupiter-ace.co.uk software archive was fetched into an external,
uncommitted corpus (280 tape files; 169 `.tap` dictionaries).
`probes/synthetic-rom/corpus_audit.py` loads each dictionary on SYNTON and
flags load failures, unrelocated cells and unknown stock words.

The first audit found a real loader bug: when the newest word is a constant
(`$0FF5`), FIX_DICT's hard-coded stock-code whitelist rejected the whole
dictionary, so nothing was relocated.  FIX_DICT now uses `CODE_LOOKUP`.
`PAD`, `PLOT`, `WORD` and `SAVE` mappings were added.  The final 16 KB
audit is **128/169 loads, 1 unknown header (`$1108` `2LITERAL`) and 126
unknown cells** (down from 180 on 8 KB); the 41 failures are tape-side
(sampled ones fail on the stock ROM too).  Hangman loads and runs.

SYNTON+ is **complete (v1.7)**: the banked 16 KB image
(`build/synthetic-16k.rom`, md5 `0110acd2...`) has the font in bank 1, a
bank-1 monitor (`D`/`R`), the corpus words, `BSAVE`/`BLOAD`, TZX conversion,
a multi-header does-stub scan, and stock-compatible floating point — `F+`,
`F-`, `F*`, `F/`, `FNEGATE`, `INT`, `UFLOAT`, `F.`, `SQRT`, `SIN`, `COS`,
`TAN` and float literals.  The full suite is 220 tests OK (1 skipped).
Corpus and design details are in `corpus.md` and `synton-plus.md`.

## Dependency graph

```
M0 ─┬─> M6 (contract sized)
    │
M1 ─┴─> M2 -> M3 -> M4 -> M5 (T1 done)
                              └─> M6 -> M7 -> M8 (T2 done)
```

M0/M1 parallel; M6 needs both M0 and M3-M5 kernels to pin.

## Session technique carry-overs

- ROM/tape restore recipe; never commit ROM or tapes' binaries via github_app
  (UTF-8 corruption law).
- type_line key-hold laws (debounce, 2-frame holds, SHIFT layers).
- ERR_NO write-hook + PC ring-buffer debugging recipe.
- Commit early: env resets lose uncommitted work.
