#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Gorillas probe 1.5 - random source for skyline, wind and gorilla spots.

Design-spec docs/gorillas/design-spec.md, Phase 1 step 1.5 and the TBD
"randomness: what does the stock ROM offer (RND/?RND naming and
semantics)? Fallback: frames-seeded LCG word."

Result: the stock ROM has no RND word at all (the dictionary table in
docs/jupiter-ace/design-spec.md and a walk of the ROM headers agree), so
the fallback is used: a 16-bit LCG masked to a byte, seeded from the
system FRAMES clock so every session differs.

    VARIABLE SEED
    : RND  SEED @ 73 * 41 + 255 AND DUP SEED ! ;
    : RANGE ( n -- 0..n )  RND SWAP 1+ MOD ;
    : SRND  15403 @ SEED ! ;      \\ FRAMES low word

Verifiers:
  PASS range      : 24 draws of RANGE 9 are all 0..9
  PASS variation  : at least 6 distinct values in 24 draws
  PASS seed-clock : the seed comes from FRAMES, not a constant

Usage: python3 probes/gorillas/1_5_random.py /path/to/ace.rom
"""
import sys

from ace_drive import Ace, load_rom

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def main():
    rom = load_rom(sys.argv[1] if len(sys.argv) > 1 else "ace.rom")
    ace = Ace(rom)
    ace.define("INVIS")
    ace.inject("CLS")
    ace.define("0 VARIABLE SEED")
    ace.define(": RND SEED @ 73 * 41 +", "255 AND DUP SEED ! ;")
    ace.define(": RANGE RND SWAP", "1+ MOD ;")
    ace.define(": SRND 15403 @ SEED ! ;")
    ace.define(": DRAW", "SRND 0 24 0 DO", "9 RANGE . LOOP ;")

    ace.inject("DRAW")
    vals = [int(t) for t in ace.text().split() if t.isdigit()]
    check("range", len(vals) == 24 and all(0 <= v <= 9 for v in vals),
          f"{vals[:12]}")
    check("variation", len(set(vals)) >= 6,
          f"{len(set(vals))} distinct in {len(vals)}")

    # FRAMES advances, so a second SRND after time passes differs.
    ace.define(": SHOW SRND", "SEED @ . ;")
    ace.inject("SHOW")
    a = ace.text().split()[-1]
    ace.m.run(200)
    ace.inject("SHOW")
    b = ace.text().split()[-1]
    check("seed-clock", a != b, f"seed {a} -> {b} after 200 frames")

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
