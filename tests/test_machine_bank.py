# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""SYNTON+ banked 16 KB ROM (port $1F)."""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ace.memory import ROM16_SIZE, ROM_SIZE, AceBus   # noqa: E402
from ace.machine import AceMachine                    # noqa: E402


def image():
    rom = bytearray(ROM16_SIZE)
    rom[0] = 0x11
    rom[0x2000] = 0x22
    return bytes(rom)


class TestBankedRom(unittest.TestCase):
    def test_bank_switch(self):
        bus = AceBus(image())
        self.assertEqual(bus.read(0), 0x11)
        bus.port_out(0x001F, 1)
        self.assertEqual(bus.read(0), 0x22)
        self.assertEqual(bus.port_in(0x001F) & 1, 1)
        bus.port_out(0x001F, 0)
        self.assertEqual(bus.read(0), 0x11)
        self.assertEqual(bus.port_in(0x001F) & 1, 0)

    def test_reset_bank_zero(self):
        bus = AceBus(image())
        self.assertEqual(bus.rom_bank, 0)

    def test_8k_image_ignores_latch(self):
        rom = bytearray(ROM_SIZE)
        rom[0] = 0x33
        bus = AceBus(bytes(rom))
        bus.port_out(0x001F, 1)
        self.assertEqual(bus.read(0), 0x33)
        self.assertEqual(bus.rom_bank, 0)

    def test_machine_snapshot(self):
        m = AceMachine(image())
        self.assertEqual(m.state()["rom_bank"], 0)
        m.bus.port_out(0x001F, 1)
        self.assertEqual(m.state()["rom_bank"], 1)


if __name__ == "__main__":
    unittest.main()
