# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Load a preserved Ace game from .TAP and capture SVG screenshots.

Usage: python3 scripts/run_game_shots.py <rom.bin> <tap> <name> <prefix> [entry]
Each of the two files on these tapes is a standalone dictionary program;
the entry word is P (empirical, works for the collection's games).
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root
from ace.machine import AceMachine
from ace import tape as tape_mod
from ace.video import frame_bytes

import sys as _s
_rom_path = _s.argv[1] if len(_s.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "resources", "ROM", "ace.rom")
import hashlib as _h
ROM = open(_rom_path, "rb").read()
assert len(ROM) == 8192 and _h.md5(ROM).hexdigest() == "db6efdfd82cebdfbb493d85b1a5efc3c", "bad ROM"

W, H = 256, 192
OUT = "screenshots"

def press(m, name, frames=10, up=8):
    m.bus.key_down(name); m.run(frames); m.bus.key_up(name); m.run(up)

def type_line(m, text):
    for ch in text:
        if ch.isupper():
            m.bus.key_down("SHIFT"); m.run(3); press(m, ch.lower()); m.bus.key_up("SHIFT"); m.run(3)
        else:
            press(m, ch if ch != " " else "SPACE")
    press(m, "ENTER")

def svg_shot(m, name):
    g = frame_bytes(m.bus)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="768" height="576" viewBox="0 0 256 192" shape-rendering="crispEdges">',
             '<rect width="256" height="192" fill="#ffffff"/>']
    for y in range(H):
        x = 0
        while x < W:
            if g[y*W+x]:
                x0 = x
                while x < W and g[y*W+x]: x += 1
                parts.append('<rect x="%d" y="%d" width="%d" height="1" fill="#000000"/>' % (x0, y, x-x0))
            else:
                x += 1
    parts.append("</svg>")
    open(os.path.join(OUT, name + ".svg"), "w").write("\n".join(parts))
    nz = sum(1 for b in g if b)
    print("  wrote %s.svg (ink pixels: %d)" % (name, nz))
    return nz

def main():
    tap_path, load_name, prefix = sys.argv[2], sys.argv[3], sys.argv[4]
    entry = sys.argv[5] if len(sys.argv) > 5 else "P"
    tap = open(tap_path, "rb").read()
    pulses = tape_mod.tap_to_pulses(tap)
    m = AceMachine(ROM)
    m.run(120)
    type_line(m, "LOAD " + load_name)
    m.bus.set_tape_input(pulses)
    m.run(1400)
    svg_shot(m, prefix + "-load")
    # entry word
    before = bytes(m.bus.read(0x2400+i) for i in range(768))
    type_line(m, entry)
    m.run(150)
    after = bytes(m.bus.read(0x2400+i) for i in range(768))
    if before == after:
        print("  entry word %r produced no screen change" % entry)
        return
    m.run(150)
    svg_shot(m, prefix + "-start")
    # try SPACE (start button on many Ace games) and let it run
    press(m, "SPACE", 10, 60)
    m.run(200)
    svg_shot(m, prefix + "-playing")

if __name__ == "__main__":
    main()
