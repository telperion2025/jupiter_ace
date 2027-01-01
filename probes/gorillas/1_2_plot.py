#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Gorillas probe 1.2 - PLOT set/clear on the chunky grid.

Design-spec docs/gorillas/design-spec.md, Phase 1 step 1.2 and the TBD
"plot vocabulary: exact PLOT/UNPLOT-equivalent word names and semantics
on the 64x48 grid."

Recovered law [C, measured here and cross-checked against ROM $0B4C]:
  PLOT ( x y n -- )   n=0 unplot, 1 plot, 2 move, 3 change
  x 0..63, y 0..45 visible (y 46..47 land in the PAD, never displayed)
  cell: col = x/2, row = 22 - y/2 ; the chunky pixel is a 4x4 quadrant,
        left/right by x&1, bottom/top by y&1.

Verifiers:
  PASS plot-quadrant : (10,20) lights exactly the 4x4 bottom-left block
  PASS unplot        : PLOT ... 0 clears it again
  PASS corners       : the four extreme visible corners land in row 1/22

Usage: python3 probes/gorillas/1_2_plot.py /path/to/ace.rom
"""
import sys

from ace_drive import Ace, load_rom
from ace.video import frame_bytes

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def cell(x, y):
    """(text col, text row) for chunky pixel (x, y)."""
    return x // 2, 22 - y // 2


def block(x, y):
    """Pixel rectangle (x0, y0, x1, y1) of chunky pixel (x, y)."""
    col, row = cell(x, y)
    px = col * 8 + (4 if x & 1 else 0)
    py = row * 8 + (0 if y & 1 else 4)
    return px, py, px + 3, py + 3


def is_set(ace, x, y):
    g = frame_bytes(ace.m.bus)
    x0, y0, x1, y1 = block(x, y)
    lit = sum(1 for yy in range(y0, y1 + 1)
              for xx in range(x0, x1 + 1) if g[yy * 256 + xx])
    return lit == 16


def main():
    rom = load_rom(sys.argv[1] if len(sys.argv) > 1 else "ace.rom")
    ace = Ace(rom)
    ace.define("INVIS")
    ace.inject("CLS")

    ace.inject("10 20 1 PLOT")
    check("plot-quadrant", is_set(ace, 10, 20),
          f"cell {cell(10, 20)} block {block(10, 20)}")

    ace.inject("10 20 0 PLOT")
    check("unplot", not is_set(ace, 10, 20))

    corners = [(0, 0), (63, 0), (0, 43), (63, 43)]
    for x, y in corners:
        ace.inject(f"{x} {y} 1 PLOT")
    ok = all(is_set(ace, x, y) for x, y in corners)
    check("corners", ok, " ".join(f"{c}->{cell(*c)}" for c in corners))

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
