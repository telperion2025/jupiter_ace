# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""The program library: every bundled tape, ready to run (no tkinter).

``scan(folder)`` finds the tapes in a ``build/`` folder (the repository's
or the one inside the Mac app) and returns one ``Program`` per program
on them, with what it is, which keys it uses, the RAM pack it needs and
the words to type.  ``launch_script`` turns a program into a typing
script for ``ace.autotype``: LOAD it (the Ace skips the files before it
on the tape) and start it.

Programs this module doesn't know (a tape you recorded yourself, say)
are still listed, with LOAD only: the word that starts them is yours.
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional

from ace import tape


@dataclass
class Program:
    name: str                 # the dictionary name on tape (LOAD name)
    tape: str                 # path of the .tap
    kind: str = "Other"       # Games, Demos, Tools, Other
    blurb: str = ""
    keys: str = ""
    ram_kb: int = 0           # smallest RAM pack it runs with
    run: Optional[str] = None  # word that starts it; None = LOAD only
    size: int = 0             # bytes on tape
    skip: List[str] = field(default_factory=list)  # files before it

    @property
    def title(self) -> str:
        return self.name.title()


# What the repository's READMEs say about each program.
# name: (kind, ram_kb, run word, description, keys)
KNOWN = {
    # demos/README.md - all run on a 3K Ace
    "BASES": ("Demos", 0, "BASES",
              "0-15 in decimal, hex and binary, then a counter in all three.",
              "any key stops"),
    "SPIRO": ("Demos", 0, "SPIRO",
              "Rolling-circle figures drawn with PLOT.", "any key stops"),
    "QUILT": ("Demos", 0, "QUILT",
              "A shimmering patchwork made by rewriting character RAM.",
              "any key stops"),
    "RAIN": ("Demos", 0, "RAIN",
             "Raindrops falling into a pond, with splashes and a tally.",
             "any key stops"),
    "CHIMES": ("Demos", 0, "CHIMES",
               "Eight tubular chimes: a tune, then you play them.",
               "1-8 play, Q stops"),
    # games/README.md - all need the 16K pack; RUN starts each
    "SPRING": ("Games", 16, "RUN", "Side-on jumper: hop the posts.",
               "any key jumps"),
    "COILS": ("Games", 16, "RUN", "Snake in a walled room.",
              "Z/X left/right, K/M up/down; 1-9 picks the speed"),
    "TRAILS": ("Games", 16, "RUN", "Light-trail duel against the Ace.",
               "Z/X left/right, K/M up/down; 1-9 picks the speed"),
    "SWERVE": ("Games", 16, "RUN", "A twisting, narrowing night road.",
               "Z left, X right; 1-9 picks the speed"),
    "DEPTHS": ("Games", 16, "RUN", "Submarine in a drifting minefield.",
               "Q/A up/down, P fire; 1-9 picks the speed"),
    "CROSSING": ("Games", 16, "RUN", "Road-and-river crossing into nests.",
                 "Z/X left/right, K forward, M back; 1-9 picks the speed"),
    "FLATTEN": ("Games", 16, "RUN", "City bomber that has to land.",
                "any key drops a bomb; 1-9 picks the speed"),
    "CHIMPS": ("Games", 16, "RUN",
               "Rooftop banana duel, against a friend or the Ace.",
               "1 or 2 players; 0-9 and ENTER for angle and power"),
    "SKYRAID": ("Games", 16, "RUN", "Fixed shooter: marching raiders.",
                "Z/X left/right, P fire; 1-9 picks the speed"),
    "TUMBLE": ("Games", 16, "RUN", "Rock field with a turning ship.",
               "Z/X turn, K thrust, P fire; 1-9 picks the speed"),
    "MASONRY": ("Games", 16, "RUN", "Bat and ball against a brick wall.",
                "Z/X bat left/right; 1-9 picks the speed"),
    "LARDER": ("Games", 16, "RUN", "Maze chase: mouse, crumbs and cats.",
               "Z/X left/right, K/M up/down; 1-9 picks the speed"),
    "CREEPER": ("Games", 16, "RUN", "Segmented creeper in a pebble field.",
                "Z/X left/right, K/M up/down, P fire; 1-9 picks the speed"),
    "GORGE": ("Games", 16, "RUN", "Scrolling cave flight with fuel.",
              "K/M up/down, P fire, L bomb; 1-9 picks the speed"),
    "SCAFFOLD": ("Games", 16, "RUN", "Ladders and girders, rolling drums.",
                 "Z/X left/right, K/M ladders, P jump; 1-9 picks the speed"),
    "RUBBLE": ("Games", 16, "RUN", "Dodge falling boulders, grab gems.",
               "Z/X left/right; 1-9 picks the speed"),
    "ROVER": ("Games", 16, "RUN", "Side-on buggy over craters.",
              "K jump, P fire; 1-9 picks the speed"),
    "TAILGATE": ("Games", 16, "RUN", "Overtaking race against the clock.",
                 "Z/X left/right, K faster, M slower; 1-9 picks the speed"),
    "ORCHARD": ("Games", 16, "RUN", "Catch the falling apples.",
                "Z/X left/right; 1-9 picks the speed"),
    "SIDESHOW": ("Games", 16, "RUN", "Fairground shooting gallery.",
                 "Z/X left/right, P fire; 1-9 picks the speed"),
    "BARRAGE": ("Games", 16, "RUN", "Two-tank duel against the Ace.",
                "K/M up/down, Z/X left/right, P fire; 1-9 picks the speed"),
    "SCRAPYARD": ("Games", 16, "RUN", "Turn-based robot chase.",
                  "QWE/ASD/ZXC move (S waits), T teleport"),
    "TOUCHDOWN": ("Games", 16, "RUN", "Lunar lander.",
                  "K main engine, Z/X side jets; 1-9 picks the speed"),
    "LIGHTHOUSE": ("Games", 16, "RUN", "Text adventure in eight rooms.",
                   "N S E W U D move, T take, A apply"),
    "FLIPSIDE": ("Games", 16, "RUN", "Reversi-style board game.",
                 "a letter A-H, then 1-8"),
    "PONTOON": ("Games", 16, "RUN", "Card game against the dealer.",
                "1-9 bet, H hit, S stick, Q quit"),
    "LOCKPICK": ("Games", 16, "RUN", "Code breaker.", "digits 1-6"),
    "SAPPER": ("Games", 16, "RUN", "Minefield logic puzzle.",
               "Z/X/K/M move, P uncover, F flag"),
    "STACKUP": ("Games", 16, "RUN", "Falling-block puzzle.",
                "Z/X left/right, K turn, M drop; 1-9 picks the speed"),
    "CATACOMB": ("Games", 16, "RUN", "First-person 3D maze.",
                 "K forward, M back, Z/X turn, P map"),
    # The big ones
    "FARHAUL": ("Games", 32, "FARHAUL",
                "Open-world space trading: fly, fight, dock and trade.",
                "title: N new commander, L load, Q quit.  Docked: 1-4 "
                "screens, F refuel, S save, L launch.  Flying: K/L roll, "
                "S/X pitch, SPACE/V speed, A laser, M missile"),
    "ROGACE": ("Games", 16, "ROGACE",
               "A Rogue-like dungeon crawl in machine code.",
               "hjkl yubn move and fight; the game lists the rest"),
    "DIAG": ("Tools", 16, "DIAG",
             "Menu-driven diagnostics and demonstrations.",
             "pick from the menu"),
    "FHSPIKE": ("Tools", 16, "FHSPIKE",
                "Farhaul's engine test: wireframe ships.", ""),
}

