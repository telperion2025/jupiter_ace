# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Speaker + tape-input (EAR) tests (Stage 5, stdlib-only, no ROM).

Laws here are [C] from the ROM listing unless noted:
* BEEP loop $0BAF-$0BC1: IN A,($FE) pushes the diaphragm IN,
  OUT ($FE),A pushes it OUT (any data value).
* Tape-read edge loop $1915-$192C: the EAR signal is bit 5 of the
  port read (RRA rotates before XOR C / AND $10), bit 0 = SPACE =
  BREAK during load.
"""

import unittest

from ace.memory import AceBus
from ace.machine import AceMachine

DUMMY_ROM = bytes(8192)


class TestSpeakerLaw(unittest.TestCase):
    def test_out_pushes_out_in_pushes_in(self):
        bus = AceBus(DUMMY_ROM)
        self.assertEqual(bus.speaker_level, 0)
        bus.port_out(0x00FE, 0x00)          # SAVE-style low tone OUT
        self.assertEqual(bus.speaker_level, 1)
        bus.port_in(0x7FFE)                 # keyboard-style IN
        self.assertEqual(bus.speaker_level, 0)
        bus.port_out(0x08FE, 0xFF)          # any value / any FE port
        self.assertEqual(bus.speaker_level, 1)

    def test_sink_fires_on_both_directions(self):
        bus = AceBus(DUMMY_ROM)
        events = []
        bus.speaker_sink = lambda b: events.append(b.speaker_level)
        bus.port_out(0x00FE, 0x00)
        bus.port_in(0x7FFE)
        self.assertEqual(events, [1, 0])

    def test_non_fe_ports_silent(self):
        bus = AceBus(DUMMY_ROM)
        events = []
        bus.speaker_sink = lambda b: events.append(b.speaker_level)
        bus.port_out(0x1234, 0xFF)
        bus.port_in(0x1234)
        self.assertEqual(events, [])
        self.assertEqual(bus.speaker_level, 0)


class TestEarLaw(unittest.TestCase):
    def test_ear_is_bit5_of_port_read(self):
        bus = AceBus(DUMMY_ROM)
        bus.ear_level = 0
        self.assertEqual(bus.port_in(0x7FFE) & 0x20, 0)
        bus.ear_level = 1
        self.assertEqual(bus.port_in(0x7FFE) & 0x20, 0x20)

    def test_ear_does_not_touch_key_bits(self):
        # V key (row 0x7F bit 4) is independent of the EAR bit
        bus = AceBus(DUMMY_ROM)
        bus.key_down("V")
        bus.ear_level = 1
        v = bus.port_in(0x7FFE)
        self.assertEqual(v & 0x10, 0, "V pressed pulls bit 4 low")
        self.assertEqual(v & 0x20, 0x20, "EAR high reads bit 5 high")

    def test_space_still_readable_during_playback(self):
        bus = AceBus(DUMMY_ROM)
        bus.ear_level = 1
        self.assertEqual(bus.port_in(0x7FFE) & 0x01, 0x01)
        bus.key_down("SPACE")
        self.assertEqual(bus.port_in(0x7FFE) & 0x01, 0)   # BREAK bit

    def test_keyboard_decode_masks_bit5(self):
        # the kernel's decoder CPL + AND $1F ignores the EAR bit
        bus = AceBus(DUMMY_ROM)
        bus.ear_level = 0
        self.assertEqual((~bus.port_in(0x7FFE)) & 0x1F, 0)


class TestTapeInputPlayback(unittest.TestCase):
    def test_tick_follows_pulse_timeline(self):
        bus = AceBus(DUMMY_ROM)
        bus.set_tape_input([(1000, 1), (500, 0), (250, 1)])
        self.assertEqual(bus.ear_level, 1)
        bus.tick(600)                       # 600 into the first pulse
        self.assertEqual(bus.ear_level, 1)
        bus.tick(400)                       # first pulse done
        self.assertEqual(bus.ear_level, 0)
        bus.tick(500)                       # second done
        self.assertEqual(bus.ear_level, 1)
        bus.tick(1000)                      # tail runs past the end
        self.assertEqual(bus.ear_level, 1)  # holds the last level

    def test_empty_input_is_idle(self):
        bus = AceBus(DUMMY_ROM)
        bus.set_tape_input([])
        bus.tick(5000)
        self.assertEqual(bus.ear_level, 1)

    def test_machine_advances_playback(self):
        m = AceMachine(DUMMY_ROM)
        # 200000 T pulses: two frames (130000 T) land inside pulse 1
        # with margin for the last instruction's overshoot
        m.bus.set_tape_input([(200000, 1), (200000, 0)])
        m.run(2)
        self.assertEqual(m.bus.ear_level, 1)
        m.run(2)                            # 260000 T: inside pulse 2
        self.assertEqual(m.bus.ear_level, 0)


if __name__ == "__main__":
    unittest.main()
