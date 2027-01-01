# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Tests for the in-repo Z80 assembler (SYNTON M1).

Golden encodings are the documented Z80 ISA.  The behaviour tests assemble
short programs and execute them on z80/core.py, so the encoder and the CPU
are checked against each other as well as against the bytes.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.asm import AsmError, assemble_text, assemble_file  # noqa: E402
from z80.core import Bus, Z80                                  # noqa: E402


# (source, expected bytes) - one instruction per case.
GOLDEN = [
    # no-operand
    ("NOP", "00"), ("HALT", "76"), ("DI", "F3"), ("EI", "FB"),
    ("EXX", "D9"), ("RET", "C9"), ("RETI", "ED4D"), ("RETN", "ED45"),
    ("RLA", "17"), ("RRA", "1F"), ("RLCA", "07"), ("RRCA", "0F"),
    ("DAA", "27"), ("CPL", "2F"), ("CCF", "3F"), ("SCF", "37"),
    ("NEG", "ED44"), ("RLD", "ED6F"), ("RRD", "ED67"),
    ("LDI", "EDA0"), ("LDIR", "EDB0"), ("LDDR", "EDB8"),
    ("CPI", "EDA1"), ("CPIR", "EDB1"), ("CPDR", "EDB9"),
    ("INI", "EDA2"), ("INIR", "EDB2"), ("OUTI", "EDA3"), ("OTDR", "EDBB"),
    # LD 8-bit
    ("LD B,C", "41"), ("LD A,(HL)", "7E"), ("LD (HL),A", "77"),
    ("LD (HL),$42", "3642"), ("LD A,$12", "3E12"), ("LD B,$34", "0634"),
    ("LD A,(BC)", "0A"), ("LD A,(DE)", "1A"),
    ("LD (BC),A", "02"), ("LD (DE),A", "12"),
    ("LD A,($1234)", "3A3412"), ("LD ($1234),A", "323412"),
    # LD 16-bit
    ("LD BC,$1234", "013412"), ("LD DE,$1234", "113412"),
    ("LD HL,$1234", "213412"), ("LD SP,$8000", "310080"),
    ("LD HL,($1234)", "2A3412"), ("LD ($1234),HL", "223412"),
    ("LD BC,($1234)", "ED4B3412"), ("LD ($1234),SP", "ED733412"),
    ("LD SP,HL", "F9"), ("LD SP,IX", "DDF9"), ("LD SP,IY", "FDF9"),
    ("LD A,I", "ED57"), ("LD A,R", "ED5F"),
    ("LD I,A", "ED47"), ("LD R,A", "ED4F"),
    # indexed
    ("LD (IX+5),B", "DD7005"), ("LD (IX-2),A", "DD77FE"),
    ("LD B,(IX+3)", "DD4603"), ("LD A,(IY-1)", "FD7EFF"),
    ("LD (IX+1),$55", "DD360155"),
    ("LD IX,$1234", "DD213412"), ("LD IY,($1234)", "FD2A3412"),
    ("LD ($1234),IX", "DD223412"),
    ("LD IXH,$12", "DD2612"), ("LD IXL,IXH", "DD6C"),
    # ALU
    ("ADD A,B", "80"), ("ADD A,(HL)", "86"), ("ADD A,$10", "C610"),
    ("ADD A,(IX+1)", "DD8601"), ("ADC A,C", "89"), ("SUB D", "92"),
    ("SBC A,E", "9B"), ("AND $0F", "E60F"), ("XOR A", "AF"),
    ("OR C", "B1"), ("CP 5", "FE05"),
    ("ADD HL,BC", "09"), ("ADD HL,SP", "39"),
    ("ADC HL,DE", "ED5A"), ("SBC HL,HL", "ED62"),
    ("ADD IX,BC", "DD09"), ("ADD IY,SP", "FD39"), ("ADD IX,IX", "DD29"),
    # inc/dec
    ("INC A", "3C"), ("DEC (HL)", "35"), ("INC BC", "03"),
    ("DEC SP", "3B"), ("INC IX", "DD23"), ("INC (IX+0)", "DD3400"),
    # jumps / calls / returns
    ("JP $1234", "C33412"), ("JP NZ,$1234", "C23412"),
    ("JP (HL)", "E9"), ("JP (IX)", "DDE9"), ("JP (IY)", "FDE9"),
    ("JR $", "18FE"), ("JR Z,$", "28FE"), ("DJNZ $", "10FE"),
    ("CALL $1234", "CD3412"), ("CALL C,$1234", "DC3412"),
    ("RET NZ", "C0"), ("RET C", "D8"),
    ("RST 0", "C7"), ("RST 8", "CF"), ("RST 56", "FF"),
    # stack
    ("PUSH BC", "C5"), ("PUSH AF", "F5"), ("PUSH IX", "DDE5"),
    ("POP DE", "D1"), ("POP AF", "F1"), ("POP IY", "FDE1"),
    # rotates / shifts / bit
    ("RLC B", "CB00"), ("RRC (HL)", "CB0E"), ("RL C", "CB11"),
    ("RR D", "CB1A"), ("SLA E", "CB23"), ("SRA H", "CB2C"),
    ("SLL A", "CB37"), ("SRL (HL)", "CB3E"),
    ("BIT 0,B", "CB40"), ("BIT 7,(HL)", "CB7E"), ("RES 2,C", "CB91"),
    ("SET 5,A", "CBEF"), ("RLC (IX+1)", "DDCB0106"),
    ("BIT 6,(IY-1)", "FDCBFF76"), ("SET 7,(IX+0)", "DDCB00FE"),
    # I/O
    ("IN A,($FE)", "DBFE"), ("IN B,(C)", "ED40"),
    ("OUT ($FE),A", "D3FE"), ("OUT (C),D", "ED51"),
    # exchange / interrupt mode
    ("EX DE,HL", "EB"), ("EX AF,AF'", "08"), ("EX (SP),HL", "E3"),
    ("EX (SP),IX", "DDE3"), ("IM 0", "ED46"), ("IM 1", "ED56"),
    ("IM 2", "ED5E"),
]


