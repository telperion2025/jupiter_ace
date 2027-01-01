# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Headless runner: boot a real ROM image and dump state.

Any 8 KB image boots: SYNTON (build/synthetic.rom) or the stock ROM kept
in resources/ROM/ for historical accuracy.  The runner warns when the md5
is not the standard 8 KB ROM set's (expected for SYNTON).

Usage:
    python3 scripts/run_headless.py build/synthetic.rom --frames 50 [--ram 16] [--screen]
"""
import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root

# [TBD #8 resolved] md5 of the standard Jupiter Ace 8 KB ROM set
# (reconstruction: Geoff Wearmouth's listing via monsonite/Jupiter-ACE
# aceROM_1.hex).  Fingerprint only; the ROM itself is never shipped.
KNOWN_ROM_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Headless Jupiter Ace runner")
    ap.add_argument("rom", help="8 KB ROM image, e.g. build/synthetic.rom or resources/ROM/ace.rom")
    ap.add_argument("--frames", type=int, default=50,
                    help="50 Hz frames to execute (default 50)")
    ap.add_argument("--ram", type=int, default=0, choices=(0, 16, 32, 48),
                    help="RAM pack size in KB (default none)")
    ap.add_argument("--screen", action="store_true",
                    help="render the 32x24 screen map as text after the run")
    args = ap.parse_args(argv)

    with open(args.rom, "rb") as fh:
        rom = fh.read()
    digest = hashlib.md5(rom).hexdigest()
    if digest == KNOWN_ROM_MD5:
        print(f"ROM md5 {digest}: standard Ace ROM set (ok)")
    else:
        print(f"warning: ROM md5 {digest} does not match expected "
              f"{KNOWN_ROM_MD5}; continuing", file=sys.stderr)

    from ace.machine import AceMachine
    m = AceMachine(rom, ram_pack_kb=args.ram)
    m.run(args.frames)

    st = m.state()
    print(f"frames={st['frames']} tstates={st['total_tstates']} "
          f"pc={st['pc']:#06x} sp={st['sp']:#06x} halted={st['halted']}")
    print(f"mirror hits: cpu={m.bus.cpu_priority_hits} "
          f"video={m.bus.video_priority_hits} echo={m.bus.echo_hits}")
    if args.screen:
        text = m.bus.screen_text()
        for row in range(24):
            line = text[row * 32:(row + 1) * 32]
            print("".join(chr(b) if 32 <= b < 127 else "." for b in line))
    return 0


if __name__ == "__main__":
    sys.exit(main())
