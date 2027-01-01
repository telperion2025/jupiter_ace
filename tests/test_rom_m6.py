# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M6 acceptance: hybrid contract (pins + LOAD-time relocation).

The unit tests build the ROM with its physical pins, check the contract
coverage and the pin map, exercise the new stock-compatibility words, and
LOAD one preserved dictionary through the synthetic ROM to confirm that
header code fields and thread cells were rewritten.
"""
import glob
import json
import os
import re
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "probes", "synthetic-rom"))

from tools.asm import assemble_file          # noqa: E402
from tools.build_rom import apply_pins, load_pins  # noqa: E402
from ace.machine import AceMachine           # noqa: E402
from ace import tape                         # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")
PINS = os.path.join(ROOT, "src", "pins.asm")
CONTRACT = os.path.join(ROOT, "docs", "synthetic-rom", "contract.json")
FIXUPS = os.path.join(ROOT, "src", "fixups.asm")

_BUILD = assemble_file(SRC)
SYM = _BUILD.symbols
_USED = [(e.address, len(e.bytes_)) for e in _BUILD.listing
         if e.address is not None and e.bytes_]
_PINS = load_pins(PINS, SYM)
ROM = apply_pins(bytes(_BUILD.data), _PINS, _USED)

SCRPOS = 0x3C1C
STKBOT = 0x3C37
BUF = 0x26E0
NOISE = {0x00A9, 0x0E0C, 0x0E12, 0x1012, 0x104B, 0x11D4}


def boot():
    m = AceMachine(ROM)
    m.run(150)
    return m


def fast_line(m, text, settle=40):
    for i, ch in enumerate(text):
        m.bus.write(BUF + i, ord(ch))
    end = BUF + len(text)
    m.bus.write(end, 0xA0)
    m.bus.write(SCRPOS, end & 0xFF)
    m.bus.write(SCRPOS + 1, end >> 8)
    m.bus.key_down("ENTER")
    m.run(6)
    m.bus.key_up("ENTER")
    m.run(settle)


def text(m):
    return "".join(chr(b) if 32 <= b < 127 else " "
                   for b in m.bus.screen_text())


def row(m, r):
    return text(m)[r * 32:(r + 1) * 32]


def run(*lines):
    m = boot()
    for line in lines:
        fast_line(m, line)
    return m


def contract_addresses():
    refs = json.load(open(CONTRACT))["references"]
    return {int(k[1:], 16) for k, v in refs.items()
            if v["class"] in ("named", "internal-confirmed")}


def fixup_addresses():
    out = set()
    section = None
    with open(FIXUPS) as fh:
        for line in fh:
            line = line.split(";", 1)[0].strip()
            if line.startswith("FIX_TAB:"):
                section = "fix"
                continue
            if line.startswith("CODE_TAB:"):
                break
            if section == "fix" and line.upper().startswith("DEFW $"):
                a = int(line.split()[1].rstrip(",")[1:], 16)
                if a != 0xFFFF:
                    out.add(a)
    return out


class TestContractCoverage(unittest.TestCase):
    def test_every_confirmed_address_is_accounted_for(self):
        confirmed = contract_addresses()
        pinned = {a for a, _v, _n in _PINS}
        covered = fixup_addresses() | pinned | (confirmed & NOISE)
        self.assertEqual(confirmed - covered, set())

    def test_pin_holds_our_code(self):
        if not _PINS:
            self.skipTest("no free ROM slot for a physical pin")
        addr, value, _name = _PINS[0]
        self.assertEqual(addr, 0x1BB1)
        self.assertEqual(ROM[addr] | (ROM[addr + 1] << 8), value)
        self.assertEqual(value, SYM["P_FPLUS"])

    def test_our_code_fields_do_not_collide_with_the_contract(self):
        cfas = {v + 1 for k, v in SYM.items() if k.startswith("W_")}
        self.assertEqual(cfas & contract_addresses(), set())


class TestStockWords(unittest.TestCase):
    def test_pick(self):
        # Stock counts from 1: 1 PICK = DUP, 2 PICK = OVER.
        m = run("CLS 1 2 3 2 PICK . . . .")
        self.assertIn("2 3 2 1 ", row(m, 0))
        m = run("CLS 1 2 3 1 PICK . . . .")
        self.assertIn("3 3 2 1 ", row(m, 0))

    def test_roll(self):
        # Stock counts from 1: 3 ROLL = ROT, 2 ROLL = SWAP, 1 ROLL no-op.
        m = run("CLS 1 2 3 3 ROLL . . .")
        self.assertIn("1 3 2 ", row(m, 0))
        m = run("CLS 1 2 3 2 ROLL . . .")
        self.assertIn("2 3 1 ", row(m, 0))
        m = run("CLS 1 2 3 1 ROLL . . .")
        self.assertIn("3 2 1 ", row(m, 0))

    def test_unsigned_less_than(self):
        m = run("CLS 5 3 U< . 3 5 U< .")
        self.assertIn("0 1 ", row(m, 0))

    def test_unsigned_multiply(self):
        m = run("CLS 1000 1000 U* . .")
        # 1,000,000 = $0F4240: high 15, low 16960.
        self.assertIn("15 16960 ", row(m, 0))

    def test_double_add(self):
        m = run("CLS 0 0 5 0 D+ . .")
        self.assertIn("0 5 ", row(m, 0))

    def test_pictured_numeric(self):
        m = run("5 0 <# -5 SIGN #S #> TYPE")
        self.assertIn("-5", row(m, 22))

    def test_cls_homes_to_the_top(self):
        m = run("CLS 0 5 AT 65 EMIT")
        self.assertEqual(row(m, 0)[5], "A")


CROSSING = os.path.join(ROOT, "build", "games", "crossing.tap")


@unittest.skipUnless(os.path.exists(CROSSING), "build/games/crossing.tap missing")
class TestLoadRelocation(unittest.TestCase):
    """LOAD an in-house, stock-built 16K dictionary through our loader.

    CROSSING was compiled and saved by the stock ROM, runs from $3C51 to
    past $4000, and defines ROTL/ROTR with DEFINER CODE DOES> CALL ;.
    """

    @classmethod
    def setUpClass(cls):
        m = AceMachine(ROM, ram_pack_kb=16)
        m.run(150)
        fast_line(m, "LOAD CROSSING", settle=2)
        m.bus.set_tape_input(tape.tap_to_pulses(open(CROSSING, "rb").read()))
        m.run(3200)
        cls.m = m

    def word(self, name):
        """(length-field address, code value) of a loaded word."""
        m = self.m
        L = m.bus.read(0x3C4C) | (m.bus.read(0x3C4D) << 8)
        while L >= 0x3C51:
            n = m.bus.read(L) & 0x3F
            raw = bytes(m.bus.read(i) & 0x7F for i in range(L - 4 - n, L - 4))
            if raw.decode("ascii") == name:
                return L, m.bus.read(L + 1) | (m.bus.read(L + 2) << 8)
            L = m.bus.read(L - 2) | (m.bus.read(L - 1) << 8)
        self.fail(f"{name} not in the loaded dictionary")

    def test_stock_dictionary_is_relocated(self):
        self.assertIn("OK", text(self.m))
        stk = self.m.bus.read(STKBOT) | (self.m.bus.read(STKBOT + 1) << 8)
        self.assertGreater(stk, 0x4000)
        L, code = self.word("RUN")
        self.assertGreater(L, 0x4000)          # header in the RAM pack
        self.assertEqual(code, SYM["DOCOLON"])
        self.assertEqual(self.word("SEED")[1], SYM["P_DOBODY"])

    def test_does_child_runs_its_action(self):
        # ROTL/ROTR rotate the 32 bytes at the address in RA.  Point RA at
        # spare pack RAM; the DOES> action (CALL) must run the machine code
        # and return through the thread with the return stack intact.
        m = self.m
        base = 0x6000
        for i in range(32):
            m.bus.write(base + i, i)
        fast_line(m, f"{base} RA ! ROTL")
        self.assertEqual([m.bus.read(base + i) for i in range(32)],
                         list(range(1, 32)) + [0])
        fast_line(m, "ROTR ROTR")
        self.assertEqual([m.bus.read(base + i) for i in range(32)],
                         [31] + list(range(31)))
        fast_line(m, "3 4 + .")
        self.assertIn("7", text(m).split("3 4 + .")[-1][:4])


CHIMPS = os.path.join(ROOT, "build", "games", "chimps.tap")


@unittest.skipUnless(os.path.exists(CHIMPS), "build/games/chimps.tap missing")
class TestLoadedStackWords(unittest.TestCase):
    """Words that a typed line cannot reach on SYNTON (ROT, OVER, J, ...)
    exist only as relocation targets for stock-compiled threads.  CHIMPS
    was compiled by the stock ROM; its words exercise them."""

    @classmethod
    def setUpClass(cls):
        m = AceMachine(ROM, ram_pack_kb=16)
        m.run(150)
        fast_line(m, "LOAD CHIMPS", settle=2)
        m.bus.set_tape_input(tape.tap_to_pulses(open(CHIMPS, "rb").read()))
        m.run(4000)
        cls.m = m

    def cells(self, col, row):
        s = [self.m.bus.read(0x2400 + i) for i in range(768)]
        return [s[row * 32 + col], s[row * 32 + col + 1],
                s[row * 32 + 32 + col], s[row * 32 + 33 + col]]

    def test_rot(self):
        # CH1 is ( g -- ) C1 @ R1 @ ROT CH: ROT must give ( a b c -- b c a ).
        fast_line(self.m, "CLS 4 C1 ! 9 R1 ! 5 CH1")
        self.assertEqual(self.cells(4, 9), [5, 6, 7, 8])

    def test_dot_prints_a_trailing_space(self):
        fast_line(self.m, "CLS 12 . 34 .")
        self.assertIn("12 34 ", text(self.m))


if __name__ == "__main__":
    unittest.main()
