"""Cassette codec tests (Stage 4, stdlib-only, no ROM needed)."""

import os
import tempfile
import unittest

from ace import tape
from ace.memory import AceBus

DUMMY_ROM = bytes(8192)


class TestPulseCodec(unittest.TestCase):
    def test_roundtrip_bytes(self):
        data = bytes(range(256))
        pulses = tape.bytes_to_pulses(data)
        out, pilots = tape.pulses_to_bytes(pulses)
        self.assertEqual(pilots, tape.PILOT_PULSES)
        self.assertEqual(out, data)

    def test_empty(self):
        out, pilots = tape.pulses_to_bytes(tape.bytes_to_pulses(b""))
        self.assertEqual(out, b"")

    def test_jitter_tolerant(self):
        pulses = tape.bytes_to_pulses(b"Jupiter")
        jittered = [(d + (3 if i % 2 else -2), lv)
                    for i, (d, lv) in enumerate(pulses)]
        out, _ = tape.pulses_to_bytes(jittered)
        self.assertEqual(out, b"Jupiter")

    def test_noise_is_skipped(self):
        pulses = tape.bytes_to_pulses(b"ok")
        noisy = [(1000, 1), (50, 0), (9000, 1)] + pulses
        out, _ = tape.pulses_to_bytes(noisy)
        self.assertEqual(out, b"ok")

    def test_events_to_pulses_dedup(self):
        # hardware law: consecutive equal levels ignored, initial low dropped
        events = [(0, 0), (100, 1), (200, 1), (350, 0), (500, 0), (600, 1)]
        pulses = tape.events_to_pulses(events)
        # first (low) is the reference; 1 at t=100 held to 350; etc.
        self.assertEqual(pulses[0], (250, 1))   # high t=100 -> t=350
        self.assertEqual(pulses[1], (250, 0))   # low  t=350 -> t=600


class TestWav(unittest.TestCase):
    def test_wav_roundtrip(self):
        data = b"ACE TAPE ROUND TRIP 1234567890"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.wav")
            tape.pulses_to_wav(tape.bytes_to_pulses(data), path)
            out, pilots = tape.pulses_to_bytes(tape.wav_to_pulses(path))
            self.assertEqual(pilots, tape.PILOT_PULSES)
            self.assertEqual(out, data)

    def test_wav_exists_nonempty(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.wav")
            tape.pulses_to_wav(tape.bytes_to_pulses(b"x"), path)
            self.assertGreater(os.path.getsize(path), 1000)


class TestContainer(unittest.TestCase):
    def test_header_length_and_layout(self):
        h = tape.header("PROGRAM", 0, 0x1234, tape.HDR_START,
                        0x1111, 0x2222, 0x3333, 0x4444, 0x5555)
        self.assertEqual(len(h), 25)
        self.assertEqual(h[0], 0)                      # file type first
        self.assertEqual(h[1:11], b"PROGRAM   ")      # name
        self.assertEqual(int.from_bytes(h[11:13], "little"), 0x1234)
        self.assertEqual(int.from_bytes(h[13:15], "little"), tape.HDR_START)
        self.assertEqual(int.from_bytes(h[15:17], "little"), 0x1111)
        self.assertEqual(int.from_bytes(h[21:23], "little"), 0x4444)  # VOCLNK
        self.assertEqual(int.from_bytes(h[23:25], "little"), 0x5555)  # STKBOT

    def test_container_split(self):
        payload = b"hello world"
        stream = tape.header("F", 1, len(payload), 0x3000) + payload
        files = tape.split_container(stream)
        self.assertEqual(len(files), 1)
        (h, data) = files[0]
        self.assertEqual(data, payload)
        self.assertEqual(int.from_bytes(h[11:13], "little"), len(payload))

    def test_long_name_truncated(self):
        h = tape.header("A" * 40, 1, 0, 0)
        self.assertEqual(h[1:11], b"AAAAAAAAAA")


class TestFastload(unittest.TestCase):
    def test_injects_into_user_ram(self):
        bus = AceBus(DUMMY_ROM)
        tape.fastload(bus, 0x3C00, b"\x01\x02\x03")
        self.assertEqual(bus.userram[0:3], b"\x01\x02\x03")


class TestPortLaw(unittest.TestCase):
    def test_tape_level_tracks_port_bit_11(self):
        bus = AceBus(DUMMY_ROM)
        seen = []
        bus.audio_sink = lambda b, port: seen.append((b.tape_level, port))
        bus.port_out(0x08FE, 0x00)     # tone high
        self.assertEqual(bus.tape_level, 1)
        bus.port_out(0x00FE, 0x00)     # tone low
        self.assertEqual(bus.tape_level, 0)
        self.assertEqual(len(seen), 2)

    def test_non_fe_ports_ignored(self):
        bus = AceBus(DUMMY_ROM)
        bus.port_out(0x1234, 0xFF)
        self.assertEqual(bus.tape_level, 0)


if __name__ == "__main__":
    unittest.main()
