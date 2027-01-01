# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Z80 core regression tests (ROM-independent).

Each test pins a real-silicon behaviour that was wrong in this core
and broke the Jupiter Ace ROM (all found via golden-core lockstep
diffing and ROM tracing; see docs/jupiter-ace/design-spec.md):

 1. CP: X/Y flags come from the operand, not the result (ZEXALL rule).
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
    def test_cp_xy_from_operand(self):
        # CP copies F3/F5 from the operand, not the result (ZEXALL rule).
        # A=0x00, B=0x28: operand bits 5/3 = both set; the result 0xD8
        # has F5 clear, so a result-based core gets this wrong.
        cpu, _ = make_cpu([0x3E, 0x00,      # LD A,0
                           0x06, 0x28,      # LD B,0x28
                           0xB8,            # CP B
                           0x76])
        for _ in range(10):
            cpu.step()
        f = cpu.f
        self.assertEqual(f & F5, F5, "F5 must come from B, not the result")
        self.assertEqual(f & F3, F3)
        self.assertEqual(f & F_C, 1)     # borrow

    def test_cp_zero_operand(self):
        # A=0xFF, val=0x00: operand 0 -> X/Y clear even though 0xFF sets them.
        cpu, _ = make_cpu([0x3E, 0xFF, 0x06, 0x00, 0xB8, 0x76])
        for _ in range(10):
            cpu.step()
        self.assertEqual(cpu.f & (F3 | F5), 0)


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


