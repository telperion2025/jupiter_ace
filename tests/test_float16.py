# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""SYNTON+ floating point: literals, arithmetic and printing (16 KB)."""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "probes", "synthetic-rom"))

import m6_audit as A                              # noqa: E402
from ace_drive import Ace                         # noqa: E402
from tools import build_16k                       # noqa: E402

ROM = os.path.join(ROOT, "build", "synthetic-16k.rom")
SPARE = 0x3C3B


def setUpModule():
    build_16k.main([])


def boot():
    ace = Ace(open(ROM, "rb").read())
    ace.m.run(120)
    return ace


def line(ace, text, frames=250):
    A.fast_line(ace, text, settle=2)
    ace.m.run(frames)


def spare(ace):
    return ace.read16(SPARE)


def stack_bytes(ace, n):
    sp = spare(ace)
    return bytes(ace.m.bus.read(sp - n + i) for i in range(n))


class TestFloatLiterals(unittest.TestCase):
    def test_literal_and_multiply(self):
        ace = boot()
        line(ace, "1.5 2.5 F*")
        # zero tolerates a stray prompt push; find the float at SPARE-4
        self.assertEqual(stack_bytes(ace, 4).hex(), "00503741")

    def test_add_and_print(self):
        ace = boot()
        line(ace, "1.5 2.5 F+ F.")
        self.assertIn("4.", A.text(ace))

    def test_subtract_and_print(self):
        ace = boot()
        line(ace, "1.5 2.5 F- F.")
        self.assertIn("-1.", A.text(ace))

    def test_divide_and_print(self):
        ace = boot()
        line(ace, "1.5 2.5 F/ F.")
        self.assertIn(".6", A.text(ace))

    def test_negate(self):
        ace = boot()
        line(ace, "1.5 FNEGATE")
        self.assertEqual(stack_bytes(ace, 4).hex(), "000015c1")

    def test_int_and_ufloat(self):
        ace = boot()
        line(ace, "3.75 INT .")
        self.assertIn("3", A.text(ace))
        ace = boot()
        line(ace, "65535 UFLOAT")
        self.assertEqual(stack_bytes(ace, 4).hex(), "50536545")

    def test_e_notation(self):
        ace = boot()
        line(ace, "1.5E3 F.")
        self.assertIn("1500.", A.text(ace))

    def test_small_and_large_format(self):
        ace = boot()
        line(ace, "0.000123456 F.")
        self.assertIn(".000123456", A.text(ace))
        ace = boot()
        line(ace, "123456000. F.")
        self.assertIn("123456000.", A.text(ace))

    def test_zero(self):
        ace = boot()
        line(ace, "0.0 F.")
        self.assertIn("0.", A.text(ace))

    def test_divide_by_zero(self):
        ace = boot()
        line(ace, "1.5 0.0 F/")
        self.assertEqual(ace.m.bus.read(0x3C3D), 10)

    def test_sqrt(self):
        ace = boot()
        line(ace, "4.0 SQRT F.")
        self.assertIn("2.", A.text(ace))
        ace = boot()
        line(ace, "2.0 SQRT F.")
        self.assertIn("1.41421", A.text(ace))

    def test_sin_cos(self):
        ace = boot()
        line(ace, "0.5 SIN F.")
        self.assertIn(".47943", A.text(ace))
        ace = boot()
        line(ace, "1.0 SIN F.")
        self.assertIn(".84148", A.text(ace))
        ace = boot()
        line(ace, "0.5 COS F.")
        self.assertIn(".87759", A.text(ace))
        ace = boot()
        line(ace, "1.0 COS F.")
        self.assertIn(".5403", A.text(ace))

    def test_tan(self):
        ace = boot()
        line(ace, "0.5 TAN F.")
        self.assertIn(".546302", A.text(ace))
        ace = boot()
        line(ace, "1.0 TAN F.")
        self.assertIn("1.55743", A.text(ace))

    def test_compiled_literal(self):
        ace = boot()
        line(ace, ": T 1.5 2.5 F* F. ; T")
        self.assertIn("3.75", A.text(ace))


if __name__ == "__main__":
    unittest.main()
