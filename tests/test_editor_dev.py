# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""SYNTON development editor: insert, cursor tiles, modes, up/down.

Runs on both dev images: build/synthetic-dev.rom (8 KB, RLE font) and
build/synthetic-16k-dev.rom.  The release images stay on the old editor.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ace.machine import AceMachine                # noqa: E402
from tools import build_8k_dev, build_16k          # noqa: E402

ROM8 = os.path.join(ROOT, "build", "synthetic-dev.rom")
ROM16 = os.path.join(ROOT, "build", "synthetic-16k-dev.rom")


def setUpModule():
    build_8k_dev.main([])
    build_16k.main(["--dev"])


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def boot(path):
    m = AceMachine(read_bytes(path))
    m.run(150)
    return m


def press(m, keys, hold=7, gap=7):
    keys = (keys,) if isinstance(keys, str) else keys
    for k in keys:
        m.bus.key_down(k)
    m.run(hold)
    for k in reversed(keys):
        m.bus.key_up(k)
    m.run(gap)


def typ(m, text):
    for ch in text:
        press(m, ch)


def row(m, r=23):
    return bytes(m.bus.screen[r * 32:(r + 1) * 32])


def text(m, r=23):
    return "".join(chr(b) if 32 <= b < 127 else "."
                   for b in row(m, r)).rstrip()


def cursor(m):
    return m.bus.read(0x3C20) | (m.bus.read(0x3C21) << 8)


class EditorCases:
    ROM = ""

    def test_insert_mode(self):
        m = boot(self.ROM)
        typ(m, "AB")
        press(m, ("SHIFT", "5"))      # left
        typ(m, "X")
        press(m, ("SHIFT", "7"))      # down (end of line)
        self.assertTrue(text(m).startswith("AXB"), repr(text(m)))
        self.assertEqual(cursor(m), 0x26E3)

    def test_stock_cursor_tile_and_restore(self):
        m = boot(self.ROM)
        typ(m, "AB")
        press(m, ("SHIFT", "5"))
        self.assertEqual(row(m)[1], 0x97)      # normal cursor tile
        press(m, ("SHIFT", "2"))
        self.assertEqual(row(m)[1], 0xC3)      # caps cursor
        press(m, ("SHIFT", "9"))
        self.assertEqual(row(m)[1], 0xC7)      # graphics cursor
        press(m, ("SHIFT", "9"))               # graphics off
        press(m, ("SHIFT", "2"))               # caps off
        press(m, ("SHIFT", "8"))               # right
        self.assertEqual(row(m)[1], ord("B"))  # hidden text restored

    def test_graphics_and_inverse(self):
        m = boot(self.ROM)
        press(m, ("SHIFT", "9"))
        typ(m, "A")
        self.assertEqual(row(m)[0], 0x01)      # 'A' AND $9F
        m = boot(self.ROM)
        press(m, ("SHIFT", "4"))
        typ(m, "A")
        self.assertEqual(row(m)[0], 0xC1)      # 'A' OR $80

    def test_delete_and_up_down(self):
        m = boot(self.ROM)
        typ(m, "AB")
        press(m, ("SHIFT", "0"))               # delete
        typ(m, "C")
        press(m, ("SHIFT", "7"))               # down
        self.assertTrue(text(m).startswith("AC"), repr(text(m)))
        m = boot(self.ROM)
        typ(m, "AB")
        press(m, ("SHIFT", "5"))
        self.assertEqual(cursor(m), 0x26E1)
        press(m, ("SHIFT", "6"))               # up
        self.assertEqual(cursor(m), 0x26E0)
        press(m, ("SHIFT", "7"))               # down
        self.assertEqual(cursor(m), 0x26E2)


class TestEditor8(EditorCases, unittest.TestCase):
    ROM = ROM8

    def test_rle_font_decompressed(self):
        m = boot(self.ROM)
        self.assertEqual(bytes(m.bus.charram[65 * 8:66 * 8]),
                         bytes([28, 34, 34, 62, 34, 34, 34, 0]))
        self.assertEqual(bytes(m.bus.charram[0x17 * 8:0x18 * 8]),
                         bytes([255, 255, 255, 255, 15, 15, 15, 15]))


class TestEditor16(EditorCases, unittest.TestCase):
    ROM = ROM16


if __name__ == "__main__":
    unittest.main()
