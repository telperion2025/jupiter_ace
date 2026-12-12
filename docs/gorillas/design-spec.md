# Gorillas — Design Specification

> **Superseded (2026-12).**  GORILLAS has been retired and replaced by
> **CHIMPS** (`games/chimps.fth`, tape `build/games/chimps.tap`, card and
> acceptance in `games/`).  CHIMPS keeps the genre (two rooftop throwers,
> wind, angle and power, bananas, destructible buildings) but is its own
> game: chimp sprites drawn as redefined glyphs, a moon, a computer
> opponent that bisects its power, `FAST`, and frame-counter pacing.  The
> files named below (`gorillas.fth`, `build_game.py`, `play_game.py`,
> `run_game.py`, `build/gorillas.tap`, the `gorillas-0*.svg` screenshots)
> were removed; `probes/gorillas/ace_drive.py` and the Phase 1 probes
> remain.  This document is kept as the design and measurement record.

**Project:** *Gorillas* for the Jupiter Ace (artillery-duel game in Ace Forth)
**Parent project:** Jupiter Ace emulator (docs/jupiter-ace/design-spec.md); the emulator is the development and acceptance harness.
**Status:** Implemented 2026-11 (needs a 16 KB RAM pack; see §11). Source: `probes/gorillas/gorillas.fth`; build: `probes/gorillas/build_game.py`; acceptance: `probes/gorillas/play_game.py`. The Phase 1 probes are in `probes/gorillas/1_*.py`.
**Confidence marks:** [C] confirmed, [S] single-source/strong inference, [TBD] to settle before or during implementation
**Language doctrine:** Ace Forth on the stock ROM; ROM-resident `ASSEMBLER` for hot inner loops only if probes prove interpreted Forth too slow. No machine code before the measurement says so.
**Reference game:** the QBasic `GORILLAS.BAS` artillery duel (two gorillas on a skyline, thrown bananas, wind, destructible buildings) [S]. We clone the *mechanics*, not the code: everything is written from scratch in Ace Forth.

---

## 1. Game identity and scope

Two gorillas stand on a randomly-generated city skyline. Players take turns
entering an angle and a power; the thrown banana flies a wind-affected
parabola and explodes on impact, clearing a small crater of chunky cells.
A direct hit on the opposing gorilla wins the round. Destruction persists:
craters and collapsed buildings carry over between throws, so late-game
skylines become Swiss cheese.

**Scope:**
- Two human players, one keyboard, alternating turns. [S] (AI opponent: possible later, not v1.)
- One static screen; 6 rounds default; score line at the top.
- Stock 3 KB Ace as the primary target (1 KB user RAM budget, see §7); 16 K
  RAM pack as a documented luxury mode the GUI already supports.
- Sound on the CPU buzzer: throw, explosion, win fanfare.
- Distribution: a dictionary saved to .tap, loadable by the exact pipeline
  the emulator acceptance suite already proves (LOAD via emulated EAR).

**Out of scope v1:** colour (machine has none), smooth scrolling (none),
real rigid-body physics (blocks fall by rule, not simulation).

---

## 2. Playfield

- The 64×48 chunky PLOT grid is the world. [C] All positions, physics and
  collisions live in grid units; no pixel-level work.
- **Skyline:** bottom ~12 rows; buildings are filled block columns of random
  heights, generated per round from a seeded random source (§8 TBD: ROM
  `RND`-family word vs a frame-seeded LCG).
