# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Video renderer + frontend logic tests (Stage 2, pygame-free).

Everything here runs headless with a zero-filled dummy ROM.
"""

import unittest

from ace.memory import AceBus
from ace.video import PIX_H, PIX_W, frame_bytes, frame_cells
from ace.frontend import SYMBOL_KEYS, StubDisplay, translate, run
from ace.machine import AceMachine

DUMMY_ROM = bytes(8192)


def fresh_bus() -> AceBus:
    return AceBus(DUMMY_ROM)


class TestVideo(unittest.TestCase):
    def test_glyph_bit7_leftmost(self):
        from ace.video import _PIX
        self.assertEqual(_PIX[0x80], bytes([255, 0, 0, 0, 0, 0, 0, 0]))
        self.assertEqual(_PIX[0x01], bytes([0, 0, 0, 0, 0, 0, 0, 255]))

    def test_frame_dimensions(self):
        bus = fresh_bus()
        px = frame_bytes(bus)
        self.assertEqual(len(px), PIX_W * PIX_H)     # 49152
        self.assertEqual((PIX_W, PIX_H), (256, 192))

    def test_pixel_origin_is_blank(self):
        bus = fresh_bus()
        px = frame_bytes(bus)
        self.assertEqual(set(px), {0})               # everything black

    def test_cell_renders(self):
        bus = fresh_bus()
        # clear screen to spaces (the boot's sign-on law)
        bus.screen[0:768] = bytes([0x20]) * 768
        # put 'A' (code 65) at row 2, col 3; give glyph 65 a left bar
        bus.screen[2 * 32 + 3] = 65
        bus.charram[65 * 8:(65 * 8) + 8] = bytes([0x80]) * 8
        px = frame_bytes(bus)
        self.assertEqual(len(px), PIX_W * PIX_H)
        # inside cell (row 2, col 3): leftmost pixel column of the cell
        for gy in range(8):
            y = 2 * 8 + gy
            x = 3 * 8
            self.assertEqual(px[y * PIX_W + x], 255)
            self.assertEqual(px[y * PIX_W + x + 1], 0)

    def test_inverse_bit7_flips_cell(self):
        bus = fresh_bus()
        bus.screen[0:768] = bytes([0x20]) * 768
        # inverse A at row 0 col 0 (bit 7 set)
        bus.screen[0] = 0x80 | 65
        bus.charram[65 * 8:(65 * 8) + 8] = bytes([0x00]) * 8   # blank glyph
        px = frame_bytes(bus)
        # blank glyph + inverse => all-white cell
        for y in range(8):
            for x in range(8):
                self.assertEqual(px[y * PIX_W + x], 255)

    def test_frame_cells_shape(self):
        bus = fresh_bus()
        cells = frame_cells(bus)
        self.assertEqual(len(cells), 24)
        self.assertEqual(len(cells[0]), 32)
        code, glyph = cells[0][0]
        self.assertEqual(len(glyph), 8)


class TestTranslate(unittest.TestCase):
    def test_plain_letters_digits(self):
        self.assertEqual(translate("a"), ("A",))
        self.assertEqual(translate("9"), ("9",))
        self.assertEqual(translate("0"), ("0",))

    def test_shift_for_uppercase(self):
        self.assertEqual(translate("M"), ("SHIFT", "M"))

    def test_symbol_layer(self):
        self.assertEqual(translate("."), ("SYMBOL", "M"))
        self.assertEqual(translate("/"), ("SYMBOL", "V"))

    def test_space_enter(self):
        self.assertEqual(translate(" "), ("SPACE",))
        self.assertEqual(translate("\r"), ("ENTER",))
        self.assertEqual(translate("\n"), ("ENTER",))

    def test_symbol_layer_extras(self):
        self.assertEqual(translate("!"), ("SYMBOL", "1"))
        self.assertEqual(translate('"'), ("SYMBOL", "P"))
        self.assertEqual(translate("_"), ("SYMBOL", "0"))

    def test_unmapped_returns_none(self):
        self.assertIsNone(translate("~"))
        self.assertIsNone(translate(""))


class TestFrontendLoop(unittest.TestCase):
    def _booted_machine(self):
        # zero ROM boots to a fixed dummy state fast; use a few frames
        m = AceMachine(DUMMY_ROM)
        m.bus.interrupts = False     # dummy ROM never EIs
        return m

    def test_stub_run_executes_frames(self):
        m = self._booted_machine()
        disp = StubDisplay()
        n = run(m, disp, max_frames=5)
        self.assertEqual(n, 5)
        self.assertEqual(len(disp.frames), 5)
        self.assertEqual(len(disp.frames[0]), 256 * 192)

    def test_key_down_and_up_reach_matrix(self):
        m = self._booted_machine()
        disp = StubDisplay()
        disp.events = [("down", "z"), ("up", "z")]
        run(m, disp, max_frames=2)
        self.assertEqual(m.bus.keyports[0], 0xFF)     # released again

    def test_quit_event_stops(self):
        m = self._booted_machine()
        disp = StubDisplay()
        disp.events = [("quit", "")]
        n = run(m, disp)
        self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main()
