#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Measure the Farhaul engine spike in the emulator.

Boots a ROM with the 16K pack, puts the FHSPIKE code at $3C74 (the same
bytes the tape carries), starts it, and for each scene and buffering mode
runs a stretch of emulated time and reports frames per second, T-states
per frame, glyphs needed and cells lost.  Writes a PNG of each scene.

Usage: python3 farhaul/measure.py [ROM] [--seconds N] [--shots DIR]
"""
import argparse
import os
import struct
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from ace.machine import AceMachine           # noqa: E402
from ace.video import frame_bytes           # noqa: E402
from tools import build_farspike_tape as bft  # noqa: E402
from tools.asm import assemble_file          # noqa: E402

T_FRAME = 64896


def png(path, grey, w=256, h=192, scale=2):
    rows = []
    for y in range(h):
        line = bytes(b for x in range(w) for b in [255 - grey[y * w + x]] * scale)
        rows += [b"\x00" + line] * scale

    def chunk(tag, data):
        c = tag + data
        return (struct.pack(">I", len(data)) + c
                + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", w * scale, h * scale, 8, 0, 0, 0, 0)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                 + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
                 + chunk(b"IEND", b""))


class Spike:
    def __init__(self, rom):
        self.m = AceMachine(rom, ram_pack_kb=16)
        self.m.run(150)
        res = assemble_file(os.path.join(ROOT, "farhaul", "fhspike.asm"))
        self.sym = {k.upper(): v for k, v in res.symbols.items()}
        org, img, _ = bft.game_image()
        for i, b in enumerate(img):
            self.m.bus.write(org + i, b)
        # return target for JP (IY): a JR $ loop
        self.m.bus.write(0x7B00, 0x18)
        self.m.bus.write(0x7B01, 0xFE)
        cpu = self.m.cpu
        cpu.iy = 0x7B00
        cpu.pc = self.sym["START"]
        self.m.run(10)
        self.m.bus.key_down("SPACE")   # leave the help page
        self.m.run(5)
        self.m.bus.key_up("SPACE")
        self.m.run(10)

    def r8(self, name):
        return self.m.bus.read(self.sym[name])

    def r16(self, name):
        a = self.sym[name]
        return self.m.bus.read(a) | (self.m.bus.read(a + 1) << 8)

    def key(self, k):
        """Hold a key until the spike's main loop has seen it (it polls
        once per rendered frame), then release it."""
        self.m.bus.key_down(k)
        f0 = self.r16("FRAMENO")
        while (self.r16("FRAMENO") - f0) & 0xFFFF < 3:
            self.m.run(1)
        self.m.bus.key_up(k)
        f0 = self.r16("FRAMENO")
        while (self.r16("FRAMENO") - f0) & 0xFFFF < 3:
            self.m.run(1)

    def measure(self, frames):
        """Run `frames` video frames; return (fps, T per frame, glyphs
        needed, glyphs torn, cells lost), the last three the most seen
        in any drawn frame."""
        f0 = self.r16("FRAMENO")
        t0 = self.m.total_tstates
        self.m.run(frames)
        n = self.r16("FRAMENO") - f0
        dt = self.m.total_tstates - t0
        return (n * 50.0 * T_FRAME / dt, dt / max(n, 1), self.r8("MAXGA"),
                self.r8("TORNA"), self.r8("LOSTA"))

    def text(self):
        raw = self.m.bus.screen_text()
        return ["".join(chr(b) if 32 <= b < 127 else "." for b in raw[r * 32:(r + 1) * 32])
                for r in range(24)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=os.path.join(ROOT, "build", "synthetic.rom"))
    ap.add_argument("--seconds", type=float, default=4)
    ap.add_argument("--shots", default=None)
    args = ap.parse_args()
    rom = open(args.rom, "rb").read()
    sp = Spike(rom)
    frames = int(args.seconds * 50)
    print("%-26s %6s %8s %7s %5s %5s" % ("scene", "fps", "T/frame",
                                          "glyphs", "torn", "lost"))
    names = {1: "1 ship (Kestrel), far", 2: "1 ship (Kestrel), near",
             3: "3 ships", 4: "5 ships"}
    results = []
    for scene in (1, 2, 3, 4):
        sp.key(str(scene))
        sp.m.run(25)
        fps, tpf, g, torn, lost = sp.measure(frames)
        results.append((scene, fps, tpf, g, torn, lost))
        print("%-26s %6.1f %8d %7d %5d %5d" % (names[scene], fps, tpf, g,
                                              torn, lost))
        if args.shots:
            os.makedirs(args.shots, exist_ok=True)
            sp.m.run(60)          # let the on-screen counters settle
            png(os.path.join(args.shots, "scene%d.png" % scene),
                frame_bytes(sp.m.bus))
    # Q: back to Forth
    sp.m.bus.key_down("Q")      # the loop stops, so no frame counting
    sp.m.run(30)
    sp.m.bus.key_up("Q")
    sp.m.run(10)
    print("after Q: PC=$%04X (expect $7B00, the JP (IY) target)" % sp.m.cpu.pc)
    return results


if __name__ == "__main__":
    main()
