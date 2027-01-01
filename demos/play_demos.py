#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Acceptance run for the in-house demo tape on any 8 KB Ace ROM.

For each demo on build/demos/demos.tap: cold boot a stock 3K Ace (no RAM
pack), LOAD <NAME> from the tape through the emulated EAR line (the ROM
skips the other files), run the demo, check what it draws and that it
keeps moving, then stop it with its key and check it hands back to Forth
with no error.  The checks are ROM-independent, so the same run gates the
stock ROM and SYNTON.

Usage:
    python3 demos/play_demos.py [ROM] [--only NAME,...] [--svg-dir DIR]
"""
import argparse
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "games"))

from ace_drive import Ace                    # noqa: E402
from ace import tape                         # noqa: E402
from play_games import (inject_line, press, text,  # noqa: E402
                        STOCK_MD5, BOOT_SPARE)

DEFAULT_ROM = os.path.join(ROOT, "build", "synthetic.rom")
TAPE = os.path.join(ROOT, "build", "demos", "demos.tap")
GLYPHS = 0x2C00

# name, entry word, text that must appear, screen codes that must appear
# (low 7 bits; SPIRO: any PLOT block code), frames to run first, the rows that must keep changing (or
# None: the character RAM must change instead), the key that stops it.
DEMOS = [
    dict(name="BASES", text=("NUMBER BASES", "1111", "ANY KEY"),
         codes=set(), settle=120, motion=(20, 20), stop="K"),
    dict(name="SPIRO", text=("SPIRO", "RATIO"), codes=set(range(16, 24)),
         anycode=True, settle=200, motion=(1, 22), stop="K"),
    dict(name="QUILT", text=("QUILT",), codes={1, 2, 3, 4},
         settle=150, motion=None, stop="K"),
    dict(name="RAIN", text=("DROPS",), codes={1, 3, 4},
         settle=150, motion=(3, 19), stop="K"),
    dict(name="CHIMES", text=("C H I M E S", "KEYS 1-8"),
         codes={1, 2, 3}, settle=420, motion=None, stop="Q", play="5"),
]


def screen_codes(ace):
    return {b & 0x7F for b in ace.screen()}


def rows(ace, span):
    s = ace.screen()
    return bytes(s[span[0] * 32:(span[1] + 1) * 32])


def glyph_ram(ace):
    return bytes(ace.m.bus.read(GLYPHS + i) for i in range(8, 64))


def run_demo(rom, cfg, pulses, svg_dir=""):
    name = cfg["name"]
    ace = Ace(rom)
    ace.stock = hashlib.md5(rom).hexdigest() == STOCK_MD5
    inject_line(ace, "LOAD " + name, settle=2)
    ace.m.bus.set_tape_input(pulses)
    # The demos are short: stop at the end of the file asked for
    # instead of playing the whole tape.
    for _ in range(56):
        ace.m.run(50)
        # DICT moves at the header; OK comes when the data is in.
        if ace.here > 0x3C51 and " OK" in text(ace):
            break
    ace.m.run(20)
    if ace.err != 0xFF:
        return "FAIL", f"LOAD {name}: error {ace.err}"
    if ace.here <= 0x3C51:
        return "FAIL", f"LOAD {name}: empty dictionary"
    inject_line(ace, name, settle=2)
    shown = ""
    seen = set()
    inverse = False
    for _ in range(cfg["settle"] // 10):
        ace.m.run(10)
        shown += text(ace)
        seen |= screen_codes(ace)
        inverse |= any(b & 0x80 and 0 < (b & 0x7F) < 32
                       for b in ace.screen())
    if svg_dir:
        ace.svg(os.path.join(svg_dir, name.lower() + "-start.svg"))
    if cfg["motion"]:
        before = rows(ace, cfg["motion"])
        ace.m.run(60)
        if rows(ace, cfg["motion"]) == before:
            return "FAIL", f"rows {cfg['motion']} did not change"
    elif name == "QUILT":
        before, screen = glyph_ram(ace), bytes(ace.screen())
        ace.m.run(10)
        if glyph_ram(ace) == before:
            return "FAIL", "character RAM did not change"
        if bytes(ace.screen()) != screen:
            return "FAIL", "screen cells changed"
    if cfg.get("play"):
        if not inverse:
            return "FAIL", "no chime lit during the phrase"
        screen = bytes(ace.screen())
        ace.m.bus.key_down(cfg["play"])
        ace.m.run(4)
        lit = any(b & 0x80 for b in ace.screen())
        ace.m.run(6)
        ace.m.bus.key_up(cfg["play"])
        ace.m.run(30)
        if not lit:
            return "FAIL", f"key {cfg['play']} lit no chime"
        if bytes(ace.screen()) != screen:
            return "FAIL", "the chime did not go out again"
    shown += text(ace)
    seen |= screen_codes(ace)
    for want in cfg["text"]:
        if want not in shown:
            return "FAIL", f"{want!r} never shown"
    missing = cfg["codes"] - seen
    if cfg.get("anycode") and cfg["codes"] & seen:
        missing = set()
    if missing:
        return "FAIL", f"codes {sorted(missing)} never drawn"
    if svg_dir:
        ace.svg(os.path.join(svg_dir, name.lower() + "-play.svg"))
    press(ace, cfg["stop"], frames=8, up=60)
    ace.m.run(60)
    if ace.err != 0xFF:
        return "FAIL", f"ROM error {ace.err}"
    if ace.spare == BOOT_SPARE:
        return "FAIL", "machine reset to boot"
    # Back at the Forth prompt: a typed word runs again.
    inject_line(ace, "1 2 + .", settle=30)
    if "3" not in text(ace) or ace.err != 0xFF:
        return "FAIL", f"{cfg['stop']} did not return to Forth"
    return "PASS", f"codes {sorted(c for c in seen if 0 < c < 32)}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=DEFAULT_ROM)
    ap.add_argument("--only", default="")
    ap.add_argument("--svg-dir", default="")
    a = ap.parse_args(argv)
    rom = open(a.rom, "rb").read()
    if len(rom) != 8192:
        print(f"error: {a.rom} is not 8192 bytes", file=sys.stderr)
        return 1
    if not os.path.exists(TAPE):
        print("error: build/demos/demos.tap missing", file=sys.stderr)
        return 1
    if a.svg_dir:
        os.makedirs(a.svg_dir, exist_ok=True)
    pulses = tape.tap_to_pulses(open(TAPE, "rb").read())
    only = {x.upper() for x in a.only.split(",") if x}
    print(f"ROM {a.rom}")
    counts = {}
    for cfg in DEMOS:
        if only and cfg["name"] not in only:
            continue
        status, detail = run_demo(rom, cfg, pulses, a.svg_dir)
        counts[status] = counts.get(status, 0) + 1
        print(f"{cfg['name']:7s} {status:5s} {detail}")
    print("demos: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    return 0 if not counts.get("FAIL") else 1


if __name__ == "__main__":
    sys.exit(main())
