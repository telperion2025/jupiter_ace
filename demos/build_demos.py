#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the in-house demo tape through a stock Ace ROM.

Each demo (demos/<name>.fth) is compiled on a fresh stock 3K Ace (no RAM
pack) by the ROM's own interpreter and saved with SAVE <NAME>; the five
files go one after another onto build/demos/demos.tap (and .tzx), the way
a demonstration tape holds several programs.  On the Ace, LOAD <NAME>
searches the tape for the file it is asked for.

The stock ROM (md5 db6efdfd82cebdfbb493d85b1a5efc3c) is kept at
resources/ROM/ace.rom for historical accuracy.  The demos are our own code.

Usage: python3 demos/build_demos.py resources/ROM/ace.rom
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "games"))

from ace_drive import load_rom               # noqa: E402
from ace import tape                         # noqa: E402
import build_games                           # noqa: E402

DEMOS = ["bases", "spiro", "quilt", "rain", "chimes"]
OUT_DIR = os.path.join(ROOT, "build", "demos")
# A stock Ace: 3 KB of RAM, about 1 KB of it free for the dictionary.
RAM_KB = 0
MAX_BYTES = 800


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    rom = load_rom(sys.argv[1])
    build_games.RAM_KB = RAM_KB
    files = []
    for key in DEMOS:
        saved, size = build_games.compile_and_save(
            rom, os.path.join(HERE, key + ".fth"), key.upper())
        if size > MAX_BYTES:
            raise SystemExit(f"{key}: {size} bytes, too big for a 3K Ace")
        files.append(saved)
        print(f"{key:7s} {size:4d} B")
    tap = build_games.tap_bytes(files)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "demos.tap"), "wb") as fh:
        fh.write(tap)
    with open(os.path.join(OUT_DIR, "demos.tzx"), "wb") as fh:
        fh.write(tape.tap_to_tzx(tap))
    print(f"-> build/demos/demos.tap ({len(tap)} B) + .tzx")
    return 0


if __name__ == "__main__":
    sys.exit(main())
