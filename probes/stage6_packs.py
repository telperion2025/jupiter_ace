#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Stage 6 acceptance: expansion RAM packs (16/32/48K).

Checks the pack decode law at the bus level, the ROM's RAMTOP/SP probe at
each size, Forth access to expansion memory, `ALLOT` growing the dictionary
past the stock 1 KB, and a real >1 KB program (the CHIMPS game dictionary)
loading and starting on a 16K pack.

Usage: python3 probes/stage6_packs.py /path/to/ace.rom
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace_drive import Ace, load_rom          # noqa: E402
from ace import tape                         # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def r16(ace, addr):
    bus = ace.m.bus
    return bus.read(addr) | (bus.read(addr + 1) << 8)


def last(ace):
    lines = [l.rstrip() for l in ace.lines() if l.strip()]
    return lines[-1] if lines else ""


def pack_law(rom):
    a = Ace(rom, ram_pack_kb=0)
    b = a.m.bus
    b.write(0x4000, 0x42)
    check("0K is open bus", b.read(0x4000) == 0xFF,
          f"$4000={b.read(0x4000):02X} after a write")

    a = Ace(rom, ram_pack_kb=16)
    b = a.m.bus
    for addr in (0x4000, 0x7FFF):
        b.write(addr, 0x42)
    check("16K $4000-$7FFF live",
          b.read(0x4000) == 0x42 and b.read(0x7FFF) == 0x42
          and b.read(0x8000) == 0xFF,
          f"$7FFF={b.read(0x7FFF):02X} $8000={b.read(0x8000):02X}")

    a = Ace(rom, ram_pack_kb=32)
    b = a.m.bus
    b.write(0xBFFF, 0x42)
    check("32K $4000-$BFFF live",
          b.read(0xBFFF) == 0x42 and b.read(0xC000) == 0xFF,
          f"$BFFF={b.read(0xBFFF):02X} $C000={b.read(0xC000):02X}")

    a = Ace(rom, ram_pack_kb=48)
    b = a.m.bus
    b.write(0xFFFF, 0x42)
    check("48K to $FFFF", b.read(0xFFFF) == 0x42)


def ramtop(rom):
    for kb, want in ((0, 0x4000), (16, 0x8000), (32, 0xC000), (48, 0x0000)):
        a = Ace(rom, ram_pack_kb=kb)
        got = r16(a, 0x3C18)
        # The stock ROM's idle loop sits a few bytes below RAMTOP; the pack
        # size fixes RAMTOP, and SP must be inside that stack page.
        below = (want - a.m.cpu.sp) & 0xFFFF
        check(f"RAMTOP/SP {kb}K", got == want and below <= 16,
              f"RAMTOP={got:04X} SP={a.m.cpu.sp:04X}")


def forth_expansion(rom):
    a = Ace(rom, ram_pack_kb=16)
    a.inject("65 20480 C! 20480 C@ .")        # 20480 = $5000
    check("Forth sees 16K RAM", "65" in last(a), last(a))

    a = Ace(rom, ram_pack_kb=0)
    a.inject("65 20480 C! 20480 C@ .")
    check("Forth sees open bus on 0K", "255" in last(a), last(a))


def allot_growth(rom):
    a = Ace(rom, ram_pack_kb=16)
    a.inject("HERE .")
    before = last(a)
    a.inject("2048 ALLOT")
    a.inject("HERE .")
    after = last(a)
    a.inject(": BIG 123 ;")
    a.inject("BIG .")
    check("ALLOT grows into 16K pack",
          "15441" in before and "17489" in after and "123" in last(a),
          f"{before.strip()} -> {after.strip()}, BIG -> {last(a).strip()}")

    a = Ace(rom, ram_pack_kb=0)
    a.inject("HERE .")
    a.inject("2048 ALLOT")
    a.inject("HERE .")
    check("0K keeps HERE below $4000", "15441" in last(a), last(a))


def larger_program(rom):
    # The tape carries the instruction card first; LOAD CHIMPS skips it.
    tap = os.path.join(ROOT, "build", "games", "chimps.tap")
    if not os.path.exists(tap):
        check("CHIMPS 3.7 KB on 16K", False, f"missing {tap}")
        return
    a = Ace(rom, ram_pack_kb=16)
    a.inject("LOAD CHIMPS")
    a.m.bus.set_tape_input(tape.tap_to_pulses(open(tap, "rb").read()))
    a.m.run(4000)
    loaded = "Dict: CHIMPS" in a.text()
    check("CHIMPS 3.7 KB loads on 16K", loaded, last(a))
    if loaded:
        a.feed("RUN", settle=2)
        a.m.run(100)
        check("CHIMPS starts on 16K", "PLAYERS 1-2" in a.text(), last(a))


def main():
    rom = load_rom(sys.argv[1] if len(sys.argv) > 1 else "ace.rom")
    pack_law(rom)
    ramtop(rom)
    forth_expansion(rom)
    allot_growth(rom)
    larger_program(rom)
    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
