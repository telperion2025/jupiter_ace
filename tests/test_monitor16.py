"""SYNTON+ 16 KB banked image and monitor smoke test."""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ace.machine import AceMachine                 # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
