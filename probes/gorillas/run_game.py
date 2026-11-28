#!/usr/bin/env python3
"""Compile gorillas.fth into a live Ace and run it, without the tape.

Development loop tool: boots a 16K Ace, compiles the source in memory,
starts the game with P, optionally feeds a key script, then dumps the
screen as ASCII art and writes an SVG.

Key script syntax: comma-separated presses, e.g.
    --keys "3,5,ENTER,6,0,ENTER"
Each item is an Ace key name (digit, ENTER, SPACE, A..Z, SHIFT).

Usage:
  python3 probes/gorillas/run_game.py /path/to/ace.rom [--keys ...]
                                        [--frames N] [--svg PATH]
"""
import argparse
import os
import sys

from ace_drive import Ace, load_rom

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "gorillas.fth")


def compile_source(ace):
    for line in open(SOURCE):
        line = line.rstrip("\n").rstrip("\r")
        if not line.strip():
            continue
        ace.inject(line)
        if ace.err != 0xFF:
            raise RuntimeError(f"ROM error {ace.err}: {line!r}")


def press(ace, key, hold=5, gap=5):
    ace.m.bus.key_down(key)
    ace.m.run(hold)
    ace.m.bus.key_up(key)
    ace.m.run(gap)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("--ram", type=int, default=16)
    ap.add_argument("--keys", default="")
    ap.add_argument("--frames", type=int, default=200)
    ap.add_argument("--after", type=int, default=300)
    ap.add_argument("--svg", default="")
    args = ap.parse_args()

    ace = Ace(load_rom(args.rom), ram_pack_kb=args.ram)
    ace.define("INVIS")
    compile_source(ace)
    print(f"compiled: HERE={ace.here:04X} "
          f"({ace.here - 0x3C51} bytes) err={ace.err}")

    ace.feed("P", settle=2)
    ace.m.run(args.frames)
    print(f"after P: pc={ace.m.cpu.pc:04X} err={ace.err}")

    if args.keys:
        for key in [k.strip() for k in args.keys.split(",") if k.strip()]:
            press(ace, key, hold=6, gap=6)
        ace.m.run(args.after)

    print(ace.ascii_art())
    print("lines:")
    for i, ln in enumerate(ace.lines()):
        if ln.strip():
            print(f"{i:2d}|{ln}")
    if args.svg:
        ink = ace.svg(args.svg)
        print(f"wrote {args.svg} (ink {ink})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
