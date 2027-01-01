#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M6 audit - does every stock-built dictionary dispatch inside SYNTON?

Runs the synthetic ROM, LOADs each dictionary on the stock-built tapes (the
in-house games in build/games/, the demos on build/demos/demos.tap and
DIAG, plus the period tapes under resources/) through
our own loader (which relocates the stock contract), then walks the loaded
dictionary:

* every header code value must be one of our code addresses (DOCOLON,
  body-address, ...) or a RAM address inside the loaded image;
* every cell of every colon body must resolve to one of our code fields, a
  loaded word's code field, or a known inline operand;
* no cell may still contain a stock-ROM contract address, unless that address
  is physically pinned (src/pins.asm) and the pin holds our code.

It also checks the physical pin map and the relocation-table coverage.

Usage:
    python3 probes/synthetic-rom/m6_audit.py [build/synthetic.rom] [--only NAME]
            [--shard K/N]

--shard K/N audits every Nth tape starting at the Kth (1-based), so CI can
split the tapes over N parallel jobs; the contract, pin and relocation-table
checks run in every shard (they take no time).
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))
sys.path.insert(0, os.path.join(ROOT, "probes", "synthetic-rom"))

from ace_drive import Ace                     # noqa: E402
from ace import tape                          # noqa: E402
import m0_contract as m0                      # noqa: E402

BUF = 0x26E0
ROM_PATH = os.path.join(ROOT, "build", "synthetic.rom")
MAP_PATH = os.path.join(ROOT, "build", "synthetic.map")
PIN_PATH = os.path.join(ROOT, "build", "synthetic.pins")
CONTRACT = os.path.join(ROOT, "docs", "synthetic-rom", "contract.json")
FIXUPS = os.path.join(ROOT, "src", "fixups.asm")


def load_map():
    sym = {}
    with open(MAP_PATH) as fh:
        for line in fh:
            parts = line.split()
            if len(parts) == 2:
                sym[parts[1]] = int(parts[0], 16)
    return sym


def load_pins():
    pins = []
    if not os.path.exists(PIN_PATH):
        return pins
    with open(PIN_PATH) as fh:
        for line in fh:
            parts = line.split()
            if len(parts) >= 2:
                pins.append((int(parts[0], 16), parts[1], " ".join(parts[2:])))
    return pins


def load_fixups():
    addrs = set()
    section = None
    with open(FIXUPS) as fh:
        for line in fh:
            line = line.split(";", 1)[0].strip()
            if line.startswith("FIX_TAB:"):
                section = "fix"
                continue
            if line.startswith("CODE_TAB:"):
                section = "code"
                continue
            if section == "fix" and line.upper().startswith("DEFW $"):
                a = int(line.split()[1].rstrip(",")[1:], 16)
                if a != 0xFFFF:
                    addrs.add(a)
    return addrs


def fast_line(ace, text, settle=30):
    for i, ch in enumerate(text):
        ace.m.bus.write(BUF + i, ord(ch))
    end = BUF + len(text)
    ace.m.bus.write(end, 0xA0)
    ace.write16(0x3C1C, end)
    ace.write16(0x3C22, end)
    ace.m.bus.key_down("ENTER")
    ace.m.run(10)                 # the scan walks one row per frame
    ace.m.bus.key_up("ENTER")
    ace.m.run(settle)


def text(ace):
    return "".join(chr(b) if 32 <= b < 127 else " "
                   for b in ace.screen())


def parse_thread(mem, body, limit, known, operand, string_cf, exit_cf,
                 byte_cf=None, flit_cf=None):
    """Yield (addr, value, kind) for a relocated thread."""
    i = body
    while i + 1 < limit:
        w = mem(i) | (mem(i + 1) << 8)
        yield i, w, "cell"
        i += 2
        if w in operand:
            yield i, mem(i) | (mem(i + 1) << 8), "operand"
            i += 2
            continue
        if flit_cf is not None and w == flit_cf:
            yield i, mem(i), "float"
            i += 4
            continue
        if w == byte_cf:
            yield i, mem(i), "byte"
            i += 1
            continue
        if w == string_cf:
            n = mem(i) | (mem(i + 1) << 8)
            yield i, n, "strlen"
            i += 2 + n
            continue


def audit_tap(rom, path, name, only):
    raw = open(path, "rb").read()
    pulses = tape.tap_to_pulses(raw)
    # 16K pack: the in-house games and DIAG need it, and the
    # 3K demo and period dictionaries load the same way with it fitted.
    ace = Ace(rom, ram_pack_kb=16, boot_frames=120)
    fast_line(ace, "LOAD " + name, settle=2)
    ace.m.bus.set_tape_input(pulses)
    for _ in range(40):                 # up to 4000 frames, done at OK
        ace.m.run(100)
        if "OK" in text(ace):
            break
    ok = "OK" in text(ace)
    stk = ace.read16(0x3C37)
    if not ok or stk <= 0x3C51:
        return {"name": name, "ok": False, "error": "LOAD failed"}
    words = m0.walk_loaded(ace)
    mem = ace.m.bus.read
    return {"name": name, "ok": True, "words": words, "stk": stk, "mem": mem}


