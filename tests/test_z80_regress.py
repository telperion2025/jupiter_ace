"""Z80 core regression tests (ROM-independent).

Each test pins a real-silicon behaviour that was wrong in this core
and broke the Jupiter Ace ROM (all found via golden-core lockstep
diffing and ROM tracing; see docs/jupiter-ace/design-spec.md):

 1. CP: X/Y flags come from the result (a - val), not the operand.
 2. ADD HL,rp: N flag is cleared (not preserved).
 3. CCF: carry is COMPLEMENTED, not preserved.
 4. JP/CALL cc for PO/PE/P/M (opcodes 0xE2/0xEA/0xF2/0xFA and
    0xE4/0xEC/0xF4/0xFC) exist and test PV/S correctly.
 5. LD r,(IX/IY+d) and LD (IX/IY+d),r use the REAL H/L as the other
    operand; only pure reg-reg moves remap H/L to IXH/IxL.
"""

import unittest

from z80.core import Z80
from ace.memory import AceBus

F_C, F_N, F_PV, F_H, F_Z, F_S = 0x01, 0x02, 0x04, 0x10, 0x40, 0x80
F3, F5 = 0x08, 0x20          # undocumented X/Y flag positions


def make_cpu(prog, ram=None):
    rom = bytearray(0x2000)
    for i, b in enumerate(prog):
        rom[i] = b
    bus = AceBus(bytes(rom))
    for a, v in (ram or {}).items():
        bus.write(a, v)
    cpu = Z80()
    cpu.bus = bus
    return cpu, bus


class TestCPFlagsXY(unittest.TestCase):
    def test_cp_xy_from_result(self):
        # CP A,r: X/Y from bits 3/5 of the result (A - r), not of r.
        # A=0x00, B=0x08: result 0xF8 -> F5=1, F3=1; the operand 0x08
        # alone would give F5=0.  The old bug copied X/Y from B.
        cpu, _ = make_cpu([0x3E, 0x00,      # LD A,0
                           0x06, 0x08,      # LD B,0x08
                           0xB8,            # CP B
                           0x76])
        for _ in range(10):
            cpu.step()
        f = cpu.f
        self.assertEqual(f & F5, F5, "F5 must come from result 0xF8, not B")
        self.assertEqual(f & F3, F3)
        self.assertEqual(f & F_C, 1)     # borrow

    def test_cp_xy_set_from_result(self):
        # A=0xFF, val=0x00: result 0xFF -> X/Y both set.
        cpu, _ = make_cpu([0x3E, 0xFF, 0x06, 0x00, 0xB8, 0x76])
        for _ in range(10):
            cpu.step()
        self.assertEqual(cpu.f & (F3 | F5), F3 | F5)


class TestAddHlRpN(unittest.TestCase):
    def test_add_hl_clears_n(self):
        # ADD HL,BC must clear N; SCF sets N=0 already, so set N first
        # via ADD A with... simplest: LD A; ADD A (sets N=0)... use
        # SUB to set N=1 then ADD HL,BC must clear it.
        cpu, _ = make_cpu([0x3E, 0x01,      # LD A,1
                           0x97,            # SUB A -> N=1
                           0x01, 0x34, 0x12,  # LD BC,0x1234
                           0x21, 0x00, 0x00,  # LD HL,0
                           0x09,            # ADD HL,BC
                           0x76])
        for _ in range(12):
            cpu.step()
        self.assertEqual(cpu.f & F_N, 0, "ADD HL,rp must clear N")
        self.assertEqual((cpu.h << 8) | cpu.l, 0x1234)


class TestCCF(unittest.TestCase):
    def test_ccf_complements(self):
        # CCF with C=0 -> C=1
        cpu, _ = make_cpu([0x3F, 0x76])
        cpu.f = 0x00                     # C=0
        cpu.step(); cpu.step()
        self.assertEqual(cpu.f & F_C, F_C, "CCF must set carry when clear")
        cpu2, _ = make_cpu([0x3F, 0x76])
        cpu2.f = F_C                     # C=1
        cpu2.step(); cpu2.step()
        self.assertEqual(cpu2.f & F_C, 0, "CCF must clear carry when set")
        self.assertEqual(cpu2.f & F_H, F_H, "H gets old carry")


