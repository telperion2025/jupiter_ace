#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Stage 5 acceptance: BEEP + SAVE->tape->LOAD round trip (needs the real ROM).

Usage: python3 scripts/acceptance_stage5.py resources/ROM/ace.rom
(md5 checked against the standard set; the stock image is kept in
resources/ROM/ for historical accuracy, see resources/NOTICE.md.)

1. BEEP: capture speaker events, check pitch/period law.
2. SAVE TEST (after VARIABLE MINE) -> capture tape pulses.
3. Fresh machine, feed pulses back as tape input, LOAD TEST, then
   confirm MINE answers ok (round-trip through the ROM's own routines).
"""
import hashlib
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root
from ace.machine import AceMachine  # noqa: E402
from ace import tape  # noqa: E402

ROM_PATH = sys.argv[1] if len(sys.argv) > 1 else "ace-reference.rom"
ROM = open(ROM_PATH, "rb").read()
assert hashlib.md5(ROM).hexdigest() == "db6efdfd82cebdfbb493d85b1a5efc3c", \
    "unexpected ROM md5 - need the standard Jupiter Ace ROM set"


def type_line(m, line):
    for ch in line:
        name = {" ": "SPACE", "\r": "ENTER"}.get(ch, ch.upper())
        m.bus.key_down(name)
        m.run(10)
        m.bus.key_up(name)
        m.run(8)


def boot(rom=ROM, frames=120):
    m = AceMachine(rom)
    m.run(frames)
    return m


# ---- 1. BEEP -------------------------------------------------------------
m = boot()
speaker = []
m.bus.speaker_sink = lambda bus: speaker.append((m.total_tstates,
                                                 bus.speaker_level))
type_line(m, "100 100 BEEP\r")
m.run(40)                    # ~ 1.2 s of emulated time is enough
deltas = [b[0] - a[0] for a, b in zip(speaker, speaker[1:])]
# the keyboard scanner's INs (one burst per 50 Hz interrupt) pollute the
# capture with tiny gaps; the beep's own half-periods are the wide ones
beep_deltas = [d for d in deltas if d >= 200]
half = statistics.median(beep_deltas)
print(f"BEEP: {len(speaker)} speaker events, {len(beep_deltas)} beep halves, "
      f"median half-period {half} T ({half/3.25:.0f} us; expect ~400 us = 8*m/2)")
assert len(beep_deltas) > 50, "speaker must toggle hundreds of times"
assert 1000 <= half <= 1650, "half-period must be near 1300 T (400 us, m=100)"
assert all(lv in (0, 1) for _, lv in speaker)
print("BEEP acceptance PASSED")

# ---- 2. SAVE -------------------------------------------------------------
m = boot()
type_line(m, "VARIABLE MINE\r")
type_line(m, "SAVE TEST\r")
events = []
m.bus.audio_sink = lambda bus, port: events.append((m.total_tstates,
                                                    bus.tape_level))
m.run(400)          # the 8192-pulse header pilot alone is ~16M T
pulses = tape.events_to_pulses(events)
files = tape.split_blocks(tape.decode_blocks(pulses))
assert len(files) == 1, f"expected 1 file, got {len(files)}"
h, d = files[0]
print(f"SAVE: name {h[1:11].decode().strip()!r} len {int.from_bytes(h[11:13], 'little')} "
      f"data {d.hex()}")
assert h[1:11].strip().upper() == b"TEST"
print("SAVE acceptance PASSED")

# ---- 3. LOAD (same pulses fed back into the EAR line) --------------------
m2 = boot()
type_line(m2, "LOAD TEST\r")
# attach the "recording" only once the line is entered, so playback
# begins as the loader starts searching (attaching earlier just wastes
# the tape: the machine consumes it in real time)
m2.bus.set_tape_input(pulses)
m2.run(400)         # playback takes as long as the recording
text = m2.bus.screen_text()
print("screen tail:", bytes(text).split(b"\x00")[-1][-60:])
assert b"test" in bytes(text).lower(), "LOAD must echo the found file name"
# the dictionary now contains MINE: typing it must answer ok
type_line(m2, "MINE\r")
m2.run(6)
after = bytes(m2.bus.screen_text()).lower()
idx = after.find(b"mine")
assert idx >= 0 and b"ok" in after[idx:], \
    f"MINE not defined after LOAD: {after[-60:]}"
print("LOAD acceptance PASSED - full SAVE->tape->LOAD round trip")
