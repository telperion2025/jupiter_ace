# Synthetic ROM — production process (build book)

How the clean-room replacement ROM ("Project SYNTON") is produced, stage by
stage, with the exact inputs, algorithms, commands, artifacts and pass/fail
gates.

**Status: M0–M8 implemented.**  The 8 KB release is complete and the
optional banked 16 KB SYNTON+ image (v1.7) is built by `tools/build_16k.py`.
The sections marked **[implemented]** describe code that runs today; no stage
is still **[planned]**.

| Stage | What it produces | Status |
| --- | --- | --- |
| M0 | T2 address contract from the preserved tapes | **implemented** (`probes/synthetic-rom/m0_contract.py`) |
| M1 | in-repo Z80 assembler + golden tests | **implemented** (`tools/asm.py`, `tools/build_rom.py`) |
| M2 | bootable ROM skeleton (vectors, RAM probe, sysvars, CLS, font) | **implemented** (`src/rom.asm`, `src/font.asm`) |
| M3 | Forth kernel (NEXT, stacks, dictionary, core words) | **implemented** (`src/kernel.asm`, `src/dict.asm`) |
| M4 | editor + Ace I/O words (PLOT, BEEP, INKEY, AT, char RAM) | **implemented** (`src/kernel.asm`, `src/rom.asm`) |
| M5 | tape words (SAVE/LOAD/BSAVE/BLOAD/VERIFY) — T1 complete | **implemented** (SAVE/LOAD; `src/kernel.asm`) |
| M6 | pin/relocate the contract addresses (T2) | **implemented** (hybrid: `src/fixups.asm`, `src/pins.asm`) |
| M7 | per-tape game acceptance against stock-ROM oracles | **implemented** (`m7_games.py`, 12/12) |
| M8 | packaging: 8K image, 2×4K split, licence, hardware notes | **complete** 2026-11-29 |
| SYNTON+ | banked 16 KB image, bank-1 monitor/font/float/tape | **complete** 2026-11-30 (`build_16k.py`) |

Companion documents: `design-spec.md` (requirements, T1/T2), `milestones.md`
(stage map and effort), `research/dossier.md` (sources and licensing),
`contract.md` + `contract.json` (the M0 output).

---

## 1. Clean-room ground rules

These bind every stage. They are not aspirational: the M0 extractor enforces
the first one mechanically.

1. **The annotated listing is an address map only.** It may answer "which word
   lives at which address" and "which labels are used as code fields". It is
   never transcribed into source, never used for instruction sequences,
   strings, comments or logic. `m0_contract.py` reads only label names and
   `DEFW Lxxxx` targets from it.
2. **The stock ROM is an oracle, not a source.** It is loaded into the
   emulator to produce behaviour (screens, tape images, execution traces) that
   the synthetic ROM must match. Its bytes are never copied into our source.
3. **Functional reimplementation at fixed addresses is the method.** Where T2
   requires a word at address `$A`, we write our own implementation and pin it
   at `$A`; we do not reproduce the stock bytes.
4. **Provenance is recorded.** Every external input is listed in
   `research/sources.md` and `resources/fig-forth/PROVENANCE.md`; every
   generated artifact records the input md5 it was built from.
5. **User-supplied material stays out of the public release.** ROM dumps are
   never committed.  The development tree keeps a small acceptance set of
   period tapes under `resources/` as fixtures; the public release repository
   is exported without them (see `RELEASING.md`).  The synthetic ROM *is* our
   code and is committed with a clean-room authorship header and a licence.

The intended kernel seed is the public-domain 1979 FIG **fig-Forth 8080**
listing plus the FIG installation manual, both already in
`resources/fig-forth/`. It is a design seed (threading, inner-interpreter
shape), not an Ace ROM substitute: the Ace outer layer, headers, sysvars and
I/O are ours.

---

## 2. Inputs

| Input | Where | Verification | Committed? | Used by |
| --- | --- | --- | --- | --- |
| Standard Ace ROM (8 KB) | `resources/ROM/ace.rom` (official zip at jupiter-ace.co.uk; also the monsonite reconstruction) | md5 `db6efdfd82cebdfbb493d85b1a5efc3c` | yes, for historical accuracy (`resources/NOTICE.md`) | M0 oracle, all acceptance runs |
| Annotated disassembly | user-supplied (`jupiter_ace_ROM_1.asm`) | cross-checks against the ROM bytes | no | M0 address map only |
| Preserved tapes (9 `.tap`) | `resources/` | per-block XOR checksums | yes (see licensing note) | M0 corpus, M7 |
| fig-Forth 8080 seed + FIG manual | `docs/synthetic-rom/resources/fig-forth/` | provenance file | yes | M1/M3 design seed |
| Ace hardware laws | `docs/jupiter-ace/design-spec.md`, `ace/*.py` | [C] entries, empirical probes | yes | M2–M5 |
| Headless acceptance harness | `probes/gorillas/ace_drive.py` | its own probes | yes | line injection, SVG capture |

