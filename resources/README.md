# resources/

Reference material.  See `NOTICE.md` first: the period files here are
kept for historical accuracy, the emulator does not need them, and rights
holders can ask for their removal.

- `jupiter-ace.md` - the curated list of reference sources.
- `ROM/ace.rom` - the standard 8 KB Ace ROM (md5
  `db6efdfd82cebdfbb493d85b1a5efc3c`), the behavioural oracle for SYNTON.
  Scripts that take a `<rom.bin>` argument can be pointed at it.
- `AceDemo-001/`, `BouncingBill-086/`, `ClaustroPhobia-087/`,
  `Death-Ride-089/`, `Drunkdriver-088/`, `FireOne-091/`, `RoadToad-092/`,
  `ShellShock-093/`, `wrd.TAP` - period tapes, used by the period checks
  (`probes/synthetic-rom/m0_contract.py`, `m7_games.py`,
  `screen_conformance.py`) and by `scripts/capture_tape.py` and
  `scripts/make_screenshots.py`.

The acceptance fixtures are our own software, built from this tree:

- `build/games/*.tap` - thirty in-house games with instruction cards
  (`games/`, see `games/README.md`), on a 16K Ace;
- `build/demos/demos.tap` - five in-house demos on one tape (`demos/`,
  see `demos/README.md`), on a stock 3K Ace;
- `build/diagnostics.tap`/`.tzx` - the DIAG suite.

All of them load on the stock ROM and on SYNTON.  For ad-hoc audits of
the wider catalogue use the external corpus at `../jupiter_ace-corpus/`
(`tools/fetch_corpus.py`).
