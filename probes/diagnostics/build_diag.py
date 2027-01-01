#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the ACE diagnostics/demo tape.

Reads probes/diagnostics/diag.fth (one logical line per line, <= 30
characters: the Ace's input buffer), compiles it through a real Ace ROM,
SAVEs the dictionary and writes build/diagnostics.tap and .tzx.

The suite is ~2 KB of compiled Forth, so it needs the 16K RAM pack
(like Gorillas).  The tape is in-house code and may be shipped in the
public release repository.  The stock ROM used to build it is kept in
resources/ROM/ for historical accuracy (resources/NOTICE.md).

Usage: python3 probes/diagnostics/build_diag.py resources/ROM/ace.rom
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace_drive import Ace, load_rom          # noqa: E402
from ace import tape                         # noqa: E402
SOURCE = os.path.join(HERE, "diag.fth")
OUT_DIR = os.path.join(HERE, "..", "..", "build")
OUT_TAP = os.path.join(OUT_DIR, "diagnostics.tap")
OUT_TZX = os.path.join(OUT_DIR, "diagnostics.tzx")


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
    with open(SOURCE) as fh:
        lines = fh.readlines()
    for n, raw in enumerate(lines, 1):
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
    rom = load_rom(rom_path)
    src = read_source()

    ace = Ace(rom, ram_pack_kb=16)
    start_here = ace.here
    for n, line in src:
        ace.inject(line)
        if ace.err != 0xFF:
            print(f"\n*** ROM error {ace.err} at source line {n}: {line!r}")
            print(ace.text()[:400])
            return 1

    # Some ROM compile errors do not leave ERR_NO set: they print ERROR n
    # and roll CURRENT/HERE back to the previous word.  Check that the
    # final definition really is DIAG and that every word survived.
    def word_name(addr):
        ln = ace.m.bus.read(addr) & 0x3F
        raw = bytes(ace.m.bus.read(addr - 4 - ln + i) & 0x7F
                    for i in range(ln))
        return raw.decode("ascii", "replace")

    def dictionary_names(limit=64):
        names = []
        addr = ace.read16(0x3C4C)
        seen = set()
        while 0x3C51 <= addr < ace.read16(0x3C18) and len(names) < limit:
            if addr in seen:
                break
            seen.add(addr)
            names.append(word_name(addr))
            addr = ace.m.bus.read(addr - 2) | (ace.m.bus.read(addr - 1) << 8)
        return names

    last = word_name(ace.read16(0x3C4C))
    wanted = ("REL", "WAIT", "GETK", "M!", "M@", "MEM", "SCR", "KEYT",
              "NOTE", "SND", "TIM", "BALL", "MENU", "DIAG")
    names = dictionary_names()
    missing = [w for w in wanted if w not in names]
    if last != "DIAG" or missing:
        print(f"\n*** compile incomplete: last={last!r} missing={missing}")
        for row in ace.lines():
            if row.strip():
                print("   ", row.rstrip())
        return 1
    print(f"compiled {len(src)} lines; "
          f"dictionary {start_here:04X} -> {ace.here:04X} "
          f"({ace.here - start_here} bytes), free~{ace.free_bytes()}")

    events = []
    ace.m.bus.audio_sink = lambda bus, port: events.append(
        (ace.m.total_tstates, bus.tape_level))
    ace.inject("SAVE DIAG")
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
    tap = tap_bytes(files)
    with open(OUT_TAP, "wb") as fh:
        fh.write(tap)
    with open(OUT_TZX, "wb") as fh:
        fh.write(tape.tap_to_tzx(tap))
    print(f"wrote {os.path.relpath(OUT_TAP)} ({len(tap)} bytes)")
    print(f"wrote {os.path.relpath(OUT_TZX)} "
          f"({os.path.getsize(OUT_TZX)} bytes)")

    # Smoke test: cold boot -> LOAD DIAG -> DIAG -> menu -> memory -> menu
    # -> Q back to the interpreter prompt.
    print("smoke test: LOAD DIAG -> DIAG -> menu -> memory -> Q")

    def press(machine, key, hold=8, settle=30):
        machine.m.bus.key_down(key)
        machine.m.run(hold)
        machine.m.bus.key_up(key)
        machine.m.run(settle)

    m = Ace(rom, ram_pack_kb=16)
    m.feed("LOAD DIAG", settle=2)
    m.m.bus.set_tape_input(tape.tap_to_pulses(tap))
    m.m.run(1600)
    loaded = "Dict: DIAG" in m.text() and "OK" in m.text()
    m.feed("DIAG", settle=2)
    m.m.run(300)
    menu = "ACE DIAGNOSTICS" in m.text()
    svg = os.path.join(OUT_DIR, "diagnostics-menu.svg")
    m.svg(svg)

    press(m, "1")
    m.m.run(900)
    mem = "MEMORY TEST" in m.text() and "RAM 2800: OK" in m.text()
    svg_mem = os.path.join(OUT_DIR, "diagnostics-memory.svg")
    m.svg(svg_mem)
    press(m, "SPACE")
    m.m.run(200)
    back = "ACE DIAGNOSTICS" in m.text()
    press(m, "Q")
    m.m.run(200)
    quit_to_prompt = (m.m.cpu.pc in (0x059B, 0x059D)
                      and "ACE DIAGNOSTICS" not in m.text())

    print(f"  load={loaded} menu={menu} mem={mem} back={back} "
          f"quit={quit_to_prompt} err={m.err} pc={m.m.cpu.pc:04X}")
    print(f"  wrote {os.path.relpath(svg)}")
    print(f"  wrote {os.path.relpath(svg_mem)}")
    return 0 if all((loaded, menu, mem, back, quit_to_prompt)) else 1


if __name__ == "__main__":
    sys.exit(main())