class TestJpCallConditions(unittest.TestCase):
    def test_jp_po_pe_p_m(self):
        # JP PO,nn (0xE2) jumps when PV clear
        cpu, _ = make_cpu([0xE2, 0x08, 0x00, 0x00, 0x00, 0x00,
                           0x00, 0x00, 0x76])
        cpu.f = 0x00                     # PV clear
        cpu.step()                     # JP PO,0x0008 (taken)
        self.assertEqual(cpu.pc, 0x08)
        # JP PE,nn (0xEA) jumps when PV set
        cpu2, _ = make_cpu([0xEA, 0x08, 0x00, 0x00, 0x00, 0x00,
                            0x00, 0x00, 0x76])
        cpu2.f = F_PV
        cpu2.step()
        self.assertEqual(cpu2.pc, 0x08)
        # JP P (0xF2) jumps when S clear; JP M (0xFA) when S set
        cpu3, _ = make_cpu([0xF2, 0x08, 0x00, 0x00, 0x00, 0x00,
                            0x00, 0x00, 0x76])
        cpu3.f = 0x00
        cpu3.step()
        self.assertEqual(cpu3.pc, 0x08)
        cpu4, _ = make_cpu([0xFA, 0x08, 0x00, 0x00, 0x00, 0x00,
                            0x00, 0x00, 0x76])
        cpu4.f = F_S
        cpu4.step()
        self.assertEqual(cpu4.pc, 0x08)

    def test_call_conditionals(self):
        # CALL PO,nn pushes and jumps; CALL PE,nn falls through
        cpu, _ = make_cpu([0xE4, 0x08, 0x00, 0x00, 0x76])
        cpu.f = 0x00
        cpu.sp = 0x3000                 # stack in user RAM
        cpu.step()                     # CALL PO,0x0008 (taken)
        self.assertEqual(cpu.pc, 0x08)
        self.assertEqual(cpu.sp, 0x2FFE)
        self.assertEqual(cpu.bus.read(0x2FFE), 0x03)   # return addr
        cpu2, _ = make_cpu([0xEC, 0x08, 0x00, 0x00, 0x76])
        cpu2.f = 0x00                     # PE not taken
        cpu2.sp = 0x3000
        cpu2.step()
        self.assertEqual(cpu2.pc, 0x03)  # falls through (HALT at 3)
        self.assertEqual(cpu2.sp, 0x3000)


class TestIndexedLdRealRegisters(unittest.TestCase):
    """DD/FD 0x40-0x7F: the non-(HL) operand is the REAL register."""

    def test_ld_l_from_iy(self):
        # FD 6E 00: LD L,(IY+0) loads the real L
        cpu, bus = make_cpu([0xFD, 0x21, 0x02, 0x23,   # LD IY,0x2302
                             0xFD, 0x6E, 0x00,         # LD L,(IY+0)
                             0x76], {0x2302: 0x54})
        for _ in range(10):
            cpu.step()
        self.assertEqual(cpu.l, 0x54)
        self.assertEqual(cpu.iy, 0x2302, "IY must be untouched")

    def test_ld_h_from_ix(self):
        cpu, bus = make_cpu([0xDD, 0x21, 0x02, 0x23,
                             0xDD, 0x66, 0x00, 0x76], {0x2302: 0x41})
        for _ in range(10):
            cpu.step()
        self.assertEqual(cpu.h, 0x41)
        self.assertEqual(cpu.ix, 0x2302)

    def test_ld_mem_from_real_h_l(self):
        # FD 74 02: LD (IY+2),H writes the REAL H, not IYH
        cpu, bus = make_cpu([0xFD, 0x21, 0x02, 0x23,   # LD IY,0x2302
                             0x26, 0x77,               # LD H,0x77
                             0xFD, 0x74, 0x02,         # LD (IY+2),H
                             0x76])
        for _ in range(12):
            cpu.step()
        self.assertEqual(bus.read(0x2304), 0x77)
        self.assertEqual(cpu.iy, 0x2302)
        # and LD (IY+3),L writes the real L (0x00 here)
        cpu2, bus2 = make_cpu([0xFD, 0x21, 0x02, 0x23,
                              0x2E, 0x55,               # LD L,0x55
                              0xFD, 0x75, 0x03, 0x76])
        for _ in range(12):
            cpu2.step()
        self.assertEqual(bus2.read(0x2305), 0x55)

    def test_reg_reg_still_remapped(self):
        # pure reg-reg under FD: LD H,L -> LD IYH,IYL (undocumented)
        cpu, _ = make_cpu([0xFD, 0x21, 0x12, 0x34,   # LD IY,0x3412
                           0xFD, 0x65,               # LD IYH,IYL
                           0x76])
        for _ in range(8):
            cpu.step()
        self.assertEqual(cpu.iy, 0x1212, "IYH := IYL remap must hold")

    def test_ixh_ixl_access(self):
        # LD IXH,n (DD 26) and reading it back via LD B,IXH (DD 44)
        cpu, _ = make_cpu([0xDD, 0x21, 0x00, 0x00,
                           0xDD, 0x26, 0x5A,         # LD IXH,0x5A
                           0xDD, 0x44,               # LD B,IXH
                           0x76])
        for _ in range(12):
            cpu.step()
        self.assertEqual(cpu.b, 0x5A)
        self.assertEqual((cpu.ix >> 8) & 0xFF, 0x5A)


