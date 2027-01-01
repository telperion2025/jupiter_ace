#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Gorillas probe 1.4 - non-blocking key capture.

Design-spec docs/gorillas/design-spec.md, Phase 1 step 1.4 and the TBD
"key input words: ROM pattern for 'wait for key, accumulate digits'."

Recovered law [C, ROM $0BD3]: INKEY ( -- code ) polls the matrix with
KEY_SCAN, no debounce, and returns 0 when no key is down.  Digit keys
return ASCII '0'..'9'; ENTER returns 13.  That is the whole input
primitive the game needs - a BEGIN INKEY DUP UNTIL loop.

The wait loop is preceded by a short busy delay so the ENTER that
started the line is released before the first poll (otherwise INKEY
correctly reports the still-held ENTER).

Verifiers:
  PASS idle-zero : INKEY at rest returns 0
  PASS digit     : a held '5' returns 53 through a wait loop
  PASS enter     : a held ENTER returns 13

Usage: python3 probes/gorillas/1_4_key.py /path/to/ace.rom
"""
import sys

from ace_drive import Ace, load_rom

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def boot(rom):
    ace = Ace(rom)
    ace.define("INVIS")
    ace.inject("CLS")
    ace.define(": DELAY", "0 2000 0 DO", "LOOP ;")
    return ace


def main():
    rom = load_rom(sys.argv[1] if len(sys.argv) > 1 else "ace.rom")

    ace = boot(rom)
    ace.inject("DELAY INKEY .")
    check("idle-zero", "0" in ace.text()[:80], ace.text()[:40].strip())

    for key, want in (("5", "53"), ("ENTER", "13")):
        ace = boot(rom)
        ace.define(": WK DELAY", "BEGIN INKEY", "?DUP UNTIL . ;")
        ace.feed("WK", settle=2)
        ace.m.run(50)               # let DELAY finish and the poll start
        ace.m.bus.key_down(key)
        ace.m.run(6)
        ace.m.bus.key_up(key)
        ok = ace.wait_idle(8000)
        got = ace.text().split()
        check(key.lower(), ok and want in got, f"screen={got[:4]}")

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
