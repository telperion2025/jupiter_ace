# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""SYNTON+ development image: monitor E/G and the 2LITERAL path.

The release 16 KB image is frozen and byte-identical; these features live
in build/synthetic-16k-dev.rom, built from src/rom16dev.asm and
src/monitor_dev.asm.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "probes", "synthetic-rom"))

from ace import tape                              # noqa: E402
from ace.machine import AceMachine                # noqa: E402
from ace_drive import Ace                          # noqa: E402
import m6_audit as A                               # noqa: E402
from tools import build_16k                        # noqa: E402

ROM = os.path.join(ROOT, "build", "synthetic-16k-dev.rom")
SYM = os.path.join(ROOT, "build", "synthetic-16k-dev.sym")


def setUpModule():
    build_16k.main(["--dev"])


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def rows(m):
    return ["".join(chr(m.bus.read(0x2400 + r * 32 + i) & 0x7F)
                    for i in range(32)) for r in range(24)]


def text(m):
    return "\n".join(rows(m))


def press(m, key, hold=20, settle=25):
    m.bus.key_down(key)
    m.run(hold)
    m.bus.key_up(key)
    m.run(settle)


def type_text(m, chars):
    for ch in chars:
        press(m, ch)


class TestMonitorDev(unittest.TestCase):
    def test_edit_and_call(self):
        m = AceMachine(read_bytes(ROM))
        m.run(120)
        m.cpu.pc = 0x30
        m.run(3)
        self.assertIn("SYNTON+ MON DEV", text(m))
        self.assertIn("E=EDIT", text(m))
        self.assertIn("G=CALL", text(m))

        # E 2790 : LD A,$42 / LD ($27A0),A / RET
        press(m, "E")
        type_text(m, "2790")
        type_text(m, "3E4232A027C9")
        press(m, "ENTER")
        self.assertEqual(
            bytes(m.bus.read(0x2790 + i) for i in range(6)),
            bytes([0x3E, 0x42, 0x32, 0xA0, 0x27, 0xC9]))

        # G 2790 : run the routine; it stores $42 and RETs to the monitor.
        press(m, "G")
        type_text(m, "2790")
        m.run(10)
        self.assertEqual(m.bus.read(0x27A0), 0x42)
        self.assertIn(">", text(m))


class Test2LiteralDev(unittest.TestCase):
    @staticmethod
    def block(payload):
        return (len(payload) + 1).to_bytes(2, "little") + bytes(payload) \
            + bytes([tape._xor_checksum(payload)])

    def tape(self):
        # One immediate word: name, 2-byte field, link to the RAM FORTH
        # header, length/imm flag, stock COMPILE code $1108, EXIT body.
        data = (b"2LITERA\xcc" + b"\x00\x00" + b"\x49\x3c"
                + b"\x48" + b"\x08\x11" + b"\xb6\x04")
        header = bytearray(25)
        header[0] = 0
        header[1:11] = b"2literal  "
        header[11:13] = len(data).to_bytes(2, "little")
        header[13:15] = (0x3C51).to_bytes(2, "little")
        header[15:17] = (0x3C5D).to_bytes(2, "little")
        header[17:19] = (0x3C4C).to_bytes(2, "little")
        header[19:21] = (0x3C4C).to_bytes(2, "little")
        header[21:23] = (0x3C4F).to_bytes(2, "little")
        header[23:25] = (0x3C51 + len(data)).to_bytes(2, "little")
        return self.block(header) + self.block(data)

    def boot(self):
        ace = Ace(read_bytes(ROM), ram_pack_kb=16)
        A.fast_line(ace, "LOAD 2literal", settle=2)
        ace.m.bus.set_tape_input(tape.tap_to_pulses(self.tape()))
        ace.m.run(4000)
        return ace

    def test_compiler_word_and_brackets(self):
        ace = self.boot()
        self.assertIn("OK", A.text(ace))

        # The stock header code $1108 was retargeted to our dev action.
        sym = {}
        with open(SYM) as fh:
            for line in fh:
                p = line.split()
                if len(p) == 2:
                    sym[p[1]] = int(p[0], 16)
        want = sym["C_2LITERAL"]
        cur = ace.read16(0x3C4C)
        got = ace.m.bus.read(cur + 1) | (ace.m.bus.read(cur + 2) << 8)
        self.assertEqual(got, want)

        # [ and ] are dev-dictionary words; 2LITERAL compiles two inline
        # cells, so T leaves 10 then 20 on the stack.
        A.fast_line(ace, ": T [ 10 20 ] 2LITERAL ;", settle=2)
        ace.m.run(100)
        self.assertEqual(ace.err, 0xFF)
        A.fast_line(ace, "T", settle=2)
        ace.m.run(100)
        sp = ace.read16(0x3C3B)
        self.assertEqual(ace.read16(sp - 2), 20)
        self.assertEqual(ace.read16(sp - 4), 10)


if __name__ == "__main__":
    unittest.main()
