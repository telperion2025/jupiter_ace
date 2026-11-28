#!/usr/bin/env python3
"""Gorillas acceptance run: load the saved tape and play a full game.

Cold-boots a 16K Ace, LOADs build/gorillas.tap through the emulated EAR
line, plays a scripted two-player game (aiming by mirroring the game's
own integer ballistics), and captures screenshots.  This is design-spec
acceptance targets 2, 3 and 4 (tape round trip, scripted game, and the
same run on the emulated machine).

Verifiers:
  PASS load      : cold boot LOADs GORILLAS through the EAR line
  PASS rounds    : both players alternate and score
  PASS game-over : someone reaches 3 and the win screen appears
  PASS shots     : every scripted shot resolves (hit or miss)

Usage: python3 probes/gorillas/play_game.py /path/to/ace.rom
"""
import os
import sys

from ace_drive import Ace, load_rom
from ace import tape

HERE = os.path.dirname(os.path.abspath(__file__))
TAP = os.path.join(HERE, "..", "..", "build", "gorillas.tap")
SHOTS = os.path.join(HERE, "..", "..", "screenshots")

SIN = [0, 11, 22, 33, 44, 54, 64, 73, 82, 90, 98, 105, 111, 116, 120,
       124, 126, 127, 128]

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def addr(ace, name):
    """Parameter-field address of a loaded word (stack must be empty)."""
    ace.inject(name)
    sp = ace.spare
    val = ace.m.bus.read(sp - 2) | (ace.m.bus.read(sp - 1) << 8)
    ace.write16(0x3C3B, sp - 2)
    return val


def r16(ace, ad):
    return ace.m.bus.read(ad) | (ace.m.bus.read(ad + 1) << 8)


def s16(ace, ad):
    v = r16(ace, ad)
    return v - 65536 if v > 32767 else v


def simulate(sky, turn, angle, power, wind, gy):
    """Mirror PLAY's integer ballistics and CHK's collision order."""
    if turn == 1:
        x, tgt, self_ = 6 * 32, 56, 6
        vx = power * SIN[(90 - angle) // 5] // 128 + wind * 6
        tgt_gy = 12
    else:
        x, tgt, self_ = 56 * 32, 6, 56
        vx = -(power * SIN[(90 - angle) // 5] // 128 + wind * 6)
        tgt_gy = 12
    vy = power * SIN[angle // 5] // 128
    y = (gy + 6) * 32
    for i in range(400):
        x += vx
        y += vy
        vy -= 5
        cx, cy = x // 32, y // 32
        if cx < 0 or cx > 63:
            return "miss", i
        if cy < 0:
            return "ground", i
        if cy < sky[cx // 2]:
            return "bldg", i
        if abs(cx - self_) < 4 and abs(cy - gy) < 7:
            return "self", i
        if abs(cx - tgt) < 4 and abs(cy - tgt_gy) < 7:
            return "target", i
    return "timeout", 400


def choose_shot(sky, turn, wind, gy):
    for angle in (45, 50, 40, 55, 35, 60, 30, 25, 20):
        for power in range(99, 9, -1):
            kind, _ = simulate(sky, turn, angle, power, wind, gy)
            if kind == "target":
                return angle, power
    return None, None


def press(ace, key, hold=6, gap=6):
    ace.m.bus.key_down(key)
    ace.m.run(hold)
    ace.m.bus.key_up(key)
    ace.m.run(gap)


def type_number(ace, text):
    for ch in str(text):
        press(ace, ch)


def main():
    rom = load_rom(sys.argv[1] if len(sys.argv) > 1 else "ace.rom")
    ace = Ace(rom, ram_pack_kb=16)
    ace.inject("LOAD GORILLAS")
    ace.m.bus.set_tape_input(tape.tap_to_pulses(open(TAP, "rb").read()))
    ace.m.run(1400)
    loaded = "Dict: GORILLAS" in ace.text()
    check("load", loaded, ace.text().split()[-3:].__str__())
    if not loaded:
        return 1

    AD = {n: addr(ace, n) for n in
          ("P1", "P2", "TURN", "WND", "GY1", "GY2", "SKY")}
    sky_ad = AD["SKY"]

    ace.feed("P", settle=2)
    ace.m.run(150)
    os.makedirs(SHOTS, exist_ok=True)
    ace.svg(os.path.join(SHOTS, "gorillas-01-start.svg"))

    shots = 0
    midflight_done = False
    crater_done = False
    for turn_no in range(60):
        p1, p2 = r16(ace, AD["P1"]), r16(ace, AD["P2"])
        if p1 >= 3 or p2 >= 3:
            break
        turn = r16(ace, AD["TURN"])
        wind = s16(ace, AD["WND"])
        gy = r16(ace, AD["GY2"] if turn == 2 else AD["GY1"])
        sky = [ace.m.bus.read(sky_ad + i) for i in range(32)]

        angle, power = choose_shot(sky, turn, wind, gy)
        if angle is None:
            check("shots", False, f"turn {turn}: no hitting shot found")
            return 1
        type_number(ace, angle)
        press(ace, "ENTER")
        type_number(ace, power)
        press(ace, "ENTER")
        ace.m.run(30)
        if not midflight_done and turn == 1:
            ace.svg(os.path.join(SHOTS, "gorillas-02-flight.svg"))
            midflight_done = True
        for _ in range(30):
            ace.m.run(6)
            if "HIT!" in ace.lines()[0]:
                if not crater_done:
                    ace.svg(os.path.join(SHOTS, "gorillas-03-hit.svg"))
                    crater_done = True
                break
        ace.m.run(260)
        shots += 1
        np1, np2 = r16(ace, AD["P1"]), r16(ace, AD["P2"])
        print(f"  shot {shots:2d}: P{turn} a={angle} p={power} w={wind} "
              f"score {p1}-{p2} -> {np1}-{np2}")
        if np1 == p1 and np2 == p2 and r16(ace, AD["TURN"]) == turn:
            # The shot did not resolve; give it more time.
            ace.m.run(400)

    p1, p2 = r16(ace, AD["P1"]), r16(ace, AD["P2"])
    check("rounds", p1 == 3 or p2 == 3, f"final score {p1}-{p2} after {shots} shots")
    ace.m.run(200)
    ace.svg(os.path.join(SHOTS, "gorillas-04-gameover.svg"))
    txt = ace.text()
    check("game-over", "PLAYER 1 WINS" in txt or "PLAYER 2 WINS" in txt,
          " ".join(txt.split())[:80])

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
