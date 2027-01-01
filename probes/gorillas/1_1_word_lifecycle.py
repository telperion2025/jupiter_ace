#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Gorillas probe 1.1 - word lifecycle on the real ROM.

Design-spec docs/gorillas/design-spec.md, Phase 1 step 1.1: define a
word, run it, SAVE the dictionary, cold-boot a second machine, LOAD the
dictionary back through the emulated EAR line, and run the word again.
This re-proves the game's whole distribution pipeline with OUR word in
the dictionary, not the acceptance suite's.

Verifiers:
  PASS define-run          : DOUBLE defined, 21 DOUBLE . prints 42
  PASS save                : the SAVE tone decodes to exactly one
                             dictionary file named GORILLA
  PASS load                : cold machine LOADs it, Dict: GORILLA OK
  PASS rerun               : the loaded word still answers 42

Usage: python3 probes/gorillas/1_1_word_lifecycle.py resources/ROM/ace.rom
The ROM image is md5-checked against the standard Ace set.  A PASS/FAIL summary line is printed last.
"""
import hashlib
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from ace.machine import AceMachine            # noqa: E402
from ace import tape                         # noqa: E402
from ace.frontend import translate           # noqa: E402

ROM_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def type_line(m, text):
    """Type one line into the machine with realistic key timing."""
    for ch in text:
        keys = translate(ch)
        for k in keys:
            m.bus.key_down(k)
        m.run(10)
        for k in reversed(keys):
            m.bus.key_up(k)
        m.run(8)
    for k in translate("\r"):
        m.bus.key_down(k)
    m.run(10)
    for k in reversed(translate("\r")):
        m.bus.key_up(k)
    m.run(12)


def screen_text(m):
    t = bytes(m.bus.screen_text())
    return t.decode("ascii", "replace")


def screen_lines(m):
    """Non-blank screen content as a single lowercased string."""
    return screen_text(m).lower()


def main():
    rom_path = sys.argv[1] if len(sys.argv) > 1 else "ace.rom"
    rom = open(rom_path, "rb").read()
    if hashlib.md5(rom).hexdigest() != ROM_MD5:
        print("warning: ROM md5 is not the standard Ace set", file=sys.stderr)
    ROM = rom

    # ---- 1. define the word and run it -------------------------------
    m1 = AceMachine(ROM)
    m1.run(120)
    type_line(m1, ": DOUBLE DUP + ;")
    type_line(m1, "21 DOUBLE .")
    m1.run(15)
    text = screen_lines(m1)
    check("define-run", "42" in text, "screen: " + text[768 - 64:768].strip())

    # ---- 2. SAVE GORILLA, decode the tape ----------------------------
    events = []
    m1.bus.audio_sink = lambda bus, port: events.append(
        (m1.total_tstates, bus.tape_level))
    type_line(m1, "SAVE GORILLA")
    m1.run(400)          # the header pilot alone is ~16M T
    pulses = tape.events_to_pulses(events)
    files = tape.split_blocks(tape.decode_blocks(pulses))
    check("save", len(files) == 1 and
          files[0][0][1:11].strip().upper() == b"GORILLA",
          f"{len(files)} file(s) decoded, name "
          f"{files[0][0][1:11].strip() if files else '-'!r}")

    # ---- 3. cold machine LOADs the tape ------------------------------
    m2 = AceMachine(ROM)
    m2.run(120)
    type_line(m2, "LOAD GORILLA")
    m2.bus.set_tape_input(pulses)
    m2.run(400)
    text = screen_lines(m2)
    check("load", "dict: gorilla" in text and "ok" in text,
          "loader said: " + " ".join(
              [ln.strip() for ln in screen_text(m2).splitlines()
               if ln.strip()][-2:]))

    # ---- 4. the loaded word still works ------------------------------
    type_line(m2, "21 DOUBLE .")
    m2.run(15)
    text = screen_lines(m2)
    check("rerun", "42" in text,
          "screen: " + text[768 - 64:768].strip())

    passed = sum(1 for r in results if r)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
