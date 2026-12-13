# Development tree vs. public release

This repository is the **development tree**.  It is not a published release
and **no release is tagged here**.  The `v1.x` git tags are development
milestones; do not publish them as releases.

## What is in this tree and why

- The emulator, tools, SYNTON/SYNTON+ ROM sources, docs and tests.
- `build/games/*.tap`/`.tzx` (thirty games with instruction cards, see
  `games/README.md`), `build/demos/demos.tap`/`.tzx` (five demos, see
  `demos/README.md`) and `build/diagnostics.tap`/`.tzx`: **in-house**
  programs compiled from this tree's own Forth sources.  These are our code, are the acceptance
  fixtures, and stay in the public release.
- `resources/`: the curated source list, plus the standard Ace ROM
  (`ROM/ace.rom`) and the period tapes, kept **for historical accuracy**
  under the notice in `resources/NOTICE.md`: the emulator does not need
  them, and rights holders can ask for their removal.
- `build/synthetic-dev.rom` and `build/synthetic-16k-dev.rom` are
  **development-only** images (dev editor, monitor E/G, `2LITERAL` shim,
  RLE font in the 8 KB variant).  They are not release artifacts and are
  not pinned; `build/synthetic.rom` and `build/synthetic-16k.rom` remain
  the only pinned release images.
- `screenshots/`: generated captures used as conformance references.
  Some are captures of **period software** (cards, gameplay) and of the
  stock ROM (covered by the same notice); `screenshots/conformance/` holds
  the references for our own demos and games.

The stock Jupiter Ace ROM is kept in `resources/ROM/` for historical
accuracy and used only as a behavioural oracle; SYNTON and every in-house
check run without it.

## Public release repository

A separate **public release repository** is exported from this tree.  It
contains the same code, ROM sources, docs, tests and fixtures:

- the period material (stock ROM, period tapes, their screenshots and
  `screenshots/paired/`) ships too, with `resources/NOTICE.md`: it is kept
  for historical accuracy, the emulator does not need it, and rights
  holders can ask for its removal (then drop the files named and the
  `conformance (period tapes)` CI job);
- the image fingerprints, the unit suite and the CI jobs are unchanged.

### Export procedure

1. Export a clean tree from the chosen commit (`git archive` or a copy).
2. Check `resources/NOTICE.md` lists every period file that ships, and
   that no removal request is outstanding.
3. Rebuild both images and verify the fingerprints:
   - 8 KB: `42f909310c53378c503a54590c2e2dd8`
   - 16 KB: `dcb8c041f4496f1fd99abb33dc545aa5`
4. Run `python3 -m unittest discover -s tests` (the unit suite does not
   need the stock ROM; the stock-ROM runs of the DIAG and ROGACE tapes
   use `resources/ROM/ace.rom` and skip only if it has been removed).  The SYNTON dev image and its
   tests are built from source.  Run `python3 games/play_games.py` and
   `python3 demos/play_demos.py` for the in-house tapes on SYNTON.
5. Tag and publish the release **in the public repository**, not here.

## Why the split

The ROM and emulator are original work under the MIT licence (`LICENSE`).
The period software and the stock ROM are not ours, so the acceptance
fixtures are our own games and demos; the period material is kept beside
them for historical accuracy only, under `resources/NOTICE.md`.
