# Screen conformance — live stock/SYNTON comparison

`probes/synthetic-rom/screen_conformance.py` goes beyond the M7 ink/bbox
check.  It runs the stock ROM and SYNTON through the same tape/card/keys
script and compares rendered frames.

The stock ROM is user-supplied and never committed, so this probe is local;
CI keeps the synthetic-only M7 batch.

## Why best-frame, not same-frame

Both ROMs execute the same game code, but their inner interpreters do not
run at the same speed: the game loop advances a different number of
iterations per 50 Hz frame.  The same post-entry frame number therefore
lands on different game phases.  The probe captures every frame and takes
the best-matching frame (pixel intersection-over-union), and separately
counts frames that are byte-identical between the two runs.

## Flows

- **Bouncing Bill** uses the direct flow: `LOAD BILL`, fix `FRAMES`, enter
  `P`, sample the level animation.  Its archived screenshot set came from
  that flow.
- **The six other games** use the card flow that produced their archived
  screenshots (`capture_tape.py`): `LOAD` card, `INS`, `B`, `FORGET` the
  card's oldest word, `LOAD` game, entry, `SPEED?` answer, then the
  scripted key rounds.

## Results (2026-11-29)

| Program | Flow | Stock vs SVG | SYNTON vs SVG | Paired exact frames | Status |
| --- | --- | ---: | ---: | ---: | --- |
| BILL | direct | 1.000 | 0.918 | 59 | **PASS** |
| PHOBIA | card | 1.000 | 0.134 | 0 | **PARTIAL** |
| RIDE | card | 0.708 | 0.703 | 0 | ORACLE |
| DRIVER | card | 0.516 | 0.037 | 2 | ORACLE |
| ONE | card | 0.275 | 0.192 | 0 | ORACLE |
| TOAD | card | 0.856 | 0.487 | 0 | ORACLE |
| SHOCK | card | 0.001 | 0.002 | 75 | ORACLE |

- **Stock vs SVG** is the stock ROM's own best IoU against the archived
  screenshot.  If it is below 0.99 the archived capture is not reproducible
  from the same script, so it cannot judge SYNTON (`ORACLE`).
- **SYNTON vs SVG** uses the same best frame.
- **Paired exact** counts non-blank frames that are *byte-identical* between
  the stock and SYNTON runs under the same script.

## Interpretation

- **Bouncing Bill is essentially conformant.**  The stock run reproduces its
  archived playing screen exactly (1.000), SYNTON reaches 0.918, and 59
  frames are pixel-identical between the two ROMs.
- **ClaustroPhobia draws the same amount of ink but a different maze**
  (0.134, zero identical frames) although the stock oracle is exact.  The
  maze seed appears to come from memory the kernels initialise differently;
  this is a seed/state difference, not an AT/PLOT coordinate bug (ink and
  bbox agree).  Locating the game's seed variable is the next step.
- **Shell Shock matches stock in 75 frames** even though its archived
  "playing" screenshot is actually the start screen, so the SVG comparison
  is meaningless there.  The paired run is the useful signal.
- The RIDE / DRIVER / ONE / TOAD oracles are not reproducible from this
  script (stock baselines 0.28–0.86), so their SVG IoUs are inconclusive.
  RIDE's paired IoU (0.703) is essentially the stock baseline (0.708).

## Conclusions

1. Paired live capture is the reliable conformance method; archived SVGs are
   too timing-sensitive for most games.
2. SYNTON can render pixel-identical frames to stock (BILL, SHOCK), so the
   video/PLOT/character pipeline is sound.
3. Remaining screen differences are game-state differences (seeds, loop
   phase), not rendering primitives.
4. Next: recapture oracles in paired stock+SYNTON runs, and find the maze
   seed for ClaustroPhobia.

## Running

```
python3 probes/synthetic-rom/screen_conformance.py \
    --stock-rom /path/to/ace.rom [--only BILL,PHOBIA] \
    [--min-iou 0.75] [--svg-dir build/conformance]
```

Exit status is nonzero for `PARTIAL` rows; `ORACLE` rows are reported but do
not count as a SYNTON failure.