The ROM and listing live wherever the operator keeps them (this repo uses a
sibling `roms/` directory, outside the working tree). The extractor defaults
the listing to the ROM's directory.

---

## 3. Artifacts

| Artifact | Path | Produced by | Format | Committed? |
| --- | --- | --- | --- | --- |
| Contract table | `docs/synthetic-rom/contract.md` | M0 extractor | Markdown | yes |
| Contract data | `docs/synthetic-rom/contract.json` | M0 extractor | JSON | yes |
| Assembler | `tools/asm.py` | M1 | Python (stdlib) | yes |
| ROM source | `src/rom.asm`, `src/kernel.asm`, `src/dict.asm`, `src/font.asm`, `src/fixups.asm`, `src/pins.asm` | M2–M6 | annotated assembly | yes |
| Font generator | `tools/make_font.py` | M2 | Python (stdlib) | yes |
| Dictionary generator | `tools/make_dict.py` | M3 | Python (stdlib) | yes |
| Build driver | `tools/build_rom.py` | M1 | Python (stdlib) | yes |
| ROM image | `build/synthetic.rom` | `build_rom.py` | 8192 raw bytes | yes (our code) |
| Listing / symbols | `build/synthetic.lst`, `build/synthetic.sym` | assembler | text | yes |
| Pin map | `build/synthetic.map` | `build_rom.py` | text | yes |
| Stock-socket split | `build/synthetic-a.rom`, `build/synthetic-b.rom` | `build_rom.py --split` | two 4 KB halves | yes |

`build/` is generated but committed for the ROM because it is our own code and
the point of the sub-project is a reproducible image; the build is
deterministic (see §13).

---

## 4. Pipeline at a glance

```
M0  tapes ──► emulator LOAD ──► dictionary walk ──► contract.md/json
                                                   │
M1  src/*.asm ──► tools/asm.py ──► synthetic.rom ◄──┘ (addresses to honour)
                        │
M2  boot skeleton ──► boots to cursor ──► M3 kernel ──► ok prompt
                                              │
M4  editor + I/O ──► PLOT/BEEP/INKEY/char RAM ──► M5 tape words
                                                   │
                                          T1 complete
                                                   │
M6  pin contract words at stock addresses ◄────────┘
        │
M7  per-tape games vs stock screenshots
        │
M8  package: 8K + 2×4K split, md5, licence, hardware notes
```

---

## 5. Stage M0 — contract extraction **[implemented]**

### 5.1 Why

A saved Ace dictionary is a memory image: compiled references to ROM words are
inline **code-field addresses**. `LOAD` performs no name resolution. Therefore
T2 does not require cloning the ROM; it requires that every ROM address a tape
references behave like the stock word at that address. M0 enumerates that set.

### 5.2 Algorithm

1. **Build the ROM word map.** Walk the stock dictionary's link chain from the
   last word (`UFLOAT`'s length field at `$1D58`). A ROM header is:

   ```
   [name bytes, last byte |$80][link 2][len 1][code 2]
   ```

   `link` is the previous word's *length field*; `len & $3F` is the name length
   (bit 6 is the immediate flag); `code` is the code-field value. The word's
   **code-field address** is `len_field + 1`.

2. **Load each dictionary file.** For every even/odd block pair in each `.tap`
   (header/data), cold-boot a stock machine, feed `LOAD <NAME>` through the
   input buffer at `$26E0`, play that file's pulses into the emulated EAR line,
   and run until `Dict: <NAME> OK`.

3. **Walk the loaded dictionary.** A RAM header is:

   ```
   [name][2-byte field][link 2][len 1][code 2][body]
   ```

   Start at `CURRENT`'s parameter field (`$3C31`), follow `link`, stop below
   `$3C51` or on an invalid header. (`len` is masked to `& $3F` here too.)

4. **Parse colon bodies as threads.** For `code == $0EC3` (docolon), walk the
   body and skip inline operands, which are not references:

   | Cell | Operand to skip |
   | --- | --- |
   | `$1011` literal | 2 bytes |
   | `$1276` branch | 2 bytes |
   | `$1283` ?branch | 2 bytes |
   | `$1396` string | 1 length byte + that many text bytes |
   | `$04B6` exit | end of word |

   Every other cell in `$0000–$1FFF` is a candidate ROM code-field address.

5. **Scan CODE words.** For `code` in RAM (`$3C51–$3FFF`), scan the body for
   `CALL`/`JP`/conditional variants and `RST` opcodes; record targets below
   `$2000` and the fixed RST vectors.

6. **Dynamic corroboration.** Run each program's entry (`P`, then `INS`, then
   the file name) for 400 frames and record PCs that land on a word's code
   value. Only code values unique to one word are traced: every colon word
   shares `$0EC3` (docolon), so mapping that value would mark the whole
   dictionary.

