#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Generate src/font.asm - the SYNTON character set.

Our own 5x7 font, centred in the 8x8 cell.  Codes $00-$1F carry the eight
4x4 mosaic glyphs ($10-$17) the PLOT path uses; $20-$5F are our own ASCII
subset; $60-$7F are blank for now (lowercase lands with the T2 game pass).

Usage: python3 tools/make_font.py [--out src/font.asm]
"""
import argparse
import os
import sys

# 7 rows x 5 columns per glyph.  A row is '#'/'.'.
GLYPHS = {
    " ": "..... ..... ..... ..... ..... ..... .....",
    "!": "..#.. ..#.. ..#.. ..#.. ..#.. ..... ..#..",
    '"': ".#.#. .#.#. ..... ..... ..... ..... .....",
    "#": ".#.#. .#.#. ##### .#.#. ##### .#.#. .#.#.",
    "$": "..#.. .#### #.#.. .###. ..#.# ####. ..#..",
    "%": "##..# ##..# ...#. ..#.. .#... #..## #..##",
    "&": ".##.. #..#. #.#.. .#... #.#.# #..#. .##.#",
    "'": "..#.. ..#.. ..... ..... ..... ..... .....",
    "(": "...#. ..#.. .#... .#... .#... ..#.. ...#.",
    ")": ".#... ..#.. ...#. ...#. ...#. ..#.. .#...",
    "*": "..... #.#.# .###. ##### .###. #.#.# .....",
    "+": "..... ..#.. ..#.. ##### ..#.. ..#.. .....",
    ",": "..... ..... ..... ..... ..... ..#.. .#...",
    "-": "..... ..... ..... ##### ..... ..... .....",
    ".": "..... ..... ..... ..... ..... ..#.. ..#..",
    "/": "....# ...#. ...#. ..#.. .#... .#... #....",
    "0": ".###. #...# #..## #.#.# ##..# #...# .###.",
    "1": "..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.",
    "2": ".###. #...# ....# ...#. ..#.. .#... #####",
    "3": "##### ...#. ..#.. ...#. ....# #...# .###.",
    "4": "...#. ..##. .#.#. #..#. ##### ...#. ...#.",
    "5": "##### #.... ####. ....# ....# #...# .###.",
    "6": "..##. .#... #.... ####. #...# #...# .###.",
    "7": "##### ....# ...#. ..#.. .#... .#... .#...",
    "8": ".###. #...# #...# .###. #...# #...# .###.",
    "9": ".###. #...# #...# .#### ....# ...#. .##..",
    ":": "..... ..#.. ..#.. ..... ..#.. ..#.. .....",
    ";": "..... ..#.. ..#.. ..... ..#.. .#... .....",
    "<": "...#. ..#.. .#... #.... .#... ..#.. ...#.",
    "=": "..... ..... ##### ..... ##### ..... .....",
    ">": ".#... ..#.. ...#. ....# ...#. ..#.. .#...",
    "?": ".###. #...# ....# ...#. ..#.. ..... ..#..",
    "@": ".###. #...# #.### #.#.# #.### #.... .###.",
    "A": ".###. #...# #...# ##### #...# #...# #...#",
    "B": "####. #...# #...# ####. #...# #...# ####.",
    "C": ".###. #...# #.... #.... #.... #...# .###.",
    "D": "###.. #..#. #...# #...# #...# #..#. ###..",
    "E": "##### #.... #.... ####. #.... #.... #####",
    "F": "##### #.... #.... ####. #.... #.... #....",
    "G": ".###. #...# #.... #.### #...# #...# .###.",
    "H": "#...# #...# #...# ##### #...# #...# #...#",
    "I": ".###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.",
    "J": "..### ...#. ...#. ...#. ...#. #..#. .##..",
    "K": "#...# #..#. #.#.. ##... #.#.. #..#. #...#",
    "L": "#.... #.... #.... #.... #.... #.... #####",
    "M": "#...# ##.## #.#.# #.#.# #...# #...# #...#",
    "N": "#...# ##..# #.#.# #..## #...# #...# #...#",
    "O": ".###. #...# #...# #...# #...# #...# .###.",
    "P": "####. #...# #...# ####. #.... #.... #....",
    "Q": ".###. #...# #...# #...# #.#.# #..#. .##.#",
    "R": "####. #...# #...# ####. #.#.. #..#. #...#",
    "S": ".#### #.... #.... .###. ....# ....# ####.",
    "T": "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
    "U": "#...# #...# #...# #...# #...# #...# .###.",
    "V": "#...# #...# #...# #...# #...# .#.#. ..#..",
    "W": "#...# #...# #...# #.#.# #.#.# ##.## #...#",
    "X": "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
    "Y": "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..",
    "Z": "##### ....# ...#. ..#.. .#... #.... #####",
    "[": ".###. .#... .#... .#... .#... .#... .###.",
    "\\": "#.... .#... .#... ..#.. ...#. ...#. ....#",
    "]": ".###. ...#. ...#. ...#. ...#. ...#. .###.",
    "^": "..#.. .#.#. #...# ..... ..... ..... .....",
    "_": "..... ..... ..... ..... ..... ..... #####",
}


def pack_glyph(pattern: str):
    """Turn '##### .....' rows into 8 bytes, centred in the 8-pixel cell."""
    rows = pattern.split()
    if len(rows) != 7 or any(len(r) != 5 for r in rows):
        raise SystemExit(f"bad glyph pattern: {pattern!r}")
    out = []
    for row in rows:
        v = 0
        for i, ch in enumerate(row):
            if ch == "#":
                v |= 1 << (4 - i)
        out.append((v << 1) & 0xFF)
    out.append(0)                    # 8th (bottom) row blank
    return out


def mosaic(tl, tr, bl, br):
    """8x8 cell from four 4x4 quadrants."""
    rows = []
    for y in range(8):
        v = 0
        for x in range(8):
            q = (tl if y < 4 else bl) if x < 4 else (tr if y < 4 else br)
            if q:
                v |= 1 << (7 - x)
        rows.append(v)
    return rows


def build():
    glyphs = [[0] * 8 for _ in range(128)]
    # $10-$17: PLOT mosaics, bit0=TR bit1=TL bit2=BR (stock bit order).
    combos = [(False, False, False, False),   # 10 none
              (False, True, False, False),    # 11 TR
              (True, False, False, False),    # 12 TL
              (True, True, False, False),     # 13 TL|TR
              (False, False, False, True),    # 14 BR
              (False, True, False, True),     # 15 TR|BR
              (True, False, False, True),     # 16 TL|BR
              (True, True, False, True)]      # 17 TL|TR|BR
    # The stock low 32 codes are four copies of the same eight block
    # patterns (0 blank, 1 TR, 2 TL, 3 top, 4 BR, 5 right, 6 TL+BR, 7 all
    # but BL).  Games and PLOT use these as walls and mosaics.
    for code in range(32):
        glyphs[code] = mosaic(*combos[code % 8])
    for ch, pattern in GLYPHS.items():
        glyphs[ord(ch)] = pack_glyph(pattern)
    return glyphs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "src", "font.asm"))
    args = ap.parse_args(argv)
    glyphs = build()
    lines = ["; Generated by tools/make_font.py - our own 5x7 character set.",
             "; $00-$1F: four copies of the eight block patterns (PLOT uses $10-$17);",
             "; $20-$5F ASCII; rest blank.",
             "FONT:"]
    for g, rows in enumerate(glyphs):
        body = ",".join(f"${b:02X}" for b in rows)
        lines.append(f"        DEFB {body}   ; ${g:02X}")
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"{args.out}: {len(glyphs)} glyphs, {len(glyphs) * 8} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