class TestZexRegressions(unittest.TestCase):
    """Cases the earlier core got wrong; the shared TRS-80 core is
    ZEXDOC/ZEXALL clean, and these pin the behaviours the Ace fork lacked."""

    def test_daa_subtract_branch(self):
        # 9A - 06 - 60 = 34: C stays set, H clears (lo was > 5).
        cpu, _ = make_cpu([0x27, 0x76])
        cpu.a, cpu.f = 0x9A, F_N | F_C | F_H
        cpu.step()
        self.assertEqual(cpu.a, 0x34)
        self.assertEqual(cpu.f & (F_C | F_N | F_H), F_C | F_N)
        # 00 - 60 = A0: the 0x60 adjust sets carry here too.
        cpu, _ = make_cpu([0x27, 0x76])
        cpu.a, cpu.f = 0x00, F_N | F_C
        cpu.step()
        self.assertEqual(cpu.a, 0xA0)
        self.assertEqual(cpu.f & (F_C | F_N | F_H), F_C | F_N)

    def test_rld_rrd(self):
        cpu, bus = make_cpu([0xED, 0x6F, 0x76])       # RLD
        cpu.a, cpu.f = 0x06, 0xC1
        cpu.set_hl(0x3000)
        bus.write(0x3000, 0x35)
        cpu.step()
        self.assertEqual(cpu.a, 0x03)
        self.assertEqual(bus.read(0x3000), 0x56)
        self.assertEqual(cpu.f & (F_C | F_PV), F_C | F_PV)

        cpu, bus = make_cpu([0xED, 0x67, 0x76])       # RRD
        cpu.a, cpu.f = 0x06, 0xC1
        cpu.set_hl(0x3000)
        bus.write(0x3000, 0x35)
        cpu.step()
        self.assertEqual(cpu.a, 0x05)
        self.assertEqual(bus.read(0x3000), 0x63)
        self.assertEqual(cpu.f & (F_C | F_PV), F_C | F_PV)

    def _block_ld(self, op, a, v, bc, f):
        cpu, bus = make_cpu([0xED, op, 0x76])
        cpu.a, cpu.f = a, f
        cpu.set_bc(bc)
        cpu.set_hl(0x3000)
        cpu.set_de(0x3100)
        bus.write(0x3000, v)
        cpu.step()
        return cpu

    def test_ldi_ldd_flags(self):
        self.assertEqual(self._block_ld(0xA0, 0x60, 0xFE, 2, 0x00).f, 0x2C)
        self.assertEqual(self._block_ld(0xA8, 0x68, 0x52, 1, 0xC1).f, 0xE9)

    def _block_cp(self, op, a, v, bc, f):
        cpu, bus = make_cpu([0xED, op, 0x76])
        cpu.a, cpu.f = a, f
        cpu.set_bc(bc)
        cpu.set_hl(0x3000)
        bus.write(0x3000, v)
        cpu.step()
        return cpu

    def test_cpi_cpd_flags(self):
        self.assertEqual(self._block_cp(0xA1, 0x52, 0x4F, 2, 0xC1).f, 0x37)
        self.assertEqual(self._block_cp(0xB1, 0x52, 0x52, 2, 0x00).f, 0x46)
        self.assertEqual(self._block_cp(0xA9, 0x68, 0x52, 1, 0xC1).f, 0x23)

    def test_dec_pv_at_0x80(self):
        cpu, _ = make_cpu([0x3D, 0x76])
        cpu.a, cpu.f = 0x80, 0
        cpu.step()
        self.assertEqual(cpu.a, 0x7F)
        self.assertEqual(cpu.f & F_PV, F_PV)

    def test_add_index_self(self):
        cpu, _ = make_cpu([0xDD, 0x29, 0x76])         # ADD IX,IX
        cpu.ix, cpu.hl = 0x1234, 0x0100
        cpu.step()
        self.assertEqual(cpu.ix, 0x2468)
        cpu, _ = make_cpu([0xFD, 0x29, 0x76])         # ADD IY,IY
        cpu.iy, cpu.hl = 0x1234, 0x0100
        cpu.step()
        self.assertEqual(cpu.iy, 0x2468)

    def test_indexed_inc_dec_consumes_displacement_once(self):
        cpu, bus = make_cpu([0xDD, 0x34, 0x02, 0x76])
        cpu.ix = 0x3000
        bus.write(0x3002, 0x41)
        cpu.step()
        self.assertEqual(bus.read(0x3002), 0x42)
        self.assertEqual(cpu.pc, 3)
        cpu, bus = make_cpu([0xDD, 0x35, 0x02, 0x76])
        cpu.ix = 0x3000
        bus.write(0x3002, 0x41)
        cpu.step()
        self.assertEqual(bus.read(0x3002), 0x40)
        self.assertEqual(cpu.pc, 3)

    def test_ed_ir_directions(self):
        cases = [
            (0x47, dict(i=0x12, a=0x56), lambda c: c.i == 0x56),   # LD I,A
            (0x4F, dict(r=0x12, a=0x56), lambda c: c.r == 0x56),   # LD R,A
            (0x57, dict(i=0x12, a=0x00), lambda c: c.a == 0x12),   # LD A,I
            (0x5F, dict(r=0x34, a=0x00), lambda c: c.a == 0x36),   # LD A,R
        ]
        for op, init, ok in cases:
            with self.subTest(op=hex(op)):
                cpu, _ = make_cpu([0xED, op, 0x76])
                for k, v in init.items():
                    setattr(cpu, k, v)
                cpu.step()
                self.assertTrue(ok(cpu))

    def test_im_encodings(self):
        for op, im in ((0x46, 0), (0x4E, 0), (0x56, 1), (0x76, 1),
                       (0x5E, 2), (0x7E, 2)):
            with self.subTest(op=hex(op)):
                cpu, _ = make_cpu([0xED, op, 0x76])
                cpu.im = 7
                cpu.step()
                self.assertEqual(cpu.im, im)

    def test_bit_hl_xy_from_wz(self):
        # LD A,(0x2800) sets WZ=0x2801; BIT 0,(HL) takes F3/F5 from WZ's
        # high byte (0x28), not from the zero tested byte.
        cpu, bus = make_cpu([0x3A, 0x00, 0x28, 0xCB, 0x46, 0x76])
        cpu.set_hl(0x3000)
        bus.write(0x3000, 0x00)
        cpu.step()
        cpu.step()
        self.assertEqual(cpu.f & 0x28, 0x28)
        self.assertEqual(cpu.f & F_Z, F_Z)

    def test_ini_flags(self):
        for in_byte, want_n in ((0x5A, 0), (0x80, F_N)):
            cpu, bus = make_cpu([0xED, 0xA2, 0x76])
            bus.port_in = lambda port, v=in_byte: v
            cpu.b, cpu.c = 0x00, 0xF0
            cpu.set_hl(0x3000)
            cpu.f = 0
            cpu.step()
            self.assertEqual(bus.read(0x3000), in_byte)
            self.assertEqual(cpu.b, 0xFF)
            self.assertEqual(cpu.f & F_N, want_n)
