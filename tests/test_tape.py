# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Cassette codec tests (Stage 4, stdlib-only, no ROM needed).

Timings and block structure here are [C]: measured from the real
ROM's write routine at $1820 and verified by decoding a ROM-driven
SAVE (see docs/jupiter-ace/design-spec.md).
"""

import os
import tempfile
import unittest

from ace import tape
from ace.memory import AceBus

DUMMY_ROM = bytes(8192)

NAME = "TEST"
H = tape.header(NAME, 0, 13, 15441, current_word=0x3C59,
                current=0x3C4C, context=0x3C4C, voclnk=0x3C4F,
                stkbot=0x3C5E)
D = bytes.fromhex("4d494ec50900493c04f00f0000")


def encode_file(h, d):
    return (tape.encode_block(tape.MARKER_HEADER, h, tape.HEADER_PILOT_PULSES)
            + tape.encode_block(tape.MARKER_DATA, d, tape.DATA_PILOT_PULSES))


class TestPulseCodec(unittest.TestCase):
    def test_block_roundtrip(self):
        pulses = encode_file(H, D)
        files = tape.split_blocks(tape.decode_blocks(pulses))
        self.assertEqual(files, [(H, D)])

    def test_body_includes_marker_and_checksum(self):
        pulses = tape.encode_block(tape.MARKER_DATA, D,
                                   tape.DATA_PILOT_PULSES)
        body, pilots = tape.pulses_to_bytes(pulses)
        self.assertEqual(body[0], tape.MARKER_DATA)
        self.assertEqual(body[1:-1], D)
        self.assertEqual(body[-1], tape._xor_checksum(D))
        self.assertEqual(pilots, tape.DATA_PILOT_PULSES)

    def test_header_pilot_is_long(self):
        pulses = tape.encode_block(tape.MARKER_HEADER, H)
        _, pilots = tape.pulses_to_bytes(pulses)
        self.assertEqual(pilots, tape.HEADER_PILOT_PULSES)

    def test_empty_block_body(self):
        body, _ = tape.pulses_to_bytes(
            tape.encode_block(tape.MARKER_HEADER, b""))
        self.assertEqual(body, bytes([tape.MARKER_HEADER,
                                      tape._xor_checksum(b"")]))

    def test_jitter_tolerant(self):
        pulses = encode_file(H, D)
        jittered = [(d + (7 if i % 2 else -5), lv)
                    for i, (d, lv) in enumerate(pulses)]
        files = tape.split_blocks(tape.decode_blocks(jittered))
        self.assertEqual(files, [(H, D)])

    def test_checksum_guard(self):
        # a tampered body fails the XOR check and is skipped
        pulses = encode_file(H, D)
        body, pilots = tape.pulses_to_bytes(pulses)
        bad = bytearray(body)
        bad[1] ^= 0x01                # flip a bit in the payload
        files = tape.split_blocks([(bytes(bad), pilots)])
        self.assertEqual(files, [])

    def test_noise_is_skipped(self):
        pulses = encode_file(H, D)
        noisy = [(1000, 1), (50, 0), (9000, 1)] + pulses
        files = tape.split_blocks(tape.decode_blocks(noisy))
        self.assertEqual(files, [(H, D)])

    def test_measured_constants(self):
        # [C] empirical values from the ROM's write routine
        self.assertEqual(tape.PILOT_T, 2011)
        self.assertEqual(tape.BIT0_T, 801)
        self.assertEqual(tape.BIT1_T, 1591)
        self.assertEqual(tape.HEADER_PILOT_PULSES, 8192)
        self.assertEqual(tape.DATA_PILOT_PULSES, 1024)


class TestEvents(unittest.TestCase):
    def test_events_to_pulses_dedup(self):
        # hardware law: consecutive equal levels ignored, initial low dropped
        events = [(0, 0), (100, 1), (200, 1), (350, 0), (500, 0), (600, 1)]
        pulses = tape.events_to_pulses(events)
        # the leading low segment is dropped; the (200,1)/(500,0)
        # repeats are ignored; the first kept segment starts at the
        # first edge (t=100) and ends at the next edge (t=350)
        self.assertEqual(pulses[0], (250, 1))
        self.assertEqual(pulses[1], (250, 0))
        self.assertEqual(pulses[-1][0], tape.END_T)

    def test_synthetic_end_pulse(self):
        pulses = tape.events_to_pulses([(0, 0), (801, 1), (801, 0)])
        self.assertEqual(pulses[-1], (tape.END_T, 0))


class TestWav(unittest.TestCase):
    def test_wav_roundtrip(self):
        pulses = encode_file(H, D)
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "t.wav")
            tape.pulses_to_wav(pulses, path)
            self.assertGreater(os.path.getsize(path), 1000)
            back = tape.wav_to_pulses(path)
            files = tape.split_blocks(tape.decode_blocks(back))
            self.assertEqual(files, [(H, D)])


class TestContainer(unittest.TestCase):
    def test_header_length_and_layout(self):
        self.assertEqual(len(H), 25)
        self.assertEqual(H[0], 0)                     # dictionary file
        self.assertEqual(H[1:11], b"TEST      ")      # padded name
        self.assertEqual(H[11:13], (13).to_bytes(2, "little"))
        self.assertEqual(H[13:15], (15441).to_bytes(2, "little"))

    def test_split_blocks_pairs_header_with_data(self):
        files = tape.split_blocks(tape.decode_blocks(encode_file(H, D)))
        (h, d), = files
        self.assertEqual(int.from_bytes(h[11:13], "little"), len(d))

    def test_long_name_truncated(self):
        h = tape.header("A" * 30, 32, 1, 0x4000)
        self.assertEqual(h[1:11], b"A" * 10)
        self.assertEqual(h[0], 32)                    # bytes file

    def test_injects_into_user_ram(self):
        bus = AceBus(DUMMY_ROM)
        tape.fastload(bus, 0x3000, b"hi!")
        self.assertEqual(bus.read(0x3000), ord("h"))
        self.assertEqual(bus.read(0x3002), ord("!"))


class TestPortLaw(unittest.TestCase):
    def test_tape_level_tracks_port_bit_3(self):
        bus = AceBus(DUMMY_ROM)
        bus.port_out(0x08FE, 0x08)
        self.assertEqual(bus.tape_level, 1)
        bus.port_out(0x00FE, 0x00)
        self.assertEqual(bus.tape_level, 0)

    def test_non_fe_ports_ignored(self):
        bus = AceBus(DUMMY_ROM)
        bus.port_out(0x1234, 0x08)
        self.assertEqual(bus.tape_level, 0)




class TestTapContainer(unittest.TestCase):
    """Cassette .TAP container (synthetic data; no fixtures needed)."""

    def _tap(self, *files_):
        out = bytearray()
        for h, d in files_:
            for b in (h, d):
                body = bytes(b) + bytes([tape._xor_checksum(b)])
                out += len(body).to_bytes(2, "little") + body
        return bytes(out)

    def test_tap_roundtrip_two_files(self):
        h2 = tape.header("SECOND", 0, 5, 15441)
        d2 = bytes([9, 8, 7, 6, 5])
        tap = self._tap((H, D), (h2, d2))
        parsed = tape.tap_blocks(tap)
        self.assertEqual([(m, len(p)) for m, p in parsed],
                         [(0x00, 25), (0xFF, len(D)),
                          (0x00, 25), (0xFF, 5)])
        files = tape.split_blocks(tape.decode_blocks(tape.tap_to_pulses(tap)))
        self.assertEqual(files, [(H, D), (h2, d2)])

    def test_tap_checksum_guard(self):
        tap = bytearray(self._tap((H, D)))
        tap[10] ^= 0x40                  # corrupt a payload byte
        with self.assertRaises(ValueError):
            tape.tap_blocks(bytes(tap))

    def test_tap_marker_parity(self):
        # even blocks are headers ($00), odd blocks are data ($FF)
        parsed = tape.tap_blocks(self._tap((H, D)))
        self.assertEqual([m for m, _ in parsed], [0x00, 0xFF])



class TestTzx(unittest.TestCase):
    def test_files_to_tzx_roundtrip(self):
        tzx = tape.files_to_tzx([(H, D)])
        self.assertEqual(tape.split_blocks(tape.decode_blocks(
            tape.tzx_to_pulses(tzx))), [(H, D)])

    def test_tap_to_tzx(self):
        tap = (TestTapContainer()._tap((H, D)))
        tzx = tape.tap_to_tzx(tap)
        self.assertEqual(tape.split_blocks(tape.decode_blocks(
            tape.tzx_to_pulses(tzx))), [(H, D)])

    def test_tzx_roundtrip(self):
        # Build a minimal TZX in memory so the test does not depend on the
        # development-only tape fixtures (the public release omits them).
        hb = bytes([0]) + H + bytes([tape._xor_checksum(H)])
        db = bytes([0xFF]) + D + bytes([tape._xor_checksum(D)])
        tzx = (b"ZXTape!\x1a" + bytes([1, 20])
               + bytes([0x10]) + (1000).to_bytes(2, "little")
               + len(hb).to_bytes(2, "little") + hb
               + bytes([0x10]) + (1000).to_bytes(2, "little")
               + len(db).to_bytes(2, "little") + db)
        pulses = tape.tzx_to_pulses(tzx)
        self.assertEqual(tape.split_blocks(tape.decode_blocks(pulses)),
                         [(H, D)])


if __name__ == "__main__":
    unittest.main()
