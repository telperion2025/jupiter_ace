#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Generate src/fixups.asm - the M6 stock -> SYNTON relocation tables.

The preserved tapes are saved dictionary images: every compiled reference to
a stock-ROM word is an inline code-field address.  Our LOAD walks the loaded
dictionary and rewrites those cells through the tables produced here, so the
tape runs against our own implementations without copying stock code.

Inputs
------
docs/synthetic-rom/contract.json  (the M0 contract: 88 confirmed addresses)
tools/make_dict.py                (our dictionary names)

Output
------
src/fixups.asm
  H_*        helper code fields for headerless stock words
  FIX_TAB    (stock code-field address, our code-field address) pairs, sorted
  CODE_TAB   (stock header code value, our code address) pairs, sorted

Entries are terminated by an $FFFF sentinel.  Cells we cannot resolve are
left alone; probes/synthetic-rom/m6_audit.py reports them.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import make_dict  # noqa: E402

CONTRACT = os.path.join(ROOT, "docs", "synthetic-rom", "contract.json")
OUT = os.path.join(ROOT, "src", "fixups.asm")
PINS = os.path.join(ROOT, "src", "pins.asm")

# Addresses the M0 triage accepted from the listing but which are not live
# code fields: they are header length bytes or literal data.  Rewriting them
# would corrupt the loaded image, so they are deliberately left untouched.
NOISE = {
    0x00A9,   # inside the ABORT name field (link noise)
    0x0E0C,   # 1+ name field / header byte
    0x0E12,   # 2+ name length field
    0x1012,   # inside the literal header, not the LIT code field ($1011)
    0x11D4,   # WHILE name length field
}

# Headerless stock words that appear in compiled threads.  The value is our
# own code-field label (a dictionary cfa or a helper cell below).
HELPERS = {
    "H_STRING": "P_SSTRING",
    "H_STOP": "P_STOP",
    "H_BLIT": "P_BLIT",
    "H_SDO": "P_SDO",
    "H_UNKNOWN": "P_UNKNOWN",
    "H_SLOOP": "P_SLOOP",
    "H_SLEAVE": "P_SLEAVE",
    "H_VLIST": "P_VLIST",
    "H_INVIS": "P_INVIS",
    "H_FAST": "P_FAST",
    "H_SLOW": "P_SLOW",
    "H_ABORT": "P_ABORT",
    "H_QUERY": "P_QUERY",
    "H_LINE": "P_LINE",
    "H_CALL": "P_CALL",
    "H_BLOAD": "P_BLOAD",
    "H_FPLUS": "P_FPLUS",
    "H_EXECUTE": "P_EXECUTE",
    "H_WORD": "P_WORD",
    "H_HERE": "P_HERE",
    "H_SPACES": "P_SPACES",
    "H_HOLD": "P_HOLD",
    "H_DECIMAL": "P_DECIMAL",
    "H_NOP": "P_VOC",
    "H_SBRANCH": "P_SBRANCH",
    "H_SQBRANCH": "P_SQBRANCH",
    "H_BASE": "P_BASE",
    "H_FIND": "P_FIND",
    "H_NUMBER": "P_NUMBER",
    "H_CR": "P_CR",
    "H_SPACE": "P_SPACE",
    "H_ROT": "P_ROT",
    "H_OVER": "P_OVER",
    "H_EXIT": "P_EXIT",
    "H_LIT": "P_LIT",
    "H_BRANCH": "P_BRANCH",
    "H_QBRANCH": "P_QBRANCH",
    "H_DO": "P_DO",
    "H_LOOP": "P_LOOP",
    "H_LEAVE": "P_SLEAVE",
    "H_PLOOP": "P_PLOOP",
    "H_J": "P_J",
    "H_PAD": "P_PAD",
}

