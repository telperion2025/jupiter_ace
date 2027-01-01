# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Keyboard matrix tests (Stage 2).

Empirically golden against the real ROM's keyboard routine:
* idle half-rows read 0xFF (all keys open);
* IN low byte 0xFE, high byte selects the half-row 0xFE..0x7F;
* pressed keys pull their bit (0-4) LOW;
* the matrix layout matches ace.memory.AceBus.KEY_MATRIX, verified by
  driving the ROM and reading what the kernel echoed [C].

Tests are ROM-independent: a zero-filled dummy ROM is used.
"""

import unittest

from ace.memory import AceBus

DUMMY_ROM = bytes(8192)


def fresh_bus() -> AceBus:
    return AceBus(DUMMY_ROM)


class TestKeyPorts(unittest.TestCase):
    def test_idle_reads_0xff(self):
        bus = fresh_bus()
        for row_addr in AceBus.KEY_ROW_ADDR:
            self.assertEqual(bus.port_in((row_addr << 8) | 0xFE), 0xFF)

    def test_press_releases_bit(self):
        bus = fresh_bus()
        port = (0xFE << 8) | 0xFE          # row 0
        bus.key_down_rc(0, 2)              # Z
        self.assertEqual(bus.port_in(port), 0xFB)
        bus.key_up_rc(0, 2)
        self.assertEqual(bus.port_in(port), 0xFF)

    def test_multiple_keys_in_row(self):
        bus = fresh_bus()
        port = (0x7F << 8) | 0xFE          # row 7
        bus.key_down_rc(7, 0)              # SPACE
        bus.key_down_rc(7, 4)              # V
        self.assertEqual(bus.port_in(port), 0xFF & ~(0x01 | 0x10))

    def test_rejects_out_of_matrix(self):
        bus = fresh_bus()
        with self.assertRaises(ValueError):
            bus.key_down_rc(8, 0)
        with self.assertRaises(ValueError):
            bus.key_up_rc(0, 5)

    def test_non_keyboard_port_floats_high(self):
        bus = fresh_bus()
        self.assertEqual(bus.port_in(0x00), 0xFF)
        self.assertEqual(bus.port_in((0xFE << 8) | 0xFD), 0xFF)  # low byte != 0xFE
        self.assertEqual(bus.port_in((0x11 << 8) | 0xFE), 0xFF)  # unknown half-row


class TestNamedKeys(unittest.TestCase):
    def test_named_press_hits_expected_bit(self):
        bus = fresh_bus()
        bus.key_down("Z")
        self.assertEqual(bus.port_in((0xFE << 8) | 0xFE), 0xFB)

    def test_all_named_keys_decode(self):
        bus = fresh_bus()
        for row, keys in enumerate(AceBus.KEY_MATRIX):
            for bit, name in enumerate(keys):
                bus.key_clear()
                bus.key_down(name)
                expect = 0xFF & ~(1 << bit)
                addr = (AceBus.KEY_ROW_ADDR[row] << 8) | 0xFE
                self.assertEqual(bus.port_in(addr), expect,
                                 f"{name} should be row {row} bit {bit}")
                bus.key_up(name)
                self.assertEqual(bus.port_in(addr), 0xFF, name)

    def test_key_clear_releases_everything(self):
        bus = fresh_bus()
        bus.key_down("SHIFT")
        bus.key_down("ENTER")
        bus.key_down("SPACE")
        bus.key_clear()
        for row_addr in AceBus.KEY_ROW_ADDR:
            self.assertEqual(bus.port_in((row_addr << 8) | 0xFE), 0xFF)

    def test_unknown_key_name_rejected(self):
        bus = fresh_bus()
        with self.assertRaises(ValueError):
            bus.key_down("F1")


if __name__ == "__main__":
    unittest.main()
