#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Stage 3 acceptance: character-RAM redefinition + PLOT/UNPLOT.

The Ace's character generator is ordinary RAM at $2C00 (video-priority
mirror) / $2800 (CPU-priority mirror).  This probe redefines a glyph from
Forth with C!, renders it in normal and inverse video, checks the mirror
alias, then exercises the stock PLOT paths on the 64x48 chunky grid.

Usage: python3 probes/stage3_chars.py /path/to/ace.rom [--svg PATH]
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace_drive import Ace, load_rom          # noqa: E402
from ace.video import frame_bytes            # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


# ---- chunky-grid geometry (stock law; see probes/gorillas/1_2_plot.py) ----
def cell(x, y):
    return x // 2, 22 - y // 2


def block_lit(ace, x, y):
    col, row = cell(x, y)
    px = col * 8 + (4 if x & 1 else 0)
    py = row * 8 + (0 if y & 1 else 4)
    g = frame_bytes(ace.m.bus)
    return sum(1 for yy in range(py, py + 4)
               for xx in range(px, px + 4) if g[yy * 256 + xx])


def find_cell(ace, code):
    s = ace.screen()
    for i, b in enumerate(s):
        if b == code:
            return i // 32, i % 32
    return None


def glyph_cell_lit(ace, row, col):
    g = frame_bytes(ace.m.bus)
    return sum(1 for xx in range(col * 8, col * 8 + 8)
               if g[row * 8 * 256 + xx])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default="ace.rom")
    ap.add_argument("--svg", default="")
    args = ap.parse_args()

    rom = load_rom(args.rom)
    ace = Ace(rom)
    ace.inject("CLS")

    # ---- character-RAM redefinition ----------------------------------
    # 'Z' = 90; its 8 glyph bytes live at 0x2C00 + 90*8 = 11984.  Write
    # $FF to the first row, then read it back through the CPU-priority
    # mirror at 0x2800.
    ace.inject("255 11264 90 8 * + C!")
    check("char-RAM write", ace.m.bus.charram[90 * 8] == 0xFF,
          f"$2C{90 * 8 % 0x100:02X} = {ace.m.bus.charram[90 * 8]:02X}")
    ace.inject("10240 90 8 * + C@ .")
    check("mirror alias ($2800/$2C00)", "255" in ace.text(),
          "C@ through the CPU-priority mirror")

    # Emit the redefined glyph and check the rendered top row.
    ace.inject("90 EMIT")
    pos = find_cell(ace, 90)
    if pos:
        lit = glyph_cell_lit(ace, *pos)
        check("redefined glyph renders", lit == 8,
              f"cell {pos[0]},{pos[1]}: {lit}/8 top pixels")
    else:
        check("redefined glyph renders", False, "'Z' not on screen")

    # Inverse video: code | $80 makes the renderer XOR the glyph.
    ace.inject("218 EMIT")
    pos = find_cell(ace, 218)
    if pos:
        lit = glyph_cell_lit(ace, *pos)
        check("inverse video", lit == 0,
              f"cell {pos[0]},{pos[1]}: {lit}/8 top pixels")
    else:
        check("inverse video", False, "inverse 'Z' not on screen")

    # ---- PLOT / UNPLOT -----------------------------------------------
    ace.inject("CLS")
    ace.inject("10 20 1 PLOT")
    check("PLOT set", ace.screen()[12 * 32 + 5] == 0x97
          and block_lit(ace, 10, 20) == 16,
          f"cell {ace.screen()[12 * 32 + 5]:02X}, {block_lit(ace, 10, 20)}/16")
    ace.inject("10 20 0 PLOT")
    check("UNPLOT", block_lit(ace, 10, 20) == 0)

    # All four quadrants of one cell, drawn in one execution.
    for line in (": Q 10 20 1 PLOT", "11 20 1 PLOT", "10 21 1 PLOT",
                 "11 21 1 PLOT ;"):
        ace.inject(line)
    ace.inject("Q")
    quad = [block_lit(ace, x, y) for x, y in
            ((10, 20), (11, 20), (10, 21), (11, 21))]
    check("PLOT quadrants", quad == [16, 16, 16, 16], f"{quad}")
    check("mosaic code", ace.screen()[12 * 32 + 5] == 0x90,
          f"{ace.screen()[12 * 32 + 5]:02X}")

    # A corner on each half of the grid (fresh screen so scrolling cannot
    # move an earlier plot).
    for x, y, name in ((0, 0, "bottom-left"), (63, 43, "top-right")):
        ace.inject("CLS")
        ace.inject(f"{x} {y} 1 PLOT")
        check(f"PLOT {name}", block_lit(ace, x, y) == 16)

    # ---- capture a small illustrative scene ---------------------------
    ace.inject("CLS")
    ace.inject("90 EMIT 90 EMIT 90 EMIT 90 EMIT")
    ace.inject(": D 8 8 1 PLOT 10 10 1 PLOT")
    ace.inject("12 12 1 PLOT 14 14 1 PLOT")
    ace.inject("16 16 1 PLOT 18 18 1 PLOT ;")
    ace.inject("D")

    if args.svg:
        ace.svg(args.svg)

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
