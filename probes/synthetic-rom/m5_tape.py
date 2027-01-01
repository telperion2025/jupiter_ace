#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M5 acceptance: SAVE and LOAD round-trip on the synthetic ROM.

Defines a word, SAVEs the dictionary with the audio sink attached, decodes
the captured tape with ace.tape (the stock block law), cold-boots a second
machine, feeds the pulses back through the emulated EAR line, LOADs the file
and runs the word.  The same captured file is written as a .tap and used
through tap_to_pulses for the container round-trip.

Usage: python3 probes/synthetic-rom/m5_tape.py [--svg PATH]
"""
import argparse
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from tools.asm import assemble_file          # noqa: E402
from ace.machine import AceMachine           # noqa: E402
from ace import tape                         # noqa: E402
from ace_drive import Ace                    # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


# ---- driving the machine -------------------------------------------------
SCRPOS = 0x3C1C


def boot(rom):
    m = AceMachine(rom)
    m.run(150)
    return m


def inject(m, text, settle=90):
    """Put a line in the input buffer and press ENTER (fast path)."""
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


def lines(m):
    s = bytes(m.bus.screen_text())
    t = "".join(chr(b) if 32 <= b < 127 else " " for b in s)
    return [l.rstrip() for l in t.splitlines() if l.strip()]


def last(m):
    ls = lines(m)
    return ls[-1] if ls else ""


def r16(m, a):
    return m.bus.read(a) | (m.bus.read(a + 1) << 8)


def capture_save(rom):
    """Define DOUBLE, SAVE TEST, return (machine, pulses, decoded files)."""
    m = boot(rom)
    inject(m, ": DOUBLE DUP + ;")
    events = []
    m.bus.audio_sink = lambda bus, port: events.append(
        (m.total_tstates, bus.tape_level))
    inject(m, "SAVE TEST", settle=600)
    m.bus.audio_sink = None
    pulses = tape.events_to_pulses(events)
    files = tape.split_blocks(tape.decode_blocks(pulses))
    return m, pulses, files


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


def cold_load(rom, pulse_stream, name="TEST", frames=700):
    m = boot(rom)
    inject(m, f"LOAD {name}", settle=6)
    m.bus.set_tape_input(pulse_stream)
    m.run(frames)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", default="")
    args = ap.parse_args()
    rom = bytes(assemble_file(SRC).data)

    m, pulses, files = capture_save(rom)
    check("SAVE", "OK" in last(m) and len(files) == 1,
          f"{len(files)} file(s), {len(pulses)} pulses")

    if files:
        header, data = files[0]
        name = header[1:11].decode("ascii", "replace").strip()
        length = int.from_bytes(header[11:13], "little")
        start = int.from_bytes(header[13:15], "little")
        check("header", name == "TEST" and header[0] == 0
              and start == 0x3C51, f"name={name!r} type={header[0]} "
              f"len={length} start={start:04X}")
        image = bytes(m.bus.read(0x3C51 + i) for i in range(length))
        check("payload", data == image, f"{len(data)} bytes")

        # direct pulse playback through the EAR line
        m2 = cold_load(rom, pulses)
        inject(m2, "21 DOUBLE .")
        check("LOAD", "OK" in "".join(lines(m2)) and "42" in last(m2),
              repr(last(m2)))

        # .tap container round-trip
        blob = tap_bytes(files)
        m3 = cold_load(rom, tape.tap_to_pulses(blob))
        inject(m3, "21 DOUBLE .")
        check(".tap round-trip", "OK" in "".join(lines(m3)) and "42" in last(m3),
              f"{len(blob)} bytes, " + repr(last(m3)))

        # the wrong name must fail, not load anything
        m4 = cold_load(rom, pulses, name="NOPE")
        check("wrong name errors", "?" in last(m4) and "OK" not in last(m4),
              repr(last(m4)))

    if args.svg:
        ace = Ace(rom)
        ace.m = m3 if files else m
        ace.svg(args.svg)

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
