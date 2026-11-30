# Development tree vs. public release

This repository is the **development tree**.  It is not a published release
and **no release is tagged here**.  The `v1.x` git tags are development
milestones; do not publish them as releases.

## What is in this tree and why

- The emulator, tools, SYNTON/SYNTON+ ROM sources, docs and tests.
- `resources/`: a small set of **period tape images** used only as
  acceptance fixtures by the M5/M7 and screen-conformance probes.  They are
  not part of a release and must not be redistributed on their own.
- `build/gorillas.tap` and `build/diagnostics.tap`/`.tzx`: **in-house**
  programs compiled from this tree's own Forth sources.  These are our
  code and stay in the public release.
- `build/synthetic-dev.rom` and `build/synthetic-16k-dev.rom` are
  **development-only** images (dev editor, monitor E/G, `2LITERAL` shim,
  RLE font in the 8 KB variant).  They are not release artifacts and are
  not pinned; `build/synthetic.rom` and `build/synthetic-16k.rom` remain
  the only pinned release images.
- `screenshots/`: generated captures used as conformance references.

The stock Jupiter Ace ROM is never committed; it is user-supplied and used
only as a behavioural oracle.

## Public release repository

A separate **public release repository** is exported from this tree.  It
contains the same code, ROM sources, docs and tests, but:

- **all period tape images are removed**:
  `resources/**/*.tap`, `resources/**/*.tzx`, `resources/*.TAP`; the
  in-house `build/gorillas.tap` and `build/diagnostics.*` stay;
- the weekly `games` CI job is removed (or guarded behind a user-supplied
  tape directory), because it needs those tapes;
- the image fingerprints and the tape-independent unit suite are unchanged.
  `tests/test_diagnostics_tap.py` always checks the committed tape's
  header/TZX; its end-to-end run skips when no stock ROM is supplied.

### Export procedure

1. Export a clean tree from the chosen commit (`git archive` or a copy).
2. Delete the tape binaries listed above.  Remove `resources/README.md`
   (it describes fixtures that no longer exist).  Keep
   `resources/jupiter-ace.md` and the per-game text/screenshots only if their
   provenance is cleared; otherwise drop the game directories as well.
3. Remove or guard the `games` job in `.github/workflows/ci.yml`.
4. Rebuild both images and verify the fingerprints:
   - 8 KB: `9dc0b0fb6ed6fd19fc93b4f5bf36154f`
   - 16 KB: `0110acd27a127780b0561e46fd3ead82`
5. Run `python3 -m unittest discover -s tests` (the unit suite does not
   need the stock ROM or the tape fixtures; the DIAG run test skips when
   no ROM is available, or set `ACE_ROM` to run it).  The SYNTON dev image
   and its tests are built from source and need neither.
6. Tag and publish the release **in the public repository**, not here.

## Why the split

The ROM and emulator are original work under the MIT licence (`LICENSE`).
The period software is not ours to redistribute; keeping it only in the
development tree lets the acceptance probes run locally without putting it
in the published artifact.