def asm_bytes(source, **kw):
    return bytes(assemble_text(source, **kw).data)


class TestGolden(unittest.TestCase):
    def test_encodings(self):
        for source, want in GOLDEN:
            with self.subTest(source=source):
                got = asm_bytes(source)
                self.assertEqual(got.hex().upper(), want,
                                 f"{source}: got {got.hex().upper()}")

    def test_determinism(self):
        src = "\n".join(s for s, _ in GOLDEN)
        self.assertEqual(asm_bytes(src), asm_bytes(src))


class TestDirectives(unittest.TestCase):
    def test_org_labels_forward_refs(self):
        src = """
        ORG $100
start:  LD A,1
        JR skip
        DB $FF
skip:   LD B,2
        DW start, skip
"""
        res = assemble_text(src)
        self.assertEqual(bytes(res.data).hex().upper(),
                         "3E011801FF060200010501")
        self.assertEqual(res.symbols["START"], 0x100)
        self.assertEqual(res.symbols["SKIP"], 0x105)

    def test_expressions(self):
        src = "DB 1+2*3, $10|1, %1010, 'A', ~0 & $FF, 1<<3, 16/3, 7%4"
        self.assertEqual(bytes(assemble_text(src).data),
                         bytes([7, 0x11, 10, 65, 0xFF, 8, 5, 3]))

    def test_db_dw_strings(self):
        src = 'DB "AB",0,"Z"\nDW "AB",$1234'
        self.assertEqual(bytes(assemble_text(src).data),
                         b"AB\x00Z" + bytes([0x42, 0x41, 0x34, 0x12]))

    def test_ds_and_align(self):
        src = """
        ORG $100
        DB 1
        DS 3,$AA
        ALIGN 8
        DB 2
"""
        res = assemble_text(src)
        self.assertEqual(res.origin, 0x100)
        self.assertEqual(res.data[0], 1)
        self.assertEqual(bytes(res.data[1:4]), b"\xAA\xAA\xAA")
        self.assertEqual(len(res.data), 9)
        self.assertEqual(res.data[8], 2)

    def test_equ(self):
        src = "BASE EQU $8000\n        LD HL,BASE+2"
        res = assemble_text(src)
        self.assertEqual(bytes(res.data).hex().upper(), "210280")
        self.assertEqual(res.symbols["BASE"], 0x8000)

    def test_listing_and_symbols(self):
        res = assemble_text("start: LD A,1\n       JR start")
        text = res.listing_text()
        self.assertIn("0000  3E 01", text)
        self.assertIn("START", res.symbol_text())

    def test_include(self):
        import tempfile
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "inc.asm"), "w") as fh:
            fh.write("VALUE EQU 42\n")
        main = os.path.join(d, "main.asm")
        with open(main, "w") as fh:
            fh.write('INCLUDE "inc.asm"\nDB VALUE\n')
        res = assemble_file(main)
        self.assertEqual(bytes(res.data), b"\x2a")


