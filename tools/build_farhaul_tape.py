#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the FARHAUL tape: build/farhaul.tap and build/farhaul.tzx.

Farhaul for the Jupiter Ace (farhaul/farhaul.asm), packaged the way
tools/build_farspike_tape.py packages the engine test: one ordinary
dictionary file, saved from $3C51, that an Ace with a 16K RAM pack loads
with

    LOAD FARHAUL
    FARHAUL

Two words: : FARHAUL 15476 CALL ; and FHGAME, a CREATE-style word whose
body is the game's code at $3C74 up to its TAPEEND label.

Usage: python3 tools/build_farhaul_tape.py [--out-dir build]
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from ace import tape                       # noqa: E402
from tools import build_farspike_tape as bft  # noqa: E402

NAME = "FARHAUL"
CODE_NAME = "FHGAME"
SOURCE = os.path.join(ROOT, "farhaul", "farhaul.asm")


def build_files():
    org, img, ram_end = bft.game_image(SOURCE)
    data, lfa = bft.dictionary(org, img, NAME, CODE_NAME)
    end = bft.DICT_START + len(data)
    if ram_end > 0xBB00:                     # stack $BD00, IM 2 $BE00
        raise SystemExit("FARHAUL RAM cells overrun the 32K pack "
                         "($%04X)" % ram_end)
    hdr = tape.header(NAME, 0, len(data), bft.DICT_START, current_word=lfa,
                      current=bft.CURRENT, context=bft.CONTEXT,
                      voclnk=bft.VOCLNK, stkbot=end)
    return hdr, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "build"))
    args = ap.parse_args()
    hdr, data = build_files()
    tap = bft.tap_bytes(hdr, data)
    os.makedirs(args.out_dir, exist_ok=True)
    tap_path = os.path.join(args.out_dir, "farhaul.tap")
    tzx_path = os.path.join(args.out_dir, "farhaul.tzx")
    with open(tap_path, "wb") as fh:
        fh.write(tap)
    with open(tzx_path, "wb") as fh:
        fh.write(tape.tap_to_tzx(tap))
    print("%s: dictionary $%04X-$%04X (%d bytes)"
          % (tap_path, bft.DICT_START, bft.DICT_START + len(data) - 1,
             len(data)))
    print(tzx_path)


if __name__ == "__main__":
    main()
