# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""IM 2 takes the routine's address from the vector table, not the table
address itself (found by the Farhaul engine spike, farhaul/fhspike.asm)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from z80.core import Z80    # noqa: E402


class Bus:
    def __init__(self):
        self.mem = bytearray(65536)

    def read(self, a):
        return self.mem[a & 0xFFFF]

    def write(self, a, v):
        self.mem[a & 0xFFFF] = v & 0xFF

    def port_in(self, port):
        return 0xFF

    def port_out(self, port, v):
        pass


class TestIM2(unittest.TestCase):
    def test_vector_is_read_from_the_table(self):
        bus = Bus()
        bus.mem[0x7DFF] = 0x34          # table word at I*256 + $FF
        bus.mem[0x7E00] = 0x12
        cpu = Z80(bus)
        cpu.i = 0x7D
        cpu.im = 2
        cpu.iff1 = cpu.iff2 = True
        cpu.sp = 0x8000
        cpu.pc = 0x4000
        cpu.int_line = True
        ts = cpu.step()
        self.assertEqual(cpu.pc, 0x1234)
        self.assertEqual(ts, 19)
        self.assertEqual((bus.mem[0x7FFF], bus.mem[0x7FFE]), (0x40, 0x00))


if __name__ == "__main__":
    unittest.main()
