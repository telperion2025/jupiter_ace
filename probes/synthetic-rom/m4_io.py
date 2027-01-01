#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M4 acceptance: the editor keys and the Ace I/O words.

One session exercises AT, PLOT (all four quadrants, set/unset/move/change),
BEEP (the 8*m us period law), INKEY (idle/held) and character-RAM
redefinition; a second machine checks the shifted editor keys (DEL, DEL
LINE, cursor left/right).  Everything is typed through the real keyboard
matrix and checked against the screen store / rendered pixels.

Usage: python3 probes/synthetic-rom/m4_io.py [--svg PATH]
"""
import argparse
import os
import statistics
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402
from ace.frontend import translate           # noqa: E402
from ace.video import frame_bytes            # noqa: E402
from ace_drive import Ace                    # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


# ---- driving the keyboard ------------------------------------------------
def press(m, keys, hold=7, gap=7):
    keys = (keys,) if isinstance(keys, str) else keys
    for k in keys:
        m.bus.key_down(k)
    m.run(hold)
    for k in reversed(keys):
        m.bus.key_up(k)
    m.run(gap)


def type_text(m, text):
    for ch in text:
        keys = translate(ch)
        if keys is None:
            raise ValueError(f"host map has no key for {ch!r}")
        press(m, keys)


def enter(m, settle=90):
    press(m, ("ENTER",))
    m.run(settle)


def line(m, text, settle=90):
    type_text(m, text)
    enter(m, settle)


# ---- reading the machine -------------------------------------------------
def text(m):
    s = bytes(m.bus.screen_text())
    return "".join(chr(b) if 32 <= b < 127 else " " for b in s)


def row(m, r):
    return text(m)[r * 32:(r + 1) * 32]


def block_lit(m, x, y):
    """Lit pixels (0..16) in the 4x4 chunky block of PLOT pixel (x, y)."""
    col, row_ = x // 2, 22 - y // 2
    px = col * 8 + (4 if x & 1 else 0)
    py = row_ * 8 + (0 if y & 1 else 4)
    g = frame_bytes(m.bus)
    return sum(1 for yy in range(py, py + 4)
               for xx in range(px, px + 4) if g[yy * 256 + xx])


def boot(rom):
    m = AceMachine(rom)
    m.run(150)
    return m


# ---- individual checks ---------------------------------------------------
def check_plot(m):
    line(m, "10 20 1 PLOT")
    check("PLOT set", block_lit(m, 10, 20) == 16 and m.bus.screen[12 * 32 + 5] == 0x97,
          f"cell {m.bus.screen[12 * 32 + 5]:02X}")

    line(m, "10 20 0 PLOT")
    check("PLOT unset", block_lit(m, 10, 20) == 0)

    line(m, "10 20 2 PLOT")
    check("PLOT move leaves the pixel", block_lit(m, 10, 20) == 0)

    line(m, "10 20 3 PLOT")
    check("PLOT change toggles on", block_lit(m, 10, 20) == 16)

    # Stock top edge: y=46/47 wrap to row 31 ($27E0), never displayed.
    line(m, "0 46 1 PLOT")
    check("PLOT top edge wraps", m.bus.screen[0x3E0] == 0x97,
          f"{m.bus.screen[0x3E0]:02X}")

    # Four quadrants of one cell, drawn by one word so the screen does not
    # scroll between them.
    for l in (": Q 10 20 1 PLOT", "11 20 1 PLOT", "10 21 1 PLOT",
              "11 21 1 PLOT ;"):
        line(m, l)
    line(m, "Q")
    lit = [block_lit(m, x, y) for x, y in ((10, 20), (11, 20), (10, 21), (11, 21))]
    check("PLOT quadrants", lit == [16, 16, 16, 16], f"{lit}")
    check("PLOT mosaic code", m.bus.screen[12 * 32 + 5] == 0x90,
          f"{m.bus.screen[12 * 32 + 5]:02X}")


def check_at(m):
    line(m, "5 10 AT 65 EMIT")
    check("AT (row col)", m.bus.screen[5 * 32 + 10] == ord("A"),
          repr(row(m, 5).rstrip()))

    line(m, "23 0 AT")
    check("AT row 23 errors", "?" in row(m, 22), repr(row(m, 22).rstrip()))


def check_inkey(m):
    line(m, ": DL 0 10000 0 DO LOOP ;")
    line(m, "DL INKEY .")
    check("INKEY idle is 0", "0" in row(m, 22), repr(row(m, 22).rstrip()))

    line(m, ": WK DL BEGIN INKEY")
    line(m, "?DUP UNTIL . ;")
    for key, want in (("5", "53"), ("ENTER", "13")):
        type_text(m, "WK")
        enter(m, settle=2)
        m.run(10)
        m.bus.key_down(key)       # hold through the delay and first poll
        m.run(60)
        m.bus.key_up(key)
        m.run(220)
        lines = [l.rstrip() for l in text(m).splitlines() if l.strip()]
        check(f"INKEY {key}", any(l.endswith(want) for l in lines[-3:]),
              repr(lines[-1]))


def check_beep(m):
    line(m, "100 100 BEEP")
    # Re-run it with the speaker tap attached: the tap is set after the
    # line is typed so the keystrokes do not pollute the edge list.
    for ch in "100 100 BEEP":
        press(m, translate(ch))
    edges = []
    m.bus.speaker_sink = lambda bus: edges.append((m.total_tstates, bus.speaker_level))
    enter(m)
    m.run(30)
    m.bus.speaker_sink = None
    deltas = [b[0] - a[0] for a, b in zip(edges, edges[1:])]
    halves = [d for d in deltas if 1000 < d < 1700]      # 4*m us at m=100
    mean = statistics.mean(halves) if halves else 0
    check("BEEP 8*m us period", 1280 <= mean <= 1325,
          f"{mean:.1f} T half = {mean / 3.25:.0f} us, {len(halves)} halves")


def check_char_ram(m):
    line(m, "255 11264 90 8 * + C!")       # glyph 'Z' row 0 = $FF
    check("char RAM write", m.bus.charram[90 * 8] == 0xFF,
          f"{m.bus.charram[90 * 8]:02X}")
    line(m, "90 EMIT")
    g = frame_bytes(m.bus)
    lit = sum(1 for xx in range(7 * 8, 8 * 8) if g[22 * 8 * 256 + xx])
    check("redefined glyph renders", lit == 8, f"{lit} pixels")


def check_editor(rom):
    for name, steps, want in (
        ("DEL", [("AB",), ("SHIFT", "0"), ("C",)], "AC"),
        ("DEL LINE", [("XYZ",), ("SHIFT", "1"), ("Q",)], "Q"),
        ("cursor left", [("AB",), ("SHIFT", "5"), ("X",)], "AX"),
        ("cursor right", [("AB",), ("SHIFT", "5"), ("SHIFT", "8"), ("X",)], "ABX"),
    ):
        m = boot(rom)
        for step in steps:
            if len(step) == 1:
                type_text(m, step[0])
            else:
                press(m, step)
        got = row(m, 23).rstrip()
        check(f"editor {name}", got.startswith(want), repr(got))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", default="")
    args = ap.parse_args()
    rom = bytes(assemble_file(SRC).data)

    m = boot(rom)
    check_plot(m)
    check_at(m)
    check_inkey(m)
    check_beep(m)
    check_char_ram(m)
    check_editor(rom)

    if args.svg:
        ace = Ace(rom)
        ace.m = m
        ace.svg(args.svg)

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