# stock code-field address -> our expression (code-field address)
INTERNAL = {
    0x04B6: "H_EXIT",          # EXIT
    0x1011: "H_LIT",           # LIT (two-byte operand)
    0x1276: "H_SBRANCH",       # BRANCH (stock offset base)
    0x1283: "H_SQBRANCH",      # ?BRANCH (stock offset base)
    0x1396: "H_STRING",        # inline string (two-byte length)
    0x104B: "H_BLIT",          # stk-data: one-byte literal, odd alignment
    0x1271: "H_SBRANCH",       # headerless branch
    0x1288: "H_SQBRANCH",      # headerless ?branch
    0x128D: "H_SQBRANCH",      # ?branch code field
    0x129F: "H_NOP",           # one-pop: continue the current thread
    0x12A4: "H_NOP",           # one-pop: continue the current thread
    0x0499: "H_PAD",           # PAD: scratch address $2701
    0x05AB: "H_WORD",          # WORD
    0x0B4A: "W_PLOT+1",        # PLOT
    0x1302: "H_J",             # J: outer loop index
    0x1323: "H_SDO",           # stock (DO): no inline offset
    0x1332: "H_SLOOP",         # stock (LOOP) offset base
    0x133C: "H_PLOOP",         # stock (+LOOP): adds n, may descend
    0x1610: "H_STOP",
    0x1934: "W_SAVE+1",         # SAVE          # docolon-typed internal, not on a live path
}

# SYNTON+ (16 KB bank 0) helpers/mappings for the external corpus.
EXTRA_HELPERS = {
    "H_0GT": "P_0GT",
    "H_VIS": "P_VIS",
    "H_ASCII": "P_ASCII",
    "H_IN": "P_IN",
    "H_OUT": "P_OUT",
    "H_DNEGATE": "P_DNEGATE",
    "H_BSAVE": "P_BSAVE16",
    "H_BLOAD": "P_BLOAD16",
    "H_FADD": "P_FADD",
    "H_FSUB": "P_FSUB",
    "H_FMUL": "P_FMUL",
    "H_FDIV": "P_FDIV",
    "H_FNEG": "P_FNEG",
    "H_FINT": "P_FINT",
    "H_UFLOAT": "P_UFLOAT",
    "H_FDOT": "P_FDOT",
}
EXTRA_INTERNAL = {
    0x0578: "H_ASCII",         # RETYPE (no-op; output is already ASCII)
    0x0818: "H_VIS",           # VIS
    0x0BEB: "H_IN",            # IN
    0x0BFD: "H_OUT",           # OUT
    0x0C3A: "H_0GT",           # 0>
    0x0DBA: "H_DNEGATE",       # DNEGATE
    0x1028: "H_ASCII",         # ASCII (no-op)
    0x12F7: "H_J",             # I' (outer loop index)
    0x1944: "H_BSAVE",         # BSAVE
    0x1954: "H_BLOAD",         # BLOAD
    0x1064: "H_FLIT16",        # stack two words: stock float literal
    0x0AAF: "H_FDOT",          # F.
    0x1BA4: "H_FSUB",          # F-
    0x1BB1: "H_FADD",          # F+
    0x1C4B: "H_FMUL",          # F*
    0x1C7B: "H_FDIV",          # F/
    0x1D0F: "H_FNEG",          # FNEGATE
    0x1D22: "H_FINT",          # INT
    0x1D59: "H_UFLOAT",        # UFLOAT
}

# Stock header code values -> our code addresses.  These are code addresses,
# not code-field addresses (they live in the code field itself).
CODE_VALUES = {
    0x0EC3: "DOCOLON",
    0x0FF5: "P_DOCONST",   # constant: push the body cell

    0x0FF0: "P_DOBODY",
    0x0FEC: "P_DOBODY",   # JR to the same body-address action
    0x1085: "P_DOBODY",
}

# Development image only.  $1108 is the stock COMPILE code used by the
# COMPILER...RUNS> defining pair.  The one known corpus case is the manual's
# 2LITERAL example; retarget that header to the dev compiler action.  The
# loaded definer body is not executed by C_2LITERAL.
DEV_CODE_VALUES = {
    0x1108: "C_2LITERAL",
}


# Stock words kept as headerless code fields to save ROM space.
NAME_OVERRIDE = {
    "VLIST": "H_VLIST",
    "INVIS": "H_INVIS",
    "FAST": "H_FAST",
    "SLOW": "H_SLOW",
    "ABORT": "H_ABORT",
    "QUERY": "H_QUERY",
    "LINE": "H_LINE",
    "CALL": "H_CALL",
    "BLOAD": "H_BLOAD",
    "F+": "H_FPLUS",
    "EXECUTE": "H_EXECUTE",
    "WORD": "H_WORD",
    "HERE": "H_HERE",
    "LEAVE": "H_SLEAVE",
    "SPACES": "H_SPACES",
    "HOLD": "H_HOLD",
    "DECIMAL": "H_DECIMAL",
    "BASE": "H_BASE",
    "FIND": "H_FIND",
    "NUMBER": "H_NUMBER",
    "CR": "H_CR",
    "SPACE": "H_SPACE",
    "ROT": "H_ROT",
    "OVER": "H_OVER",
    "EXIT": "H_EXIT",
}


