# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M5 acceptance: SAVE/LOAD and the .tap container on the synthetic ROM."""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402
from ace import tape                         # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")
BUILD = assemble_file(SRC)
ROM = bytes(BUILD.data)

SCRPOS = 0x3C1C


def boot():
    m = AceMachine(ROM)
    m.run(150)
    return m


def inject(m, text, settle=90):
    buf = 0x26E0
    for i, ch in enumerate(text):
        m.bus.write(buf + i, ord(ch))
    end = buf + len(text)
    m.bus.write(end, 0xA0)
    m.bus.write(SCRPOS, end & 0xFF)
    m.bus.write(SCRPOS + 1, end >> 8)
    m.bus.key_down("ENTER")
    m.run(6)
    m.bus.key_up("ENTER")
    m.run(settle)


def text(m):
    s = bytes(m.bus.screen_text())
    return "".join(chr(b) if 32 <= b < 127 else " " for b in s)


def tap_bytes(files):
    out = bytearray()

    def block(payload):
        out.extend((len(payload) + 1).to_bytes(2, "little"))
        out.extend(payload)
        out.append(tape._xor_checksum(payload))

    for header, data in files:
        block(header)
        block(data)
    return bytes(out)


_CACHE = {}


def captured():
    """Define DOUBLE and SAVE TEST once per test run."""
    if "tape" not in _CACHE:
        m = boot()
        inject(m, ": DOUBLE DUP + ;")
        events = []
        m.bus.audio_sink = lambda bus, port: events.append(
            (m.total_tstates, bus.tape_level))
        inject(m, "SAVE TEST", settle=400)
        m.bus.audio_sink = None
        pulses = tape.events_to_pulses(events)
        files = tape.split_blocks(tape.decode_blocks(pulses))
        _CACHE.update(m=m, pulses=pulses, files=files)
    return _CACHE["m"], _CACHE["pulses"], _CACHE["files"]


def cold_load(pulse_stream, name="TEST", frames=430):
    m = boot()
    inject(m, f"LOAD {name}", settle=6)
    m.bus.set_tape_input(pulse_stream)
    m.run(frames)
    return m


class TestSave(unittest.TestCase):
    def test_stock_block_law(self):
        m, pulses, files = captured()
        self.assertEqual(len(files), 1)
        self.assertIn("OK", text(m))

    def test_header(self):
        _, _, files = captured()
        header, data = files[0]
        self.assertEqual(header[0], 0)                      # dictionary
        self.assertEqual(header[1:11].strip(), b"TEST")
        self.assertEqual(int.from_bytes(header[11:13], "little"), len(data))
        self.assertEqual(int.from_bytes(header[13:15], "little"), 0x3C51)

    def test_payload_is_the_dictionary(self):
        m, _, files = captured()
        header, data = files[0]
        length = int.from_bytes(header[11:13], "little")
        image = bytes(m.bus.read(0x3C51 + i) for i in range(length))
        self.assertEqual(data, image)
        self.assertEqual(data[:5], b"DOUBL")
        self.assertEqual(data[5] & 0x7F, ord("E"))


class TestLoad(unittest.TestCase):
    def test_round_trip_pulses(self):
        _, pulses, _ = captured()
        m = cold_load(pulses)
        self.assertIn("OK", text(m))
        inject(m, "21 DOUBLE .")
        self.assertIn("42", text(m))
        # the chain and stack base came back from the header
        self.assertEqual(m.bus.read(0x3C37) | (m.bus.read(0x3C38) << 8),
                         0x3C64)

    def test_tap_container_round_trip(self):
        _, _, files = captured()
        blob = tap_bytes(files)
        m = cold_load(tape.tap_to_pulses(blob))
        self.assertIn("OK", text(m))
        inject(m, "21 DOUBLE .")
        self.assertIn("42", text(m))

    def test_wrong_name_errors(self):
        _, pulses, _ = captured()
        m = cold_load(pulses, name="NOPE")
        self.assertIn("?", text(m))
        self.assertNotIn("OK", text(m))


if __name__ == "__main__":
    unittest.main()
