# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M3 acceptance: the Forth kernel's interpreter, compiler and control words.

Lines are injected into the input buffer and submitted with ENTER (the editor
path is exercised by m3_conformance.py; this keeps the unit tests fast).
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")
BUILD = assemble_file(SRC)
ROM = bytes(BUILD.data)
SYM = BUILD.symbols

SCRPOS = 0x3C1C
CONTEXT = 0x3C33


def boot():
    m = AceMachine(ROM)
    m.run(150)
    return m


def fast_line(m, text, settle=30):
    buf = 0x26E0
    for i, ch in enumerate(text):
        m.bus.write(buf + i, ord(ch))
    end = buf + len(text)
    m.bus.write(end, 0xA0)
    m.bus.write(SCRPOS, end & 0xFF)
    m.bus.write(SCRPOS + 1, end >> 8)
    m.bus.key_down("ENTER")
    m.run(6)
    m.bus.key_up("ENTER")
    m.run(settle)


def row(m, r=22):
    s = bytes(m.bus.screen_text())
    return "".join(chr(b) if 32 <= b < 127 else " "
                   for b in s[r * 32:(r + 1) * 32])


def run(*lines):
    m = boot()
    for line in lines:
        fast_line(m, line)
    return m


class TestInterpreter(unittest.TestCase):
    def test_arithmetic(self):
        m = run("1 2 + .")
        self.assertIn("3", row(m))

    def test_stack_words(self):
        m = run("5 DUP * .")
        self.assertIn("25", row(m))

    def test_number_base(self):
        m = run("10 3 /MOD . .")
        self.assertIn("3 1 ", row(m))

    def test_comparison(self):
        m = run("3 4 < .", "4 3 < .")
        self.assertIn("0", row(m))
        m2 = run("3 4 < .")
        self.assertIn("1", row(m2))

    def test_comment(self):
        m = run("( ignored ) 1 2 + .")
        self.assertIn("3", row(m))

    def test_string(self):
        m = run(': HI ." HELLO" ;', "HI")
        self.assertIn("HELLO", row(m))


class TestCompiler(unittest.TestCase):
    def test_colon_definition(self):
        m = run(": SQ DUP * ;", "5 SQ .")
        self.assertIn("25", row(m))

    def test_if_else_then(self):
        m = run(": T IF 111 ELSE 222 THEN ;", "0 T .", "1 T .")
        self.assertIn("111", row(m))
        m2 = run(": T IF 111 ELSE 222 THEN ;", "0 T .")
        self.assertIn("222", row(m2))

    def test_begin_until(self):
        m = run(": B BEGIN 1+ DUP 5 = UNTIL ;", "0 B .")
        self.assertIn("5", row(m))

    def test_do_loop(self):
        m = run(": C 0 5 0 DO I + LOOP ;", "C .")
        self.assertIn("10", row(m))

    def test_do_loop_print(self):
        m = run(": N 10 0 DO I . LOOP ;", "N")
        self.assertIn("0 1 2 3 4 5 6 7 8 9 ", row(m))

    def test_recursion(self):
        m = run(": FACT DUP 2 < IF", "DROP 1 ELSE DUP 1- FACT *",
                "THEN ;", "5 FACT .")
        self.assertIn("120", row(m))

    def test_compiled_body_layout(self):
        m = run(": SQ DUP * ;")
        ctx = m.bus.read(CONTEXT) | (m.bus.read(CONTEXT + 1) << 8)
        L = m.bus.read(ctx) | (m.bus.read(ctx + 1) << 8)
        self.assertEqual(m.bus.read(L) & 0x3F, 2)          # name length
        self.assertEqual(SYM["DOCOLON"],
                         m.bus.read(L + 1) | (m.bus.read(L + 2) << 8))
        body = L + 3
        self.assertEqual(SYM["W_DUP"] + 1,
                         m.bus.read(body) | (m.bus.read(body + 1) << 8))
        self.assertEqual(SYM["W__2A"] + 1,
                         m.bus.read(body + 2) | (m.bus.read(body + 3) << 8))
        self.assertEqual(SYM["W_EXIT"] + 1,
                         m.bus.read(body + 4) | (m.bus.read(body + 5) << 8))

    def test_loop_offsets_are_signed(self):
        m = run(": C 0 5 0 DO I + LOOP ;")
        ctx = m.bus.read(CONTEXT) | (m.bus.read(CONTEXT + 1) << 8)
        L = m.bus.read(ctx) | (m.bus.read(ctx + 1) << 8)
        # walk the body; find the (LOOP) cell and check its inline back offset
        i = L + 3
        while True:
            w = m.bus.read(i) | (m.bus.read(i + 1) << 8)
            i += 2
            if w == SYM["W_EXIT"] + 1:
                self.fail("(LOOP) not found in body")
            if w == SYM["W_PARENLOOP"] + 1:
                off = (m.bus.read(i) | (m.bus.read(i + 1) << 8))
                off = off - 65536 if off > 32767 else off
                self.assertLess(off, 0)
                break


class TestDefiningWords(unittest.TestCase):
    def test_variable(self):
        m = run("42 VARIABLE X", "X @ .")
        self.assertIn("42", row(m))

    def test_constant(self):
        m = run("7 CONSTANT SEVEN", "SEVEN .")
        self.assertIn("7", row(m))

    def test_variable_store(self):
        m = run("0 VARIABLE V", "99 V !", "V @ .")
        self.assertIn("99", row(m))


if __name__ == "__main__":
    unittest.main()
