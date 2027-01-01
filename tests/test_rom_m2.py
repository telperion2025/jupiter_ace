# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M2 acceptance: the synthetic ROM boots, detects RAM, shows a cursor,
echoes typed keys, and counts frames.

The ROM is assembled from src/rom.asm on every run, so the test covers the
source, the assembler and the boot code together.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402

ROM_SRC = os.path.join(ROOT, "src", "rom.asm")

RAMTOP = 0x3C18
FRAMES = 0x3C2B
SCRPOS = 0x3C1C
STATIN = 0x3C28
KEYCOD = 0x3C26
CURSOR = 0x26E0


def boot(kb=0, frames=120):
    rom = bytes(assemble_file(ROM_SRC).data)
    m = AceMachine(rom, ram_pack_kb=kb)
    m.run(frames)
    return m


def r16(m, addr):
    return m.bus.read(addr) | (m.bus.read(addr + 1) << 8)


def press(m, key, hold=6, gap=10):
    m.bus.key_down(key)
    m.run(hold)
    m.bus.key_up(key)
    m.run(gap)


class TestSyntheticRomM2(unittest.TestCase):
    def test_image_size(self):
        rom = bytes(assemble_file(ROM_SRC).data)
        self.assertEqual(len(rom), 8192)

    def test_restart_vectors(self):
        rom = bytes(assemble_file(ROM_SRC).data)
        self.assertEqual(rom[0x00], 0xF3)          # DI
        self.assertEqual(rom[0x01], 0xC3)          # JP boot
        for vec in (0x08, 0x10, 0x18, 0x20, 0x38):
            self.assertEqual(rom[vec], 0xC3, hex(vec))   # JP handler
        self.assertEqual(rom[0x28], 0xC9)          # RET
        self.assertEqual(rom[0x30], 0xC9)          # RET

    def test_ram_packs(self):
        for kb, top in ((0, 0x4000), (16, 0x8000), (32, 0xC000),
                        (48, 0x0000)):
            with self.subTest(kb=kb):
                m = boot(kb)
                self.assertEqual(r16(m, RAMTOP), top)
                self.assertEqual(m.cpu.sp, top)

    def test_cursor_and_blank_screen(self):
        m = boot(0)
        screen = bytes(m.bus.screen)
        self.assertTrue(all(b == 0x20 for b in screen[:0x2E0]),
                        "screen should be blank above the prompt row")
        self.assertEqual(screen[0x2E0], 0xA0)       # inverse-space cursor
        self.assertTrue(all(b == 0x20 for b in screen[0x2E1:0x300]))
        self.assertEqual(r16(m, SCRPOS), CURSOR)

    def test_echo(self):
        m = boot(0)
        press(m, "A")
        self.assertEqual(m.bus.screen[0x2E0], ord("A"))
        self.assertEqual(m.bus.screen[0x2E1], 0xA0)
        press(m, "B")
        self.assertEqual(m.bus.screen[0x2E1], ord("B"))
        self.assertEqual(m.bus.screen[0x2E2], 0xA0)
        self.assertEqual(r16(m, SCRPOS), CURSOR + 2)

    def test_same_key_repeats_after_release(self):
        m = boot(0)
        press(m, "A")
        press(m, "A")
        self.assertEqual(m.bus.screen[0x2E0], ord("A"))
        self.assertEqual(m.bus.screen[0x2E1], ord("A"))

    def test_enter_starts_a_new_line(self):
        # M3 replaced the M2 echo loop with the Forth editor: ENTER scrolls
        # the line up and starts a fresh prompt at row 23.
        m = boot(0)
        press(m, "A")
        press(m, "ENTER")
        m.run(20)
        self.assertEqual(r16(m, SCRPOS), CURSOR)
        self.assertEqual(m.bus.screen[0x2E0], 0xA0)

    def test_frame_counter(self):
        m = boot(0, frames=120)
        count = int.from_bytes(
            bytes(m.bus.read(FRAMES + i) for i in range(4)), "little")
        self.assertGreaterEqual(count, 118)
        self.assertLessEqual(count, 121)

    def test_font_is_copied_and_readable(self):
        m = boot(0)
        self.assertEqual(bytes(m.bus.charram[0x20 * 8:0x20 * 8 + 8]),
                         b"\x00" * 8)               # space is blank
        a = bytes(m.bus.charram[0x41 * 8:0x41 * 8 + 8])
        self.assertNotEqual(a, b"\x00" * 8)         # 'A' is drawn
        self.assertNotEqual(bytes(m.bus.charram[0x11 * 8:0x11 * 8 + 4]),
                            b"\x00" * 4)            # mosaic TR

    def test_no_error(self):
        m = boot(0)
        self.assertEqual(m.bus.read(0x3C3D), 0xFF)


if __name__ == "__main__":
    unittest.main()
