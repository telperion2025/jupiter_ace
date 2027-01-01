# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Tests for the ROM build driver (SYNTON M1)."""
import hashlib
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from tools.asm import assemble_file          # noqa: E402
from tools.build_rom import build            # noqa: E402

SELFTEST = os.path.join(ROOT, "src", "selftest.asm")
SELFTEST_MD5 = "a7de5c8f9440cd8ee9446c34b98207b9"
SELFTEST_LEN = 41


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def _paths(self, name="out.bin"):
        out = os.path.join(self.tmp, name)
        return (out, out + ".lst", out + ".sym", out + ".map")

    def test_selftest_exact_bytes(self):
        out, lst, sym, mp = self._paths()
        rc = build(SELFTEST, out, size=0, lst=lst, sym=sym, mapfile=mp)
        self.assertEqual(rc, 0)
        data = open(out, "rb").read()
        self.assertEqual(len(data), SELFTEST_LEN)
        self.assertEqual(hashlib.md5(data).hexdigest(), SELFTEST_MD5)
        for path in (lst, sym, mp):
            self.assertTrue(os.path.exists(path))
            self.assertTrue(os.path.getsize(path) > 0)
        self.assertIn("FILL", open(sym).read())

    def test_selftest_runs(self):
        res = assemble_file(SELFTEST)
        from z80.core import Bus, Z80
        bus = Bus()
        bus.ram[0:len(res.data)] = res.data
        cpu = Z80(bus)
        cpu.pc = 0
        for _ in range(5000):
            if cpu.halted:
                break
            cpu.step()
        self.assertTrue(cpu.halted)
        self.assertNotEqual(cpu.a, 0xFF)       # ok path, not fail

    def test_size_mismatch_fails(self):
        out, _, _, _ = self._paths()
        rc = build(SELFTEST, out, size=8192)
        self.assertEqual(rc, 1)
        self.assertFalse(os.path.exists(out))

    def test_pad_and_split(self):
        out, _, _, _ = self._paths("synth.rom")
        rc = build(SELFTEST, out, size=8192, pad=True, fill=0xFF, split=True)
        self.assertEqual(rc, 0)
        data = open(out, "rb").read()
        self.assertEqual(len(data), 8192)
        self.assertEqual(data[SELFTEST_LEN:], b"\xFF" * (8192 - SELFTEST_LEN))
        a = out[:-4] + "-a.rom"
        b = out[:-4] + "-b.rom"
        self.assertEqual(os.path.getsize(a), 4096)
        self.assertEqual(os.path.getsize(b), 4096)
        self.assertEqual(open(a, "rb").read(), data[:4096])
        self.assertEqual(open(b, "rb").read(), data[4096:])

    def test_check_detects_stale_output(self):
        out, _, _, _ = self._paths()
        self.assertEqual(build(SELFTEST, out, size=0), 0)
        with open(out, "wb") as fh:
            fh.write(b"\x00")
        self.assertEqual(build(SELFTEST, out, size=0, check=True), 1)

    def test_split_requires_8k(self):
        out, _, _, _ = self._paths()
        self.assertEqual(build(SELFTEST, out, size=0, split=True), 1)


if __name__ == "__main__":
    unittest.main()
