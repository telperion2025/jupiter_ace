"""Headless runner: boot a real ROM image and dump state.

ROM policy (house doctrine): ROMs are user-supplied and md5-verified, never
shipped.  The expected md5 of the standard 8 KB ROM set is a Stage 0 TBD
(#8): until recorded, the runner warns on mismatch rather than refusing.

Usage:
    python -m run_headless rom.bin --frames 50 [--ram 16] [--screen]
"""
import argparse
import hashlib
import sys

# [TBD ledger #8] md5 of the standard Jupiter Ace 8 KB ROM set.
KNOWN_ROM_MD5 = None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Headless Jupiter Ace runner")
    ap.add_argument("rom", help="8 KB ROM image (user-supplied)")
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
    if KNOWN_ROM_MD5 is None:
        print(f"note: ROM md5 {digest} (canonical fingerprint not yet recorded)")
    elif digest != KNOWN_ROM_MD5:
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
