# Gorillas probes — Phase 1 log

Each probe retires design-spec TBDs or proves a pipeline step. All run
headless against the real ROM via the repo's `ace` package (never
committed with the ROM). PASS/FAIL summary lines per the harness
contract.

## 1.1 Word lifecycle — PASS 2026-11-27 (PASS=4 | FAIL=0)

`probes/gorillas/1_1_word_lifecycle.py`

- `: DOUBLE DUP + ;` defined on a booted machine; `21 DOUBLE .` → 42.
- `SAVE GORILLA` decoded to exactly one dictionary file named GORILLA.
- Cold machine: `LOAD GORILLA` → `Dict: GORILLA OK`.
- Loaded dictionary: `21 DOUBLE .` → 42.

Finding: the save/load/reload pipeline holds for our game dictionary;
no new facts. The lesson stock: the SAVE pilot needs ~16M T of run time
(~250 frames) before decoding, and the tape must be attached *after*
typing LOAD (or use mount/auto-play).