7. **Classify.**
   - *named* — the address is a stock word's code field.
   - *internal-confirmed* — not named, `mem16(addr)` is ROM code (`$0092 <= v <
     $2000`), and the address appears in the listing's own `DEFW` references.
   - *internal-unconfirmed* — passes the code-pointer test but is not in the
     listing's references: manual review. After the 2026-11-29 triage this set
     is empty; every such candidate was rejected with a recorded reason.
   - *rejected* — fails the code-pointer test: inline data.

### 5.3 Command

```
python3 probes/synthetic-rom/m0_contract.py /path/to/ace.rom \
        [/path/to/jupiter_ace_ROM_1.asm]
```

The second argument is optional; it defaults to `jupiter_ace_ROM_1.asm` next to
the ROM. Without it, internals are reported as unconfirmed.

### 5.4 Output and current result

`docs/synthetic-rom/contract.md` (table: address → word → tapes → static count
→ dynamic hit) and `contract.json` (per-address `class`, `static` per file,
`dynamic` files, gate result).

Recorded 2026-11-29, all 9 tapes / 20 dictionary files / 206 words:

| Class | Count |
| --- | --- |
| named | 74 |
| internal-confirmed | 14 |
| internal triaged out (operand/name/body/font) | 39 |
| internal unconfirmed remaining | 0 |
| rejected inline data | 118 |
| **confirmed total (gate N)** | **88** |

Gate: `N <= 120` → **PASS**, T2 via pinning is viable.

Acceptance also included a five-address manual spot check against the listing:
PLOT `$0B4A`, BEEP `$0B98`, DUP `$086B`, INKEY `$0BDB`, AT `$0B19` — 5/5.

### 5.5 What M0 deliberately does not settle

- ~~The 39 review candidates~~ **Resolved 2026-11-29.** Each was checked against
  the listing and rejected: instruction operands, name/header bytes, threaded
  body cells, or font data. The per-address findings are in the "Triage of
  internal candidates" table in `contract.md`. The review set is empty.
- Whether any tape CALLs low-ROM utilities or the RST block directly (the RST
  table is recorded; CALL targets are scanned only inside CODE words).
- Font/data pointers into `$1D7A–$1FFB` (the extractor records ROM-range
  thread cells, but a pointer used as data rather than threaded code is not
  distinguished).

---

## 6. Stage M1 — in-repo Z80 assembler **[implemented 2026-11-29]**

**Purpose.** Assemble `src/*.asm` to `build/synthetic.rom` with no external
toolchain, deterministically.

**Design as built.**
- `tools/asm.py`: two-pass, stdlib-only, table-driven. Covers the documented
  Z80 set plus the useful undocumented IXH/IXL/IYH/IYL and SLL forms. The
  tables are written from the public ISA, not derived from the stock ROM.
- Syntax: labels (with or without `:`), `NAME EQU expr`, `ORG`, `DB/DEFB`,
  `DW/DEFW`, `DS/DEFS`, `ALIGN`, `INCLUDE`, `END`; expressions with
  `+ - * / % & | ^ << >> ~`, `$hex`, `0x`, `%bin`, `0b`, character literals,
  symbols and `$`. A leading `ORG` sets the image origin; later `ORG`s create
  filled gaps.
- `tools/build_rom.py`: image size check, `--pad`, listing, symbols, pin map
  and the 2x4K stock-socket split; `--check` reassembles and compares
  (determinism and staleness).

**Commands.**

```
python3 tools/asm.py src/selftest.asm -o build/selftest.bin \
        --lst build/selftest.lst --sym build/selftest.sym
python3 tools/build_rom.py src/selftest.asm --out build/selftest.bin --size 0
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --split --check
python3 -m unittest tests.test_asm tests.test_build_rom -v
```

**Result.**
- `src/selftest.asm` assembles to 41 bytes, md5
  `a7de5c8f9440cd8ee9446c34b98207b9`, and executes correctly on
  `z80/core.py`.
- Golden encodings cover every addressing mode; directives, expressions and
  error cases are tested; programs are assembled and executed on the core.
- The cross-check found a real core bug: DD/FD `LD (IX+d),n` fetched the
  immediate before the displacement and wrote to `(IX+n)` with value `d`.
  It is fixed with regression tests in `tests/test_z80_regress.py`.

**Gate.** PASS at M1 scope: exact bytes, deterministic builds, size and split
checks. The pin map becomes meaningful in M6; M2-M5 supply the addresses.

## 7. Stage M2 — ROM skeleton and boot **[implemented 2026-11-29]**

**Fixed vectors** (as built in `src/rom.asm`; the T2 surface):

| Address | Vector | Behaviour |
| --- | --- | --- |
| `$0000` | START | `DI`; `JP boot` |
| `$0008` | PRINT | `JP emit` (A -> SCRPOS) |
| `$0010` | push DE | push 16-bit DE through `SPARE` |
| `$0018` | pop DE | pop 16-bit DE through `SPARE` |
| `$0020` | ERROR | read the inline code after the RST, store `ERR_NO`, restart |
| `$0028`,`$0030` | — | `RET` |
| `$0038` | INT | `JP intr` (50 Hz IM1) |

