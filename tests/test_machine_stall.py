# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Video-priority mirror wait (design-spec TBD #2, settled from the schematic).

On the real Ace, /WAIT = OR(/vram.mreq, NAND(A10, /blank)): a CPU access
through 0x2400-0x27FF or 0x2C00-0x2FFF is held until the beam leaves the
display window (first 128 T of each of the first 192 lines).  These tests
pin the counter geometry and the wait law derived from it.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ace.machine import (AceMachine, video_wait_states,      # noqa: E402
                         LINE_T, FRAME_LINES, DISPLAY_LINES, DISPLAY_T,
                         VSYNC_LINE, T_STATES_PER_FRAME)

# Frame time (from INT) at which display line 0, dot 0 starts.
TOP = (FRAME_LINES - VSYNC_LINE) * LINE_T


def rom_with(*code):
    buf = bytearray(8192)
    buf[:len(code)] = bytes(code)
    return bytes(buf)


class TestVideoGeometry(unittest.TestCase):
    def test_counter_chain(self):
        # 416 dots / line (CNT5|CNT7|CNT8 reset), 2 dots per T.
        self.assertEqual(LINE_T, 208)
        # 312 lines (CNT12|CNT13|CNT14 & CNT17 reset).
        self.assertEqual(FRAME_LINES, 312)
        self.assertEqual(T_STATES_PER_FRAME, 64896)
        # Display: X < 256 dots, Y < 192.
        self.assertEqual(DISPLAY_T, 128)
        self.assertEqual(DISPLAY_LINES, 192)
        self.assertEqual(VSYNC_LINE, 248)


class TestWaitLaw(unittest.TestCase):
    def test_no_wait_in_vertical_border(self):
        # From INT (line 248) to the top of the display there is no wait.
        for t in range(0, TOP - 2, 97):
            self.assertEqual(video_wait_states(t), 0, t)

    def test_no_wait_in_horizontal_blank(self):
        for line in (0, 100, 191):
            for x in range(DISPLAY_T - 1, LINE_T - 2):
                t = TOP + line * LINE_T + x
                self.assertEqual(video_wait_states(t), 0, (line, x))

    def test_wait_runs_to_end_of_display_part(self):
        # T1 at dot 0: T2 falls 1.5 T in; samples at 1.5, 2.5 ... 127.5
        # are inside the window -> 127 wait states.
        self.assertEqual(video_wait_states(TOP), 127)
        self.assertEqual(video_wait_states(TOP + 1), 126)
        self.assertEqual(video_wait_states(TOP + 126), 1)
        self.assertEqual(video_wait_states(TOP + 127), 0)
        # Starting just before the line: the T2 sample lands in the window.
        self.assertEqual(video_wait_states(TOP - 1), 128)
        self.assertEqual(video_wait_states(TOP - 2), 0)

    def test_every_display_line_and_none_after(self):
        for line in range(DISPLAY_LINES):
            self.assertEqual(video_wait_states(TOP + line * LINE_T + 10),
                             117)
        self.assertEqual(video_wait_states(TOP + DISPLAY_LINES * LINE_T),
                         0)

    def test_periodic_per_frame(self):
        for t in (0, TOP + 5, TOP + 50 * LINE_T + 64):
            self.assertEqual(video_wait_states(t),
                             video_wait_states(t + T_STATES_PER_FRAME))

    def test_worst_and_mean_over_frame(self):
        waits = [video_wait_states(t) for t in range(T_STATES_PER_FRAME)]
        self.assertEqual(max(waits), 128)
        # Mean over a random phase: 192 lines x sum(1..128) / frame.
        self.assertAlmostEqual(sum(waits) / len(waits),
                               192 * (128 * 129 // 2) / 64896, places=6)


class TestMachineWait(unittest.TestCase):
    def _at(self, rom, frame_t, **kw):
        kw.setdefault("video_wait", True)
        m = AceMachine(rom, **kw)
        m.frame_start = 0
        m.total_tstates = frame_t
        return m

    def test_video_priority_read_waits_in_display(self):
        # LD A,($2400): 13 T, data read is the last M-cycle (T1 at +10).
        rom = rom_with(0x3A, 0x00, 0x24, 0x76)
        m = self._at(rom, TOP)
        got = m.step()
        self.assertEqual(got, 13 + video_wait_states(TOP + 10))
        self.assertEqual(m.stall_tstates, 117)

    def test_video_priority_write_in_border_is_free(self):
        # LD A,1 ; LD ($2400),A
        rom = rom_with(0x3E, 0x01, 0x32, 0x00, 0x24, 0x76)
        m = self._at(rom, 0)          # INT time: vertical border
        m.step()
        self.assertEqual(m.step(), 13)
        self.assertEqual(m.stall_tstates, 0)
        self.assertEqual(m.bus.video_priority_hits, 1)

    def test_second_access_lands_in_blanking(self):
        # LD HL,($2400): two reads; the first waits out the window, so the
        # second falls in horizontal blanking and costs nothing.
        rom = rom_with(0x2A, 0x00, 0x24, 0x76)
        m = self._at(rom, TOP)
        got = m.step()
        first = video_wait_states(TOP + 16 - 6)
        self.assertEqual(got, 16 + first)
        self.assertEqual(m.stall_tstates, first)

    def test_char_ram_mirror_also_waits(self):
        rom = rom_with(0x3A, 0x00, 0x2C, 0x76)      # LD A,($2C00)
        m = self._at(rom, TOP)
        self.assertGreater(m.step(), 13)

    def test_cpu_priority_never_waits(self):
        rom = rom_with(0x3A, 0x00, 0x20, 0x76)      # LD A,($2000)
        m = self._at(rom, TOP)
        self.assertEqual(m.step(), 13)
        self.assertEqual(m.stall_tstates, 0)
        self.assertEqual(m.bus.cpu_priority_hits, 1)

    def test_on_by_default_and_can_be_switched_off(self):
        rom = rom_with(0x3A, 0x00, 0x24, 0x76)
        on = AceMachine(rom)
        on.frame_start, on.total_tstates = 0, TOP
        self.assertGreater(on.step(), 13)
        m = self._at(rom, TOP, video_wait=False)
        self.assertEqual(m.step(), 13)
        self.assertEqual(m.stall_tstates, 0)


class TestFrameGrid(unittest.TestCase):
    def test_frames_anchor_to_fixed_grid(self):
        m = AceMachine(bytes(8192))
        m.run(5)
        self.assertEqual(m.frame_start, 4 * T_STATES_PER_FRAME)
        self.assertGreaterEqual(m.total_tstates, 5 * T_STATES_PER_FRAME)
        self.assertLess(m.total_tstates, 5 * T_STATES_PER_FRAME + 30)


if __name__ == "__main__":
    unittest.main()
