#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Acceptance run for the in-house game tapes on any 8 KB Ace ROM.

For each tape in build/games/: cold boot a 16K Ace, LOAD CARD from the
tape through the emulated EAR line, run CARD and check its text, FORGET
CARD, LOAD the game, RUN it, answer the speed prompt (CHIMPS: the
players prompt, then one throw) and play a short key script.  The checks are ROM-independent (fixed frame budgets, no stock
idle-loop address), so the same run gates the stock ROM and SYNTON:

  - CARD prints the title and the TO PLAY lines,
  - the game's status line appears and the speed prompt is answered,
  - the play area shows the game's own glyphs (custom codes 1-8),
  - no ROM error and no reset back to the boot state.

Usage:
    python3 games/play_games.py [ROM] [--only NAME,...] [--shard K/N]
            [--svg-dir DIR]

--shard K/N runs every Nth game starting at the Kth (1-based), so CI can
split the games over N parallel jobs.
"""
import argparse
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace_drive import Ace                    # noqa: E402
from ace import tape                         # noqa: E402

BUF = 0x26E0
SCRPOS = 0x3C1C
BOOT_SPARE = 0x3C5D
STOCK_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"
DEFAULT_ROM = os.path.join(ROOT, "build", "synthetic.rom")
TAPES = os.path.join(ROOT, "build", "games")

# name, status-line text, glyph codes that must be on screen, keys, and
# the rows that must change with no key pressed.  Only the game's own
# motion changes them; for SWERVE, DEPTHS and CROSSING that motion is
# their DEFINER CODE machine-code words (column 31, where new objects
# spawn, is ignored).
GAMES = [
    dict(name="SPRING", status="SCORE", glyphs={1, 3}, speed=None,
         keys=("K", "", "K", "", "K"), motion=(12, 16)),
    dict(name="COILS", status="BEST", glyphs={1, 2, 3}, speed="SPEED",
         keys=("K", "Z", "M", "X"), motion=(3, 20)),
    dict(name="TRAILS", status="ACE", glyphs={1, 2, 3}, speed="SPEED",
         keys=("K", "X", "M", "Z"), motion=(3, 20)),
    dict(name="SWERVE", status="MILES", glyphs={1, 2, 3}, speed="SPEED",
         keys=("Z", "X", "X", "Z"), motion=(3, 17)),
    dict(name="DEPTHS", status="SUBS", glyphs={1, 7, 8}, speed="SPEED",
         keys=("P", "Q", "P", "A"), motion=(4, 20)),
    dict(name="CROSSING", status="DUCKS", glyphs={1, 2, 3, 4, 7},
         speed="SPEED", keys=("Z", "X", "K", "M"), motion=(3, 13)),
    dict(name="FLATTEN", status="CITY", glyphs={1, 2, 3, 6}, speed="SPEED",
         keys=("K", "", "K", ""), motion=(2, 20)),
    # CHIMPS waits for typed numbers: one player against the Ace, then a
    # throw at angle 45, power 60.  The banana's flight is the motion.
    dict(name="CHIMPS", status="CHIMP 2", glyphs={1, 2, 3, 4, 9, 10},
         speed="PLAYERS", answer="1",
         throw=("4", "5", "ENTER", "6", "0", "ENTER"),
         keys=("", "", ""), motion=(2, 21)),
    # The catalogue genres.  settle = extra frames after RUN (and the
    # speed key) for games that draw a maze or board first; gap = frames
    # between keys for turn-based games that redraw after each one.
    # Turn-based games have motion=None: the keys must change the screen.
    dict(name="SKYRAID", status="SHIPS", glyphs={1, 2, 3, 4}, speed="SPEED",
         keys=("P", "Z", "P", "X"), motion=(2, 10)),
    dict(name="TUMBLE", status="SHIPS", glyphs={1, 8}, speed="SPEED",
         keys=("X", "K", "P", "Z"), motion=(1, 22)),
    dict(name="MASONRY", status="BALLS", glyphs={1, 2, 3, 4, 5},
         speed="SPEED", keys=("Z", "X", "Z", "X"), motion=(3, 20)),
    dict(name="LARDER", status="MICE", glyphs={1, 2, 3, 4, 5},
         speed="SPEED", keys=("Z", "K", "X", "M"), motion=(1, 21),
         settle=120),
    dict(name="CREEPER", status="LIVES", glyphs={1, 3, 5, 7}, speed="SPEED",
         keys=("P", "Z", "P", "X"), motion=(2, 17)),
    dict(name="GORGE", status="FUEL", glyphs={1, 3}, speed="SPEED",
         keys=("K", "P", "M", "L"), motion=(2, 21), settle=60),
    dict(name="SCAFFOLD", status="BONUS", glyphs={1, 2, 4, 5, 6},
         speed="SPEED", keys=("X", "X", "P", "X"), motion=(0, 20)),
    dict(name="RUBBLE", status="LIVES", glyphs={4, 5}, speed="SPEED",
         keys=("Z", "X", "Z", "X"), motion=(1, 20)),
    dict(name="ROVER", status="ROVERS", glyphs={1, 3, 5}, speed="SPEED",
         keys=("K", "P", "K", "P"), motion=(17, 21), settle=60),
    dict(name="TAILGATE", status="SPEED", glyphs={1, 3, 5}, speed="SPEED",
         keys=("K", "Z", "X", "M"), motion=(1, 21)),
    dict(name="ORCHARD", status="APPLES", glyphs={1, 4, 5, 6},
         speed="SPEED", keys=("Z", "X", "Z", "X"), motion=(3, 20)),
    dict(name="SIDESHOW", status="CORKS", glyphs={1, 4, 6, 7},
         speed="SPEED", keys=("P", "X", "P", "Z"), motion=(5, 13)),
    dict(name="BARRAGE", status="BARRAGE", glyphs={1, 9},
         speed="SPEED", keys=("X", "P", "K", "P"), motion=(1, 21)),
    dict(name="SCRAPYARD", status="ROBOTS", glyphs={1, 3, 4},
         speed=None, keys=("S", "Q", "D", "S"), motion=None),
    dict(name="TOUCHDOWN", status="FUEL", glyphs={1, 3}, speed="SPEED",
         keys=("K", "Z", "K", "X"), motion=(1, 21), settle=40),
    dict(name="LIGHTHOUSE", status="MOVES", glyphs=set(), speed=None,
         keys=("T", "N", "A", "W"), motion=None),
    dict(name="FLIPSIDE", status="FLIPSIDE", glyphs={1, 2, 3},
         speed=None, keys=("D", "3"), motion=None, settle=300,
         after=600),
    dict(name="PONTOON", status="CASH", glyphs={5}, speed=None,
         keys=("2",), motion=None, settle=40),
    dict(name="LOCKPICK", status="SAFES", glyphs={1, 2}, speed=None,
         keys=("1", "2", "3", "4", "5", "6", "5", "4"), motion=None,
         anyglyph=True),
    dict(name="SAPPER", status="SAFE", glyphs={1}, speed=None,
         keys=("X", "P", "F"), motion=None, settle=400, after=1500),
    dict(name="STACKUP", status="ROWS", glyphs={1, 3}, speed="SPEED",
         keys=("Z", "K", "X", "M"), motion=(1, 20)),
    dict(name="CATACOMB", status="FACING", glyphs={3}, speed=None,
         keys=("Z", "K", "X", "K"), motion=None, settle=700, gap=200),
]


def text(ace):
    return "".join(chr(b & 0x7F) if 32 <= (b & 0x7F) < 127 else " "
                   for b in ace.screen())


def codes(ace):
    return {b & 0x7F for b in ace.screen() if 0 < (b & 0x7F) < 32}


def region(ace, rows):
    """Screen codes in rows[0]..rows[1], columns 0-30."""
    s = ace.screen()
    return bytes(s[r * 32 + c] for r in range(rows[0], rows[1] + 1)
                 for c in range(31))


def moves(ace, rows, frames, step=5):
    """True if `rows` change at any 5-frame sample over `frames` frames.

    Games seed their RNG from FRAMES, so what is on screen at one fixed
    frame follows the emulated frame length (64896 T on the real Ace).
    Sampling the whole window catches motion that comes in bursts (shells,
    a banana after the Ace's turn) instead of comparing two snapshots that
    can both land in a quiet spell.
    The whole window always runs, so the rest of the script sees the same
    timeline whether or not the motion came early.
    """
    before = region(ace, rows)
    moved = False
    for _ in range(frames // step):
        ace.m.run(step)
        moved = moved or region(ace, rows) != before
    return moved


def inject_line(ace, line, settle=40):
    """Type a line and press ENTER.  The stock editor keeps its line
    after a leading zero and three pointer sysvars; SYNTON keeps one."""
    if getattr(ace, "stock", False):
        ace.feed(line, settle=settle)
        return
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
    if key:
        ace.m.bus.key_down(key)
        ace.m.run(frames)
        ace.m.bus.key_up(key)
    ace.m.run(up)


def load(ace, name, pulses, frames=1800):
    inject_line(ace, "LOAD " + name, settle=2)
    ace.m.bus.set_tape_input(pulses)
    ace.m.run(frames)
    return ace.err == 0xFF


def run_game(rom, cfg, svg_dir=""):
    name = cfg["name"]
    path = os.path.join(TAPES, name.lower() + ".tap")
    if not os.path.exists(path):
        return "SKIP", "tape missing"
    pulses = tape.tap_to_pulses(open(path, "rb").read())
    ace = Ace(rom, ram_pack_kb=16)
    ace.stock = hashlib.md5(rom).hexdigest() == STOCK_MD5
    notes = []

    if not load(ace, "CARD", pulses):
        return "FAIL", f"LOAD CARD: error {ace.err}"
    inject_line(ace, "CARD", settle=60)
    card = text(ace)
    if name not in card or "FORGET CARD" not in card:
        return "FAIL", "card text missing"
    if svg_dir:
        ace.svg(os.path.join(svg_dir, name.lower() + "-card.svg"))
    inject_line(ace, "FORGET CARD")
    if ace.err != 0xFF:
        return "FAIL", f"FORGET CARD: error {ace.err}"

    if not load(ace, name, pulses, frames=3200):
        return "FAIL", f"LOAD {name}: error {ace.err}"
    inject_line(ace, "RUN", settle=30)
    if cfg["speed"]:
        if cfg["speed"] not in text(ace):
            return "FAIL", f"no {cfg['speed']} prompt"
        press(ace, cfg.get("answer", "5"), frames=8, up=10)
    if cfg.get("throw"):
        ace.m.run(40)
        for key in cfg["throw"]:
            press(ace, key, frames=4, up=8)
        ace.m.run(10)
        moved = moves(ace, cfg["motion"], 100)
    elif cfg["motion"]:
        # Motion with no key pressed, early (before the first crash).
        ace.m.run(cfg.get("settle", 0) + 60)
        moved = moves(ace, cfg["motion"], 60)
    else:
        ace.m.run(cfg.get("settle", 0) + 120)
    still = bytes(ace.screen())
    if cfg["motion"] and not moved:
        return "FAIL", f"rows {cfg['motion']} did not move"
    if svg_dir:
        ace.svg(os.path.join(svg_dir, name.lower() + "-start.svg"))
    # The status line is checked over the whole key script: on the stock
    # ROM a game can still be drawing its first screen at this point.
    shown = text(ace)
    seen = codes(ace)
    for key in cfg["keys"]:
        press(ace, key, up=cfg.get("gap", 20))
        seen |= codes(ace)
        shown += text(ace)
    ace.m.run(cfg.get("after", 100))
    seen |= codes(ace)
    shown += text(ace)
    if cfg["motion"] is None and bytes(ace.screen()) == still:
        return "FAIL", "keys did not change the screen"
    if cfg["status"] not in shown:
        return "FAIL", f"status line {cfg['status']!r} missing"
    if svg_dir:
        ace.svg(os.path.join(svg_dir, name.lower() + "-play.svg"))
    missing = cfg["glyphs"] - seen
    if cfg.get("anyglyph") and cfg["glyphs"] & seen:
        missing = set()
    if missing:
        return "FAIL", f"glyphs {sorted(missing)} never drawn"
    if ace.err != 0xFF:
        return "FAIL", f"ROM error {ace.err}"
    if ace.spare == BOOT_SPARE:
        return "FAIL", "machine reset to boot"
    return "PASS", f"glyphs {sorted(seen)}" + ("; " + "; ".join(notes)
                                               if notes else "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rom", nargs="?", default=DEFAULT_ROM)
    ap.add_argument("--only", default="")
    ap.add_argument("--shard", default="",
                    help="K/N: run games K, K+N, K+2N, ... (1-based)")
    ap.add_argument("--svg-dir", default="")
    a = ap.parse_args(argv)
    shard = None
    if a.shard:
        k, n = (int(x) for x in a.shard.split("/"))
        if not 1 <= k <= n:
            ap.error("--shard needs 1 <= K <= N")
        shard = (k - 1, n)
    rom = open(a.rom, "rb").read()
    if len(rom) != 8192:
        print(f"error: {a.rom} is not 8192 bytes", file=sys.stderr)
        return 1
    if a.svg_dir:
        os.makedirs(a.svg_dir, exist_ok=True)
    only = {x.upper() for x in a.only.split(",") if x}
    print(f"ROM {a.rom}")
    counts = {}
    for i, cfg in enumerate(GAMES):
        if only and cfg["name"] not in only:
            continue
        if shard and i % shard[1] != shard[0]:
            continue
        status, detail = run_game(rom, cfg, a.svg_dir)
        counts[status] = counts.get(status, 0) + 1
        print(f"{cfg['name']:9s} {status:5s} {detail}")
    print("games: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    return 0 if not counts.get("FAIL") else 1


if __name__ == "__main__":
    sys.exit(main())