**Boot sequence as built.**
1. `DI`; probe 1 KB pages from `$3C00` writing/reading `$FC`, stopping at the
   first page that does not hold the pattern; stash the page, copy the sysvar
   block, then set `RAMTOP` (`$3C18`) and `SP = RAMTOP`.
2. Copy the 40-byte sysvar block to `$3C18-$3C3F` (stock addresses; our
   values: `SCRPOS=$26E0`, `L_HALF=$26E0`, `BASE=10`, `ERR_NO=$FF`, ...).
3. `CLS`: fill `$2400-$26FF` with spaces, zero `$2700`, point the input
   variables at `$26E0`.
4. Copy the 1 KB character set to `$2C00-$2FFF`.
5. `IM 1`; `EI`; enter `QUERY`.

**As-built extras.** The IM1 handler increments the 4-byte `FRAMES` and scans
the 8 keyboard rows (plain layer) into `KEYCOD`/`STATIN`; `QUERY` draws an
inverse-space cursor, echoes a key, and does CRLF on ENTER. RST 8 is EMIT;
RST 10/18 are the data-stack push/pop helpers the kernel will use.

**Character set.** `tools/make_font.py` emits `src/font.asm`: our own 5x7
font centred in the 8x8 cell. `$10-$17` are the eight PLOT mosaics
(bit0=TR, bit1=TL, bit2=BR, matching the stock quadrant order), `$20-$5F` are
ASCII, `$60-$7F` are blank for now (lowercase lands with the T2 game pass).

**Result.**
- `build/synthetic.rom`: 8192 bytes, md5 `9cb3c5ab76cd2eaebcacee928f4a7ff5`,
  plus `-a.rom`/`-b.rom` (2x4K), `.lst`, `.sym`, `.map`.
- `probes/synthetic-rom/m2_boot.py`: PASS=8 (image, four RAM-pack sizes,
  cursor, echo, frames).
- `tests/test_rom_m2.py`: 10 tests (vectors, packs, blank screen + cursor,
  echo, repeat key, ENTER newline, frame counter, font copy, no error).

**Commands.**

```
python3 tools/make_font.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --split --lst build/synthetic.lst \
        --sym build/synthetic.sym --map build/synthetic.map --check
python3 probes/synthetic-rom/m2_boot.py
python3 -m unittest tests.test_rom_m2 -v
```

**Gate.** PASS: boots to a cursor within 120 frames, blank screen with the
cursor at row 23, all four RAM packs detected with the expected `RAMTOP`.

## 8. Stage M3 — Forth kernel **[implemented 2026-11-29]**

**Threading as built.** Indirect threaded code with the stock dictionary
layout. IX is the interpretation pointer; NEXT reads a thread cell (a code
field address), reads the code address from it, and jumps. DOCOLON pushes the
caller's IX and sets IX to the body; EXIT pops it. Primitives end with
`JP NEXT`. Data stack at `SPARE`; return stack the Z80 SP.

**Dictionary.** `tools/make_dict.py` generates `src/dict.asm`: 73 words with
`[name][2-byte][link][len][code][body]`, links to the previous length field,
bit 6 of `len` for immediate words, DOCOLON for colon words and a routine
address for primitives. A RAM `FORTH` vocabulary word at `$3C40` links into
the ROM dictionary and its parameter field is the word-list head.

**Words implemented.** EXIT LIT BRANCH ?BRANCH (DO) (LOOP) (LEAVE); DUP DROP
SWAP OVER ROT ?DUP; + - * /MOD NEGATE ABS MIN MAX; = < > 0= 0< AND OR XOR;
@ ! C@ C! HERE ALLOT , ; EMIT . CR SPACE TYPE SPACES; >R R> I; BASE; WORD FIND
NUMBER EXECUTE '; colon words 1+ 1- 2+ 2- / MOD 0> DECIMAL; compiler words
`: ; IF ELSE THEN BEGIN UNTIL DO LOOP ( ." VARIABLE CONSTANT CREATE`.

**Result.**
- `probes/synthetic-rom/m3_conformance.py`: **31/31** in one session, e.g.
  `1 2 + .` -> 3, `5 SQ .` -> 25, `0 TIF .` -> 222, `CNT .` -> 10,
  `5 FACT .` -> 120 (recursion), `NN` -> 0123456789, `HI` -> HELLO.
- `tests/test_rom_m3.py`: 17 tests (interpreter, compiler, defining words,
  compiled body layout, signed loop offsets). Whole suite 146 tests.
- Screenshot: `screenshots/synton-m3-session.svg`.

**Commands.**

```
python3 tools/make_dict.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --split --lst build/synthetic.lst \
        --sym build/synthetic.sym --map build/synthetic.map --check
python3 probes/synthetic-rom/m3_conformance.py
python3 -m unittest tests.test_rom_m3 -v
```

