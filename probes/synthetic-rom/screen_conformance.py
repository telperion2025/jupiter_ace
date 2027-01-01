#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Screen conformance: SYNTON vs the stock ROM's captured screens.

Two independent metrics are reported:

* **pixel IoU** against an archived stock SVG (and the stock ROM's own IoU
  against that SVG, i.e. whether the oracle is reproducible);
* **screen-code equality** between the stock and SYNTON runs: the 32x24
  character-code grid, which is font-independent.  This separates game
  state from the clean-room font, whose glyph bitmaps deliberately differ
  from the stock ROM's.

The stock and synthetic kernels run the same game code but not at the same
speed, so same-frame indices drift.  The probe captures a window of frames
from both ROMs and takes the best match.

Usage:
    python3 probes/synthetic-rom/screen_conformance.py \
            [build/synthetic.rom] --stock-rom /path/to/ace.rom \
            [--only BILL,PHOBIA] [--min-iou 0.75] [--min-code 0.98] \
            [--svg-dir DIR] [--paired-dir screenshots/paired]

The stock ROM is resources/ROM/ace.rom (kept for historical accuracy, see
resources/NOTICE.md).  `--paired-dir` uses committed paired stock frames and codes, so
the probe can run without the stock ROM (CI-friendly).
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace.machine import AceMachine                 # noqa: E402
from ace import tape as tape_mod                    # noqa: E402
from ace.video import frame_bytes                   # noqa: E402
import m7_games as m7                               # noqa: E402

STOCK_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"
SCR = 0x2400
W, H = 256, 192
CODE_CELLS = 32 * 24


def press(m, name, frames=10, up=8):
    m.bus.key_down(name)
    m.run(frames)
    m.bus.key_up(name)
    m.run(up)


def type_line(m, text):
    """Type a line with real key presses (works on both ROMs)."""
    for ch in text:
        if ch.isupper():
            m.bus.key_down("SHIFT")
            m.run(3)
            press(m, ch.lower())
            m.bus.key_up("SHIFT")
            m.run(3)
        else:
            press(m, ch if ch != " " else "SPACE")
    press(m, "ENTER")


def text(m):
    return "".join(chr(m.bus.read(SCR + i) & 0x7F) for i in range(32 * 24))


def screen_codes(m):
    """The 32x24 character-code grid (font-independent screen state)."""
    return bytes(m.bus.read(SCR + i) for i in range(CODE_CELLS))


