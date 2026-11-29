"""Video-priority mirror stall model (design-spec TBD #2).

The model is off by default; these tests pin its accounting so a future
hardware calibration only has to choose the penalty value.
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ace.machine import AceMachine            # noqa: E402


def rom_with(*code):
    buf = bytearray(8192)
    buf[:len(code)] = bytes(code)
    return bytes(buf)


class TestVideoStall(unittest.TestCase):
    def test_video_priority_write_stalls(self):
        # LD A,1 ; LD ($2400),A ; HALT
        rom = rom_with(0x3E, 0x01, 0x32, 0x00, 0x24, 0x76)
        plain = AceMachine(rom)
        plain.step()
        base = plain.step()
        stalled = AceMachine(rom, video_stall=4)
        stalled.step()
        got = stalled.step()
        self.assertEqual(got - base, 4)
        self.assertEqual(stalled.stall_tstates, 4)
        self.assertEqual(stalled.bus.video_priority_hits, 1)

    def test_video_priority_read_stalls(self):
        # LD A,($2400) ; HALT
        rom = rom_with(0x3A, 0x00, 0x24, 0x76)
        plain = AceMachine(rom)
        base = plain.step()
        stalled = AceMachine(rom, video_stall=3)
        got = stalled.step()
        self.assertEqual(got - base, 3)
        self.assertEqual(stalled.stall_tstates, 3)

    def test_cpu_priority_does_not_stall(self):
        # LD A,1 ; LD ($2000),A ; HALT
        rom = rom_with(0x3E, 0x01, 0x32, 0x00, 0x20, 0x76)
        plain = AceMachine(rom)
        plain.step()
        base = plain.step()
        stalled = AceMachine(rom, video_stall=4)
        stalled.step()
        got = stalled.step()
        self.assertEqual(got, base)
        self.assertEqual(stalled.stall_tstates, 0)
        self.assertEqual(stalled.bus.cpu_priority_hits, 1)

    def test_off_by_default(self):
        rom = rom_with(0x3A, 0x00, 0x24, 0x76)
        m = AceMachine(rom)
        m.step()
        self.assertEqual(m.stall_tstates, 0)


if __name__ == "__main__":
    unittest.main()
