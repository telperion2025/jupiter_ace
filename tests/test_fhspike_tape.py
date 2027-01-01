# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""The Farhaul engine spike tape (build/fhspike.tap): drift, layout, and a
LOAD-and-run on each ROM.

tools/build_farspike_tape.py makes the tape from farhaul/fhspike.asm.  The
runs play it into the EAR line of a 3K Ace with a 16K pack, type LOAD
FHSPIKE and FHSPIKE, leave the help page, let it draw for a while (it
must be rendering frames), quit with Q and check that the character set
is restored and Forth is back and working.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ace import tape                                # noqa: E402
from tools import build_farspike_tape as bft        # noqa: E402
from tools.asm import assemble_file                 # noqa: E402
from test_rogace_tape import RogaceOnTheAce, read_bytes   # noqa: E402
import stock_rom                                    # noqa: E402

TAP = os.path.join(ROOT, "build", "fhspike.tap")
TZX = os.path.join(ROOT, "build", "fhspike.tzx")


class TestFhspikeTapeFile(unittest.TestCase):
    def test_no_drift(self):
        hdr, data = bft.build_files()
        self.assertEqual(read_bytes(TAP), bft.tap_bytes(hdr, data))
        self.assertEqual(read_bytes(TZX), tape.tap_to_tzx(read_bytes(TAP)))

    def test_layout(self):
        (_, header), (_, data) = tape.tap_blocks(read_bytes(TAP))
        self.assertEqual(header[1:11], b"FHSPIKE   ")
        self.assertEqual(bytes(data[:7]), b"FHSPIK\xc5")
        org, img, ram_end = bft.game_image()
        self.assertEqual(org, 0x3C74)
        self.assertEqual(bytes(data[org - 0x3C51:]), img)
        self.assertLessEqual(ram_end, 0x7C00)     # below the ISR and table


class SpikeRun:
    ROM = None
    STOCK = False

    def test_load_run_quit(self):
        r = RogaceOnTheAce(read_bytes(self.ROM), self.STOCK)
        r.line("LOAD FHSPIKE", settle=2)
        r.ace.m.bus.set_tape_input(tape.tap_to_pulses(read_bytes(TAP)))
        r.ace.m.run(2600)
        self.assertEqual(r.ace.here, 0x3C51 + len(
            tape.tap_blocks(read_bytes(TAP))[1][1]), "LOAD FHSPIKE failed")
        font = bytes(r.ace.m.bus.charram)
        r.line("FHSPIKE", settle=2)
        r.ace.m.run(20)
        self.assertEqual(r.text()[2].strip(), "FARHAUL ON THE JUPITER ACE")
        r.key("SPACE", up=150)              # leave the help page, fly
        rows = r.text()
        self.assertTrue(rows[17].startswith(" FPS"), rows[17])
        sym = {k.upper(): v for k, v in assemble_file(
            os.path.join(ROOT, "farhaul", "fhspike.asm")).symbols.items()}
        frames = r.ace.read16(sym["FRAMENO"])
        self.assertGreater(frames, 30)            # 3 seconds of drawing
        self.assertGreater(int(rows[17][4:8]), 10)   # frames per second
        self.assertNotEqual(bytes(r.ace.m.bus.charram), font)
        r.ace.m.bus.key_down("Q")
        r.ace.m.run(30)
        r.ace.m.bus.key_up("Q")
        r.ace.m.run(20)
        self.assertNotIn("FPS", "".join(r.text()))
        # the character set is back as it was
        self.assertEqual(bytes(r.ace.m.bus.charram), font)
        r.line("2 3 + .", settle=30)
        rows = [x for x in r.text() if x.strip()]
        self.assertTrue(any(x.startswith("2 3 + .") and "5" in x[7:]
                            for x in rows), rows)


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "build", "synthetic.rom")),
                     "build/synthetic.rom missing")
class TestSpikeSynton(SpikeRun, unittest.TestCase):
    ROM = os.path.join(ROOT, "build", "synthetic.rom")


@unittest.skipUnless(stock_rom.find(),
                     "stock Ace ROM not found (resources/ROM/ace.rom or ACE_ROM)")
class TestSpikeStock(SpikeRun, unittest.TestCase):
    ROM = stock_rom.find()
    STOCK = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