class TestErrors(unittest.TestCase):
    def assert_fails(self, src, fragment):
        with self.assertRaises(AsmError) as cm:
            assemble_text(src)
        self.assertIn(fragment, str(cm.exception).lower())

    def test_unknown_instruction(self):
        self.assert_fails("FROB A", "unknown instruction")

    def test_jr_out_of_range(self):
        self.assert_fails("JR $+200", "out of range")

    def test_duplicate_label(self):
        self.assert_fails("a: NOP\na: NOP", "duplicate label")

    def test_undefined_symbol(self):
        self.assert_fails("LD A,MISSING", "undefined symbol")

    def test_bad_rst(self):
        self.assert_fails("RST 5", "rst target")

    def test_bad_bit(self):
        self.assert_fails("BIT 8,A", "bit number")

    def test_byte_range(self):
        self.assert_fails("DB 256", "8-bit")

    def test_word_range(self):
        self.assert_fails("DW 70000", "16-bit")

    def test_mixed_index_halves(self):
        self.assert_fails("LD H,IXH", "mix")

    def test_ld_hl_hl(self):
        self.assert_fails("LD (HL),(HL)", "halt")

    def test_org_backwards(self):
        # A backward ORG used to overlap emitted bytes silently.
        self.assert_fails("ORG $100\nNOP\nORG $80\nNOP", "backwards")


def run_program(code, max_steps=2000):
    bus = Bus()
    bus.ram[0:len(code)] = code
    cpu = Z80(bus)
    cpu.pc = 0
    for _ in range(max_steps):
        if cpu.halted:
            break
        cpu.step()
    return cpu, bus


class TestBehaviour(unittest.TestCase):
    """Assemble then execute on z80/core.py."""

    def test_arithmetic(self):
        cpu, _ = run_program(asm_bytes(
            "LD A,5\nLD B,7\nADD A,B\nHALT"))
        self.assertEqual(cpu.a, 12)

    def test_memory(self):
        cpu, bus = run_program(asm_bytes(
            "LD HL,$8000\nLD (HL),$42\nLD A,(HL)\nHALT"))
        self.assertEqual(cpu.a, 0x42)
        self.assertEqual(bus.ram[0x8000], 0x42)

    def test_djnz_loop(self):
        cpu, _ = run_program(asm_bytes(
            "LD B,3\nLD A,0\nloop: INC A\nDJNZ loop\nHALT"))
        self.assertEqual(cpu.a, 3)

    def test_stack(self):
        cpu, _ = run_program(asm_bytes(
            "LD SP,$9000\nLD BC,$1234\nPUSH BC\nPOP DE\nHALT"))
        self.assertEqual((cpu.d << 8) | cpu.e, 0x1234)

    def test_indexed_memory(self):
        cpu, bus = run_program(asm_bytes(
            "LD IX,$8000\nLD (IX+2),$55\nLD A,(IX+2)\nHALT"))
        self.assertEqual(cpu.a, 0x55)
        self.assertEqual(bus.ram[0x8002], 0x55)

    def test_bits(self):
        cpu, _ = run_program(asm_bytes(
            "LD A,0\nSET 3,A\nBIT 3,A\nHALT"))
        self.assertEqual(cpu.a, 0x08)
        self.assertFalse(cpu.f & 0x40)         # bit 3 of A is set: Z clear

    def test_call_ret(self):
        cpu, _ = run_program(asm_bytes(
            "LD SP,$9000\nCALL sub\nHALT\nsub: LD A,$5A\nRET"))
        self.assertEqual(cpu.a, 0x5A)


class TestSelfTestBlob(unittest.TestCase):
    BLOB = """
        ORG $0000
        DI
        LD SP,$9000
        LD HL,$8000
        LD BC,8
fill:   LD (HL),$AA
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,fill
        LD IX,$8000
        LD A,(IX+0)
        CP $AA
        JP NZ,fail
        LD B,0
sum:    ADD A,B
        DJNZ sum
        JP ok
fail:   LD A,$FF
ok:     HALT
"""
    # Filled in by test_first_build_matches_expected_md5 once verified.
    EXPECTED_LEN = None
    EXPECTED_MD5 = None

    def test_blob_assembles_and_runs(self):
        res = assemble_text(self.BLOB)
        self.assertEqual(res.origin, 0)
        cpu, bus = run_program(bytes(res.data))
        self.assertTrue(cpu.halted)
        self.assertNotEqual(cpu.a, 0xFF)      # took the ok path

    def test_blob_deterministic(self):
        self.assertEqual(bytes(assemble_text(self.BLOB).data),
                         bytes(assemble_text(self.BLOB).data))


if __name__ == "__main__":
    unittest.main()