def san(name: str) -> str:
    return make_dict.san(name)


def load_contract():
    with open(CONTRACT) as fh:
        doc = json.load(fh)
    return doc["references"]


def pinned_addresses():
    """Addresses physically pinned in src/pins.asm are not relocated."""
    out = set()
    if not os.path.exists(PINS):
        return out
    with open(PINS) as fh:
        for line in fh:
            code = line.split(";", 1)[0].strip()
            if not code:
                continue
            parts = code.upper().replace(",", " ").split()
            if parts and parts[0] == "PIN" and len(parts) > 1:
                raw = parts[1]
                try:
                    if raw.startswith("$"):
                        out.add(int(raw[1:], 16))
                    else:
                        out.add(int(raw, 0))
                except ValueError:
                    pass
    return out


def build(extra=False, dev=False):
    refs = load_contract()
    pinned = pinned_addresses()
    pairs = {}
    unresolved = []
    for key, entry in refs.items():
        if entry["class"] not in ("named", "internal-confirmed"):
            continue
        addr = int(key[1:], 16)
        if addr in NOISE or addr in pinned:
            continue
        name = entry.get("name")
        if name:
            pairs[addr] = NAME_OVERRIDE.get(name) or f"{san(name)}+1"
        elif addr in INTERNAL:
            pairs[addr] = INTERNAL[addr]
        else:
            unresolved.append(addr)
    # helper words the contract did not classify as named (they are helpers,
    # not dictionary entries)
    for addr, expr in INTERNAL.items():
        if addr not in NOISE and addr not in pinned:
            pairs.setdefault(addr, expr)
    helpers = dict(HELPERS)
    if extra:
        helpers.update(EXTRA_HELPERS)
        for addr, expr in EXTRA_INTERNAL.items():
            pairs[addr] = expr

    code_values = dict(CODE_VALUES)
    if dev:
        code_values.update(DEV_CODE_VALUES)

    lines = [
        "; Generated by tools/make_fixups.py - M6 stock relocation tables."
        + (" (development image)" if dev else ""),
        "; Do not edit by hand; edit the generator and rebuild.",
        "",
        "; Helper code fields for headerless stock words.",
    ]
    for label, target in helpers.items():
        lines.append(f"{label}: DEFW {target}")
    # compatibility names for tests and the kernel
    for name, helper in (("W_EXIT", "H_EXIT"), ("W_LIT", "H_LIT"),
                         ("W_BRANCH", "H_BRANCH"), ("W_QBRANCH", "H_QBRANCH"),
                         ("W_PARENDO", "H_DO"), ("W_PARENLOOP", "H_LOOP"),
                         ("W__28LOOP_29", "H_LOOP"),
                         ("W__28LEAVE_29", "H_LEAVE")):
        lines.append(f"{name} EQU {helper}-1")
    lines += ["", "; stock code-field address -> SYNTON code-field address"]
    lines.append("FIX_TAB:")
    for addr in sorted(pairs):
        lines.append(f"        DEFW ${addr:04X}, {pairs[addr]}")
    lines.append("        DEFW $FFFF, 0")
    lines += ["", "; stock header code value -> SYNTON code address"]
    lines.append("CODE_TAB:")
    for addr in sorted(code_values):
        lines.append(f"        DEFW ${addr:04X}, {code_values[addr]}")
    lines.append("        DEFW $FFFF, 0")
    lines.append("")
    text = "\n".join(lines)
    return text, len(pairs), unresolved


if __name__ == "__main__":
    for path, extra, dev in (
            (OUT, False, False),
            (os.path.join(ROOT, "src", "fixups16.asm"), True, False),
            (os.path.join(ROOT, "src", "fixups16dev.asm"), True, True)):
        text, count, unresolved = build(extra, dev)
        with open(path, "w") as fh:
            fh.write(text)
        print(f"{os.path.relpath(path, ROOT)}: {count} references, "
              f"{len(CODE_VALUES) + (len(DEV_CODE_VALUES) if dev else 0)} "
              f"header code values, {len(unresolved)} unresolved")
        if unresolved:
            print("  unresolved: " + ", ".join(f"${a:04X}" for a in unresolved))
    sys.exit(0)
