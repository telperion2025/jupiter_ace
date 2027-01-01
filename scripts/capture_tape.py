# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Capture a preserved Ace game tape: instruction card + the game running.

Authentic sequence [C, from the programs' own instructions]: LOAD <instr>
(word B shows the title/keys card), FORGET A, LOAD <game>, entry word P,
answer any "Speed? (n-n)" prompt with 3, let it play (never press SPACE -
that is BREAK and aborts with Error 3).
"""
import os, sys
"""Usage: python3 scripts/capture_tape.py <rom.bin> <game.tap> <INSTR> <GAME> <prefix>"""
sys.argv = ["cap"] + sys.argv[1:]  # run_game_shots.py consumes argv[1] as the ROM path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # repo root
from run_game_shots import type_line, press, svg_shot, ROM
from ace.machine import AceMachine
from ace import tape as T

def screen_text(m):
    out = []
    for r in range(24):
        row = "".join(chr(m.bus.read(0x2400+r*32+c)&0x7f) for c in range(32))
        out.append(row)
    return "\n".join(out)

tap_path, instr, game, prefix = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
tap = open(tap_path, "rb").read()
pulses = T.tap_to_pulses(tap)
m = AceMachine(ROM)
m.run(120)

# --- instructions program ---
type_line(m, "LOAD " + instr)
m.bus.set_tape_input(pulses); m.run(1400)
svg_shot(m, prefix + "-instructions-load")
type_line(m, "INS"); m.run(200)
type_line(m, "B"); m.run(200)
svg_shot(m, prefix + "-instructions")

# --- the game (authentic: FORGET A first, freeing the card program) ---
type_line(m, "FORGET A")
type_line(m, "LOAD " + game)
m.bus.set_tape_input(pulses); m.run(1500)
svg_shot(m, prefix + "-game-load")
type_line(m, "P")
m.run(200)
if "eed? (" in screen_text(m):
    type_line(m, "3"); m.run(120)
svg_shot(m, prefix + "-game-start")
# play with the keys the program's own instruction card names
KEYS = {
    "fireone": [],  # self-animating: keys only echo after it ends
    "claustrophobia": ["Z", "X", "K", "M"],
    "roadtoad": ["Z", "X", "K"],
    "shellshock": ["Q"],
    "deathride": ["Z", "X", "K"],
    "drunkdriver": ["Z", "X"],
}
import os
for _ in range(2):
    for key in KEYS.get(prefix, []):
        press(m, key, 20, 30)
    m.run(40)
m.run(100)
svg_shot(m, prefix + "-game-playing")
for _ in range(10):
    for key in KEYS.get(prefix, []):
        press(m, key, 20, 30)
    m.run(40)
m.run(400)
svg_shot(m, prefix + "-game-over")
print("done", prefix)