**Gate.** PASS at M3 scope: define and run words, `1 2 + .` prints 3, errors
return to the prompt (`?`), and a 31-line conformance session passes.

## 9. Stage M4 — editor and I/O words **[implemented 2026-11-29]**

**Editor.** The input line is the stock buffer at `$26E0-$26FF` with
`INSCRN/CURSOR/ENDBUF` and `SCRPOS`. On ENTER the row scrolls up to row 22
*first*, then the line is interpreted in place, so `AT`/`PLOT` output lands
where it was asked for (the stock order; scrolling afterwards moved it a row).
The cursor is the inverse of the cell under it rather than a blanking glyph,
so cursor moves preserve text. Shift-layer control codes: DEL 5 (SHIFT+0),
DEL LINE 10 (SHIFT+1), LEFT 1 (SHIFT+5), RIGHT 3 (SHIFT+8/3); lines are
limited to 31 characters.

**Words.**
- `AT (row col)`: rows 0-22 only; row 23 (or a row above 22) prints `?`.
- `PLOT (x y n)`: n=0 unplot, 1 plot, 2 move (leave the pixel), 3 change
  (toggle). Cell `(x/2, 22-y/2)`, four 4x4 quadrants, the 16 mosaic codes in
  the QUAD/CODE tables; y=46/47 wrap to row 31 (`$27E0`), matching the stock.
- `BEEP (m n)`: n ms of an 8*m us square wave. The two delay loops are trimmed
  per half because the out->in half carries the loop bookkeeping; at m=100 the
  halves measure 1297/1310 T (mean 401 us).
- `INKEY (-- code)`: matrix scan, 0 when idle, ASCII digits and ENTER; it
  clears the editor's interrupt latch when it returns a key.

**Character RAM.** The 128x8 glyph store at `$2C00` (video-priority mirror) is
ordinary RAM: `C!` redefines a glyph and the renderer picks it up immediately.

**Deliberate M4 limits.** Typing overwrites at the cursor (the stock editor
inserts and shifts the tail); the cursor is the inverse of the cell rather
than the stock solid `$97` tile; there is no up/down, caps, graphics or
inverse toggle yet. DEL and DEL LINE, cursor left/right and the 31-character
line limit behave as the gate requires. Insert-mode editing is a later
editor-polish item, not an M4 gate condition.

**Result.**
- `probes/synthetic-rom/m4_io.py`: **19/19** - PLOT set/unset/move/change,
  four quadrants in one cell, top-edge wrap, AT, AT row 23 error, INKEY
  0/53/13, BEEP 1303.6 T (401 us) half-period, glyph redefinition, DEL,
  DEL LINE, cursor left/right.
- `tests/test_rom_m4.py`: 17 tests; whole suite 164 tests.
- Screenshot: `screenshots/synton-m4-session.svg`.

**Commands.**

```
python3 tools/make_dict.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --split --lst build/synthetic.lst \
        --sym build/synthetic.sym --map build/synthetic.map --check
python3 probes/synthetic-rom/m4_io.py
python3 -m unittest tests.test_rom_m4 -v
```

**Gate.** Redefine a glyph from Forth and see it render; `PLOT` set/unset
verified by a pixel probe; `100 100 BEEP` measures a 401 us half-period;
`INKEY` returns 0/digits/ENTER. PASS.

## 10. Stage M5 — tape words **[implemented 2026-11-29]**

**Law.** `SAVE`/`LOAD` use the stock two-block format: the leader is 8192
pulses for the header and 1024 for the data block (`~2011 T` each), then two
sync pulses (601/791 T), then bytes MSB-first as two equal pulses per bit
(801 T for 0, 1591 T for 1), then a 917 T tail and a 1083 T gap. Each block
is `[marker][payload][xor checksum]`, marker `$00` for the header and `$FF`
for the data block. The 25-byte header is
`[type][name 10][length][start][current word][CURRENT][CONTEXT][VOCLNK]
[STKBOT]`, all little-endian.

**Implementation.**
- `P_SAVE` parses the filename with the interpreter's `word`, builds the
  header (type 0, start `$3C51`, length `HERE-$3C51`, our head cell at
  `$3C4C`, CURRENT/CONTEXT/VOCLNK/STKBOT), and writes the header and data
  blocks through `tape_pulse`.
- `P_LOAD` finds the leader, skips the sync pulses, reads the header, checks
  the marker, checksum and requested name, reads the data block to the
  header's start address, then restores the head cell and the four sysvars
  (`ADJUST_SPARE` moves the data stack to `STKBOT+12`).
- Both disable interrupts for the transfer. The writer trims the second half
  of each bit by 2 units and the last bit of each byte by 9, because that
  pulse also carries the next-byte setup; the reader measures every pulse
  with one fixed 41-T frame (pilot ~50 units, 1 ~41, 0 ~21).

