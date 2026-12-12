# resources/

This directory now holds only `jupiter-ace.md`, the curated list of
reference sources.  The repository no longer carries any period tapes.

The acceptance fixtures are our own software, built from this tree:

- `build/games/*.tap` - seven in-house games with instruction cards
  (`games/`, see `games/README.md`), compiled through the stock ROM;
- `build/gorillas.tap` and `build/diagnostics.tap`/`.tzx` - Gorillas and
  the DIAG suite.

All of them load on the stock ROM and on SYNTON, and none needs anything
from outside the repository except a user-supplied stock ROM to rebuild.

The older probes that replay specific period tapes (`m0_contract.py`,
`m7_games.py`, `screen_conformance.py` with `--stock-rom`,
`capture_tape.py`, `make_screenshots.py`) still need those tapes: put your
own legally obtained copies here under the paths they name.  Do not commit
them.  For ad-hoc audits use the
external corpus at `../jupiter_ace-corpus/` (`tools/fetch_corpus.py`).
