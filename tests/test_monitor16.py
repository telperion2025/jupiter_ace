# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""SYNTON+ 16 KB banked image and monitor smoke test."""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "probes", "synthetic-rom"))

from ace import tape                               # noqa: E402
from ace.machine import AceMachine                 # noqa: E402
from ace_drive import Ace                           # noqa: E402
import m6_audit as A                                # noqa: E402
from tools import build_16k                        # noqa: E402

ROM16 = os.path.join(ROOT, "build", "synthetic-16k.rom")


def rows(m):
    return ["".join(chr(m.bus.read(0x2400 + r * 32 + i) & 0x7F)
                    for i in range(32)) for r in range(24)]


class TestMonitor16(unittest.TestCase):
    def test_monitor_entry_dump_and_return(self):
        self.assertEqual(build_16k.main([]), 0)
        m = AceMachine(open(ROM16, "rb").read())
        m.run(120)
        self.assertEqual(m.bus.rom_bank, 0)
        m.cpu.pc = 0x30                 # patched RST $30 entry
        m.run(2)
        self.assertIn("SYNTON+ MON", rows(m)[23])
        m.bus.key_down("D")
        m.run(20)
        m.bus.key_up("D")
        m.run(120)
        text = "\n".join(rows(m))
        self.assertRegex(text, r"[0-9A-F]{2}")
        self.assertIn(">", text)
        m.bus.key_down("R")
        m.run(20)
        m.bus.key_up("R")
        m.run(300)
        self.assertEqual(m.bus.rom_bank, 0)
        self.assertLess(m.cpu.pc, 0x2000)   # back in the bank-0 interpreter

    def test_bload_bytes_file(self):
        header = bytearray(25)
        header[0] = 0x20
        header[1:11] = b"TEST      "
        header[11:13] = (4).to_bytes(2, "little")
        header[13:15] = (0x3F00).to_bytes(2, "little")
        data = bytes([0x11, 0x22, 0x33, 0x44])
        pulses = (tape.encode_block(0, bytes(header), tape.HEADER_PILOT_PULSES)
                  + tape.encode_block(0xFF, data, tape.DATA_PILOT_PULSES))
        self.assertEqual(build_16k.main([]), 0)
        ace = Ace(open(ROM16, "rb").read())
        ace.m.run(120)
        for i in range(4):
            ace.m.bus.write(0x3F00 + i, 0)
        ace.m.bus.set_tape_input(pulses)
        A.fast_line(ace, "0 0 BLOAD TEST", settle=2)
        ace.m.run(4000)
        self.assertEqual(bytes(ace.m.bus.read(0x3F00 + i) for i in range(4)),
                         data)

    def test_mon_word_and_zero_greater(self):
        self.assertEqual(build_16k.main([]), 0)
        ace = Ace(open(ROM16, "rb").read())
        ace.m.run(120)
        A.fast_line(ace, "5 0> ."); ace.m.run(60)
        self.assertIn("1", A.text(ace))
        A.fast_line(ace, "0 0> ."); ace.m.run(60)
        self.assertIn("0", A.text(ace))
        A.fast_line(ace, "MON"); ace.m.run(60)
        self.assertIn("SYNTON+ MON", A.text(ace))


if __name__ == "__main__":
    unittest.main()
