# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""The Farhaul tape (build/farhaul.tap): drift, layout, and a LOAD-and-run
on each ROM.

tools/build_farhaul_tape.py makes the tape from farhaul/farhaul.asm.  The
runs play it into the EAR line of a 3K Ace with the 32K pack, type LOAD
FARHAUL and FARHAUL, start a new commander, launch, fly for a while, dock
again by hand (the station is put in front of the slot), quit with Q from
the docked pages and check that the character set is restored and Forth
is back and working.  With only the 16K pack the game says it needs 32K
and returns at once.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ace import tape                                # noqa: E402
from tools import build_farhaul_tape as bfh         # noqa: E402
from tools import build_farspike_tape as bft        # noqa: E402
from tools.asm import assemble_file                 # noqa: E402
from test_rogace_tape import RogaceOnTheAce, read_bytes, Ace   # noqa: E402
import stock_rom                                    # noqa: E402

TAP = os.path.join(ROOT, "build", "farhaul.tap")
TZX = os.path.join(ROOT, "build", "farhaul.tzx")


class TestFarhaulTapeFile(unittest.TestCase):
    def test_no_drift(self):
        hdr, data = bfh.build_files()
        self.assertEqual(read_bytes(TAP), bft.tap_bytes(hdr, data))
        self.assertEqual(read_bytes(TZX), tape.tap_to_tzx(read_bytes(TAP)))

    def test_layout(self):
        (_, header), (_, data) = tape.tap_blocks(read_bytes(TAP))
        self.assertEqual(header[1:11], b"FARHAUL   ")
        self.assertEqual(bytes(data[:7]), b"FARHAU\xcc")
        org, img, ram_end = bft.game_image(bfh.SOURCE)
        self.assertEqual(org, 0x3C74)
        self.assertEqual(bytes(data[org - 0x3C51:]), img)
        self.assertLess(0x3C51 + len(data), 0x8000)  # loads on a 16K pack
        self.assertLessEqual(ram_end, 0xBB00)     # below its stack


class FarhaulOnTheAce(RogaceOnTheAce):
    def __init__(self, rom, stock, ram=32):
        self.stock = stock
        self.ace = Ace(rom, ram_pack_kb=ram, boot_frames=150)

    def text(self):
        # the game prints headings in inverse video: read them as letters
        raw = self.ace.m.bus.screen_text()
        return ["".join(chr(b & 127) if 32 <= (b & 127) < 127 else " "
                        for b in raw[r * 32:(r + 1) * 32])
                for r in range(24)]

    def load(self):
        self.line("LOAD FARHAUL", settle=2)
        self.ace.m.bus.set_tape_input(tape.tap_to_pulses(read_bytes(TAP)))
        self.ace.m.run(5400)
        return self.ace.here == 0x3C51 + len(
            tape.tap_blocks(read_bytes(TAP))[1][1])

    def forth_ok(self, test):
        self.line("2 3 + .", settle=30)
        rows = [x for x in self.text() if x.strip()]
        test.assertTrue(any(x.startswith("2 3 + .") and "5" in x[7:]
                            for x in rows), rows)


class FarhaulRun:
    ROM = None
    STOCK = False

    def test_load_play_quit(self):
        r = FarhaulOnTheAce(read_bytes(self.ROM), self.STOCK)
        self.assertTrue(r.load(), "LOAD FARHAUL failed")
        font = bytes(r.ace.m.bus.charram)
        r.line("FARHAUL", settle=2)
        r.ace.m.run(20)
        self.assertEqual(r.text()[2].strip(), "F A R H A U L")
        r.key("N", up=30)
        self.assertTrue(r.text()[0].startswith(" DOCKED AT"), r.text()[0])
        r.key("L", up=150)                  # three seconds of flight
        rows = r.text()
        self.assertEqual(rows[16].strip(), "SPEED")
        sym = {k.upper(): v for k, v in assemble_file(bfh.SOURCE).symbols.items()}
        self.assertGreater(r.ace.read16(sym["FRAMENO"]), 30)
        self.assertNotEqual(bytes(r.ace.m.bus.charram), font)
        # the station lined up in front: fly in
        bus = r.ace.m.bus
        o = sym["OBJS"]
        for off, v in ((2, 0), (4, 0), (6, 1200), (8, -16384), (10, 0),
                       (12, 0), (14, 0), (16, 16384), (18, 0), (20, 0),
                       (22, 0), (24, -16384)):
            bus.write(o + off, v & 255)
            bus.write(o + off + 1, (v >> 8) & 255)
        bus.write(o + sym["O_ROT"], 0)
        bus.write(sym["PSPD"], 8)
        r.ace.m.run(300)
        self.assertTrue(r.text()[0].startswith(" DOCKED AT"), r.text())
        self.assertEqual(bytes(r.ace.m.bus.charram), font)
        r.key("Q", up=30)
        self.assertNotIn("DOCKED", "".join(r.text()))
        self.assertEqual(bytes(r.ace.m.bus.charram), font)
        r.forth_ok(self)

    def test_needs_32k(self):
        r = FarhaulOnTheAce(read_bytes(self.ROM), self.STOCK, ram=16)
        self.assertTrue(r.load(), "LOAD FARHAUL failed")
        r.line("FARHAUL", settle=10)
        self.assertIn("FARHAUL NEEDS THE 32K RAM PACK", "".join(r.text()))
        r.forth_ok(self)


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "build", "synthetic.rom")),
                     "build/synthetic.rom missing")
class TestFarhaulSynton(FarhaulRun, unittest.TestCase):
    ROM = os.path.join(ROOT, "build", "synthetic.rom")


@unittest.skipUnless(stock_rom.find(),
                     "stock Ace ROM not found (resources/ROM/ace.rom or ACE_ROM)")
class TestFarhaulStock(FarhaulRun, unittest.TestCase):
    ROM = stock_rom.find()
    STOCK = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
