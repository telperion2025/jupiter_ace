# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""The committed DIAG tape: header, LOAD, menu and memory test.

The diagnostics program is ordinary Ace Forth compiled through the stock
ROM, so the end-to-end part runs on the stock image in resources/ROM/
(or ACE_ROM, if set).  The tape container checks need no ROM.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # stock_rom

from ace import tape                               # noqa: E402
from ace_drive import QUERY_PC, Ace                 # noqa: E402
import stock_rom                                    # noqa: E402

TAP = os.path.join(ROOT, "build", "diagnostics.tap")
TZX = os.path.join(ROOT, "build", "diagnostics.tzx")


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


STOCK_ROM = stock_rom.find()


class TestDiagnosticsTapeFile(unittest.TestCase):
    def test_header_and_length(self):
        blocks = list(tape.tap_blocks(read_bytes(TAP)))
        self.assertEqual(len(blocks), 2)
        (flag_h, header), (flag_d, data) = blocks
        self.assertEqual(flag_h, 0)
        self.assertEqual(flag_d, 0xFF)
        self.assertEqual(len(header), 25)
        self.assertEqual(header[0], 0)                  # dictionary file
        self.assertEqual(header[1:11].decode("ascii").strip(), "DIAG")
        length = int.from_bytes(header[11:13], "little")
        start = int.from_bytes(header[13:15], "little")
        self.assertEqual(length, len(data))
        self.assertEqual(start, 0x3C51)                 # stock STKBOT

    def test_tzx_twin(self):
        self.assertEqual(read_bytes(TZX),
                         tape.tap_to_tzx(read_bytes(TAP)))


@unittest.skipUnless(STOCK_ROM, "stock Ace ROM not found (resources/ROM/ace.rom or ACE_ROM)")
class TestDiagnosticsRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom = read_bytes(STOCK_ROM)
        cls.pulses = tape.tap_to_pulses(read_bytes(TAP))

    def boot(self):
        ace = Ace(self.rom, ram_pack_kb=16)
        ace.feed("LOAD DIAG", settle=2)
        ace.m.bus.set_tape_input(self.pulses)
        ace.m.run(1600)
        return ace

    @staticmethod
    def press(ace, key, hold=8, settle=30):
        ace.m.bus.key_down(key)
        ace.m.run(hold)
        ace.m.bus.key_up(key)
        ace.m.run(settle)

    def test_load_menu_and_memory(self):
        ace = self.boot()
        text = ace.text()
        self.assertIn("Dict: DIAG", text)
        self.assertIn("OK", text)

        ace.feed("DIAG", settle=2)
        ace.m.run(300)
        text = ace.text()
        for wanted in ("ACE DIAGNOSTICS", "1 MEMORY", "2 SCREEN",
                       "3 KEYBOARD", "4 SOUND", "5 TIMING", "6 DEMO",
                       "Q QUIT", "SELECT:"):
            self.assertIn(wanted, text)

        self.press(ace, "1")
        ace.m.run(900)
        text = ace.text()
        self.assertIn("MEMORY TEST", text)
        self.assertIn("RAM 2800: OK", text)
        self.assertIn("RAMTOP K: 32", text)
        self.assertIn("PRESS A KEY", text)

        # Any key returns to the menu.
        self.press(ace, "SPACE")
        ace.m.run(200)
        self.assertIn("ACE DIAGNOSTICS", ace.text())

        # Q quits the menu and clears the screen.
        self.press(ace, "Q")
        ace.m.run(200)
        self.assertIn(ace.m.cpu.pc, QUERY_PC)
        self.assertNotIn("ACE DIAGNOSTICS", ace.text())


if __name__ == "__main__":
    unittest.main()
