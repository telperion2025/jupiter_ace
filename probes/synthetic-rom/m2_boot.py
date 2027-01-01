#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M2 acceptance rig: boot the synthetic ROM, check RAM/cursor/echo, capture.

Assembles src/rom.asm, boots it on the emulator at every RAM-pack size,
types a word at the keyboard, and writes the boot/echo screenshots.

Verifiers:
  PASS image      : 8192-byte image assembles
  PASS packs      : RAMTOP/SP = 4000/8000/C000/0000 for 0/16/32/48K
  PASS cursor     : blank screen, inverse-space cursor at row 23
  PASS echo       : typed keys appear and the cursor advances
  PASS frames     : the 50 Hz frame counter advances

Usage: python3 probes/synthetic-rom/m2_boot.py
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from tools.asm import assemble_file          # noqa: E402
from ace_drive import Ace                    # noqa: E402

SRC = os.path.join(ROOT, "src", "rom.asm")
SHOTS = os.path.join(ROOT, "screenshots")

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def r16(a, addr):
    return a.m.bus.read(addr) | (a.m.bus.read(addr + 1) << 8)


def main():
    rom = bytes(assemble_file(SRC).data)
    check("image", len(rom) == 8192, f"{len(rom)} bytes")

    for kb, top in ((0, 0x4000), (16, 0x8000), (32, 0xC000), (48, 0x0000)):
        a = Ace(rom, ram_pack_kb=kb)
        check(f"pack-{kb}k", r16(a, 0x3C18) == top and a.m.cpu.sp == top,
              f"RAMTOP={r16(a, 0x3C18):04X} SP={a.m.cpu.sp:04X}")

    a = Ace(rom)
    screen = bytes(a.m.bus.screen)
    check("cursor", screen[0x2E0] == 0xA0 and
          all(b == 0x20 for b in screen[:0x2E0]),
          f"cursor=${screen[0x2E0]:02X}")
    os.makedirs(SHOTS, exist_ok=True)
    a.svg(os.path.join(SHOTS, "synton-m2-boot.svg"))

    for ch in "SYNTON":
        a.m.bus.key_down(ch)
        a.m.run(6)
        a.m.bus.key_up(ch)
        a.m.run(10)
    text = bytes(a.m.bus.screen[0x2E0:0x2E7])
    check("echo", text[:6] == b"SYNTON" and text[6] == 0xA0,
          text.hex(" "))
    a.svg(os.path.join(SHOTS, "synton-m2-echo.svg"))

    frames = int.from_bytes(
        bytes(a.m.bus.read(0x3C2B + i) for i in range(4)), "little")
    check("frames", frames > 100, f"FRAMES={frames}")

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
