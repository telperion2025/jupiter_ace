#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M3 conformance: ~30 Forth one-liners typed at the synthetic prompt.

One machine, one session: definitions persist, as on real hardware.  Each
line is typed through the keyboard matrix (plain and SYMBOL layers), then
the last screen row is checked for the expected output.

Usage: python3 probes/synthetic-rom/m3_conformance.py [--svg PATH]
"""
import argparse
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402
from ace.frontend import translate           # noqa: E402
from ace_drive import Ace                    # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")

# Extra symbol-layer keys the host map does not carry (typed as SYMBOL + key).
EXTRA = {'"': "P"}

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def press_char(m, ch):
    keys = translate(ch)
    if keys is None:
        keys = ("SYMBOL", EXTRA[ch])
    for k in keys:
        m.bus.key_down(k)
    m.run(5)
    for k in reversed(keys):
        m.bus.key_up(k)
    m.run(5)


def type_line(m, text):
    for ch in text:
        press_char(m, ch)
    press_char(m, "\r")
    m.run(70)


def row(m, r):
    s = bytes(m.bus.screen_text())
    return "".join(chr(b) if 32 <= b < 127 else " " for b in s[r * 32:(r + 1) * 32])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", default="")
    args = ap.parse_args()
    rom = bytes(assemble_file(SRC).data)
    m = AceMachine(rom)
    m.run(150)

    cases = [
        ("1 2 + .", "3"),
        ("5 DUP * .", "25"),
        (": SQ DUP * ;", "OK"),
        ("5 SQ .", "25"),
        ("-5 ABS .", "5"),
        (": A2 DUP 0< IF NEGATE THEN ;", "OK"),
        ("-7 A2 .", "7"),
        (": TIF IF 111 ELSE 222 THEN ;", "OK"),
        ("0 TIF .", "222"),
        ("1 TIF .", "111"),
        (": CNT 0 5 0 DO I + LOOP ;", "OK"),
        ("CNT .", "10"),
        ("42 VARIABLE X", ""),
        ("X @ .", "42"),
        ("7 CONSTANT SEVEN", ""),
        ("SEVEN .", "7"),
        (": BB BEGIN 1+ DUP 5 = UNTIL ;", "OK"),
        ("0 BB .", "5"),
        (': HI ." HELLO" ;', "OK"),
        ("HI", "HELLO"),
        ("( a comment ) 1 2 + .", "3"),
        ("10 3 /MOD . .", "31"),
        ("3 4 < .", "1"),
        ("4 3 < .", "0"),
        ("5 3 MAX . 5 3 MIN .", "53"),
        (": FACT DUP 2 < IF", ""),
        ("DROP 1 ELSE DUP 1- FACT *", ""),
        ("THEN ;", "OK"),
        ("5 FACT .", "120"),
        (": NN 10 0 DO I . LOOP ;", "OK"),
        ("NN", "0123456789"),
        ("0= .", ""),          # stack underflow not exercised; skip below
    ]
    # drop the last placeholder
    cases = cases[:-1]

    for text, want in cases:
        type_line(m, text)
        got = row(m, 22)
        check(text, want in got, got.strip())

    if args.svg:
        ace = Ace(rom)
        ace.m = m                      # capture the live session, not a fresh boot
        ace.svg(args.svg)

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
