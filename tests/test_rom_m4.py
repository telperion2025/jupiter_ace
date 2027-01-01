# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M4 acceptance: AT, PLOT, BEEP, INKEY, character RAM and editor keys.

Most command lines are injected into the input buffer and submitted with
ENTER (fast); the shifted editor keys are pressed through the real matrix.
"""
import os
import statistics
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402
from ace.frontend import translate           # noqa: E402
from ace.video import frame_bytes            # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")
BUILD = assemble_file(SRC)
ROM = bytes(BUILD.data)
SYM = BUILD.symbols

SCRPOS = 0x3C1C


def boot():
    m = AceMachine(ROM)
    m.run(150)
    return m


def fast_line(m, text, settle=40):
    buf = 0x26E0
    for i, ch in enumerate(text):
        m.bus.write(buf + i, ord(ch))
    end = buf + len(text)
    m.bus.write(end, 0xA0)
    m.bus.write(SCRPOS, end & 0xFF)
    m.bus.write(SCRPOS + 1, end >> 8)
    m.bus.write(0x3C22, end & 0xFF)
    m.bus.write(0x3C23, end >> 8)
    m.bus.key_down("ENTER")
    m.run(6)
    m.bus.key_up("ENTER")
    m.run(settle)


def press(m, keys, hold=7, gap=7):
    keys = (keys,) if isinstance(keys, str) else keys
    for k in keys:
        m.bus.key_down(k)
    m.run(hold)
    for k in reversed(keys):
        m.bus.key_up(k)
    m.run(gap)


def type_text(m, text):
    for ch in text:
        press(m, translate(ch))


def row(m, r=22):
    s = bytes(m.bus.screen_text())
    return "".join(chr(b) if 32 <= b < 127 else " "
                   for b in s[r * 32:(r + 1) * 32])


def block_lit(m, x, y):
    col, r = x // 2, 22 - y // 2
    px = col * 8 + (4 if x & 1 else 0)
    py = r * 8 + (0 if y & 1 else 4)
    g = frame_bytes(m.bus)
    return sum(1 for yy in range(py, py + 4)
               for xx in range(px, px + 4) if g[yy * 256 + xx])


class TestPlot(unittest.TestCase):
    def test_set_and_unset(self):
        m = boot()
        fast_line(m, "10 20 1 PLOT")
        self.assertEqual(m.bus.screen[12 * 32 + 5], 0x97)
        self.assertEqual(block_lit(m, 10, 20), 16)
        fast_line(m, "10 20 0 PLOT")
        self.assertEqual(block_lit(m, 10, 20), 0)

    def test_move_and_change(self):
        m = boot()
        fast_line(m, "10 20 2 PLOT")       # move: leave the pixel alone
        self.assertEqual(block_lit(m, 10, 20), 0)
        fast_line(m, "10 20 3 PLOT")       # change: toggle it on
        self.assertEqual(block_lit(m, 10, 20), 16)
        # Two toggles in one execution (separate lines would scroll the
        # first plot up a row) return the pixel to clear.
        for l in (": C2 10 20 3 PLOT", "10 20 3 PLOT ;", "C2"):
            fast_line(m, l)
        self.assertEqual(block_lit(m, 10, 20), 0)

    def test_quadrants(self):
        m = boot()
        for l in (": Q 10 20 1 PLOT", "11 20 1 PLOT", "10 21 1 PLOT",
                  "11 21 1 PLOT ;", "Q"):
            fast_line(m, l)
        self.assertEqual([block_lit(m, x, y)
                          for x, y in ((10, 20), (11, 20), (10, 21), (11, 21))],
                         [16, 16, 16, 16])
        self.assertEqual(m.bus.screen[12 * 32 + 5], 0x90)

    def test_plot_top_edge_wraps_into_the_pad(self):
        # Stock law: y=46/47 wrap to row 31 ($27E0), outside the visible 768.
        m = boot()
        fast_line(m, "0 46 1 PLOT")
        self.assertEqual(m.bus.screen[0x3E0], 0x97)
        fast_line(m, "0 47 1 PLOT")       # adds the top-left quadrant
        self.assertEqual(m.bus.screen[0x3E0], 0x95)

    def test_plot_survives_the_enter_scroll(self):
        # The editor scrolls the input row up before interpreting, so a plot
        # lands on its requested row instead of being scrolled away.
        m = boot()
        fast_line(m, "10 20 1 PLOT")
        self.assertEqual(m.bus.screen[12 * 32 + 5], 0x97)
        self.assertEqual(m.bus.screen[11 * 32 + 5], 0x20)   # not scrolled


class TestAT(unittest.TestCase):
    def test_at(self):
        m = boot()
        fast_line(m, "5 10 AT 65 EMIT")
        self.assertEqual(m.bus.screen[5 * 32 + 10], ord("A"))

    def test_at_row_23_errors(self):
        m = boot()
        fast_line(m, "23 0 AT")
        self.assertIn("?", row(m))


class TestInkey(unittest.TestCase):
    def test_idle_is_zero(self):
        m = boot()
        fast_line(m, ": DL 0 10000 0 DO LOOP ;", settle=140)
        fast_line(m, "DL INKEY .", settle=200)
        self.assertIn("0", row(m))

    def test_held_key(self):
        m = boot()
        for l in (": DL 0 10000 0 DO LOOP ;", ": WK DL BEGIN INKEY",
                  "?DUP UNTIL . ;"):
            fast_line(m, l, settle=140)
        fast_line(m, "WK", settle=2)
        m.run(10)
        m.bus.key_down("5")       # hold through the delay and first poll
        m.run(60)
        m.bus.key_up("5")
        m.run(220)
        text = "".join(chr(b) if 32 <= b < 127 else " "
                       for b in bytes(m.bus.screen_text()))
        self.assertIn("WK53", text)


class TestBeep(unittest.TestCase):
    def test_period_law(self):
        m = boot()
        edges = []
        m.bus.speaker_sink = lambda bus: edges.append(
            (m.total_tstates, bus.speaker_level))
        fast_line(m, "100 100 BEEP", settle=200)
        m.bus.speaker_sink = None
        deltas = [b[0] - a[0] for a, b in zip(edges, edges[1:])]
        halves = [d for d in deltas if 1000 < d < 1700]
        self.assertGreater(len(halves), 100)
        mean = statistics.mean(halves)
        # 4*m us = 1300 T at m=100 (401 us)
        self.assertGreaterEqual(mean, 1280)
        self.assertLessEqual(mean, 1325)

    def test_zero_m_is_silent(self):
        m = boot()
        edges = []
        m.bus.speaker_sink = lambda bus: edges.append(m.total_tstates)
        fast_line(m, "0 100 BEEP")
        m.bus.speaker_sink = None
        deltas = [b - a for a, b in zip(edges, edges[1:])]
        # The keyboard scan's INs still tickle the speaker once per frame;
        # a real tone would add deltas of half a period (~1300 T at m=100).
        self.assertFalse([d for d in deltas if 500 < d < 5000])


class TestCharRam(unittest.TestCase):
    def test_redefine_glyph(self):
        m = boot()
        fast_line(m, "255 11264 90 8 * + C!")      # 'Z' row 0 = $FF
        self.assertEqual(m.bus.charram[90 * 8], 0xFF)
        fast_line(m, "90 EMIT")
        g = frame_bytes(m.bus)
        lit = sum(1 for xx in range(7 * 8, 8 * 8) if g[22 * 8 * 256 + xx])
        self.assertEqual(lit, 8)


class TestEditorKeys(unittest.TestCase):
    def _line(self, steps):
        m = boot()
        for step in steps:
            if len(step) == 1:
                type_text(m, step[0])
            else:
                press(m, step)
        return row(m, 23).rstrip()

    def test_del(self):
        self.assertTrue(self._line([("AB",), ("SHIFT", "0"), ("C",)]).startswith("AC"))

    def test_del_line(self):
        self.assertTrue(self._line([("XYZ",), ("SHIFT", "1"), ("Q",)]).startswith("Q"))

    def test_cursor_left(self):
        self.assertTrue(self._line([("AB",), ("SHIFT", "5"), ("X",)]).startswith("AX"))

    def test_cursor_right(self):
        self.assertTrue(self._line([("AB",), ("SHIFT", "5"),
                                    ("SHIFT", "8"), ("X",)]).startswith("ABX"))

    def test_cursor_preserves_text(self):
        # Moving the cursor restores the character it was drawn over.
        got = self._line([("AB",), ("SHIFT", "5"), ("SHIFT", "8")])
        self.assertTrue(got.startswith("AB"))


if __name__ == "__main__":
    unittest.main()
