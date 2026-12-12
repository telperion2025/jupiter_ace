# Development tree vs. public release

This repository is the **development tree**.  It is not a published release
and **no release is tagged here**.  The `v1.x` git tags are development
milestones; do not publish them as releases.

## What is in this tree and why

- The emulator, tools, SYNTON/SYNTON+ ROM sources, docs and tests.
- `build/games/*.tap`/`.tzx` (seven games with instruction cards, see
  `games/README.md`), `build/gorillas.tap` and
  `build/diagnostics.tap`/`.tzx`: **in-house** programs compiled from this
  tree's own Forth sources.  These are our code, are the acceptance
  fixtures, and stay in the public release.
- `resources/`: only the curated source list.  The period tape images that
  used to live here were removed when the in-house games replaced them as
  fixtures; the probes that replay specific period tapes need a
  user-supplied copy.
- `build/synthetic-dev.rom` and `build/synthetic-16k-dev.rom` are
  **development-only** images (dev editor, monitor E/G, `2LITERAL` shim,
  RLE font in the 8 KB variant).  They are not release artifacts and are
  not pinned; `build/synthetic.rom` and `build/synthetic-16k.rom` remain
  the only pinned release images.
- `screenshots/`: generated captures used as conformance references.
  Many are captures of **period software** (cards, gameplay) and of the
  stock ROM, made before the in-house games existed.

The stock Jupiter Ace ROM is never committed; it is user-supplied and used
only as a behavioural oracle.

## Public release repository

A separate **public release repository** is exported from this tree.  It
contains the same code, ROM sources, docs and tests, but:

- the period-software screenshots are dropped unless their provenance is
  cleared (the tree no longer carries any period tapes, so nothing else
  needs removing);
- the image fingerprints, the unit suite and the CI jobs are unchanged.
  The `games` job runs the in-house tapes, which ship in the release.
  `tests/test_diagnostics_tap.py` always checks the committed tape's
  header/TZX; its end-to-end run skips when no stock ROM is supplied.

### Export procedure

1. Export a clean tree from the chosen commit (`git archive` or a copy).
2. Keep the period-software screenshots (and `screenshots/paired/`, which
   the `conformance` CI job reads) only if their provenance is cleared;
   otherwise drop them and that job.
3. Rebuild both images and verify the fingerprints:
   - 8 KB: `142fe59f7e6a7530edcc2bf47c6cdcaa`
   - 16 KB: `74938cdb4b6db1774f085bd25e9e50b0`
4. Run `python3 -m unittest discover -s tests` (the unit suite does not
   need the stock ROM or the tape fixtures; the DIAG run test skips when
   no ROM is available, or set `ACE_ROM` to run it).  The SYNTON dev image
   and its tests are built from source and need neither.  Run
   `python3 games/play_games.py` for the in-house tapes on SYNTON.
5. Tag and publish the release **in the public repository**, not here.

## Why the split

The ROM and emulator are original work under the MIT licence (`LICENSE`).
The period software is not ours to redistribute, so the acceptance fixtures
are now our own games; what remains of the period material is screenshots.
