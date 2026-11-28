#!/usr/bin/env python3
"""Build GORILLAS: inject the Forth source into a real Ace and SAVE it.

Reads probes/gorillas/gorillas.fth (one logical line per line, <= 30
characters: that is the Ace's screen-width input buffer), feeds the
lines to the ROM's own interpreter through the input buffer, verifies
no ROM error was raised, then SAVE GORILLAS and writes the captured tape
to build/gorillas.tap.

Usage: python3 probes/gorillas/build_game.py /path/to/ace.rom
"""
import os
import sys

from ace_drive import Ace, load_rom
from ace import tape

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "gorillas.fth")
OUT_DIR = os.path.join(HERE, "..", "..", "build")
OUT_TAP = os.path.join(OUT_DIR, "gorillas.tap")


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


def read_source():
    src = []
    for n, raw in enumerate(open(SOURCE), 1):
        line = raw.rstrip("\n").rstrip("\r")
        if not line.strip():
            continue
        if len(line) > 30:
            raise SystemExit(
                f"{SOURCE}:{n}: {len(line)} chars (max 30): {line!r}")
        src.append((n, line))
    return src


def main():
    rom_path = sys.argv[1] if len(sys.argv) > 1 else "ace.rom"
    ram_pack = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    rom = load_rom(rom_path)
    src = read_source()

    ace = Ace(rom, ram_pack_kb=ram_pack)
    ace.define("INVIS")
    start_here = ace.here

    for n, line in src:
        ace.inject(line)
        if ace.err != 0xFF:
            print(f"\n*** ROM error {ace.err} at source line {n}: {line!r}")
            print(ace.text()[:400])
            return 1
    print(f"compiled {len(src)} lines; "
          f"dictionary {start_here:04X} -> {ace.here:04X} "
          f"({ace.here - start_here} bytes)")
    print(f"HERE={ace.here:04X} SPARE={ace.spare:04X} "
          f"free~{ace.free_bytes()} bytes")

    # SAVE the dictionary exactly as a user would, capturing the tape.
    events = []
    ace.m.bus.audio_sink = lambda bus, port: events.append(
        (ace.m.total_tstates, bus.tape_level))
    ace.inject("VIS")
    ace.inject("SAVE GORILLAS")
    ace.m.run(400)
    pulses = tape.events_to_pulses(events)
    files = tape.split_blocks(tape.decode_blocks(pulses))
    if not files:
        print("*** SAVE produced no decodable file")
        return 1
    header, data = files[0]
    name = header[1:11].decode("ascii", "replace").strip()
    print(f"saved tape: name={name!r} type={header[0]} "
          f"length={int.from_bytes(header[11:13], 'little')} "
          f"data={len(data)}B")
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_TAP, "wb") as fh:
        fh.write(tap_bytes(files))
    print(f"wrote {os.path.relpath(OUT_TAP)} ({os.path.getsize(OUT_TAP)} bytes)")

    # Smoke test on a fresh machine: cold boot, LOAD, run P, show the scene.
    print("smoke test: cold boot -> LOAD GORILLAS -> P")
    m = Ace(rom, ram_pack_kb=ram_pack)
    m.feed("LOAD GORILLAS", settle=2)
    m.m.bus.set_tape_input(tape.tap_to_pulses(open(OUT_TAP, "rb").read()))
    m.m.run(1400)
    loaded = "Dict: GORILLAS" in m.text()
    m.feed("P", settle=2)
    m.m.run(300)
    print(f"  load ok={loaded} err={m.err} pc={m.m.cpu.pc:04X}")
    print(m.ascii_art())
    svg = os.path.join(OUT_DIR, "gorillas-start.svg")
    ink = m.svg(svg)
    print(f"  wrote {os.path.relpath(svg)} (ink pixels {ink})")
    return 0 if loaded else 1


if __name__ == "__main__":
    sys.exit(main())