- **Gorillas:** one per side, standing on a rooftop, drawn as a 2×2-cell
  chunky sprite [S]; erase/redraw words parameterised by position. A
  redefined-glyph gorilla (the Daniel Leonard games' trick) is the polish
  path if 2×2 blocks read too coarsely. [TBD: sprite shape]
- **Sun:** one chunky sun, top-centre; flinches (glyph swap) for a few frames
  after a nearby explosion. [S]

---

## 3. Turn flow

1. Prompt `A?` — angle in degrees 0-90 (or 0-359 if underslung shots feel
   worth it [TBD]).
2. Prompt `P?` — power, 1-100.
3. Wind for this throw is displayed (random per throw, signed, 0-9).
4. Optional aiming preview: dotted first-N steps of the trajectory, redrawn
   as inputs change. [TBD: keep or cut for RAM; cut is acceptable]
5. Throw; flight animates; outcome resolves (§4-5); turn passes.

Input parsing reuses the ROM's number handling rather than a custom parser
wherever possible [S]; digit capture from the STATIN key-available loop
(the QUERY mechanism, already mapped in the emulator's Monitor work).

---

## 4. Physics

Integer arithmetic only (Forth cells are 16-bit signed):

```
x' = x + vx          vx' = vx + wind/N
y' = y - vy          vy' = vy - g          (y grows downward, grid units)
```

- Fixed-point if granularity demands it [TBD: sub-cell steps; default whole
  cells, N-step sub-position only if flight looks too chunky].
- Flight stops at: gorilla cells (hit), building/ground cell (impact),
  or leaving x-bounds (miss; classic Gorillas lets it wrap — **no wrap**,
  a miss ends the turn [S]).
- Trail: the flight leaves lit cells behind (the original's visual
  signature); cleared when the next throw begins. [S]

**Performance budget:** one physics step + one cell test + one PLOT per
iteration. Probe 1.3 measures interpreted-Forth step rate headlessly;
target ≥ 25 steps/s on the emulated 3.25 MHz machine. If below target,
the step word (only) becomes an `ASSEMBLER` code word. [S]

---

## 5. Impact and destruction

- Explosion clears a radius-2 disc of grid cells (buildings, trail, sun
  spared) and redraws the crater edge cells. [S]
- **Fall rule:** building cells with nothing beneath them fall one row per
  animation frame until supported; cells falling > 4 rows shatter (removed).
  Simple, readable, cheap. [S]
- Hit detection: explosion disc intersecting gorilla cells = round win.
- Collapsed cells become craters permanently for the round. [S]

---

## 6. Audio

One-bit BEEP events, driven through the ROM's own `BEEP` (the pitch/period
law is already acceptance-verified in the emulator, and the new host-audio
path makes them audible in the GUI): throw = short rising pair, explosion =
low long burst, win = three-note fanfare. [S]

---

## 7. Memory budget (the hard constraint)

- Stock machine: 1 KB user RAM for variables, stacks and the whole
  dictionary the game adds. World state is small (grid positions and a few
  counters; the screen store *is* the world — no shadow buffer).
- The dictionary: ~30 short words estimated. [S] Fitting stock 3 KB is a
  first-class acceptance target; if probes show it impossible, the spec
  downgrades to "16 K pack required" with the reason recorded. [TBD]
- No graphics buffers: PLOT state lives in screen/char RAM, the Ace's own
  mechanism. [C]

---

## 8. TBD ledger

- [TBD] Randomness: what does the stock ROM offer (`RND`/`?RND` naming and
  semantics)? Fallback: `frames`-seeded LCG word. Probe 1.5.
- [TBD] Plot vocabulary: exact `PLOT`/`UNPLOT`-equivalent word names and
  semantics on the 64×48 grid. Probe 1.2.
- [TBD] Key input words: ROM pattern for "wait for key, accumulate digits".
  Probe 1.4.
- [TBD] Sprite shape: 2×2 chunky blocks vs a redefined glyph. Probe 2.2
  screenshots decide.
- [TBD] Angle range (0-90 vs 0-359), sub-cell physics granularity,
  aiming-preview retention (RAM trade).
- [TBD] Interpreter speed: measured, not assumed (probe 1.3).

---

## 9. Acceptance targets (house pattern)

1. **Primitives:** each Phase 1 probe runs headless through the emulator
   and produces a screenshot proving the word behaved.
2. **Round trip:** the finished dictionary SAVEs to a blank .tap through
   the tkinter recorder, cold-boots, `LOAD GORILLAS` answers
   `Dict: GORILLAS OK`, `P` starts the game.
3. **Scripted game:** injected keys play a full two-throw scripted round
   (aim tuned by measurement) ending in a gorilla hit and the win screen;
   headless run + screenshots (white-on-black), per the screenshot
   collection's conventions.
4. **Stock machine:** all of the above on the 3 KB configuration.
5. Sound events fire at the right moments (speaker event capture asserts
   BEEP bursts after throw and impact).

---

## 10. Build ladder (microsteps)

Each step ends in a verifier (headless run, screenshot, or tape round
trip); no step builds on an unproven one.

- **Phase 1 probes:** 1.1 word-lifecycle (define/run/save/load);
  1.2 plot set/clear cells; 1.3 animation-rate measurement;
  1.4 key-capture pattern; 1.5 random source. Each retires a §8 TBD.
- **Phase 2 static scene:** 2.1 skyline generator; 2.2 gorilla sprite;
  2.3 sun.
- **Phase 3 input:** 3.1 angle; 3.2 power + wind; 3.3 aiming preview
  (cuttable).
- **Phase 4 flight:** 4.1 ballistics word + trail; 4.2 bounds/miss;
  4.3 explosion disc + fall rule.
- **Phase 5 game loop:** 5.1 turns/score/win; 5.2 BEEP events;
  5.3 polish (sun flinch, hit shatter).
- **Phase 6 packaging:** 6.1 SAVE via GUI blank-tape recorder;
  6.2 scripted acceptance run + screenshots; 6.3 README/knowledge.

---

## 11. Implementation record (2026-11)

**Status: complete and accepted on the emulator.** The ladder in §10 was
followed: each Phase 1 probe runs headless against the real ROM, then the
game was written as Ace Forth and accepted through the tape round trip.

### What shipped

| Piece | Where |
| --- | --- |
| Game source (246 logical lines, all <= 30 chars) | `probes/gorillas/gorillas.fth` |
| Compile + `SAVE` + smoke test | `probes/gorillas/build_game.py` |
| Cold-boot `LOAD` + scripted game + screenshots | `probes/gorillas/play_game.py` |
| Live compile/run/art dump for development | `probes/gorillas/run_game.py` |
| Shared headless driver (line injection, SVG, art) | `probes/gorillas/ace_drive.py` |
| Generated tape | `build/gorillas.tap` (2.9 KB dictionary, our own code) |
| Screenshots | `screenshots/gorillas-01-start.svg`, `-02-flight`, `-03-hit`, `-04-gameover` |

### Phase 1 probes (all PASS)

| Probe | Resolves | Result |
| --- | --- | --- |
| `1_1_word_lifecycle.py` | distribution pipeline | define/run/SAVE/cold-LOAD/rerun PASS |
| `1_2_plot.py` | PLOT vocabulary (§8) | `PLOT (x y n)`, n=0 unplot / 1 plot; 64 wide, y=0 at the bottom; cell = (x/2, 22-y/2), 4x4 quadrant |
| `1_3_speed.py` | interpreter speed | a physics-shaped step is ~58.5k T = 0.9 frames => ~56 steps/s, over the 25/s target |
| `1_4_key.py` | key input | `INKEY (-- code)` is non-blocking, 0 when idle, digits 48-57, ENTER 13; `BEGIN INKEY ?DUP UNTIL` is the whole primitive |
| `1_5_random.py` | randomness | the ROM has **no** RND; frames-seeded LCG `SEED @ 73 * 41 + 255 AND` is used |

### Recovered hardware/ROM facts used here

- **AT is `(row col)`**, valid for rows 0-22 only; row 23 (the input line)
  raises Error 9. Printing at row 23 via SCRPOS scrolls the screen.
- **PLOT y 46-47 is invisible**: those cells land in the PAD
  (store offsets 0x3E0-0x3FF), which the display never shows. The usable
  chunky grid is 64x46; row 0 of text is y=44-45 and is used for the
  status line.
- **`VARIABLE` takes an initial value**: `0 VARIABLE X`, not `VARIABLE X`.
- **`(` comments are not accepted at the top level** by this ROM; the
  source therefore carries no Forth comments.
- **Skyline indexing**: buildings are one per text column (32), while the
  chunky x is 0-63, so collisions index `SKY[x/2]`.

### Stock 3 KB: not achievable, recorded per §7

The finished game needs a **2,940-byte** dictionary (20 variables, 40
words, a 32-byte skyline and a 19-byte sine table). The stock machine has
about 900 bytes of user RAM above the system variables, and the build
aborts with ROM Error 1 at the twentieth variable. Per §7 the target
downgrades to "16 K pack required": the same binary runs on the emulated
16 K pack (`ram_pack_kb=16`), where RAMTOP is 0x8000 and the dictionary
sits at 0x3C51-0x47CD.

A stock build would need roughly 25 words and a single byte-array for
state; that is left as future work (the ram-pack path also matches the
tkinter GUI's documented luxury mode).

### Design notes

- **Physics** are integer only: position in 1/32 chunky pixels, velocity
  in 1/32 px/step, gravity 5, launch `v = power * sin(angle) / 128` with a
  19-entry 5-degree sine table (cos = sin(90-angle)). Wind is a launch
  velocity offset (`+/-6` px), not a per-step acceleration, because a
  per-step wind drifted the shot by up to 40 px.
- **Sprites** are 4x6 chunky PLOTs; the gorillas stand on a forced
  plateau (height 12) so they read against the skyline.
- **Explosions** clear a radius-2.4 disc (`dx^2 + dy^2 < 6`); the crater
  persists for the round. Two spec items are deliberately deferred from
  v1: the falling-block rule (§5) and the BEEP event layer (§6). Both are
  additive and do not change the accepted game loop.
- **Scoring** is first to 3. A direct hit on the opponent scores for the
  thrower; hitting your own gorilla scores for the opponent; turns
  alternate across rounds (the other player starts the next round).
- **Self-hits and misses** both resolve cleanly; the step counter (200)
  guards against a zero-power shot that never leaves its cell.

### Acceptance

`play_game.py` cold-boots the emulator, `LOAD`s `build/gorillas.tap`
through the emulated EAR line, reads the live skyline/wind from the
dictionary, aims by mirroring the game's own ballistics in Python, and
plays to a win. The recorded run finished **3-2 to player 1 in 5 shots**,
with `PASS load`, `PASS rounds`, `PASS game-over`.
