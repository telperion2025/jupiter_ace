# Notice: period material in this repository

This repository keeps some period Jupiter Ace material **for historical
accuracy**: so the emulator and SYNTON can be checked against the software
and ROM the machine actually shipped with, and so anyone can reproduce
those checks.

| What | Where |
| --- | --- |
| The standard Jupiter Ace 8 KB ROM (md5 `db6efdfd82cebdfbb493d85b1a5efc3c`; Jupiter Cantab, 1982) | `resources/ROM/ace.rom` |
| The Ace demonstration tape and its notes and pictures | `resources/AceDemo-001/` |
| Seven 1983 game tapes (Bouncing Bill, ClaustroPhobia, Death Ride, Drunk Driver, Fire One, Road Toad, Shell Shock) | `resources/*-08x/`, `resources/*-09x/` |
| A small word-list tape | `resources/wrd.TAP` |
| Screenshots of that software running, and paired stock/SYNTON references | `screenshots/` (`01`-`07`, the six game prefixes), `screenshots/paired/` |

**The emulator does not need any of it.**  It runs on SYNTON, the
clean-room replacement ROM built from `src/` (`build/synthetic.rom`), and
the project's own software (`games/`, `demos/`, DIAG, ROGACE) is the
acceptance fixture set.  Nothing in the build, the unit suite or the
in-house checks depends on these files; the period checks
(`screen_conformance.py`, `m7_games.py`, `m0_contract.py`) use them.

The ROM image is byte-identical to the standard ROM set (it matches the
canonical md5); it was assembled from the public reconstruction of Geoff
Wearmouth's annotated listing.  The tapes are the copies preserved by the
Jupiter Ace archive (jupiter-ace.co.uk).

These files are not covered by this repository's MIT licence; their
rights stay with their owners.  **If you hold the rights to any of them and
want it removed, open an issue on this repository or contact the
maintainer, and it will be taken down.**