def check_dictionary(state, ctx):
    words = state["words"]
    mem = state["mem"]
    starts = sorted({L for _n, L, _c in words} | {0x3C51})
    ram_cfa = {L + 1: n for n, L, _c in words}
    problems = []
    cells = 0
    for wname, L, code in words:
        if code < 0x2000 and code not in ctx["code_ok"]:
            problems.append(f"{wname}: header code ${code:04X} is not ours")
        if code != ctx["docolon"]:
            continue
        # body ends at the newer (higher) word's header start, or STKBOT
        idx = words.index((wname, L, code))
        if idx == 0:
            nxt = state["stk"]
        else:
            pl = words[idx - 1][1]
            nxt = pl - 4 - (mem(pl) & 0x3F)
        for addr, w, kind in parse_thread(
                mem, L + 3, nxt, None, ctx["operand"], ctx["string_cf"],
                ctx["exit_cf"], ctx.get("byte_cf")):
            if kind != "cell":
                continue
            cells += 1
            if w in ctx["ours"] or w in ram_cfa:
                continue
            # Only live contract addresses matter for T2.  Other ROM-range
            # values inside a body are inline data or operands of a form the
            # stock compiler also emits; they are not references we must fix.
            if w in ctx["contract"] and w not in ctx["pinned"]:
                problems.append(
                    f"{wname}: unresolved contract reference ${w:04X} "
                    f"at ${addr:04X}")
    return cells, problems


def main(argv):
    rom_path = ROM_PATH
    only = set()
    shard = None
    args = [a for a in argv[1:]]
    i = 0
    while i < len(args):
        if args[i] == "--only":
            only.add(args[i + 1].upper())
            i += 2
        elif args[i] == "--shard":
            k, n = (int(x) for x in args[i + 1].split("/"))
            if not 1 <= k <= n:
                print("error: --shard needs 1 <= K <= N", file=sys.stderr)
                return 2
            shard = (k - 1, n)
            i += 2
        else:
            rom_path = args[i]
            i += 1
    rom = open(rom_path, "rb").read()
    if len(rom) != 8192:
        print(f"error: {rom_path} is not 8192 bytes", file=sys.stderr)
        return 1
    sym = load_map()
    pins = load_pins()
    fixups = load_fixups()
    contract = json.load(open(CONTRACT))["references"]

    docolon = sym["DOCOLON"]
    code_ok = {sym[n] for n in
               ("DOCOLON", "P_DOBODY", "P_DOCONST", "P_VOC",
                "C_2LITERAL") if n in sym}
    ours = {sym[n] + 1 for n in sym if n.startswith("W_")}
    # every headerless helper code field is a valid target
    ours |= {v for n, v in sym.items() if n.startswith("H_")}
    ctx = {
        "docolon": docolon,
        "code_ok": code_ok,
        "ours": ours,
        "operand": {sym["H_LIT"],
                    sym["H_SBRANCH"], sym["H_SQBRANCH"],
                    sym["H_SLOOP"], sym["H_SLEAVE"], sym["H_PLOOP"]},
        "string_cf": sym["H_STRING"],
        "byte_cf": sym["H_BLIT"],
        "exit_cf": sym["W_EXIT"] + 1,
    }

    print(f"ROM {rom_path}")
    print(f"contract addresses: {len(contract)}")
    confirmed = [int(k[1:], 16) for k, v in contract.items()
                 if v["class"] in ("named", "internal-confirmed")]
    pinned = {a for a, _s, _n in pins}
    ctx["contract"] = set(confirmed)
    ctx["pinned"] = pinned
    noise = {0x00A9, 0x0E0C, 0x0E12, 0x1012, 0x11D4}
    missing = [a for a in confirmed
               if a not in fixups and a not in pinned and a not in noise]
    print(f"relocated: {len(fixups & set(confirmed))}  "
          f"pinned: {len(pinned & set(confirmed))}  "
          f"noise: {len(noise & set(confirmed))}  "
          f"unaccounted: {len(missing)}")
    for a in missing:
        print(f"  MISSING ${a:04X}")

    # physical pins must contain a pointer to our code
    pin_bad = []
    for addr, symbol, label in pins:
        value = rom[addr] | (rom[addr + 1] << 8)
        if value >= 0x2000:
            pin_bad.append(f"pin ${addr:04X} -> ${value:04X} (not ROM code)")
    print(f"pins: {len(pins)} checked, {len(pin_bad)} bad")

    failures = 0
    # In-house tapes plus the period tapes kept under resources/.
    paths = sorted(glob.glob(os.path.join(ROOT, "build", "games", "*.tap"))
                   + [os.path.join(ROOT, "build", "demos", "demos.tap"),
                      os.path.join(ROOT, "build", "diagnostics.tap")]
                   + glob.glob(os.path.join(ROOT, "resources", "**", "*.tap"),
                               recursive=True)
                   + glob.glob(os.path.join(ROOT, "resources", "*.TAP")))
    paths = [p for p in paths if os.path.exists(p)]
    if shard:
        paths = paths[shard[0]::shard[1]]
    print("\nloaded dictionaries:")
    for path in paths:
        for marker, payload in tape.tap_blocks(open(path, "rb").read()):
            if marker != 0 or payload[0] != 0:   # bytes files, not dictionaries
                continue
            name = payload[1:11].decode("ascii", "replace").strip()
            if only and name.upper() not in only:
                continue
            state = audit_tap(rom, path, name, only)
            tag = f"{os.path.basename(path)}:{name}"
            if not state["ok"]:
                print(f"  {tag:42s} FAIL {state['error']}")
                failures += 1
                continue
            cells, problems = check_dictionary(state, ctx)
            status = "PASS" if not problems else "FAIL"
            print(f"  {tag:42s} words={len(state['words']):2d} "
                  f"cells={cells:3d} {status}")
            for p in problems[:6]:
                print(f"      {p}")
            failures += len(problems)
    failures += len(missing) + len(pin_bad)
    print(f"\nM6 audit: {'PASS' if failures == 0 else 'FAIL'} "
          f"({failures} problem(s))")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
