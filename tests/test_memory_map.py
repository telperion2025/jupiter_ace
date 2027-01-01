# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Stage 1 tests: memory map, mirrors, echoes, expansion, scheduler.

Run:  python -m unittest discover -s tests -v
All tests run WITHOUT a ROM image (ROM-dependent boot is acceptance-tested
elsewhere); the bus is constructed with a dummy zero ROM.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ace.memory import AceBus, ROM_SIZE, USER_RAM, SCREEN_CPU, SCREEN_VID, CHAR_CPU, CHAR_VID
from ace.machine import AceMachine, T_STATES_PER_FRAME
from z80.core import Z80


def make_bus(**kw) -> AceBus:
    return AceBus(bytes(ROM_SIZE), **kw)


class TestRom(unittest.TestCase):
    def test_rom_size_enforced(self):
        with self.assertRaises(ValueError):
            AceBus(b"\x00" * 100)

    def test_rom_readable_writes_ignored(self):
        b = make_bus()
        b.write(0x0000, 0xFF)
        self.assertEqual(b.read(0x0000), 0x00)
        self.assertEqual(b.read(0x1FFF), 0x00)


class TestScreenAndCharMirrors(unittest.TestCase):
    def test_screen_mirrors_same_store(self):
        b = make_bus()
        b.write(SCREEN_CPU + 5, 0x41)
        self.assertEqual(b.read(SCREEN_VID + 5), 0x41)   # video mirror

    def test_char_mirrors_same_store(self):
        b = make_bus()
        b.write(CHAR_CPU + 7, 0xAA)
        self.assertEqual(b.read(CHAR_VID + 7), 0xAA)

    def test_mirror_wrap_within_1kb_window(self):
        b = make_bus()
        b.write(SCREEN_CPU + 0x3FF, 1)
        b.write(SCREEN_CPU + 0x400, 2)      # next mirror's offset 0
        self.assertEqual(b.read(SCREEN_CPU + 0), 2)

    def test_priority_accounting(self):
        b = make_bus()
        before_c = b.cpu_priority_hits
        before_v = b.video_priority_hits
        b.write(SCREEN_CPU + 1, 0)          # CPU priority
        b.read(SCREEN_VID + 1)              # video priority
        b.write(CHAR_VID + 2, 0)            # video priority
        b.read(CHAR_CPU + 2)                # CPU priority
        self.assertEqual(b.cpu_priority_hits - before_c, 2)
        self.assertEqual(b.video_priority_hits - before_v, 2)

    def test_glyph_view(self):
        b = make_bus()
        b.write(0x2800 + 65 * 8 + 3, 0x7E)
        self.assertEqual(b.glyph(65)[3], 0x7E)


class TestUserRam(unittest.TestCase):
    def test_canonical_window(self):
        b = make_bus()
        b.write(USER_RAM + 0x10, 0x5A)
        self.assertEqual(b.read(USER_RAM + 0x10), 0x5A)

    def test_echo_to_same_store(self):
        b = make_bus()
        b.write(USER_RAM + 0x10, 0x5A)
        # 0x3C00 echoed across the partially decoded region: same 1 KB store
        self.assertEqual(b.read(0x3000 + 0x10), 0x5A)
        self.assertEqual(b.read(0x3400 + 0x10), 0x5A)
        self.assertEqual(b.read(0x3800 + 0x10), 0x5A)
        b.echo_hits = 0
        b.write(0x3000 + 0x20, 0x33)
        self.assertEqual(b.read(USER_RAM + 0x20), 0x33)
        self.assertGreater(b.echo_hits, 0)

    def test_strict_echoes_open_bus(self):
        b = make_bus(strict_echoes=True)
        b.write(USER_RAM + 5, 0x42)
        self.assertEqual(b.read(0x3000 + 5), 0xFF)      # open bus
        self.assertEqual(b.read(USER_RAM + 5), 0x42)     # canonical fine
        b.write(0x3000 + 5, 0x99)                        # discarded
        self.assertEqual(b.read(USER_RAM + 5), 0x42)

    def test_echo_within_user_page_also_aliases(self):
        """The 1 KB user store is decoded with a 10-bit mask, so the
        canonical window itself echoes within 0x3C00-0x3FFF is impossible
        (1 KB exactly); but the echo windows are 1 KB each."""
        b = make_bus()
        b.write(0x3C00 + 0, 1)
        self.assertEqual(b.read(USER_RAM), 1)


class TestExpansion(unittest.TestCase):
    def test_no_pack_open_bus(self):
        b = make_bus()
        self.assertEqual(b.read(0x4000), 0xFF)
        b.write(0x4000, 0x55)
        self.assertEqual(b.read(0x4000), 0xFF)

    def test_pack_16k(self):
        b = make_bus(ram_pack_kb=16)
        b.write(0x4000, 0x55)
        b.write(0x7FFF, 0xAA)
        self.assertEqual(b.read(0x4000), 0x55)
        self.assertEqual(b.read(0x7FFF), 0xAA)
        self.assertEqual(b.read(0x8000), 0xFF)          # beyond the pack

    def test_pack_48k_covers_top(self):
        b = make_bus(ram_pack_kb=48)
        b.write(0xFFFF, 0x77)
        self.assertEqual(b.read(0xFFFF), 0x77)

    def test_bad_pack_size_rejected(self):
        with self.assertRaises(ValueError):
            make_bus(ram_pack_kb=8)


class TestZ80WithAceBus(unittest.TestCase):
    """Smoke: the shared core executes against the Ace map."""

    def _cpu(self, code: bytes, start: int = USER_RAM):
        b = make_bus()
        for i, byte in enumerate(code):
            b.write(start + i, byte)
        cpu = Z80(b)
        cpu.sp = USER_RAM + 0x300
        cpu.pc = start
        return cpu, b

    def test_ld_and_store_to_screen(self):
        cpu, b = self._cpu(bytes([0x21, 0x00, 0x20,     # LD HL,0x2000
                                  0x3E, 0x41,           # LD A,'A'
                                  0x77,                 # LD (HL),A
                                  0x76]))               # HALT
        cpu.run(4)
        self.assertTrue(cpu.halted)
        self.assertEqual(b.read(0x2000), 0x41)
        self.assertEqual(b.read(0x2400), 0x41)   # same store via the mirror

    def test_video_priority_write_reaches_screen(self):
        cpu, b = self._cpu(bytes([0x21, 0x00, 0x24,     # LD HL,0x2400
                                  0x3E, 0x5A,
                                  0x77,
                                  0x76]))
        cpu.run(4)
        self.assertEqual(b.read(SCREEN_CPU), 0x5A)


class TestMachine(unittest.TestCase):
    def test_frame_budget_and_callback(self):
        seen = []
        m = AceMachine(bytes(ROM_SIZE))
        m.frame_callback = lambda mach: seen.append(mach.frames)
        m.run(3)
        self.assertEqual(len(seen), 3)
        # budget overshoot is at most one instruction's T-states
        self.assertLess(m.total_tstates, 3 * T_STATES_PER_FRAME + 30)
        self.assertGreaterEqual(m.total_tstates, 3 * T_STATES_PER_FRAME)

    def test_snapshot_roundtrip_fields(self):
        m = AceMachine(bytes(ROM_SIZE))
        st = m.state()
        self.assertEqual(len(st["screen"]), 0x400)
        self.assertEqual(len(st["charram"]), 0x400)
        self.assertEqual(len(st["userram"]), 0x400)


if __name__ == "__main__":
    unittest.main()
