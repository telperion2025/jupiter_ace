# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Generate emulator screenshots from the stock ROM.

Renders headless frames of the Bouncing Bill acceptance run to PNG + SVG
screenshots (SVG is committed: text-safe and pixel-exact; PNG is for local use).
Usage: python3 scripts/make_screenshots.py resources/ROM/ace.rom \
           resources/BouncingBill-086/BouncingBill-086.tap [outdir]
ROM md5 must be db6efdfd82cebdfbb493d85b1a5efc3c (standard ROM set).  The ROM
and tape are period material kept for historical accuracy (resources/NOTICE.md).
"""
import hashlib
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root

from ace.machine import AceMachine
from ace import tape as tape_mod
from ace.video import frame_bytes


ROM_PATH = sys.argv[1] if len(sys.argv) > 1 else "ace.rom"
TAP_PATH = sys.argv[2] if len(sys.argv) > 2 else "game.tap"
OUT = sys.argv[3] if len(sys.argv) > 3 else "screenshots"
SCALE = 2
W, H = 256, 192

rom = open(ROM_PATH, "rb").read()
assert len(rom) == 8192 and hashlib.md5(rom).hexdigest() == "db6efdfd82cebdfbb493d85b1a5efc3c", "bad ROM"
tap = open(TAP_PATH, "rb").read()

os.makedirs(OUT, exist_ok=True)


def png8(path, grey, w, h):
    """grey: bytes of len w*h, values 0..255."""
    raw = b"".join(b"\x00" + grey[y * w:(y + 1) * w] for y in range(h))
    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def svg(m, name):
    """Pixel-exact SVG screenshot (text format, safe for text-only commit paths)."""
    g = frame_bytes(m.bus)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="768" height="576" viewBox="0 0 256 192" shape-rendering="crispEdges">',
             '<rect width="256" height="192" fill="#ffffff"/>']
    for y in range(H):
        x = 0
        while x < W:
            if g[y * W + x]:
                x0 = x
                while x < W and g[y * W + x]:
                    x += 1
                parts.append('<rect x="%d" y="%d" width="%d" height="1" fill="#000000"/>' % (x0, y, x - x0))
            else:
                x += 1
    parts.append("</svg>")
    with open(os.path.join(OUT, name + ".svg"), "w") as f:
        f.write("\n".join(parts))
    print("wrote", name + ".svg")


def shot(m, name):
    """Capture the current frame, scaled SCALEx nearest-neighbour."""
    g = frame_bytes(m.bus)
    print("  [shot]", name, "nonzero:", sum(1 for b in g if b))
    png8_local(m, name, g)
    svg(m, name)


def png8_local(m, name, g):
    sw, sh = W * SCALE, H * SCALE
    big = bytearray(sw * sh)
    for y in range(H):
        for x in range(W):
            v = g[y * W + x]
            for dy in range(SCALE):
                r = (y * SCALE + dy) * sw + x * SCALE
                for dx in range(SCALE):
                    big[r + dx] = v
    png8(os.path.join(OUT, name + ".png"), bytes(big), sw, sh)
    print("wrote", name + ".png")


def press(m, name, frames=10, up=8):
    m.bus.key_down(name)
    m.run(frames)
    m.bus.key_up(name)
    m.run(up)


def type_line(m, text):
    for ch in text:
        if ch.isupper():
            m.bus.key_down("SHIFT")
            m.run(3)
            press(m, ch.lower(), 10, 8)
            m.bus.key_up("SHIFT")
            m.run(3)
        else:
            press(m, ch if ch != " " else "SPACE")
    press(m, "ENTER")


m = AceMachine(rom)

# 1. cold boot to the sign-on / Forth prompt
m.run(120)
shot(m, "01-boot-signon")

# 2. LOAD BOUNCING
type_line(m, "LOAD BOUNCING")
shot(m, "02-load-bouncing-typed")

# 3. play the tape: first file (BOUNCING dictionary)
m.bus.set_tape_input(tape_mod.tap_to_pulses(tap))
m.run(560)
shot(m, "03-dict-bouncing-ok")

# 4. FORGET D, rewind, LOAD BILL (second file on the same tape)
type_line(m, "FORGET D")
type_line(m, "LOAD BILL")
m.bus.set_tape_input(tape_mod.tap_to_pulses(tap))
m.run(1030)
shot(m, "04-dict-bill-ok")

# 5. run the game (entry word is uppercase P, SHIFT held)
m.bus.key_down("SHIFT"); m.run(3)
press(m, "p", 10, 8)
m.bus.key_up("SHIFT"); m.run(3)
press(m, "ENTER")
m.run(50)
shot(m, "05-bouncing-bill-level1")

# 6. the playfield in full swing
m.run(250)
shot(m, "06-bouncing-bill-playing")

# 7. let it play out to the GAME OVER screen
m.run(200)
shot(m, "07-bouncing-bill-game-over")
print("done")
