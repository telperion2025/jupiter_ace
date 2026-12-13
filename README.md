# Jupiter Ace Emulator (Python)

[![CI](https://github.com/telperion2025/jupiter_ace/actions/workflows/ci.yml/badge.svg)](https://github.com/telperion2025/jupiter_ace/actions/workflows/ci.yml)

> **Development repository — not a release.**  This is the working tree, not
> a published release; the separate **public release repository** is
> exported from it.  The acceptance fixtures are in-house games, demos
> and programs (`games/`, `demos/`, `build/games/`, `build/demos/`, DIAG).
> Period tapes and the stock ROM are kept under `resources/` **for
> historical accuracy only**: the emulator does not need them (it runs on
> SYNTON), and rights holders can ask for removal (`resources/NOTICE.md`).
> The `v1.x` git tags here
> are development milestones, not release tags; no release is tagged in this
> repository.  See `RELEASING.md`.

From-scratch emulator of the standard Jupiter Ace (Jupiter Cantab, 1982):
Z80A @ 3.25 MHz, 8 KB ROM (Ace Forth), 3 KB internal RAM in a
partially-decoded map with CPU/video-priority mirrors, 32×24 monochrome
display with a RAM-resident (fully redefinable) 128-glyph character set,
40-key rubber keyboard, CPU-driven buzzer, 1500-baud cassette.

House conventions: spec before code, `[C]/[S]/[TBD]` confidence marks in
`docs/jupiter-ace/design-spec.md`, Python (stdlib-only core), macOS/Linux
targets, md5-verified ROMs (the stock ROM is kept in `resources/ROM/` for
historical accuracy only; SYNTON, built from `src/`, needs no stock ROM).

**Current state (2026-12-12):** stock-compatible 8 KB release image
`4c54910ec88161cee0a340a27684c439`; optional banked 16 KB SYNTON+ image
`7777f04c6b2db6cf78fae87aec25d9ef` (monitor, floating point,
`SQRT`/`SIN`/`COS`/`TAN`, `BSAVE`/`BLOAD`, TZX; not a release);
thirty in-house games and five in-house demos on tape, passing on the
stock ROM and on SYNTON;
**290 tests OK** (2 skipped);
corpus 128/169 loads, 1 unknown header, 126 unknown cells.  The
chronological status log follows.

Status:
- **Stage 0/1 complete:** z80 core (shared with the TRS-80 Model III
  project; ZEXDOC/ZEXALL-clean as of the 2026-11-29 re-base, including the
  `LD (nn),HL` two-byte store fix), Ace memory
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
- **Stage 3 (logic complete):** character-RAM redefinition and the chunky
  `PLOT`/`UNPLOT` paths, verified against the real ROM by
  `probes/stage3_chars.py` (10/10: `C!` glyph redefinition, `$2800`/`$2C00`
  mirror alias, normal and inverse rendering, PLOT set/unset/quadrants/
  corners). Screenshot: `screenshots/stage3-char-ram-plot.svg`.
- **Video timing (TBD #2, resolved from the schematic):** a CPU access
  through the video-priority mirrors (`$2400`, `$2C00`) waits until the
  beam leaves the display part of the line: 0 T in the border, up to
  128 T at the left edge of a display line. On by default
  (`AceMachine(video_wait=False)` turns it off). SYNTON addresses its tape
  variables through the `$23xx` alias so its SAVE/LOAD pulses never wait. Lines are 208 T and
  frames 312 lines = 64896 T. Pinned by `tests/test_machine_stall.py`;
  derivation and sources in the design spec, ledger #2 and #9.
- **Stage 6 (logic complete):** RAM packs (0/16/32/48K). The decoder is
  open bus above the mounted size, the ROM's RAMTOP/SP probe follows the
  pack, Forth can read/write expansion RAM, `ALLOT` grows the dictionary
  past the stock 1 KB, and the 3.7 KB CHIMPS dictionary loads and starts
  on a 16K pack. `probes/stage6_packs.py` (14/14); the mirror-priority
  wait is modelled from the schematic (TBD #2, resolved).
- **Stage 4 (logic complete):** cassette codec (`ace/tape.py`) with the
  tape law measured from the real ROM's write routine at $1820: pilot
  2011T (8192 header / 1024 data pulses), sync 601/791T, bits 801/1591T
  as two pulses each MSB-first, tail 917T, gap 1083T, checksum = XOR of
  the data bytes. ROM-driven acceptance: boot -> `VARIABLE MINE` ->
  `SAVE TEST` -> captured port tones decode back to the exact dictionary
  bytes; WAV round-trip passes. Five Z80 core bugs found via lockstep
  diffing against a golden core are fixed with regression tests (the
  last, DD/FD `LD r,(IY+d)` touching IYL instead of the real L, was
  zeroing every tape byte).
- **Stage 5 (logic complete):** speaker + tape input. The speaker is
  driven by BOTH 0xFE port directions (IN pushes the diaphragm in, OUT
  pushes it out — ROM BEEP loop at $0BAF; `m n BEEP` → period 8·m µs,
  verified: `100 100 BEEP` measures 401 µs). The tape-input (EAR)
  signal is bit 5 of the port read (the ROM's edge loop RRA-rotates
  before testing — trap: bit 4 is the V key). Full
  SAVE→tape→LOAD round trip passes through the ROM's own routines
  (`acceptance_stage5.py`, needs a user-supplied ROM).
- **Stage 5+ / preserved software:** .TAP container support
  (tap_blocks / tap_to_pulses; marker folded away, re-inflated from block
  parity; checksum covers all data). **Acceptance target 4 achieved:**
  Bouncing Bill (1983) LOADs from the preserved .TAP through the
  emulated EAR line and runs to its LEVEL 1 screen; every .tap in
  resources/ parses with a valid checksum. All six preserved game tapes
  load and run through their authentic sequences (12 programs: the
  instruction-card program via INS then B, the game itself via uppercase
  P, SPEED? prompts answered where asked; SPACE is BREAK, Error 3).
  Screenshots in screenshots/ show instruction cards, gameplay, and
  game-over screens for all six games; capture_tape.py regenerates them.
- **GORILLAS → CHIMPS:** the from-scratch artillery duel that used to live
  in `probes/gorillas/` was retired and replaced by CHIMPS, one of the
  in-house games below.  Its design record stays in
  `docs/gorillas/design-spec.md`; its Phase 1 probes (word lifecycle,
  PLOT, speed, INKEY, RNG) and the shared harness `ace_drive.py` remain.
- **ROGACE (complete, 3K Ace + 16K pack, on tape):** a from-scratch Rogue
  clone in clean-room Z80 machine code (`rog/rogace.asm`, not Forth). On a
  3K Ace with the 16K RAM pack, `LOAD ROGACE` then `ROGACE` (about a minute
  of tape, `build/rogace.tap` / `.tzx`; stock ROM and both SYNTON builds).
  The title page gives a random dungeon each game (key-press timing, R and
  FRAMES), or type a dungeon number and ENTER to replay one; at the end,
  `n` starts a new game and `q` returns to Forth with the screen restored.
  While it runs it never touches the ROM: direct keyboard-matrix polling
  and screen-RAM writes, about 50 ms of drawing per move. It covers the
  full core-spec: seeded dungeons (3×3 room slots, 30×21 playfield, 32-col
  message/status law), 26-monster ladder with depth-scaled spawns, greedy
  chase AI, steal/drain/randwalk specials, melee both ways with exp/levels,
  weapons/armour/potions/scrolls/wands/rings/food, 8-slot pack with a
  letter-selection inventory screen, hunger with faint/starve, hidden
  traps (darts, trap doors), hp regeneration, stairs, the depth-26 amulet
  of Yendor and the win screen; plus fog of war (lit rooms, remembered
  map, monsters only in view), searching for traps, unidentified
  potions/scrolls/wands/rings with per-game names, and throwing. Verified
  against a byte-exact Python twin of the PRNG and game logic:
  `tests/test_rogace.py` (65 tests) boots the real image on the emulator
  harness and compares every screen frame; `tests/test_rogace_tape.py`
  checks the tape layout and LOADs and plays it from tape on SYNTON (and
  the stock ROM with `ACE_ROM`). Ace keys: hjkl/yubn move, SPACE rest,
  s search, t throw, g/a descend/ascend, i/w/o/f/r/z/p/e commands, a..h
  pack letters, x cancel, q quit. No save game: a game is one sitting.
- **In-house games (complete, 16K pack):** eight original Ace Forth games
  replace the period tapes as acceptance fixtures (`games/`, see
  `games/README.md`): SPRING (jumper), COILS (snake), TRAILS (light-trail
  duel), SWERVE (twisting road), DEPTHS (submarine), CROSSING (road and
  river), FLATTEN (city bomber) and CHIMPS (rooftop banana duel against a
  friend or the Ace), each with an instruction card on the
  same tape (`LOAD CARD`, `CARD`, `FORGET CARD`, `LOAD <game>`, `RUN`).
  `games/build_games.py` compiles them through the stock ROM; SWERVE, DEPTHS
  and CROSSING add Z80 code words with `DEFINER CODE DOES> CALL ;`.
  `games/play_games.py` passes all eight on the stock ROM and on SYNTON.
  They found five SYNTON bugs, now fixed: relocation stopped at `$4000`
  (16K-pack dictionaries hung), a stock `DOES>` child skipped its action
  thread (new `P_DODOES`), `ROT` returned `( a c b )` instead of
  `( b c a )`, `.` left out the stock trailing space, and `PICK`/`ROLL`
  counted from 0 where the stock Ace counts from 1.  The period tapes were removed from
  `resources/`; the 12-program batch passed on the fixed ROM before they
  went.
- **Diagnostics/demo tape (in-house, 16K pack):** a menu-driven Forth
  suite (`probes/diagnostics/diag.fth`) covering a `$2800` memory test,
  screen/glyph/PLOT checks, an INKEY code viewer, a BEEP scale and siren,
  frame timing, and a bouncing-ball demo. `build_diag.py` compiles it
  through the stock ROM and writes `build/diagnostics.tap`/`.tzx`.
  `LOAD DIAG` then `DIAG`. The compiled dictionary is ~2 KB, so the stock
  3K machine reports Error 10; use the 16K pack. The tape is our own code
  and stays in the public release.
- **In-house demos (stock 3K Ace):** five original Ace Forth demos on one
  tape, our own replacements for the five programs on the period
  demonstration tape (`demos/`, see `demos/README.md`): BASES (number
  bases with `<# # #>`), SPIRO (rolling-circle figures with `PLOT`), QUILT
  (a patchwork animated purely by rewriting character RAM), RAIN
  (raindrops, splashes and a tally) and CHIMES (eight chimes in inverse
  video with `BEEP`).  Each is under 800 bytes and runs on an unexpanded
  Ace; `demos/play_demos.py` passes all five on the stock ROM and on
  SYNTON, from `build/demos/demos.tap`.
- **Project SYNTON, M5 complete:** the clean-room replacement ROM is a
  working Forth with tape I/O, so T1 is complete. `probes/synthetic-rom/
  m0_contract.py` LOADs all 20 dictionary files from the preserved tapes and
  confirms **88 ROM code-field references** (74 named + 14 internal), so T2
  via pinning is viable; the in-repo Z80 assembler and build driver are in
  `tools/`. `src/rom.asm` + `src/kernel.asm` build an 8 KB image with RST
  vectors, RAM probe, sysvars, CLS, 1 KB font, IM1 keyboard scan, a 79-word
  dictionary, an interpreter and a compiler (IF/ELSE/THEN, BEGIN/UNTIL,
  DO/LOOP). M4 adds `AT`, `PLOT` (the stock 64x48 chunky grid), `BEEP`
  (8*m us), `INKEY`, character-RAM redefinition and the shifted editor keys;
  M5 adds `SAVE`/`LOAD` in the stock two-block tape law with the 25-byte
  header, and the captured tape round-trips through `.tap`. **31/31** M3
  conformance, **19/19** M4 I/O probe, **6/6** M5 tape probe, **182** tests.
  Screenshots: `screenshots/synton-m2-boot.svg`, `-echo.svg`,
  `-m3-session.svg`, `-m4-session.svg`, `-m5-tape.svg`. See
  `docs/synthetic-rom/`.
- **Project SYNTON, M6 complete (relocation contract):** the clean-room
  replacement ROM answers the preserved tapes' ROM references. `src/
  fixups.asm` (generated by `tools/make_fixups.py`) maps the live stock
  code-field addresses to our own words, plus three header-code
  translations (DOCOLON, body-address, does>). Our `LOAD` walks the loaded
  dictionary and rewrites header code fields and thread cells in place. It
  understands the stock thread forms: LIT and stk-data (a one-byte literal,
  which shifts alignment), BRANCH/?BRANCH, STRING with a 16-bit length,
  `(DO)` with no inline operand, and `(LOOP)`/`(LEAVE)` with the stock
  one-byte-earlier offset base. It skips its own tapes (detected from the
  header code value) and stubs any unresolved stock ROM-range cell instead
  of letting it execute an unrelated address. Physical pinning is supported
  by `build_rom.py --pins` (overlap-checked, `build/synthetic.pins`), but no
  slot is free now: the dictionary runs to the font at `$1C00`, so `F+` is
  relocated rather than pinned.
  Twenty-three stock words were added (`CLS`, `QUERY`, `LINE`, `PICK`,
  `ROLL`, `U<`, `U*`, `D+`, `CALL`, `LEAVE`, `BLOAD`, `F+`, `ABORT`, `FAST`,
  `SLOW`, `INVIS`, `VLIST`, pictured numeric). `CLS` preserves the rest of
  the input line, `TYPE` takes `(addr len)`, and `QUERY` returns to its
  caller after one line. The character ROM now includes the stock eight
  block patterns at `$00-$1F` (four copies), so PLOT and the games render.
  **Acceptance:** `probes/synthetic-rom/m6_audit.py` loads all 20 preserved
  dictionaries and checks every relocated header/thread cell and contract
  coverage. ClaustroPhobia loads as `PHOBIA`, prints the Speed prompt, and
  draws its full-screen maze after `3`.
- **M7 (complete):** `probes/synthetic-rom/m7_games.py` is the batch
  runner. It loads each program from the tape, runs its entry, answers the
  Speed prompt, plays keys and compares ink/bbox with the stock SVG
  oracles. Supporting stock semantics landed with it: `FORGET`; the
  `CALL $0FF0` CODE-word stub (a shim runs the machine-code body directly);
  stock `(DO)` with no inline operand; stock `(LOOP)`/`(+LOOP)` and
  `BRANCH`/`?BRANCH` offset bases; `LEAVE` with no inline offset; and the
  `$104B` one-byte literal.  Earlier matrix: only Road Toad passed; the
  other games loaded and drew partially.
  The headerless `$129F`/`$12A4` conflict is resolved (stock one-pop = no-op).
  A second core bug is fixed: `?BRANCH` only consumed its inline offset when
  taken, so the not-taken path executed the offset as a thread cell and
  jumped to 0; Bouncing Bill no longer resets. Headerless branch
  operands (`$1271`/`$1288`/`$128D`) were being stubbed as unknown cells;
  the walker now treats the whole `$1271-$128D` cfa range as branch-like.
  Bouncing Bill and ClaustroPhobia stay running and draw. Game matrix:
  **7 PASS** (Bouncing Bill, ClaustroPhobia, Death Ride, Drunk Driver,
  Fire One, Road Toad, Shell Shock), 0 FAIL. Three fixes closed the last
  gaps: stock `$133C` is `(+LOOP)` (signed step), stock `$1316` LEAVE has
  no inline offset and forces the loop counter to the limit, and stock
  `J` (`$1302`, outer loop index) was missing from relocation. Shell Shock
  now draws its terrain and survives the bomb/quit path. The demo tape
  exposed a loader bug: a `DOES>` word's inline `CALL $0FF0` stub inside
  its `DEFINER` body was retargeted to the CODE-word fast path instead of
  `DOBODY`, and the action thread was never walked. The loader now walks
  `DEFINER` bodies, retargets the stub and relocates the action thread.
  M7 batch: **12 PASS** (5 demo programs + 7 games), 0 PARTIAL, 0 FAIL.
  Each game also runs the authentic instruction-card path (`LOAD` card,
  `INS`/`B`, `FORGET` its oldest word, `LOAD` game); the ink metric uses a
  separate direct reference load because the card changes glyphs/timing.
- **Project SYNTON, M8 complete (release):** the clean-room ROM is packaged
  under the MIT licence (`LICENSE`), with a clean-room authorship header in
  `src/rom.asm`/`src/kernel.asm`.  `build/synthetic.rom` is 8192 bytes, md5
  `9dc0b0fb6ed6fd19fc93b4f5bf36154f`; `build/synthetic-a.rom` and
  `build/synthetic-b.rom` are the 4 KB halves for the stock two-socket
  layout.  `docs/synthetic-rom/hardware.md` covers EPROM/EEPROM options and
  the boot check.  A fresh clone rebuilds byte-identically and boots in
  `run_headless.py`; the M6 audit and the full test suite still pass
  (the suite is 236 tests at the time of writing).
- **Screen conformance (post-release):** `probes/synthetic-rom/
  screen_conformance.py` runs the stock ROM and SYNTON through the same
  script and compares pixels **and** the 32×24 character-code grid (the
  latter is font-independent).  Five games reach ≥0.975 code equality:
  BILL 0.995 (58 pixel-identical frames), RIDE 0.996, ONE 0.986, SHOCK
  0.997 and PHOBIA 0.975.  DRIVER (0.922) and TOAD (0.900) differ only in
  animation/lifecycle phase (game-over timing, scores, one-column scroll).
  Pixel-exact text screens are bounded by the clean-room font.  Paired
  stock/SYNTON references are committed under `screenshots/paired/`, and
  `--paired-dir` compares without the stock ROM; see
  `docs/synthetic-rom/conformance.md`.  `inhouse_conformance.py` does the
  same for our own software (the five demos and seven original games,
  references in `screenshots/conformance/`): 9 PASS and 3 PHASE (RAIN
  0.926, TRAILS 0.895, FLATTEN 0.944: the same screen at a different
  moment of the animation).  CI runs both on every push.
- **External corpus (post-release):** the jupiter-ace.co.uk software archive
  was fetched into an external, uncommitted corpus (280 tape files).  Auditing
  every `.tap` dictionary found a real loader bug: dictionaries whose newest
  word is a constant (`$0FF5`) were misclassified as ours and not relocated.
  FIX_DICT now uses `CODE_LOOKUP`; `PAD`, `PLOT`, `WORD` and `SAVE` were also
  mapped.  Unknown headers fell 53→8 and unknown cells 208→180; Hangman now
  loads and runs.  See `docs/synthetic-rom/corpus.md`.
- **SYNTON+ (complete):** a banked 16 KB image (8 KB window, bank latch on
  port `$1F`) with the font in bank 1 and a bank-1 monitor.  Bank 0 uses
  `$1C00-$1FFF` for `MON` and the corpus words `0>`, `VIS`, `ASCII`, `IN`,
  `OUT`, `DNEGATE`, `I'`, `RETYPE`.  `MON` enters the monitor (`D` dump,
  `R` return to Forth).  `tools/build_16k.py` builds
  `build/synthetic-16k.rom` (md5 `0110acd2…`); `tests/test_monitor16.py`
  covers the font copy, monitor, `MON`, `0>` and a `BLOAD` round trip.
  Separate dev images (`build/synthetic-dev.rom` 8 KB and
  `build/synthetic-16k-dev.rom` 16 KB, unpinned) add monitor `E`/`G`,
  dev-dictionary `[`/`]`, a targeted `2LITERAL` (`$1108`) compatibility
  path, and the editor work: insert mode, stock `$97`/`$C3`/`$C7` cursor
  tiles, caps/graphics/inverse, and up/down to the line ends.  The 8 KB
  dev image stores an RLE font at `$1D00` to make room.  Release images
  are unchanged (`tests/test_synton16_dev.py`, `tests/test_editor_dev.py`).
  SYNTON+ also adds `BSAVE`/`BLOAD`, TZX conversion
  (`ace.tape.tzx_to_pulses`), a multi-header does-stub scan, and a complete
  stock-compatible floating point: `F+`, `F-`, `F*`, `F/`, `FNEGATE`, `INT`,
  `UFLOAT`, `F.`, `SQRT`, `SIN`, `COS`, `TAN`, and literals such as `1.5`,
  `.001` and `1.5E-3` (`tests/test_float16.py`).  The 16 KB corpus audit: 128/169 loads (failures
  are tape-side), 1 unknown header (`2LITERAL`) and 126 unknown cells
  (down from 180 on 8 KB).
  Design in `docs/synthetic-rom/synton-plus.md`.


## Layout

```
z80/core.py           Z80 CPU core (bus-agnostic, shared with TRS-80 project)
ace/memory.py         AceBus: partially-decoded map, mirrors, echoes, packs,
                      keyboard matrix + port law
ace/machine.py        AceMachine: CPU + bus + 50 Hz frame scheduler w/
                      interrupt pulse, snapshots
run_headless.py       Boot a ROM image headless, dump state/screen
ace/tape.py           cassette codec: encode/decode, events->pulses, WAV bridge
ace/video.py          32x24 -> 256x192 pixel renderer (inverse video)
ace/frontend.py       pygame frontend (lazy import; testable loop)
ace/audio.py          buzzer -> host audio (SpeakerTap render + pygame.mixer
                      playback; silent no-op without pygame)
ace/tkfrontend.py     tkinter front-end: RAM packs, tapes (.tap/.wav in,
                      blank-tape recording out), state snapshots,
                      screenshots, pause/turbo -- stdlib-only
tests/                unittest suite (no stock ROM required; includes
                      test_float16.py, test_monitor16.py, test_machine_bank.py)
acceptance_stage5.py   real-ROM acceptance: BEEP + SAVE->LOAD round trip
                      (ROM supplied by you, md5-verified)
docs/jupiter-ace/     design spec with TBD ledger
resources/            source list, plus the stock ROM and period tapes kept
                      for historical accuracy (see resources/NOTICE.md)
screenshots/          pixel-exact SVG captures (Bouncing Bill acceptance set
                      + all six preserved games: cards, gameplay, game-overs)
screenshots/paired/   paired stock/SYNTON best frames + JSON for conformance
screenshots/conformance/ stock code-grid references for the in-house demos
                      and games, with SYNTON's matching frames
demos/                five in-house demos (3K Ace), build and play scripts
make_screenshots.py   Bouncing Bill screenshot generator (user ROM + tape)
run_game_shots.py     screenshot helpers (type_line / press / svg_shot)
capture_tape.py       authentic-sequence game capture driver (user ROM + .tap)
probes/gorillas/      shared headless harness (ace_drive.py) and the
                      Phase 1 ROM-law probes (the game became CHIMPS)
rog/                  ROGACE: the Rogue clone in clean-room Z80 (rogace.asm)
tests/test_rogace.py  ROGACE battery: byte-exact twin, 65 tests, real image
tests/test_rogace_tape.py  ROGACE tape: layout, drift, LOAD and play
tools/build_rogace_tape.py builds build/rogace.tap/.tzx (no ROM needed)
probes/diagnostics/   DIAG: menu-driven Forth diagnostics/demo, build script
probes/synthetic-rom/ SYNTON M0-M8: contract, boot, Forth, I/O, tape,
                      contract-audit, screen-conformance and corpus audits
tools/asm.py          in-repo Z80 assembler (SYNTON M1)
tools/build_rom.py    ROM build driver (image, listing, symbols, pins, 2x4K split)
tools/rom_space.py    free-space and pin-address report from the listing
tools/fetch_corpus.py fetch the external software archive (not committed)
tools/build_16k.py    build the 16K banked image (monitor, float, tape, font)
src/rom16.asm         SYNTON+ bank 0 (same kernel, font moved to bank 1)
src/kernel16.asm      SYNTON+ primitives (0>, VIS, IN, OUT, DNEGATE, MON,
                      BSAVE/BLOAD, float wrappers and literals)
src/float.asm         SYNTON+ floating point / SQRT / SIN / COS / TAN
src/tape16.asm        SYNTON+ BSAVE/BLOAD (bank 1)
src/dict16.asm        generated dictionary for SYNTON+ (94 words)
src/fixups16.asm      generated relocation tables for SYNTON+
tools/make_fixups.py  generate the stock -> SYNTON relocation tables
src/selftest.asm      assembler self-test source (41 bytes, runs on the core)
src/rom.asm           SYNTON M2-M8 ROM: vectors, boot, editor, keyscan
src/kernel.asm        SYNTON M3-M8 kernel: NEXT, primitives, interpreter,
                      compiler, control words, AT/PLOT/BEEP/INKEY, SAVE/LOAD,
                      stock-compatibility words, LOAD relocation
src/dict.asm          generated dictionary (71 words + helper cfas; tools/make_dict.py)
src/fixups.asm        generated relocation tables (tools/make_fixups.py)
src/pins.asm          physical contract pins (M6)
src/monitor.asm       SYNTON+ bank-1 monitor (16 KB variant)
src/font.asm          generated 1 KB character set (tools/make_font.py)
src/font_rle.asm      RLE font for the 8 KB dev image (tools/make_font_rle.py)
LICENSE               MIT licence for the emulator, tools and SYNTON ROM
RELEASING.md          development tree vs. public release repository
games/                in-house games: Forth sources, cards, tape builder,
                      acceptance run (games/README.md)
build/games/          the game tapes (.tap/.tzx, our own code)
build/synthetic.rom   SYNTON release image (8 KB, our own code)
build/synthetic-a.rom / -b.rom   2x4K halves for stock ROM sockets
build/synthetic-16k.rom / .sym   banked SYNTON+ image and bank-0 symbols
build/synthetic-dev.rom / .sym     8 KB dev variant (dev editor; unpinned)
build/synthetic-16k-dev.rom / .sym  dev variant (monitor E/G, 2LITERAL, editor; unpinned)
docs/synthetic-rom/   clean-room replacement ROM: spec, milestones,
                      build-process (production book), contract, hardware,
                      release, screen-conformance, corpus and SYNTON+ notes
build/diagnostics.tap / .tzx   DIAG diagnostics/demo dictionary (our own code)
```

## Running

```
python -m unittest discover -s tests -v          # tests
python run_headless.py <rom.bin> --frames 120 --screen
python3 acceptance_stage5.py <rom.bin>   # BEEP + SAVE->LOAD round trip
python3 probes/synthetic-rom/m6_audit.py build/synthetic.rom  # contract audit
python3 probes/synthetic-rom/screen_conformance.py --stock-rom <rom.bin>  # screen diff
python3 tools/fetch_corpus.py                    # external archive -> ../jupiter_ace-corpus
python3 probes/synthetic-rom/corpus_audit.py ../jupiter_ace-corpus/catalog.json
python3 tools/rom_space.py build/synthetic.lst   # free bytes before the font
python3 tools/build_16k.py                       # SYNTON+ 16 KB banked image
python3 tools/build_16k.py --dev                 # 16 KB dev: monitor E/G, 2LITERAL, editor
python3 tools/build_8k_dev.py                    # 8 KB dev: editor, RLE font
python3 tools/make_font_rle.py                   # regenerate the dev RLE font
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --pad --pins src/pins.asm \
        --pinmap build/synthetic.pins --map build/synthetic.map \
        --lst build/synthetic.lst --sym build/synthetic.sym \
        --split --check
python -m ace.frontend <rom.bin> --scale 2     # window (needs pygame)
python -m ace.tkfrontend <rom.bin> --scale 2    # GUI (tkinter, stdlib-only)
python -m ace.tkfrontend --self-test            # headless GUI-logic battery

# ROGACE (3K Ace + 16K pack; LOAD ROGACE, then ROGACE)
python3 tools/build_rogace_tape.py     # build/rogace.tap + .tzx
python3 tests/test_rogace.py           # 65-test twin battery (~1.5 min)
python3 -m unittest tests.test_rogace_tape   # tape LOAD + play (~3 min)

# In-house games (16K pack; the stock ROM is needed only to rebuild)
python3 games/build_games.py <rom.bin>         # compile + SAVE -> build/games/
python3 games/play_games.py                    # acceptance on SYNTON
python3 games/play_games.py <rom.bin>          # ... and on the stock ROM

# DIAG (needs the 16K pack; ROM is user-supplied)
python3 probes/diagnostics/build_diag.py <rom.bin>   # compile + SAVE + smoke
ACE_ROM=<rom.bin> python3 -m unittest tests.test_diagnostics_tap

# In-house demos (stock 3K Ace; the stock ROM is needed only to rebuild)
python3 demos/build_demos.py resources/ROM/ace.rom   # compile + SAVE
python3 demos/play_demos.py                    # five demos on SYNTON
python3 demos/play_demos.py resources/ROM/ace.rom    # ... and on stock

# In-house screen conformance against the committed stock references
python3 probes/synthetic-rom/inhouse_conformance.py \
        --paired-dir screenshots/conformance
python3 probes/synthetic-rom/inhouse_conformance.py \
        --stock-rom resources/ROM/ace.rom --write-refs screenshots/conformance
```

CI (`.github/workflows/ci.yml`) runs the unit suite, a deterministic
`--check` rebuild, font-independent screen-conformance comparisons of
SYNTON against the committed stock references (the period tapes in
`resources/` and the in-house demos and games, four parallel jobs), the
demo tape on SYNTON (`demos/play_demos.py`), the thirty game tapes on
SYNTON (`games/play_games.py`, six parallel jobs) and the M6 relocation
audit, with SVG screens uploaded as artifacts, on every push and pull
request.

The stock ROM image must be exactly 8192 bytes (the 2×4 KB EPROM pair
concatenated) and match md5 `db6efdfd82cebdfbb493d85b1a5efc3c` (the
standard ROM set); `resources/ROM/ace.rom` is that image.

## Licence

MIT — see `LICENSE`.  The emulator, tools and the SYNTON replacement ROM
are original work.  The stock ROM image and the period tapes and
screenshots are not covered by this licence: they are kept for historical
accuracy only, the emulator does not need them, and rights holders can ask
for their removal (`resources/NOTICE.md`).  The replacement ROM is a
functional reimplementation at the addresses the preserved software
expects, not a copy of the original code.  There is no affiliation with,
or endorsement by, the Jupiter Ace brand owner.
