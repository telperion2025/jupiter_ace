#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Generate games/cards/*.fth, the instruction card for each game.

Each card is a one-word dictionary, CARD, that clears the screen and prints
the instructions.  It is saved on the tape ahead of the game, the way the
period tapes carried a card program: LOAD CARD, CARD, FORGET CARD, then
LOAD the game and RUN it.

Usage: python3 games/make_cards.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "cards")
CHUNK = 24          # ." text per source token (fits a 30-char line)

CARDS = {
    "spring": ("SPRING", [
        "Roll the ball along the track",
        "and hop over the posts that",
        "come in from the right.",
        "Every ten posts the pace",
        "picks up.  Three balls.",
        "", "KEYS: any key jumps"]),
    "coils": ("COILS", [
        "Steer the snake round the room",
        "and eat the numbers.  Each one",
        "adds its value to your score",
        "and your tail, and drops a new",
        "block into the room.",
        "", "KEYS: Z/X left/right",
        "      K/M up/down"]),
    "trails": ("TRAILS", [
        "You and the Ace both leave a",
        "solid trail.  Whoever runs",
        "into a wall or a trail first",
        "loses the round.  First to",
        "five rounds wins.",
        "", "KEYS: Z/X left/right",
        "      K/M up/down"]),
    "swerve": ("SWERVE", [
        "Drive the night road home.",
        "It twists, it narrows every",
        "fifty miles, and there are",
        "rocks on it.  Three cars.",
        "", "KEYS: Z left  X right"]),
    "depths": ("DEPTHS", [
        "Take your sub through a field",
        "of drifting mines.  Torpedo",
        "a mine for 10 points; a fish",
        "costs you 5.  Watch for the",
        "boat's charges.  Three subs.",
        "", "KEYS: Q/A up/down  P fire"]),
    "crossing": ("CROSSING", [
        "Walk the duckling over the",
        "road, then across the river",
        "on the logs, into a nest.",
        "Fill all four nests before",
        "the time runs out.",
        "", "KEYS: Z/X left/right",
        "      K forward  M back"]),
    "flatten": ("FLATTEN", [
        "Your plane is out of fuel and",
        "drops lower on every pass.",
        "Bomb the towers flat so you",
        "can land on the runway.",
        "", "KEYS: any key drops a bomb"]),
    "chimps": ("CHIMPS", [
        "Two chimps on the rooftops",
        "throw bananas at each other.",
        "Type an angle (0-90) and a",
        "power (1-99), each with ENTER.",
        "Mind the wind.  1 player: the",
        "Ace is chimp 2.  First to 3.",
        "", "KEYS: 0-9 and ENTER"]),
    "skyraid": ("SKYRAID", [
        "A block of raiders marches",
        "from side to side, stepping",
        "down at each wall and dropping",
        "bombs.  Shoot them all before",
        "they reach the bunkers.",
        "Three ships.",
        "",
        "KEYS: Z/X left/right  P fire"]),
    "tumble": ("TUMBLE", [
        "Turn and thrust your ship",
        "round a wrap-around field of",
        "tumbling rocks.  Big rocks",
        "split in two when shot, small",
        "ones break up.  Clear the",
        "field.  Three ships.",
        "",
        "KEYS: Z/X turn  K thrust",
        "      P fire"]),
    "masonry": ("MASONRY", [
        "Knock the wall down with the",
        "ball.  Where it meets the bat",
        "sets its angle, and the top",
        "rows score most.  Five balls.",
        "",
        "KEYS: Z/X bat left/right"]),
    "larder": ("LARDER", [
        "You are a mouse in a pantry",
        "maze.  Eat every crumb while",
        "three cats hunt you.  Cheese",
        "makes the cats run, and you",
        "can chase them home for 200.",
        "Three mice.",
        "",
        "KEYS: Z/X left/right",
        "      K/M up/down"]),
    "creeper": ("CREEPER", [
        "A long creeper winds down",
        "through the pebbles towards",
        "your patch.  Each segment you",
        "shoot becomes a pebble and",
        "the creeper splits.",
        "Three lives.",
        "",
        "KEYS: Z/X left/right",
        "      K/M up/down  P fire"]),
    "gorge": ("GORGE", [
        "Fly along a winding gorge.",
        "Shoot or bomb fuel drums to",
        "refuel, radio masts for",
        "points.  Don't touch the rock",
        "or run dry.  Three ships.",
        "",
        "KEYS: K/M up/down  P fire",
        "      L bomb"]),
    "scaffold": ("SCAFFOLD", [
        "Climb the building site to",
        "the flag at the top while",
        "paint drums roll down the",
        "girders at you.  Jump a drum",
        "for 100.  Get up before the",
        "bonus runs out.",
        "",
        "KEYS: Z/X left/right",
        "      K/M ladders  P jump"]),
    "rubble": ("RUBBLE", [
        "A rockslide pours down the",
        "quarry face.  Dodge the",
        "boulders and grab the gems.",
        "The slide gets thicker the",
        "longer you last.  Three lives.",
        "",
        "KEYS: Z/X left/right"]),
    "rover": ("ROVER", [
        "Drive the survey rover over",
        "a pitted plain.  Jump the",
        "craters, and jump or blast",
        "the boulders.  The ground",
        "speeds up as you go.",
        "Three rovers.",
        "",
        "KEYS: K jump  P fire"]),
    "tailgate": ("TAILGATE", [
        "Weave through the slow",
        "motorway traffic and pass as",
        "many cars as you can before",
        "the clock runs out.  Every 20",
        "cars passed earns more time.",
        "",
        "KEYS: Z/X left/right",
        "      K faster  M slower"]),
    "orchard": ("ORCHARD", [
        "Apples drop from the trees.",
        "Catch them in your basket.",
        "Five lost apples or wasp",
        "stings and the day is over.",
        "",
        "KEYS: Z/X left/right"]),
    "sideshow": ("SIDESHOW", [
        "Three rows of tin targets",
        "slide past at the fair:",
        "bottles 10, ducks 20, stars",
        "50.  You have 40 corks; make",
        "them count.",
        "",
        "KEYS: Z/X left/right  P fire"]),
    "barrage": ("BARRAGE", [
        "Your tank against the Ace's",
        "in a yard full of crates.",
        "Shells smash crates.  First",
        "tank to five hits wins.",
        "",
        "KEYS: K/M up/down",
        "      Z/X left/right  P fire"]),
    "scrapyard": ("SCRAPYARD", [
        "Each time you move, every",
        "robot steps towards you.",
        "Make them crash into each",
        "other or into scrap heaps.",
        "T teleports you somewhere",
        "random, which may not be safe.",
        "",
        "KEYS: Q W E / A S D / Z X C",
        "      move (S waits)  T jump"]),
    "touchdown": ("TOUCHDOWN", [
        "Bring the lander down gently",
        "on one of the flat pads.",
        "Too fast, sideways or onto",
        "rock and it's over.  Spare",
        "fuel adds to your score.",
        "Three landers.",
        "",
        "KEYS: K main engine",
        "      Z/X side jets"]),
    "lighthouse": ("LIGHTHOUSE", [
        "A storm is up, the keeper is",
        "away and the lighthouse lamp",
        "is dark.  A ship is due on",
        "the rocks before long.  Get",
        "the lamp lit in time.",
        "",
        "KEYS: N S E W U D move",
        "      T take  A apply"]),
    "flipside": ("FLIPSIDE", [
        "Place a counter so it traps",
        "a line of the Ace's counters",
        "between two of yours; they",
        "flip to your colour.  Most",
        "counters at the end wins.",
        "You play black.",
        "",
        "KEYS: letter A-H then 1-8"]),
    "pontoon": ("PONTOON", [
        "Get closer to 21 than the",
        "Ace's dealer without going",
        "over.  Aces are 1 or 11,",
        "faces 10.  A two-card 21 or",
        "five cards pays double.",
        "",
        "KEYS: 1-9 bet  H hit",
        "      S stick  Q quit"]),
    "lockpick": ("LOCKPICK", [
        "The safe's code is four",
        "digits from 1 to 6.  A solid",
        "pin is right digit, right",
        "place; a hollow pin is right",
        "digit, wrong place.  Ten",
        "tries per safe.",
        "",
        "KEYS: digits 1-6"]),
    "sapper": ("SAPPER", [
        "Mines are hidden in the",
        "field.  Uncover a square to",
        "see how many mines touch it,",
        "and flag the ones you are",
        "sure of.  Uncover every safe",
        "square to win.",
        "",
        "KEYS: Z/X/K/M move",
        "      P uncover  F flag"]),
    "stackup": ("STACKUP", [
        "Shapes of four blocks drop",
        "into the well.  Slide and",
        "turn them to fill whole rows;",
        "full rows vanish.  The drop",
        "speeds up every ten rows.",
        "",
        "KEYS: Z/X left/right",
        "      K turn  M drop"]),
    "catacomb": ("CATACOMB", [
        "You are lost under the old",
        "abbey.  Find the stair out",
        "in the far corner.  The",
        "tunnels are new every game.",
        "P shows a map but costs ten",
        "steps.",
        "",
        "KEYS: K forward  M back",
        "      Z/X turn  P map"]),
}


