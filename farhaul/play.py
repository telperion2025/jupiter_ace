#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Drive Farhaul in the emulator: for the tests, screenshots and timing.

Boots a ROM with the 32K pack, puts the FARHAUL code at $3C74 (the same
bytes the tape carries) and starts it.  Keys are held for real time
(emulated frames); the screen can be read as text or saved as a PNG.

Usage: python3 farhaul/play.py [ROM] [--shots DIR]
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from ace.machine import AceMachine           # noqa: E402
from ace.video import frame_bytes           # noqa: E402
from tools import build_farspike_tape as bft  # noqa: E402
from tools.asm import assemble_file          # noqa: E402
from farhaul.measure import png             # noqa: E402

SOURCE = os.path.join(ROOT, "farhaul", "farhaul.asm")
RET_AT = 0xBF80             # JP (IY) target: a JR $ loop


class Game:
    def __init__(self, rom, ram=32):
        self.m = AceMachine(rom, ram_pack_kb=ram)
        self.m.run(150)
        res = assemble_file(SOURCE)
        self.sym = {k.upper(): v for k, v in res.symbols.items()}
        org, img, _ = bft.game_image(SOURCE)
        for i, b in enumerate(img):
            self.m.bus.write(org + i, b)
        self.m.bus.write(RET_AT, 0x18)
        self.m.bus.write(RET_AT + 1, 0xFE)
        cpu = self.m.cpu
        cpu.iy = RET_AT
        cpu.pc = self.sym["START"]
        self.m.run(20)

    # memory
    def r8(self, name, off=0):
        return self.m.bus.read(self.sym[name] + off)

    def r16(self, name, off=0):
        a = self.sym[name] + off
        return self.m.bus.read(a) | (self.m.bus.read(a + 1) << 8)

    def s16(self, name, off=0):
        v = self.r16(name, off)
        return v - 65536 if v & 0x8000 else v

    def w8(self, name, v, off=0):
        self.m.bus.write(self.sym[name] + off, v & 0xFF)

    def w16(self, name, v, off=0):
        self.w8(name, v, off)
        self.w8(name, v >> 8, off + 1)

    # keys
    def press(self, *keys, frames=6, after=6):
        for k in keys:
            self.m.bus.key_down(k)
        self.m.run(frames)
        for k in keys:
            self.m.bus.key_up(k)
        self.m.run(after)

    def hold(self, keys, frames):
        for k in keys:
            self.m.bus.key_down(k)
        self.m.run(frames)
        for k in keys:
            self.m.bus.key_up(k)

    # screen
    def text(self):
        raw = self.m.bus.screen_text()
        return ["".join(chr(b & 127) if 32 <= (b & 127) < 127 else "."
                        for b in raw[r * 32:(r + 1) * 32]) for r in range(24)]

    def show(self):
        print("\n".join("%2d|%s|" % (i, t) for i, t in enumerate(self.text())))

    def shot(self, path):
        png(path, frame_bytes(self.m.bus))

    # objects
    def place(self, slot, model, x, y, z, ai, en=120, spd=0, nose=1):
        """Put a ship in a slot: model M_..., facing +z (nose=1) or -z."""
        osz = self.sym["OSZ"]
        o = slot * osz
        for i in range(osz):
            self.w8("OBJS", 0, o + i)
        m = self.sym[model]
        self.w16("OBJS", m, o)
        for k, v in ((2, x), (4, y), (6, z)):
            self.w16("OBJS", v, o + k)
        self.w16("OBJS", 0x4000 * nose, o + 8)       # side
        self.w16("OBJS", 0x4000, o + 16)             # roof
        self.w16("OBJS", 0x4000 * nose, o + 24)      # nose
        self.w8("OBJS", ai, o + self.sym["O_AI"])
        self.w8("OBJS", en, o + self.sym["O_EN"])
        self.w8("OBJS", spd, o + self.sym["O_SPD"])
        self.w16("OBJS", self.m.bus.read(m + 4) * 16, o + self.sym["O_RAD"])

    def objs(self):
        out = []
        osz = self.sym["OSZ"]
        for i in range(self.sym["MAXOBJ"]):
            o = i * osz
            mdl = self.r16("OBJS", o)
            if not mdl:
                continue
            name = [k for k, v in self.sym.items()
                    if v == mdl and k.startswith("M_")]
            out.append(dict(slot=i, model=name[0] if name else mdl,
                            x=self.s16("OBJS", o + 2), y=self.s16("OBJS", o + 4),
                            z=self.s16("OBJS", o + 6),
                            ai=self.r8("OBJS", o + self.sym["O_AI"]),
                            ex=self.r8("OBJS", o + self.sym["O_EX"])))
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=os.path.join(ROOT, "build", "synthetic.rom"))
    ap.add_argument("--shots", default=None)
    args = ap.parse_args()
    g = Game(open(args.rom, "rb").read())
    g.show()


if __name__ == "__main__":
    main()
