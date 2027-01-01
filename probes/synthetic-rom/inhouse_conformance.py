#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""In-house screen conformance: SYNTON against the stock ROM on our own
programs (screen_conformance.py does the same for the period tapes).

Every program here is in-house: the five demos on build/demos/demos.tap
(stock 3K Ace) and the original games on build/games/ (16K pack).  Each
one is loaded from its tape, started with the frame counter pinned to the
same value, given the same key script, and its 32x24 character-code grid
is captured every frame.  The metric is **screen-code equality**: the
fraction of cells whose code (glyph number and inverse bit) matches,
counted over the cells that are not blank on both screens.  It
is font-independent, so it compares game state, not the clean-room font,
whose glyph bitmaps deliberately differ from the stock ROM's.

The stock and synthetic kernels run the same program code but not at the
same speed, so same-frame indices drift.  The reference is one stock
frame near the end of the script; the probe takes the best match over the
whole SYNTON capture.

  PASS     code equality >= --min-code
  PHASE    >= --min-phase: same screen, a different moment of animation
  PARTIAL  below that: a real difference (fails the run)

References live in --paired-dir (CI: screenshots/conformance/), one set
per program: <name>-stock.codes (the stock code grid), <name>-stock.svg
(that grid drawn with the program's own glyphs and SYNTON's font),
<name>-synton.svg (SYNTON's best frame) and <name>.json (the numbers).
Regenerate the references with the stock ROM (kept for historical
accuracy at resources/ROM/ace.rom):

    python3 probes/synthetic-rom/inhouse_conformance.py \
            --stock-rom resources/ROM/ace.rom --write-refs screenshots/conformance

and check SYNTON against them, with no stock ROM, as CI does:

    python3 probes/synthetic-rom/inhouse_conformance.py \
            [build/synthetic.rom] --paired-dir screenshots/conformance \
            [--only SPRING,RAIN] [--svg-dir DIR]
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "games"))

from ace_drive import Ace                          # noqa: E402
from ace import tape as tape_mod                    # noqa: E402
from play_games import inject_line                  # noqa: E402

STOCK_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"
SCR = 0x2400
CHARS = 0x2C00
FRAMES = 0x3C2B
W, H = 256, 192
CODE_CELLS = 32 * 24
DEMO_TAPE = os.path.join("build", "demos", "demos.tap")

# The programs: tape, RAM pack, entry word, speed prompt, key script
# (key, frames held, frames after), extra frames before the reference.
PROGRAMS = [
    dict(name="BASES", tape=DEMO_TAPE, ram=0, entry="BASES",
         keys=(), frames=150),
    dict(name="SPIRO", tape=DEMO_TAPE, ram=0, entry="SPIRO",
         keys=(), frames=400),
    dict(name="QUILT", tape=DEMO_TAPE, ram=0, entry="QUILT",
         keys=(), frames=150),
    dict(name="RAIN", tape=DEMO_TAPE, ram=0, entry="RAIN",
         keys=(), frames=150),
    dict(name="CHIMES", tape=DEMO_TAPE, ram=0, entry="CHIMES",
         keys=(), frames=420),
    dict(name="SPRING", tape="build/games/spring.tap", ram=16,
         entry="RUN", keys=("K", "", "K"), frames=60),
    dict(name="COILS", tape="build/games/coils.tap", ram=16, entry="RUN",
         speed="SPEED", keys=("K", "Z", "M", "X"), frames=60),
    dict(name="TRAILS", tape="build/games/trails.tap", ram=16,
         entry="RUN", speed="SPEED", keys=("K", "X", "M", "Z"), frames=60),
    dict(name="SWERVE", tape="build/games/swerve.tap", ram=16,
         entry="RUN", speed="SPEED", keys=("Z", "X", "X", "Z"), frames=60),
    dict(name="DEPTHS", tape="build/games/depths.tap", ram=16,
         entry="RUN", speed="SPEED", keys=("P", "Q", "P", "A"), frames=60),
    dict(name="CROSSING", tape="build/games/crossing.tap", ram=16,
         entry="RUN", speed="SPEED", keys=("Z", "X", "K", "M"), frames=60),
    dict(name="FLATTEN", tape="build/games/flatten.tap", ram=16,
         entry="RUN", speed="SPEED", keys=("K", "", "K", ""), frames=60),
]


def text(m):
    return "".join(chr(m.bus.read(SCR + i) & 0x7F) for i in range(768))


