#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Development loop for the in-house games: compile, run, script keys, dump.

Compiles one or more .fth sources (free-form; tokens are packed into
the Ace's 30-character input lines, ." strings kept whole) into a booted Ace (the ROM's own
interpreter, via the gorillas line-injection harness), runs an entry word
and plays a small script.  Screens are printed as text (custom glyphs as
'@' + code) so a game can be checked without a display.

Script items, separated by ';':
    wait N        run N frames
    key K [N]     hold Ace key K for N frames (default 4), then release
    hold K N      same as key
    shot          print the screen
    svg PATH      write an SVG of the current frame
    line TEXT     type a line and press ENTER (no idle wait)

Usage:
    python3 games/devrun.py ROM SRC.fth [SRC2.fth ...] --entry RUN
            [--ram 16] [--script "wait 50; key K; wait 20; shot"]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "probes", "gorillas"))
sys.path.insert(0, os.path.join(HERE, ".."))

from ace_drive import Ace, load_rom          # noqa: E402

LINE_MAX = 30
# Words that read the next word as a name: never split them from it.
NAMERS = {":", "CREATE", "VARIABLE", "CONSTANT", "DEFINER", "CODE",
          "FORGET", "COMPILER"}


def tokens(text):
    """Split Forth source into tokens, keeping ." strings whole (with
    their spacing) and dropping ( ... ) comments."""
    out = []
    i, n = 0, len(text)
    while i < n:
        if text[i].isspace():
            i += 1
            continue
        j = i
        while j < n and not text[j].isspace():
            j += 1
        w = text[i:j]
        if w == '."':
            k = text.index('"', j + 1)
            out.append(text[i:k + 1])
            i = k + 1
        elif w == "(":
            i = text.index(")", j) + 1
        elif w in NAMERS:
            k = j
            while k < n and text[k].isspace():
                k += 1
            m = k
            while m < n and not text[m].isspace():
                m += 1
            out.append(f"{w} {text[k:m]}")
            i = m
        else:
            out.append(w)
            i = j
    return out


def read_source(path):
    """Host comments dropped, tokens packed into <= 30-char lines."""
    body = []
    for raw in open(path):
        if raw.startswith("\\"):
            continue
        body.append(raw)
    out, cur = [], ""
    for tok in tokens("".join(body)):
        if len(tok) > LINE_MAX:
            raise SystemExit(f"{path}: token too long: {tok!r}")
        if cur and len(cur) + 1 + len(tok) > LINE_MAX:
            out.append(cur)
            cur = tok
        else:
            cur = f"{cur} {tok}" if cur else tok
    if cur:
        out.append(cur)
    return list(enumerate(out, 1))


def compile_into(ace, path):
    for n, line in read_source(path):
        ace.inject(line)
        # A line the stock ROM rejects (ERROR n, or an unknown word inside
        # a definition, which reports nothing) stays in the input row with
        # the "?" cursor; ERR_NO alone misses both.
        shown = bytes(b & 0x7F for b in ace.screen())
        left = bytes(ace.screen()[738:768]).strip(b" ")
        if ace.err != 0xFF or b"ERROR" in shown or left:
            print(ace.text())
            raise SystemExit(f"{path}:{n}: ROM error {ace.err}: {line!r}")


def show(ace):
    s = ace.screen()
    rows = []
    for r in range(24):
        line = ""
        for c in range(32):
            b = s[r * 32 + c]
            ch = b & 0x7F
            if 32 <= ch < 127:
                line += chr(ch) if not b & 0x80 else chr(ch).lower() \
                    if chr(ch).isalpha() else "~"
            elif ch == 0:
                line += " " if not b & 0x80 else "#"
            else:
                line += "0123456789ABCDEFGHIJKLMNOPQRSTUV"[ch]
        rows.append(f"{r:2d}|{line}|")
    print("\n".join(rows))


def run_script(ace, script):
    for item in [s.strip() for s in script.split(";") if s.strip()]:
        parts = item.split(None, 1)
        op = parts[0]
        arg = parts[1] if len(parts) > 1 else ""
        if op == "wait":
            ace.m.run(int(arg))
        elif op in ("key", "hold"):
            bits = arg.split()
            n = int(bits[1]) if len(bits) > 1 else 4
            ace.m.bus.key_down(bits[0])
            ace.m.run(n)
            ace.m.bus.key_up(bits[0])
        elif op == "shot":
            show(ace)
        elif op == "svg":
            ace.svg(arg)
        elif op == "line":
            ace.feed(arg, settle=2)
        else:
            raise SystemExit(f"bad script item {item!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("sources", nargs="+")
    ap.add_argument("--entry", default="")
    ap.add_argument("--ram", type=int, default=16)
    ap.add_argument("--script", default="wait 100; shot")
    a = ap.parse_args()
    ace = Ace(load_rom(a.rom), ram_pack_kb=a.ram)
    start = ace.here
    for src in a.sources:
        compile_into(ace, src)
    print(f"compiled {start:04X}->{ace.here:04X} "
          f"({ace.here - start} bytes)")
    if a.entry:
        ace.feed(a.entry, settle=2)
    run_script(ace, a.script)


if __name__ == "__main__":
    main()