KIND_ORDER = ("Games", "Demos", "Tools", "Other")


def tape_programs(path: str):
    """[(name, length)] of the dictionaries on a .tap, in tape order."""
    try:
        with open(path, "rb") as fh:
            blocks = tape.tap_blocks(fh.read())
    except (OSError, ValueError):
        return []
    out = []
    for n, (_marker, payload) in enumerate(blocks):
        if n % 2 == 0 and len(payload) >= 25 and payload[0] == 0:
            name = payload[1:11].decode("ascii", "replace").strip()
            out.append((name, int.from_bytes(payload[11:13], "little")))
    return out


def program_for(name: str, path: str, size: int = 0,
                skip=()) -> Program:
    """A Program for ``name`` on ``path``, described if it is known."""
    p = Program(name=name, tape=path, size=size, skip=list(skip))
    info = KNOWN.get(name.upper())
    if info:
        p.kind, p.ram_kb, p.run, p.blurb, p.keys = info
    else:
        # Unknown: a 3K Ace has about 1 KB free for a dictionary.
        p.ram_kb = 0 if size < 900 else (16 if size < 14000 else 32)
    return p


def scan(folder: str) -> List[Program]:
    """Every program on every .tap under ``folder``, sorted for display.

    A game's instruction card (CARD) is not listed on its own: the
    library describes the game itself.
    """
    progs = []
    if not folder or not os.path.isdir(folder):
        return progs
    for d, _sub, files in os.walk(folder):
        for f in sorted(files):
            if not f.lower().endswith(".tap"):
                continue
            path = os.path.join(d, f)
            before = []
            for name, size in tape_programs(path):
                if name.upper() != "CARD":
                    progs.append(program_for(name, path, size, before))
                before.append(name)
    kinds = {k: i for i, k in enumerate(KIND_ORDER)}
    progs.sort(key=lambda p: (kinds.get(p.kind, 9), p.name))
    return progs


def ram_needed(prog: Program, current_kb: int) -> int:
    """The RAM pack to run ``prog``: the current one if it is enough."""
    return current_kb if current_kb >= prog.ram_kb else prog.ram_kb


def launch_script(prog: Program):
    """Typing steps: wait for the prompt, LOAD the program, start it.

    The machine is cold-booted first by the caller, with the tape
    inserted, so the dictionary always has room.
    """
    steps = [("learn",), ("note", f"Loading {prog.name}..."),
             ("type", f"LOAD {prog.name}\r"),
             ("loaded", prog.name), ("ready",), ("check", prog.name)]
    if prog.run:
        steps += [("note", f"{prog.name}: {prog.keys}" if prog.keys
                   else f"Running {prog.name}"),
                  ("type", prog.run + "\r")]
    else:
        steps += [("note", f"{prog.name} is loaded: type the word that "
                   "starts it")]
    return steps