**Result.**
- `probes/synthetic-rom/m5_tape.py`: **6/6** - SAVE decodes with
  `ace.tape.decode_blocks`/`split_blocks` (one file, name `TEST`, type 0,
  length 19, start `$3C51`, payload = the dictionary image); cold-boot LOAD
  runs `21 DOUBLE .` -> 42; the same file as a `.tap` round-trips through
  `tap_to_pulses`; a wrong name prints `?`.
- `tests/test_rom_m5.py`: 6 tests; the whole suite was 182 tests at M5.
- Screenshot: `screenshots/synton-m5-tape.svg`.

**Commands.**

```
python3 tools/make_dict.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --split --lst build/synthetic.lst \
        --sym build/synthetic.sym --map build/synthetic.map --check
python3 probes/synthetic-rom/m5_tape.py
python3 -m unittest tests.test_rom_m5 -v
```

**Gate.** SAVE → cold boot → LOAD → the word answers; the captured tape
parses with `ace.tape.tap_to_pulses` and the `.tap` container round-trips.
PASS. **T1 is complete here.**

## 11. Stage M6 — contract pinning (T2) **[implemented, hybrid]**

**Input.** `contract.json` (88 confirmed; review set empty after the M0
triage), and the M3–M5 kernel.

**Method adopted (2026-11-29):** load-time relocation plus a small physical
pin set. Physical pinning of all 88 code fields would require splitting the
kernel into dozens of relocatable sections (the largest pin-free run is under
1 KB); relocation gives the same T2 behaviour without that relink.

- `tools/make_fixups.py` reads `contract.json` and emits `src/fixups.asm`:
  stock code-field -> our code-field pairs (sorted, `$FFFF` sentinel; 89
  entries including headerless helpers) and three stock header-code values
  -> our code addresses.
- `FIX_DICT` in `src/kernel.asm` runs inside `LOAD` after the payload is read.
  It walks the dictionary top-down, translates header code values, parses
  colon threads and rewrites each stock cell. Operand-bearing words are skipped
  (LIT and stk-data, the latter a one-byte literal that changes alignment;
  BRANCH/?BRANCH; STRING with a 16-bit length; `(DO)` with no inline operand;
  `(LOOP)`/`(LEAVE)` with the stock one-byte-earlier offset base). The walk is
  bounded by STKBOT and validates length bytes, skips our own tapes (detected
  from the header code value), and stubs unresolved stock cells instead of
  letting them execute an unrelated address.
- Addresses whose cell falls in free ROM may be pinned instead: `src/pins.asm`
  lists `PIN <stock>, <our code>`; `build_rom.py --pins` resolves symbols,
  rejects overlaps with emitted bytes or other pins, and writes
  `build/synthetic.pins`. The dictionary now fills the ROM to the font, so no
  pin is active today; `F+` is relocated instead. The mechanism is kept for a
  layout pass that reserves a hole at a word boundary.
