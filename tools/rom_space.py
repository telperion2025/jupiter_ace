#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Report ROM headroom from the assembler listing.

The image has a fixed 1 KB character set at $1C00; everything before it is
code, relocation tables and the generated dictionary.  This tool finds the
last emitted byte below the font and reports the free gap (zero means the
next feature must free space first).  It also checks whether a given stock
address is occupied, which is what decides whether a contract pin fits.

Usage:
    python3 tools/rom_space.py [build/synthetic.lst] [--check ADDR ...]
"""
import argparse
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FONT = 0x1C00
FONT_END = 0x2000
LINE = re.compile(r"^([0-9A-F]{4})\s+((?:[0-9A-F]{2}(?:\s+|$))+)(.*)$")


def parse(path):
    runs = []
    for raw in open(path):
        m = LINE.match(raw.rstrip("\n"))
        if not m:
            continue
        addr = int(m.group(1), 16)
        count = len(m.group(2).split())
        runs.append((addr, count, m.group(3).strip()))
    return runs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("listing", nargs="?", default=os.path.join(
        ROOT, "build", "synthetic.lst"))
    ap.add_argument("--check", action="append", default=[], metavar="ADDR",
                    help="report the source line covering a hex address")
    args = ap.parse_args(argv)

    runs = parse(args.listing)
    pre = [(a, n, s) for a, n, s in runs if a < FONT]
    if not pre:
        print("error: no code below the font?", file=sys.stderr)
        return 1
    end = max(a + n for a, n, _s in pre)
    font = [r for r in runs if FONT <= r[0] < FONT_END]
    print(f"pre-font end: ${end:04X}")
    print(f"font region:  ${FONT:04X}-${FONT_END - 1:04X} "
          f"({len(font)} listing lines)")
    print(f"free before font: {FONT - end} byte(s)")
    if end > FONT:
        print("OVERFLOW: code crosses into the font", file=sys.stderr)

    for spec in args.check:
        addr = int(spec, 16) if spec.lower().startswith("0x") else int(spec, 16)
        hit = None
        for a, n, s in runs:
            if a <= addr < a + n:
                hit = (a, n, s)
                break
        if hit is None:
            print(f"${addr:04X}: free")
        else:
            a, n, s = hit
            print(f"${addr:04X}: used (line ${a:04X}, {n} byte(s): {s})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
