#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the in-house game tapes through a stock Ace ROM.

For each game: compile its instruction card (games/cards/<name>.fth) on a
fresh 16K machine and SAVE CARD; compile the game (games/<name>.fth) on
another fresh 16K machine and SAVE <NAME>; write both files, card first,
to build/games/<name>.tap and .tzx.  Each dictionary is compiled by the
ROM's own interpreter from a clean start, so both load at the stock
dictionary origin, just as a card and game saved on a real Ace would.

The stock ROM (md5 db6efdfd82cebdfbb493d85b1a5efc3c) is resources/ROM/ace.rom,
kept for historical accuracy (resources/NOTICE.md).  The tapes are our own code.

Usage: python3 games/build_games.py resources/ROM/ace.rom [name ...]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, HERE)

from ace_drive import Ace, load_rom          # noqa: E402
from ace import tape                         # noqa: E402
import devrun                                # noqa: E402

GAMES = ["spring", "coils", "trails", "swerve", "depths", "crossing",
         "flatten", "chimps",
         # the catalogue genres, action then thinking
         "skyraid", "tumble", "masonry", "larder", "creeper", "gorge",
         "scaffold", "rubble", "rover", "tailgate", "orchard", "sideshow",
         "barrage", "scrapyard", "touchdown",
         "lighthouse", "flipside", "pontoon", "lockpick", "sapper",
         "stackup", "catacomb"]
OUT_DIR = os.path.join(ROOT, "build", "games")
RAM_KB = 16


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


def compile_and_save(rom, source, name):
    """Fresh machine -> compile source -> SAVE name -> (header, data)."""
    ace = Ace(rom, ram_pack_kb=RAM_KB)
    start = ace.here
    devrun.compile_into(ace, source)
    size = ace.here - start
    events = []
    ace.m.bus.audio_sink = lambda bus, port: events.append(
        (ace.m.total_tstates, bus.tape_level))
    ace.inject("SAVE " + name)
    ace.m.run(400)
    files = tape.split_blocks(tape.decode_blocks(
        tape.events_to_pulses(events)))
    if len(files) != 1:
        raise SystemExit(f"{name}: SAVE gave {len(files)} files")
    header, data = files[0]
    saved = header[1:11].decode("ascii").strip()
    if saved != name or header[0] != 0:
        raise SystemExit(f"{name}: unexpected header {header!r}")
    return (header, data), size


def build(rom, key):
    card, card_size = compile_and_save(
        rom, os.path.join(HERE, "cards", key + ".fth"), "CARD")
    game, game_size = compile_and_save(
        rom, os.path.join(HERE, key + ".fth"), key.upper())
    tap = tap_bytes([card, game])
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, key + ".tap"), "wb") as fh:
        fh.write(tap)
    with open(os.path.join(OUT_DIR, key + ".tzx"), "wb") as fh:
        fh.write(tape.tap_to_tzx(tap))
    print(f"{key:9s} card {card_size:4d} B  game {game_size:4d} B  "
          f"-> build/games/{key}.tap ({len(tap)} B) + .tzx")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    rom = load_rom(sys.argv[1])
    for key in sys.argv[2:] or GAMES:
        build(rom, key)
    return 0


if __name__ == "__main__":
    sys.exit(main())