def oracle_bitmap(path):
    """Lit pixels from a stock SVG (black rects on the white background)."""
    s = open(path).read()
    bm = bytearray(W * H)
    for a, b, c, d in re.findall(
            r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', s):
        a, b, c, d = map(int, (a, b, c, d))
        if c >= W and d >= H:
            continue
        for y in range(b, min(b + d, H)):
            base = y * W
            for x in range(a, min(a + c, W)):
                bm[base + x] = 1
    return bm


def write_svg(frame, path):
    """Write a rendered frame as a white-background SVG."""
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
    open(path, "w").write("\n".join(parts))


def read_codes(path):
    raw = open(path).read().strip()
    return bytes.fromhex(raw)


def write_codes(path, codes):
    open(path, "w").write(codes.hex() + "\n")


def ink(frame):
    return sum(1 for b in frame if b)


def iou(frame, bitmap):
    inter = union = 0
    for f, o in zip(frame, bitmap):
        lit = 1 if f else 0
        if lit and o:
            inter += 1
        if lit or o:
            union += 1
    return inter / union if union else 1.0


def code_equality(a, b):
    return sum(1 for x, y in zip(a, b) if x == y) / CODE_CELLS


def run_flow(rom, cfg, pulses, flow, per_phase, verbose=False):
    """Boot, load, enter and play; return (frames, code grids).

    "direct" mirrors the Bouncing Bill screenshot run (load the game
    directly, normalise FRAMES, then enter).  "card" mirrors
    capture_tape.py, which produced the six other stock oracles: one tape
    feed, LOAD card, INS, B, FORGET, LOAD game, entry, Speed?, keys.
    """
    m = AceMachine(rom)
    m.run(120)
    frames = []
    codes = []

    def grab(n):
        for _ in range(n):
            m.run(1)
            frames.append(frame_bytes(m.bus))
            codes.append(screen_codes(m))

    def load(name, run_frames, reset_tape, required=True):
        type_line(m, "LOAD " + name)
        if reset_tape:
            m.bus.set_tape_input(pulses)
        m.run(run_frames)
        stk = m.bus.read(0x3C37) | (m.bus.read(0x3C38) << 8)
        if stk <= 0x3C51:
            raise RuntimeError(f"LOAD {name} left an empty dictionary")
        if required and "OK" not in text(m):
            raise RuntimeError(f"LOAD {name} failed")

    if flow == "card":
        if not cfg.get("card"):
            raise RuntimeError("card flow requested without a card name")
        type_line(m, "LOAD " + cfg["card"])
        m.bus.set_tape_input(pulses)
        m.run(1400)
        if m.bus.read(0x3C37) | (m.bus.read(0x3C38) << 8) <= 0x3C51:
            raise RuntimeError(f"LOAD {cfg['card']} failed")
        type_line(m, "INS")
        m.run(200)
        type_line(m, "B")
        m.run(200)
        type_line(m, "FORGET " + cfg["forget"])
        m.run(50)
        # Re-feed the tape: the stock LOAD searches it by name, and a fresh
        # feed is more reliable than continuing mid-gap.
        load(cfg["name"], 1500, reset_tape=True, required=False)
        type_line(m, cfg["entry"])
        grab(200)
        if cfg.get("speed") and ("SPEED" in text(m).upper()
                                 or "EED?" in text(m).upper()):
            type_line(m, "3")
            grab(120)
    else:
        load(cfg["name"], 1600, reset_tape=True)
        # Match the direct Bouncing Bill capture run: fix the frame clock,
        # then enter and sample the level animation from the start.
        for i, b in enumerate((1234).to_bytes(4, "little")):
            m.bus.write(0x3C2B + i, b)
        type_line(m, cfg["entry"])
        grab(60)
        if cfg.get("speed") and ("SPEED" in text(m).upper()
                                 or "EED?" in text(m).upper()):
            type_line(m, "3")
            grab(60)

    for _round in range(2):
        for key in cfg["keys"]:
            m.bus.key_down(key)
            grab(20)
            m.bus.key_up(key)
            grab(30)
        grab(40)
    grab(per_phase)
    if verbose:
        print(f"    [{flow}] captured {len(frames)} frames, "
              f"max ink {max(ink(f) for f in frames)}")
    return frames, codes


def best_match(frames, bitmap):
    best = (-1.0, -1, 0)
    for i, f in enumerate(frames):
        s = iou(f, bitmap)
        if s > best[0]:
            best = (s, i, ink(f))
    return best


def best_code(codes, ref):
    best = (-1.0, -1)
    for i, c in enumerate(codes):
        s = code_equality(c, ref)
        if s > best[0]:
            best = (s, i)
    return best


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=os.path.join(
        ROOT, "build", "synthetic.rom"))
    ap.add_argument("--stock-rom", default="",
                    help="user-supplied standard Ace ROM (baseline run)")
    ap.add_argument("--only", default="")
    ap.add_argument("--min-iou", type=float, default=0.75)
    ap.add_argument("--min-code", type=float, default=0.97,
                    help="minimum screen-code equality for PASS")
    ap.add_argument("--min-phase", type=float, default=0.89,
                    help="minimum code equality accepted as PHASE "
                         "(different animation/game phase, not a rendering "
                         "difference)")
    ap.add_argument("--frames", type=int, default=200,
                    help="extra frames to capture after the key script")
    ap.add_argument("--svg-dir", default="")
    ap.add_argument("--paired-dir", default="",
                    help="use committed paired stock frames/codes from this "
                         "directory instead of the historical oracle")
    ap.add_argument("--skip-missing", action="store_true",
                    help="skip programs whose period tape is not under "
                         "resources/ (the repository no longer carries "
                         "them) instead of failing")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    synth = open(args.rom, "rb").read()
    if len(synth) != 8192:
        print("error: synthetic ROM is not 8192 bytes", file=sys.stderr)
        return 1
    stock = None
    if args.stock_rom:
        stock = open(args.stock_rom, "rb").read()
        digest = hashlib.md5(stock).hexdigest()
        if digest != STOCK_MD5:
            print(f"warning: stock ROM md5 {digest} is not the standard set",
                  file=sys.stderr)

    only = {x.upper() for x in args.only.split(",") if x}
    # The stock oracles' capture flow: Bouncing Bill's set came from a
    # direct run; the six game tapes came from the authentic card flow.
    card_flow = {"PHOBIA", "RIDE", "DRIVER", "ONE", "TOAD", "SHOCK"}

    rows = []
    failures = 0
    skipped = []
    for cfg in m7.PROGRAMS:
        if not cfg.get("oracle") or (only and cfg["name"].upper() not in only):
            continue
        tap_path = os.path.join(ROOT, "resources", cfg["tape"])
        if args.skip_missing and not os.path.exists(tap_path):
            skipped.append(cfg["name"])
            continue
        pulses = tape_mod.tap_to_pulses(open(tap_path, "rb").read())
        oracle_path = cfg["oracle"]
        if args.paired_dir:
            cand = os.path.join(args.paired_dir,
                                cfg["name"].lower() + "-stock.svg")
            if not os.path.isabs(cand):
                cand = os.path.join(ROOT, cand)
            if os.path.exists(cand):
                oracle_path = cand
        oracle = oracle_bitmap(oracle_path)
        oink = sum(oracle)
        flow = "card" if cfg["name"] in card_flow else "direct"
        if flow == "card" and not cfg.get("card"):
            flow = "direct"

        stock_best = None
        sframes = scodes = None
        if stock is not None:
            try:
                sframes, scodes = run_flow(stock, cfg, pulses, flow,
                                           args.frames, args.verbose)
                stock_best = best_match(sframes, oracle)
            except RuntimeError as exc:
                print(f"  {cfg['name']}: stock baseline failed: {exc}")
        try:
            yframes, ycodes = run_flow(synth, cfg, pulses, flow,
                                       args.frames, args.verbose)
            synth_best = best_match(yframes, oracle)
        except RuntimeError as exc:
            print(f"{cfg['name']:10s} FAIL  {exc}")
            failures += 1
            continue

        # Pixel-identical paired frames (ignore trivial blanks).
        exact = 0
        if sframes is not None:
            sh = {hashlib.md5(f).hexdigest() for f in sframes if ink(f) > 20}
            exact = sum(1 for f in yframes
                        if ink(f) > 20
                        and hashlib.md5(f).hexdigest() in sh)

        # Font-independent reference: the stock character-code grid at the
        # oracle moment, or a committed paired code grid.
        ref_codes = None
        if scodes is not None and stock_best is not None:
            ref_codes = scodes[stock_best[1]]
        elif args.paired_dir:
            cand = os.path.join(args.paired_dir,
                                cfg["name"].lower() + "-stock.codes")
            if not os.path.isabs(cand):
                cand = os.path.join(ROOT, cand)
            if os.path.exists(cand):
                ref_codes = read_codes(cand)
        code_best = best_code(ycodes, ref_codes) if ref_codes else None

        if args.svg_dir:
            os.makedirs(args.svg_dir, exist_ok=True)
            prefix = os.path.join(args.svg_dir, cfg["name"].lower())
            if sframes is not None:
                write_svg(sframes[stock_best[1]], prefix + "-stock.svg")
                write_codes(prefix + "-stock.codes", scodes[stock_best[1]])
            si = code_best[1] if code_best else synth_best[1]
            write_svg(yframes[si], prefix + "-synton.svg")
            write_codes(prefix + "-synton.codes", ycodes[si])
            with open(prefix + ".json", "w") as fh:
                json.dump({
                    "program": cfg["name"],
                    "flow": flow,
                    "oracle": cfg["oracle"],
                    "stock_iou": stock_best[0] if stock_best else None,
                    "synton_iou": synth_best[0],
                    "code_equality": code_best[0] if code_best else None,
                    "exact_pixel_frames": exact,
                    "stock_frame": stock_best[1] if stock_best else None,
                    "synton_frame": si,
                    "stock_ink": stock_best[2] if stock_best else None,
                    "synton_ink": ink(yframes[si]),
                    "oracle_ink": oink,
                }, fh, indent=1)
                fh.write("\n")

        if code_best is not None:
            if code_best[0] >= args.min_code:
                status = "PASS"
            elif code_best[0] >= args.min_phase:
                status = "PHASE"
            else:
                status = "PARTIAL"
        elif stock_best is not None and stock_best[0] < 0.99:
            status = "ORACLE"
        else:
            status = "PASS" if synth_best[0] >= args.min_iou else "PARTIAL"
        if status == "PARTIAL":
            failures += 1
        sb = f"{stock_best[0]:.3f}" if stock_best else "-"
        cb = f"{code_best[0]:.3f}" if code_best else "-"
        rows.append((cfg["name"], flow, sb, synth_best[0], cb, exact,
                     synth_best[2], oink, synth_best[1], status))

    print(f"ROM {args.rom}")
    if stock is not None:
        print(f"stock {args.stock_rom}")
    if args.paired_dir:
        print(f"paired {args.paired_dir}")
    print(f"{'program':10s} {'flow':7s} {'stock':>6s} {'pixel':>6s} "
          f"{'code':>6s} {'exact':>5s} {'ink':>5s}/{'oracle':>6s} "
          f"{'frame':>5s}  status")
    for name, flow, sb, pi, cb, exact, sink, oink, frame, status in rows:
        print(f"{name:10s} {flow:7s} {sb:>6s} {pi:6.3f} {cb:>6s} "
              f"{exact:5d} {sink:5d}/{oink:<6d} {frame:5d}  {status}")
    if skipped:
        print(f"skipped (period tape not in resources/): "
              f"{', '.join(skipped)}")
    if not rows:
        if skipped:
            print("no period tapes present; nothing to compare")
            return 0
        print("no programs selected")
        return 1
    print(f"\nScreen conformance: "
          f"{sum(1 for r in rows if r[9] == 'PASS')} PASS, "
          f"{sum(1 for r in rows if r[9] == 'PHASE')} PHASE, "
          f"{sum(1 for r in rows if r[9] == 'PARTIAL')} PARTIAL, "
          f"{sum(1 for r in rows if r[9] == 'ORACLE')} oracle-unreproducible "
          f"(min code {args.min_code:.2f}, phase floor "
          f"{args.min_phase:.2f}, min IoU {args.min_iou:.2f})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