def screen_codes(m):
    """The 32x24 character-code grid (font-independent screen state)."""
    return bytes(m.bus.read(SCR + i) for i in range(CODE_CELLS))


def char_ram(m):
    return bytes(m.bus.read(CHARS + i) for i in range(1024))


def render(codes, glyphs):
    """256x192 pixels (1 = lit) of a code grid drawn with a glyph table."""
    out = bytearray(W * H)
    for cell, code in enumerate(codes):
        r, c = divmod(cell, 32)
        g = glyphs[(code & 0x7F) * 8:(code & 0x7F) * 8 + 8]
        for y in range(8):
            b = g[y] ^ (0xFF if code & 0x80 else 0)
            base = (r * 8 + y) * W + c * 8
            for x in range(8):
                if b & (0x80 >> x):
                    out[base + x] = 1
    return bytes(out)


def write_svg(frame, path):
    """Write a frame as a white-background SVG (lit pixels black)."""
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" '
             'width="768" height="576" viewBox="0 0 256 192" '
             'shape-rendering="crispEdges">',
             '<rect width="256" height="192" fill="#ffffff"/>']
    for y in range(H):
        x = 0
        while x < W:
            if frame[y * W + x]:
                x0 = x
                while x < W and frame[y * W + x]:
                    x += 1
                parts.append(f'<rect x="{x0}" y="{y}" '
                             f'width="{x - x0}" height="1"/>')
            else:
                x += 1
    parts.append("</svg>")
    with open(path, "w") as fh:
        fh.write("\n".join(parts) + "\n")


def read_codes(path):
    return bytes.fromhex(open(path).read().strip())


def write_codes(path, codes):
    with open(path, "w") as fh:
        fh.write(codes.hex() + "\n")


def code_equality(a, b):
    """Matching cells over the cells that are not blank in both grids
    (a mostly empty screen would otherwise match almost anything)."""
    used = [(x, y) for x, y in zip(a, b) if x != 32 or y != 32]
    if not used:
        return 1.0
    return sum(1 for x, y in used if x == y) / len(used)


def run_flow(rom, cfg, extra=0):
    """Boot, LOAD, pin FRAMES, enter, answer the speed prompt, play the
    key script; return (code grids, char RAM at the end, boot char RAM)."""
    ace = Ace(rom, ram_pack_kb=cfg["ram"])
    ace.stock = hashlib.md5(rom).hexdigest() == STOCK_MD5
    m = ace.m
    boot_chars = char_ram(m)
    pulses = tape_mod.tap_to_pulses(
        open(os.path.join(ROOT, cfg["tape"]), "rb").read())
    inject_line(ace, "LOAD " + cfg["name"], settle=2)
    m.bus.set_tape_input(pulses)
    for _ in range(80):
        m.run(50)
        # DICT moves at the header; OK comes when the data is in.
        if ace.here > 0x3C51 and " OK" in text(m):
            break
    m.run(20)
    if ace.here <= 0x3C51 or ace.err != 0xFF:
        raise RuntimeError(f"LOAD {cfg['name']} failed")
    # The same random seeds on both ROMs: the programs seed from FRAMES.
    for i, b in enumerate((1234).to_bytes(4, "little")):
        m.bus.write(FRAMES + i, b)
    inject_line(ace, cfg["entry"], settle=2)
    codes = []

    def grab(n):
        for _ in range(n):
            m.run(1)
            codes.append(screen_codes(m))

    if cfg.get("speed"):
        for _ in range(30):
            grab(5)
            if cfg["speed"] in text(m):
                break
        else:
            raise RuntimeError(f"no {cfg['speed']} prompt")
        m.bus.key_down("5")
        grab(8)
        m.bus.key_up("5")
        grab(10)
    for key in cfg["keys"]:
        if key:
            m.bus.key_down(key)
        grab(10)
        if key:
            m.bus.key_up(key)
        grab(20)
    grab(cfg["frames"] + extra)
    if ace.err != 0xFF:
        raise RuntimeError(f"ROM error {ace.err}")
    return codes, char_ram(m), boot_chars


def best_code(codes, ref):
    best = (-1.0, -1)
    for i, c in enumerate(codes):
        s = code_equality(c, ref)
        if s > best[0]:
            best = (s, i)
    return best