- Five M0 "internal" addresses are header bytes/literal data, not code fields;
  they are left untouched (documented in the generator's `NOISE` set).

**Gate — audit mode.** `probes/synthetic-rom/m6_audit.py`:

```
python3 probes/synthetic-rom/m6_audit.py build/synthetic.rom
```

It loads all 20 dictionaries through the synthetic ROM and checks that every
header code value is ours, every colon-thread cell resolves, no stock contract
reference remains, the pins point at our code, and every confirmed contract
address is accounted for. **PASS** on the retained collection.

---

## 12. Stage M7 — per-tape game acceptance **[implemented 2026-11-29]**

For each preserved tape: cold boot the synthetic ROM, `LOAD` the program,
enter it (`INS`/`P` per the cards), and compare against the stock captures in
`screenshots/` (43 SVGs are the oracle).

**Gate.** All 12 programs load and reach their first screen; screenshot diffs
pass (allow only timing-dependent pixels); no Error other than those the stock
ROM also raises.

`docs/gorillas/design-spec.md` §11 shows the harness pattern: a headless
driver with line injection, tape feed, SVG capture and a scripted run.

**Result.** `probes/synthetic-rom/m7_games.py` loads all 12 programs,
runs each entry, answers `SPEED?`, plays scripted keys and compares
ink/bbox with the stock SVGs.  **12 PASS, 0 PARTIAL, 0 FAIL**: 5 demos
(`stackdemo`, `jupiter`, `banner`, `worms`, `lunar`) and 7 games
(Bouncing Bill, ClaustroPhobia, Death Ride, Drunk Driver, Fire One,
Road Toad, Shell Shock).  Demos have no stock oracle and are judged on
running/changing the screen without reset; games use the ink oracle.
Shell Shock's stock "playing" capture is identical to its start screen,
so that oracle is weak.  Each game also runs the authentic card path (LOAD
the instruction card, `INS`/`B`, `FORGET` its oldest word, LOAD the game);
the ink metric stays on a separate direct reference load because the card
leaves custom glyphs and advances FRAMES, changing the startup animation.
The batch exposed and fixed `J` (`$1302`), the no-offset stock `LEAVE`,
`(+LOOP)` and the `DOES>` action-thread relocation.  Run time is ~12
minutes, so the batch stays a probe rather than a unit test.

---

## 13. Stage M8 — release packaging **[implemented 2026-11-29]**

**Deliverables.**
- MIT licence (`LICENSE`) and a clean-room authorship header at the top of
  `src/rom.asm` and `src/kernel.asm`.
- Release image md5 `9dc0b0fb6ed6fd19fc93b4f5bf36154f` (8192 bytes) plus the
  2×4K halves `build/synthetic-a.rom` / `build/synthetic-b.rom`.
- `docs/synthetic-rom/hardware.md`: EPROM/EEPROM options, socket order,
  programming and boot check.
- Docs pass: README status/matrix, milestone map, artifact and traceability
  tables.

**Acceptance (fresh clone).**

```
git clone <repo> && cd jupiter_ace
python3 tools/make_dict.py
python3 tools/make_fixups.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --pad --pins src/pins.asm \
        --pinmap build/synthetic.pins --map build/synthetic.map \
        --lst build/synthetic.lst --sym build/synthetic.sym \
        --split --check
python3 scripts/run_headless.py build/synthetic.rom --frames 120 --screen
```

The build is byte-identical (`--check`) and boots to the cursor; at the
prompt `1 2 + .` prints `3`.  The M6 audit passes on all 20 dictionaries; the
M3/M5/M6 checks are 34 OK, and the full suite is 236 tests OK (1 skipped).

---

## 14. Reproducibility

- **Deterministic.** No timestamps, no randomness, no external toolchain in
  the image. Two builds from the same source hash are byte-identical; the
  build prints the image md5.
- **Test matrix.** `python3 -m unittest discover -s tests` (emulator +
  assembler), the M0 extractor, the boot/kernel/IO/tape probes, and the M7
  game batch.
- **Fresh clone → image.**
  ```
  git clone <repo>
  python3 tools/make_dict.py && python3 tools/make_fixups.py
  python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
          --size 8192 --pad --pins src/pins.asm \
          --pinmap build/synthetic.pins --map build/synthetic.map \
          --lst build/synthetic.lst --sym build/synthetic.sym \
          --split --check
  python3 scripts/run_headless.py build/synthetic.rom --frames 120 --screen
  ```
- **Never committed:** the stock ROM, the listing, commercial tapes. The
  synthetic image and its listing are ours and are committed.

---

## 15. Traceability

| Requirement | Stage | Artifact | Test |
| --- | --- | --- | --- |
| T2 contract extracted | M0 | `contract.md/json` | extractor + 5-address spot check |
| No external toolchain | M1 | `tools/asm.py`, `build_rom.py` | `tests/test_asm.py` |
| Boots on stock + packs | M2 | `synthetic.rom` | boot probe, RAMTOP check |
| Forth system to `ok` | M3 | kernel | 40-line conformance |
| Editor, PLOT, BEEP, INKEY, char RAM | M4 | words | pixel/period/key probes, 19/19 |
| SAVE/LOAD round trip | M5 | tape words | tape probe, 6/6 |
| Stock addresses behave | M6 | pins + `synthetic.map` | audit-mode M0 |
| Games run | M7 | `m7_games.py` | 12/12 PASS; ink/bbox vs stock |
| Screen fidelity | post-M8 | `screen_conformance.py` | paired stock run: code grid + exact pixels |
| Corpus compatibility | post-M8 | `corpus_audit.py` | 128/169 dictionaries load; 0 unrelocated |
| Hardware + licence | M8 | 8K, 2×4K, `LICENSE`, `hardware.md` | fresh build boots; md5 recorded |

---

## 16. Open risks

1. ~~39 unconfirmed internals~~ **Triaged 2026-11-29.** None are real; all are
   instruction operands, name/header bytes, body cells or font data. N stays 88
   and the pin set needs no extra trampolines for them.
2. **Sysvar layout.** T2 keeps the stock block verbatim (addresses, not code).
   Confirm no tape writes outside it.
3. **Stock 1 KB.** T1 must fit ~900 bytes of dictionary; if it does not, the
   ROM still boots but the built-in dictionary is trimmed. (The in-house games
   need up to 3.7 KB and run on a 16 K pack.)
4. **Timing.** The emulator is frame-granular (the INT pulse is issued once per
   frame); a real machine raises it at a phase within the frame. Only matters
   if a tape measures interrupt phase.
5. **Legal.** The 1998 Boldfield clearance covers ROM distribution for
   emulators, not a derived ROM. The safe posture is the one used here: no
   copied bytes, our own licence, no brand marketing.

---

## 17. Change record

| Date | Change |
| --- | --- |
| 2026-11-29 | M0 complete: contract extracted from 20 dictionary files; N=88 (74 named + 14 internal), 39 review, 118 rejects; gate PASS; 5/5 spot check. |
| 2026-11-29 | M0 triage: all 39 review candidates rejected as operands/name bytes/body cells/font data; review set empty, N=88 unchanged. |
| 2026-11-29 | M1 complete: assembler + build driver + golden/behaviour tests; self-test blob 41 bytes md5 a7de5c8f...; fixed DD/FD `LD (IX+d),n` operand order in the core. |
| 2026-11-29 | M2 complete: 8 KB bootable skeleton (vectors, RAM probe, sysvars, CLS, font, IM1 scan, QUERY echo); md5 9cb3c5ab...; PASS=8 probe, 10 tests. |
| 2026-11-29 | M3 complete: 73-word Forth kernel (threading, headers, interpreter, compiler, control structures); 31/31 conformance, 17 tests; suite 146. |
| 2026-11-29 | M4 complete: AT/PLOT/BEEP/INKEY, shifted editor keys, char-RAM redefinition; 19/19 probe, 17 tests; suite 164. Fixed `?DUP` zero, PLOT mosaic inverse and the editor scroll order. |
| 2026-11-29 | M5 complete: SAVE/LOAD in the stock two-block pulse law, 25-byte header, dictionary chain/sysvar restore, .tap round-trip; 6/6 probe, 6 tests; suite 170. BSAVE/BLOAD/VERIFY deferred. |
| 2026-11-29 | M6 complete: 88-address contract relocated (84 relocated, 4 noise) via the generated FIX_TAB/CODE_TAB; all 20 dictionaries PASS the audit; 34 checks. Pins inactive (no free ROM slot). |
| 2026-11-29 | M7 complete: all 12 preserved programs pass (5 demos, 7 games). Fixed `J`, stock no-offset `LEAVE`, `(+LOOP)` and `DOES>` action-thread relocation; runner judges demos on running, games on ink/bbox. |
| 2026-11-29 | M8 complete: MIT licence + clean-room header; release image md5 `9dc0b0fb...`; 2×4K halves; hardware notes; fresh-clone build/boot verified. |
| 2026-11-29 | Screen conformance probe: paired stock/SYNTON runs with best-frame IoU and exact-frame counts. Bouncing Bill 0.918 with 59 identical frames; Shell Shock 75 identical frames; ClaustroPhobia seed-dependent (0.134); other archived oracles not reproducible. |
| 2026-11-29 | Paired reference frames committed (`screenshots/paired/`) with `--paired-dir` mode; Bouncing Bill's 96-pixel gap explained as a scroll-phase artifact (59 exact frames). |
| 2026-11-29 | Video stall model (TBD #2) added off by default with tests; `tools/rom_space.py` reports 0 free bytes before the font and keeps the `F+` pin inactive. |
| 2026-11-29 | Screen conformance now compares the 32×24 character-code grid (font-independent). Five games PASS at ≥0.975 (BILL 0.995, RIDE 0.996, SHOCK 0.997, ONE 0.977, PHOBIA 0.975); DRIVER 0.922 / TOAD 0.900 are PHASE (game-over/scroll timing). Paired codes committed. |
| 2026-11-29 | External corpus fetched (280 tape files, uncommitted). Fixed constant-dictionary relocation: FIX_DICT uses CODE_LOOKUP, so `$0FF5` dictionaries relocate; added PAD/PLOT/WORD/SAVE. Unknown headers 53→8, unknown cells 208→180; Hangman runs. |
| 2026-11-29 | SYNTON+ banked 16 KB support in the emulator (port `$1F`, two 8 KB banks, snapshot) with tests; design for font-in-bank-1 + monitor. |
| 2026-11-30 | SYNTON+ complete: banked 16 KB image with the font in bank 1, a bank-1 monitor (`D`/`R`), the corpus words, `BSAVE`/`BLOAD`, TZX conversion and a multi-header does-stub scan. |
| 2026-11-30 | Floating point in stock byte order (`F+`…`F.`, literals, `$1064` relocation), `SQRT`/`SIN`/`COS`/`TAN`; `BSAVE`/`BLOAD` moved to bank 1; corpus 128/169 loads, 1 unknown header, 126 cells; 8 KB release unchanged; 16 KB md5 `0110acd2...`; 220 tests. |
| 2026-11-30 | DIAG: menu-driven in-house Forth diagnostics/demo compiled through the stock ROM (`probes/diagnostics/`), committed as `build/diagnostics.tap`/`.tzx`; memory, screen, keyboard, sound, timing and ball demo; needs the 16K pack; 225 tests. |
| 2026-11-30 | SYNTON+ development image (`tools/build_16k.py --dev`): monitor `E`/`G`, dev-dictionary `[`/`]`, and a `$1108` → `C_2LITERAL` retarget for the manual `2literal.tap`; the release 16 KB image stays `0110acd2...`; 227 tests. |
| 2026-11-30 | Dev editor (8 KB `build/synthetic-dev.rom` + 16 KB `--dev`): insert mode, stock `$97`/`$C3`/`$C7` cursor tiles, caps/graphics/inverse, up/down to line ends; the 8 KB dev uses an RLE font at `$1D00`; release images unchanged; 236 tests. |