def chunks(text):
    """Split text at spaces into pieces of at most CHUNK characters."""
    out, start = [], 0
    while len(text) - start > CHUNK:
        cut = text.rfind(" ", start, start + CHUNK)
        if cut <= start:
            cut = start + CHUNK
        out.append((start, text[start:cut]))
        start = cut
    out.append((start, text[start:]))
    return out


def card_source(title, lines):
    col = (32 - len(title)) // 2
    out = [f"\\ {title} instruction card (in-house, MIT).  Generated by",
           "\\ games/make_cards.py: edit that, not this file.",
           ": CARD CLS",
           f'1 {col} AT ." {title}"',
           f'2 {col} AT ." {"-" * len(title)}"',
           '3 6 AT ." an original game"']
    row = 5
    for line in lines:
        if len(line) > 31:
            raise SystemExit(f"{title}: line too long: {line!r}")
        for off, part in chunks(line):
            if part.strip():
                out.append(f'{row} {1 + off} AT ." {part}"')
        row += 1
    row += 1
    out += [f'{row} 1 AT ." TO PLAY:  FORGET CARD"',
            f'{row + 1} 11 AT ." LOAD {title}"',
            f'{row + 2} 11 AT ." RUN"',
            "22 0 AT ;"]
    return "\n".join(out) + "\n"


def main():
    os.makedirs(OUT, exist_ok=True)
    for key, (title, lines) in CARDS.items():
        with open(os.path.join(OUT, key + ".fth"), "w") as fh:
            fh.write(card_source(title, lines))
    print(f"wrote {len(CARDS)} cards to {os.path.relpath(OUT)}")


if __name__ == "__main__":
    main()
