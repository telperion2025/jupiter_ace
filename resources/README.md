# Development tape fixtures

The tape images in this directory are **period software used only as
acceptance fixtures** by the development tree:

- `AceDemo-001/` and the seven game directories feed the M7 preserved-program
  batch (`probes/synthetic-rom/m7_games.py`);
- `BouncingBill-086/` also feeds the paired screen-conformance captures;
- `wrd.TAP` is a small miscellaneous type-in fixture.

They are **not part of the public release**.  The public release repository is
exported without the `.tap`/`.tzx`/`.TAP` binaries; see `../RELEASING.md`.

Rules for this directory:

- Do not add commercial tapes here without recorded permission.  Use the
  external corpus at `../jupiter_ace-corpus/` for ad-hoc audits instead.
- The unit test suite is tape-independent; only the optional probes
  (`m7_games.py`, `screen_conformance.py`) need these files.
- If a test starts depending on a file here, make it construct its own
  synthetic tape so the public release can still run the suite.
