# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""The in-house demo tape: layout, and one demo LOADed and run on SYNTON.

The full acceptance run (all five demos, stock ROM and SYNTON) is
demos/play_demos.py; this keeps the unit suite quick.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "demos"))
sys.path.insert(0, os.path.join(ROOT, "games"))
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace import tape                          # noqa: E402

TAPE = os.path.join(ROOT, "build", "demos", "demos.tap")
TZX = os.path.join(ROOT, "build", "demos", "demos.tzx")
SYNTON = os.path.join(ROOT, "build", "synthetic.rom")
NAMES = ["BASES", "SPIRO", "QUILT", "RAIN", "CHIMES"]


@unittest.skipUnless(os.path.exists(TAPE), "build/demos/demos.tap missing")
class DemoTapeLayout(unittest.TestCase):
    def setUp(self):
        self.raw = open(TAPE, "rb").read()
        self.blocks = tape.tap_blocks(self.raw)

    def test_five_dictionaries_in_order(self):
        headers = [p for m, p in self.blocks if m == 0]
        self.assertEqual([h[1:11].decode("ascii").strip() for h in headers],
                         NAMES)
        for h in headers:
            self.assertEqual(h[0], 0, "dictionary file type")

    def test_each_fits_a_stock_3k_ace(self):
        headers = [p for m, p in self.blocks if m == 0]
        for h in headers:
            length = h[11] | (h[12] << 8)
            start = h[13] | (h[14] << 8)
            self.assertEqual(start, 0x3C51, "stock dictionary origin")
            self.assertLessEqual(length, 800)

    def test_tzx_matches_tap(self):
        self.assertEqual(open(TZX, "rb").read(), tape.tap_to_tzx(self.raw))


@unittest.skipUnless(os.path.exists(TAPE) and os.path.exists(SYNTON),
                     "demo tape or build/synthetic.rom missing")
class DemoRunsOnSynton(unittest.TestCase):
    def test_quilt_loads_and_runs_on_a_3k_ace(self):
        import play_demos
        rom = open(SYNTON, "rb").read()
        cfg = next(d for d in play_demos.DEMOS if d["name"] == "QUILT")
        pulses = tape.tap_to_pulses(open(TAPE, "rb").read())
        status, detail = play_demos.run_demo(rom, cfg, pulses)
        self.assertEqual(status, "PASS", detail)


if __name__ == "__main__":
    unittest.main()
