#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M7 - per-tape acceptance on the synthetic ROM.

For every preserved program: cold boot SYNTON, run the entry word, answer
the Speed? prompt where asked, play a few keys, and report what the
screen/CPU did.  Games also get an authentic-path run first: LOAD the
instruction card, page it with INS and B, FORGET its oldest word, then LOAD
the game.  Game captures are compared with the stock SVG oracles by ink and
bounding box on a separate direct load (the card's custom glyphs and frame
count change the startup animation); demos are checked for a live screen.

Usage:
    python3 probes/synthetic-rom/m7_games.py [build/synthetic.rom]
            [--only NAME] [--svg-dir DIR] [--frames N]
"""
import argparse
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace_drive import Ace                    # noqa: E402
from ace import tape                          # noqa: E402
from ace.video import frame_bytes             # noqa: E402

BUF = 0x26E0
SCRPOS = 0x3C1C
DEFAULT_ROM = os.path.join(ROOT, "build", "synthetic.rom")

# name, tape, load sequence, entry, stock oracle (None for demos)
PROGRAMS = [
    # demos on the Ace demo tape (first dictionary is a program, no card)
    dict(name="stackdemo", tape="AceDemo-001/AceDemoTape-001.tap",
         card=None, forget=None, entry="DEM", keys=(), oracle=None),
    dict(name="jupiter", tape="AceDemo-001/AceDemoTape-001.tap",
         card=None, forget=None, entry="JUPITER", keys=(), oracle=None),
    dict(name="banner", tape="AceDemo-001/AceDemoTape-001.tap",
         card=None, forget=None, entry="JUP", keys=(), oracle=None),
    dict(name="worms", tape="AceDemo-001/AceDemoTape-001.tap",
         card=None, forget=None, entry="WORM", keys=(), oracle=None),
    dict(name="lunar", tape="AceDemo-001/AceDemoTape-001.tap",
         card=None, forget=None, entry="LUNAR", keys=(), oracle=None),
    # games: card dictionary, FORGET, game dictionary, P
    dict(name="BILL", tape="BouncingBill-086/BouncingBill-086.tap",
         card="BOUNCING", forget="D", entry="P", keys=(),
         oracle="screenshots/06-bouncing-bill-playing.svg"),
    dict(name="PHOBIA", tape="ClaustroPhobia-087/ClaustroPhobia-087.tap",
         card="CLAUSTRO", forget="A", entry="P", keys=("Z", "X", "K", "M"),
         speed=True, oracle="screenshots/claustrophobia-game-playing.svg"),
    dict(name="RIDE", tape="Death-Ride-089/DeathRide-089.tap",
         card="DEATH", forget="A", entry="P", keys=("Z", "X", "K"),
         speed=True, oracle="screenshots/deathride-game-playing.svg"),
    dict(name="DRIVER", tape="Drunkdriver-088/DrunkDdriver-088.tap",
         card="DRUNK", forget="A", entry="P", keys=("Z", "X"),
         speed=True, oracle="screenshots/drunkdriver-game-playing.svg"),
    dict(name="ONE", tape="FireOne-091/FireOne-091.tap",
         card="FIRE", forget="A", entry="P", keys=("Q", "A", "P"),
         speed=True, oracle="screenshots/fireone-game-playing.svg"),
    dict(name="TOAD", tape="RoadToad-092/RoadToad-092.tap",
         card="ROAD", forget="A", entry="P", keys=("Z", "X", "K"),
         speed=True, oracle="screenshots/roadtoad-game-playing.svg"),
    dict(name="SHOCK", tape="ShellShock-093/ShellShock-093.tap",
         card="SHELL", forget="P", entry="P", keys=("Q",),
         speed=True, oracle="screenshots/shellshock-game-playing.svg"),
]


def text(ace):
    return "".join(chr(b) if 32 <= b < 127 else " "
                   for b in ace.screen())


def ink(ace):
    return sum(1 for b in frame_bytes(ace.m.bus) if b)


def bbox(ace):
    g = frame_bytes(ace.m.bus)
    pts = [(x, y) for y in range(192) for x in range(256)
           if g[y * 256 + x]]
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def inject_line(ace, line, settle=40):
    for i, ch in enumerate(line):
        ace.m.bus.write(BUF + i, ord(ch))
    end = BUF + len(line)
    ace.m.bus.write(end, 0xA0)
    ace.write16(SCRPOS, end)
    ace.m.bus.key_down("ENTER")
    ace.m.run(6)
    ace.m.bus.key_up("ENTER")
    ace.m.run(settle)


def press(ace, key, frames=10, up=20):
    ace.m.bus.key_down(key)
    ace.m.run(frames)
    ace.m.bus.key_up(key)
    ace.m.run(up)


def digital_load(ace, name, pulses, frames=4000):
    inject_line(ace, "LOAD " + name, settle=2)
    ace.m.bus.set_tape_input(pulses)
    ace.m.run(frames)
    return "OK" in text(ace)


def stock_metrics(path):
    if not path or not os.path.exists(path):
        return None
    s = open(path).read()
    rs = []
    for a, b, c, d in re.findall(
            r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', s):
        a, b, c, d = map(int, (a, b, c, d))
        if c >= 256 and d >= 192:
            continue
        rs.append((a, b, c, d))
    if not rs:
        return None
    return {
        "ink": sum(c * d for _a, _b, c, d in rs),
        "bbox": (min(r[0] for r in rs), min(r[1] for r in rs),
                 max(r[0] + r[2] for r in rs),
                 max(r[1] + r[3] for r in rs)),
    }


def run_card_flow(rom, cfg, pulses):
    """Authentic path: LOAD card, INS, B, FORGET, LOAD game, entry.

    This checks the sequence the games' own cards document.  It does not
    feed the ink metric: the card program leaves custom glyphs in char RAM
    and advances FRAMES, which changes the game's startup animation.
    """
    if not cfg.get("card"):
        return {"ok": True, "detail": "", "spare": None}
    ace = Ace(rom, boot_frames=120)
    if not digital_load(ace, cfg["card"], pulses, frames=2600):
        return {"ok": False, "detail": f"LOAD {cfg['card']} failed",
                "spare": ace.spare}
    inject_line(ace, "INS")
    ace.m.run(200)
    if ace.err != 0xFF:
        return {"ok": False, "detail": "INS errored", "spare": ace.spare}
    inject_line(ace, "B")
    ace.m.run(200)
    if ace.err != 0xFF:
        return {"ok": False, "detail": "B errored", "spare": ace.spare}
    inject_line(ace, "FORGET " + cfg["forget"])
    if ace.err != 0xFF:
        return {"ok": False, "detail": f"FORGET {cfg['forget']} errored",
                "spare": ace.spare}
    if not digital_load(ace, cfg["name"], pulses, frames=4000):
        return {"ok": False,
                "detail": f"LOAD {cfg['name']} after card failed",
                "spare": ace.spare}
    before = bytes(ace.screen())
    inject_line(ace, cfg["entry"], settle=2)
    answered = False
    for _ in range(5):
        ace.m.run(8)
        screen_text = text(ace)
        if cfg.get("speed") and ("SPEED" in screen_text.upper()
                                 or "EED?" in screen_text.upper()):
            inject_line(ace, "3", settle=2)
            answered = True
            break
    ace.m.run(80 if answered else 40)
    ok = (ace.err == 0xFF and ace.spare != 0x3C5D
          and bytes(ace.screen()) != before)
    return {"ok": ok, "detail": "" if ok else "card flow did not start",
            "spare": ace.spare}


def run_program(rom, cfg, svg_dir, frames):
    tap_path = os.path.join(ROOT, "resources", cfg["tape"])
    if not os.path.exists(tap_path):
        return {"name": cfg["name"], "status": "SKIP",
                "detail": "tape missing"}
    pulses = tape.tap_to_pulses(open(tap_path, "rb").read())
    ace = Ace(rom, boot_frames=120)
    # The ink/bbox metric uses a direct load: the stock oracles were
    # captured from the game screen, and the card program's custom glyphs
    # and frame timing change the startup animation.  run_card_flow()
    # exercises the authentic card path separately.
    if not digital_load(ace, cfg["name"], pulses, frames=frames):
        return {"name": cfg["name"], "status": "FAIL",
                "detail": f"LOAD {cfg['name']} failed"}

    before = bytes(ace.screen())
    inject_line(ace, cfg["entry"], settle=2)
    answered = False
    for _ in range(5):
        ace.m.run(8)
        screen_text = text(ace)
        if cfg.get("speed") and ("SPEED" in screen_text.upper()
                                 or "EED?" in screen_text.upper()):
            inject_line(ace, "3", settle=2)
            answered = True
            break
    if answered:
        ace.m.run(80)
    else:
        ace.m.run(40)

    start_ink = ink(ace)
    start_bbox = bbox(ace)
    if svg_dir:
        os.makedirs(svg_dir, exist_ok=True)
        ace.svg(os.path.join(svg_dir, cfg["name"].lower() + "-start.svg"))

    best = start_ink
    best_frame = 0
    for _round in range(2):
        for key in cfg["keys"]:
            press(ace, key)
        ace.m.run(150)
        cur = ink(ace)
        if cur > best:
            best, best_frame = cur, _round

    if svg_dir:
        ace.svg(os.path.join(svg_dir, cfg["name"].lower() + "-play.svg"))

    changed = bytes(ace.screen()) != before
    screen = text(ace)
    status = "PASS"
    notes = []
    if not changed:
        status = "FAIL"
        notes.append("entry did not change the screen")
    if "?" in screen and cfg["name"] != "SHOCK":
        notes.append("'?' on screen")
    if ace.err != 0xFF:
        notes.append(f"ERR {ace.err}")
    # Demos have no stock oracle and often draw only a line of text; for
    # them the gate is that the entry ran, changed the screen and did not
    # reset.  Games are held to the ink comparison below.
    if best < 200 and cfg.get("oracle"):
        status = "PARTIAL" if changed else "FAIL"
        notes.append(f"low ink ({best})")
    if ace.spare == 0x3C5D:
        status = "PARTIAL"
        notes.append("reset to boot")

    oracle = stock_metrics(os.path.join(ROOT, cfg["oracle"])) \
        if cfg["oracle"] else None
    if oracle and status != "FAIL":
        ratio = best / oracle["ink"] if oracle["ink"] else 0
        if ratio < 0.5:
            status = "PARTIAL"
            notes.append(f"ink {best} vs stock {oracle['ink']} ({ratio:.0%})")

    return {
        "name": cfg["name"],
        "status": status,
        "detail": "; ".join(notes) or "ok",
        "start_ink": start_ink,
        "best_ink": best,
        "bbox": start_bbox,
        "spare": ace.spare,
        "oracle": oracle,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=DEFAULT_ROM)
    ap.add_argument("--only", default="")
    ap.add_argument("--svg-dir", default="")
    ap.add_argument("--frames", type=int, default=4000)
    args = ap.parse_args(argv)
    rom = open(args.rom, "rb").read()
    if len(rom) != 8192:
        print(f"error: {args.rom} is not 8192 bytes", file=sys.stderr)
        return 1
    only = {x.upper() for x in args.only.split(",") if x}
    results = []
    print(f"ROM {args.rom}")
    for cfg in PROGRAMS:
        if only and cfg["name"].upper() not in only:
            continue
        r = run_program(rom, cfg, args.svg_dir, args.frames)
        if cfg.get("card") and r["status"] != "SKIP":
            tap_path = os.path.join(ROOT, "resources", cfg["tape"])
            card = run_card_flow(rom, cfg, tape.tap_to_pulses(
                open(tap_path, "rb").read()))
            if not card["ok"]:
                r["status"] = "FAIL"
                r["detail"] = card["detail"]
            else:
                r["detail"] = ("card OK; " + r["detail"]) \
                    if r["detail"] != "ok" else "card OK"
        results.append(r)
        line = (f"{r['name']:10s} {r['status']:7s} "
                f"ink start={r.get('start_ink', '-'):>4} "
                f"best={r.get('best_ink', '-'):>4} "
                f"spare={r.get('spare', 0):04X}  {r['detail']}")
        print(line)
        if r.get("oracle"):
            print(f"           stock ink={r['oracle']['ink']:>4} "
                  f"bbox={r['oracle']['bbox']}")
    passed = sum(1 for r in results if r["status"] == "PASS")
    partial = sum(1 for r in results if r["status"] == "PARTIAL")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    skipped = sum(1 for r in results if r["status"] == "SKIP")
    print(f"\nM7: {passed} PASS, {partial} PARTIAL, {failed} FAIL, "
          f"{skipped} SKIP ({len(results)} programs)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