def font_for(chars, boot_chars, synton_boot):
    """SYNTON's boot font, with every glyph the program redefined taken
    from the program's own character RAM."""
    out = bytearray(synton_boot)
    for g in range(128):
        sl = slice(g * 8, g * 8 + 8)
        if chars[sl] != boot_chars[sl]:
            out[sl] = chars[sl]
    return bytes(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=os.path.join(
        ROOT, "build", "synthetic.rom"))
    ap.add_argument("--stock-rom", default="",
                    help="standard Ace ROM: take the "
                         "references live instead of from --paired-dir")
    ap.add_argument("--write-refs", default="",
                    help="with --stock-rom: write the references here")
    ap.add_argument("--paired-dir", default="",
                    help="committed references (stock code grids)")
    ap.add_argument("--only", default="")
    ap.add_argument("--min-code", type=float, default=0.97)
    ap.add_argument("--min-phase", type=float, default=0.89)
    ap.add_argument("--extra", type=int, default=120,
                    help="extra SYNTON frames to search for the match")
    ap.add_argument("--svg-dir", default="")
    args = ap.parse_args(argv)

    synth = open(args.rom, "rb").read()
    if len(synth) != 8192:
        print("error: synthetic ROM is not 8192 bytes", file=sys.stderr)
        return 1
    stock = None
    if args.stock_rom:
        stock = open(args.stock_rom, "rb").read()
        if hashlib.md5(stock).hexdigest() != STOCK_MD5:
            print("error: the stock ROM is not the standard set "
                  f"({STOCK_MD5})", file=sys.stderr)
            return 1
    elif not args.paired_dir:
        print("error: give --stock-rom or --paired-dir", file=sys.stderr)
        return 1
    out_dir = args.write_refs or args.svg_dir
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    only = {x.upper() for x in args.only.split(",") if x}
    rows = []
    failures = 0
    for cfg in PROGRAMS:
        name = cfg["name"]
        if only and name not in only:
            continue
        ref_path = os.path.join(args.paired_dir or args.write_refs or ".",
                                name.lower() + "-stock.codes")
        if not os.path.isabs(ref_path):
            ref_path = os.path.join(ROOT, ref_path)
        try:
            if stock is not None:
                scodes, schars, sboot = run_flow(stock, cfg)
                ref = scodes[-1]
            elif os.path.exists(ref_path):
                ref = read_codes(ref_path)
            else:
                raise RuntimeError(f"no reference {ref_path}")
            ycodes, ychars, yboot = run_flow(synth, cfg, args.extra)
        except RuntimeError as exc:
            print(f"{name:9s} FAIL     {exc}")
            failures += 1
            continue
        score, frame = best_code(ycodes, ref)
        if score >= args.min_code:
            status = "PASS"
        elif score >= args.min_phase:
            status = "PHASE"
        else:
            status = "PARTIAL"
            failures += 1
        rows.append((name, score, frame, len(ycodes), status))

        if out_dir:
            prefix = os.path.join(out_dir, name.lower())
            write_svg(render(ycodes[frame], ychars),
                      prefix + "-synton.svg")
            if stock is not None:
                write_codes(prefix + "-stock.codes", ref)
                write_svg(render(ref, font_for(schars, sboot, yboot)),
                          prefix + "-stock.svg")
                with open(prefix + ".json", "w") as fh:
                    json.dump({
                        "program": name,
                        "tape": cfg["tape"],
                        "ram_pack_kb": cfg["ram"],
                        "stock_frame": len(scodes) - 1,
                        "synton_frame": frame,
                        "code_equality": round(score, 4),
                        "status": status,
                    }, fh, indent=1)
                    fh.write("\n")

    print(f"ROM {args.rom}")
    print("reference: " + (f"stock {args.stock_rom}" if stock is not None
                           else f"paired {args.paired_dir}"))
    print(f"{'program':9s} {'code':>6s} {'frame':>11s}  status")
    for name, score, frame, total, status in rows:
        print(f"{name:9s} {score:6.3f} {frame:5d}/{total:<5d}  {status}")
    if not rows and not failures:
        print("no programs selected")
        return 1
    print(f"\nScreen conformance: "
          f"{sum(1 for r in rows if r[4] == 'PASS')} PASS, "
          f"{sum(1 for r in rows if r[4] == 'PHASE')} PHASE, "
          f"{sum(1 for r in rows if r[4] == 'PARTIAL')} PARTIAL, "
          f"{failures - sum(1 for r in rows if r[4] == 'PARTIAL')} FAIL "
          f"(min code {args.min_code:.2f}, phase floor "
          f"{args.min_phase:.2f})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