if __name__ == "__main__":
    unittest.main()


class TestIndexedImmediateStore(unittest.TestCase):
    """DD/FD 36 d n must fetch the displacement before the immediate."""

    def _run(self, prefix, ix_reg):
        from z80.core import Bus, Z80
        bus = Bus()
        bus.ram[0:4] = bytes([prefix, 0x36, 0x02, 0x55])
        cpu = Z80(bus)
        cpu.pc = 0
        if ix_reg == "ix":
            cpu.ix = 0x8000
        else:
            cpu.iy = 0x8000
        cpu.step()
        return bus

    def test_ld_ix_d_n(self):
        bus = self._run(0xDD, "ix")
        self.assertEqual(bus.ram[0x8002], 0x55)
        self.assertEqual(bus.ram[0x8055], 0x00)

    def test_ld_iy_d_n(self):
        bus = self._run(0xFD, "iy")
        self.assertEqual(bus.ram[0x8002], 0x55)
        self.assertEqual(bus.ram[0x8055], 0x00)


class TestRetConditions(unittest.TestCase):
    """RET cc, all eight conditions.

    Regression: the core's RET cc table only registered cc 0-3, so RET
    PO/PE/P/M (0xE0/0xE8/0xF0/0xF8) raised KeyError instead of decoding.
    Found 2026-11-29 via the Aquarius S1 BASIC ROM (which executes RET PE
    at boot); the Ace core shares the same table builder.
    """

    CASES = [
        (0xC0, F_Z, False), (0xC0, 0x00, True),    # RET NZ
        (0xC8, F_Z, True),  (0xC8, 0x00, False),   # RET Z
        (0xD0, F_C, False), (0xD0, 0x00, True),    # RET NC
        (0xD8, F_C, True),  (0xD8, 0x00, False),   # RET C
        (0xE0, F_PV, False), (0xE0, 0x00, True),   # RET PO
        (0xE8, F_PV, True),  (0xE8, 0x00, False),  # RET PE
        (0xF0, F_S, False),  (0xF0, 0x00, True),   # RET P
        (0xF8, F_S, True),   (0xF8, 0x00, False),  # RET M
    ]

    def _ret_case(self, opcode, f, taken):
        from z80.core import Bus, Z80
        bus = Bus()
        bus.ram[0x0000] = opcode
        bus.ram[0x0100] = 0x34          # return address $1234 (little-endian)
        bus.ram[0x0101] = 0x12
        cpu = Z80(bus)
        cpu.f = f
        cpu.sp = 0x0100
        cpu.step()
        if taken:
            self.assertEqual(cpu.pc, 0x1234)
        else:
            self.assertEqual(cpu.pc, 0x0001)

    def test_ret_all_conditions(self):
        for opcode, f, taken in self.CASES:
            with self.subTest(opcode=hex(opcode), f=hex(f), taken=taken):
                self._ret_case(opcode, f, taken)
