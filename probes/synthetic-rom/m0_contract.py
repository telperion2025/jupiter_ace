#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""M0 - extract the ROM address contract from the preserved tapes.

Project SYNTON (docs/synthetic-rom/): a saved Ace dictionary is a memory
image, so every compiled reference to a ROM word is an inline code-field
address.  This probe LOADs each preserved tape on the real ROM, walks the
loaded dictionary, and records every ROM address the program references.

Method
------
1. Build the ROM word map by walking the stock dictionary's link chain
   (length-field address -> name, code value).  The code *field* address
   of a word is its length field + 1.
2. For each dictionary file on each tape: cold boot, LOAD it through the
   emulated EAR line, walk the loaded dictionary
   ([name][2-byte][link][len][code][body]) from CURRENT.
3. Parse each colon body as a thread, skipping the inline operands of
   literals, branches and strings, and record every cell that is a ROM
   code-field address.
4. Scan CODE words (code in RAM) for CALL/JP/RST targets into ROM.
5. Run the program's entry word and record which ROM words actually
   execute (dynamic corroboration).
6. Emit docs/synthetic-rom/contract.md + contract.json and apply the
   M0 gate (N <= ~120 -> T2 via pinning is viable).

Usage: python3 probes/synthetic-rom/m0_contract.py /path/to/ace.rom
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace_drive import Ace, load_rom          # noqa: E402
from ace import tape                         # noqa: E402

RES = os.path.join(ROOT, "resources")
DOCS = os.path.join(ROOT, "docs", "synthetic-rom")
GATE_N = 120

# Triage of the 39 M0 review candidates (2026-11-29).  Each was checked
# against the listing as an address map: a code field must be a word entry
# (a DEFW at a header end), never an instruction operand, a name/header
# byte, a threaded body cell or font data.  None survived.
TRIAGE_REJECT = {
    0x00A1: "mid-code in the START/SP path",
    0x00A9: "inside the ABORT name field",
    0x0410: "mid-code in the print routine",
    0x0413: "mid-code in the print routine",
    0x0512: "inline branch offset in LINE's thread",
    0x0602: "mid-instruction in WORD",
    0x0605: "mid-instruction in WORD",
    0x0710: "mid-instruction (LD DE,nn)",
    0x0712: "instruction operand",
    0x0910: "inside the OVER name field",
    0x09CE: "inside the U. header",
    0x0C13: "threaded body cell",
    0x0D0D: "threaded body cell (label on a DEFW)",
    0x0D13: "threaded body cell",
    0x0F10: "operand of CALL L0F8C",
    0x1100: "marker/data byte after L10FF",
    0x110C: "mid-instruction (BIT (IX+d))",
    0x110E: "mid-instruction (BIT (IX+d))",
    0x1113: "mid-code after CALL L0FF0",
    0x1129: "threaded body cell",
    0x113C: "data block inside L1127",
    0x1152: "JP opcode whose two bytes read back as $0EC3",
    0x11CB: "threaded body cell (EXIT)",
    0x11D2: "inside the WHILE name field",
    0x120B: "threaded body cell",
    0x120C: "threaded body data",
    0x123C: "threaded body cell",
    0x1312: "inside the LEAVE name field",
    0x1510: "mid-code in the U/MOD loop",
    0x1513: "mid-code in the U/MOD loop",
    0x1713: "mid-instruction (LD A,(BC))",
    0x1900: "mid-code in the tape edge loop",
    0x1912: "operand of CALL L1915",
    0x1A12: "threaded body cell",
    0x1A13: "misaligned body data",
    0x1B13: "mid-code in the FP workspace clear",
    0x1E10: "font data ($1D7A-$1FFB image)",
    0x1F00: "font data ($1D7A-$1FFB image)",
    0x1F12: "font data ($1D7A-$1FFB image)",
}

# Thread words with inline operands (code-field addresses).
LITERAL = 0x1011
BRANCH = 0x1276
QBRANCH = 0x1283
STRING = 0x1396
EXIT = 0x04B6

SKIP_OPERAND = {LITERAL, BRANCH, QBRANCH}

# RST opcodes -> vector address.
RST_VECTORS = {0xC7: 0x00, 0xCF: 0x08, 0xD7: 0x10, 0xDF: 0x18,
               0xE7: 0x20, 0xEF: 0x28, 0xF7: 0x30, 0xFF: 0x38}


def build_rom_map(rom):
    """length-field address -> (name, code value) for the ROM dictionary."""
    words = {}
    L = 0x1D58
    seen = set()
    while 0 < L < 0x2000 and L not in seen:
        seen.add(L)
        ln = rom[L] & 0x3F      # bit 6 = immediate flag
        if ln == 0:
            break
        name = bytes(b & 0x7F for b in rom[L - 2 - ln:L - 2]).decode(
            "ascii", "replace")
        code = rom[L + 1] | (rom[L + 2] << 8)
        words[L] = (name, code)
        L = rom[L - 2] | (rom[L - 1] << 8)
    # code-field address -> name (a thread cell holds the code field)
    refs = {}
    for L, (name, _code) in words.items():
        refs[L + 1] = name
    return words, refs


def build_listing_refs(path):
    """Labels the annotated listing itself uses as code fields (address map).

    The listing is only consulted for *which address is a word entry*, never
    for code.  Returns the set of label addresses that appear in a DEFW.
    """
    if not path or not os.path.exists(path):
        return set()
    asm = open(path).read()
    return {int(m.group(1)[1:], 16)
            for m in re.finditer(r"DEFW\s+(L[0-9A-F]{4})", asm)}


def tap_files(raw):
    blocks = tape.tap_blocks(raw)
    return [(blocks[i][1], blocks[i + 1][1])
            for i in range(0, len(blocks), 2)]


def tap_bytes(pairs):
    out = bytearray()

    def block(payload):
        out.extend((len(payload) + 1).to_bytes(2, "little"))
        out.extend(payload)
        out.append(tape._xor_checksum(payload))

    for header, data in pairs:
        block(header)
        block(data)
    return bytes(out)


def load_program(ace, header, data):
    name = header[1:11].decode("ascii", "replace").strip()
    ace.feed("LOAD " + name, settle=2)
    ace.m.bus.set_tape_input(
        tape.tap_to_pulses(tap_bytes([(header, data)])))
    ace.m.run(1400)
    return name, "Dict:" in ace.text()


def walk_loaded(ace):
    """Walk the loaded dictionary; return [(name, L, code)] (top first)."""
    mem = ace.m.bus.read
    stk = mem(0x3C37) | (mem(0x3C38) << 8)
    par = mem(0x3C31) | (mem(0x3C32) << 8)
    L = mem(par) | (mem(par + 1) << 8)
    out = []
    seen = set()
    while 0x3C51 <= L < stk and L not in seen:
        seen.add(L)
        ln = mem(L) & 0x3F     # bit 6 = immediate flag
        if not (1 <= ln <= 40):
            break
        n0 = L - 4 - ln
        if n0 < 0x3C51:
            break
        raw = [mem(i) for i in range(n0, L - 4)]
        if not all(0x20 <= (b & 0x7F) <= 0x7E for b in raw):
            break
        if not (raw[-1] & 0x80):
            break
        name = bytes(b & 0x7F for b in raw).decode("ascii", "replace")
        code = mem(L + 1) | (mem(L + 2) << 8)
        out.append((name, L, code))
        L = mem(L - 2) | (mem(L - 1) << 8)
    return out


def parse_thread(ace, body, limit):
    """Yield ROM-range cells from a colon body, skipping inline operands."""
    mem = ace.m.bus.read
    i = body
    while i + 1 < limit:
        w = mem(i) | (mem(i + 1) << 8)
        i += 2
        if w == EXIT:
            return
        if w in SKIP_OPERAND:
            i += 2
            continue
        if w == STRING:
            n = mem(i)
            i += 1 + n
            continue
        yield w


def scan_code(ace, start, limit):
    """Conservative CALL/JP/RST target scan over a CODE word body."""
    mem = ace.m.bus.read
    out = []
    i = start
    while i < limit:
        op = mem(i)
        if op in RST_VECTORS:
            out.append(("rst", RST_VECTORS[op], i))
        if op in (0xC3, 0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC,
                  0xF4, 0xFC, 0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA,
                  0xF2, 0xFA):
            tgt = mem(i + 1) | (mem(i + 2) << 8)
            if tgt < 0x2000:
                out.append(("call", tgt, i))
            i += 3
            continue
        i += 1
    return out


def trace(ace, frames, code_to_cf):
    """Run frames, recording code-field addresses whose code executes."""
    hits = set()
    for _ in range(frames):
        if ace.m.interrupts:
            ace.m._pulse_interrupt()
        budget = ace.m.total_tstates + 65000
        while ace.m.total_tstates < budget:
            pc = ace.m.cpu.pc
            if pc in code_to_cf:
                hits |= code_to_cf[pc]
            dt = ace.m.cpu.step()
            ace.m.total_tstates += dt
            ace.m.bus.tick(dt)
        ace.m.frames += 1
    return hits


def try_entry(ace, name, frames, code_to_cf):
    ace.feed(name, settle=1)
    hits = trace(ace, frames, code_to_cf)
    if ace.err != 0xFF:          # word not found / aborted: ignore REPL hits
        return set()
    return hits


def main():
    rom_path = sys.argv[1] if len(sys.argv) > 1 else "ace.rom"
    rom = load_rom(rom_path)
    listing = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(rom_path)),
        "jupiter_ace_ROM_1.asm")
    listing_refs = build_listing_refs(listing)
    print(f"listing code-field labels: {len(listing_refs)}"
          + ("" if listing_refs else " (no listing; internals unconfirmed)"))
    rom_words, rom_refs = build_rom_map(rom)
    # Only code values that identify exactly one word can be traced: every
    # colon definition shares code value 0x0EC3 (docolon), so those would
    # mark the whole dictionary as "executed".
    code_count = {}
    for _L, (_n, code) in rom_words.items():
        code_count[code] = code_count.get(code, 0) + 1
    code_to_cf = {}
    for L, (name, code) in rom_words.items():
        if code_count[code] == 1:
            code_to_cf[code] = {L + 1}
    print(f"ROM dictionary: {len(rom_words)} words, "
          f"{len(rom_refs)} code-field addresses")

    static = {}    # addr -> {file: count}
    dynamic = {}   # addr -> {file}
    rst_used = {}  # file -> set(vectors)
    files = []

    paths = sorted(glob.glob(os.path.join(RES, "**", "*.tap"),
                             recursive=True)
                   + glob.glob(os.path.join(RES, "*.TAP")))
    for path in paths:
        rel = os.path.relpath(path, ROOT)
        for header, data in tap_files(open(path, "rb").read()):
            if header[0] != 0:          # bytes files are not dictionaries
                continue
            ace = Ace(rom)
            name, ok = load_program(ace, header, data)
            words = walk_loaded(ace)
            if not ok or not words:
                print(f"  {rel} / {name}: LOAD failed (words={len(words)})")
                continue
            files.append(f"{os.path.basename(path)}:{name}")
            mem = ace.m.bus.read
            stk = mem(0x3C37) | (mem(0x3C38) << 8)
            # body extent: up to the next (lower) header start, else STKBOT
            starts = sorted({L for _n, L, _c in words} | {0x3C51})
            for wname, L, code in words:
                nxt = min([s for s in starts if s > L] or [stk])
                body = L + 3
                if code == 0x0EC3:
                    for ref in parse_thread(ace, body, nxt):
                        if ref < 0x2000:
                            static.setdefault(ref, {}).setdefault(
                                f"{os.path.basename(path)}:{name}", 0)
                            static[ref][f"{os.path.basename(path)}:{name}"] += 1
                elif 0x3C51 <= code < 0x4000:
                    for kind, tgt, _at in scan_code(ace, code, nxt):
                        if kind == "rst":
                            rst_used.setdefault(
                                f"{os.path.basename(path)}:{name}",
                                set()).add(tgt)
                        else:
                            static.setdefault(tgt, {}).setdefault(
                                f"{os.path.basename(path)}:{name}", 0)
                            static[tgt][f"{os.path.basename(path)}:{name}"] += 1
            # dynamic: try the conventional entries
            key = f"{os.path.basename(path)}:{name}"
            for entry in ("P", "INS", name.upper()):
                hits = try_entry(ace, entry, 400, code_to_cf)
                if hits:
                    for pc in hits:
                        dynamic.setdefault(pc, set()).add(key)
                    break
            print(f"  {key:38s} words={len(words):2d} "
                  f"static_refs={len(static)} dynamic={len(dynamic)}")

    # ---- report -------------------------------------------------------
    def plausible(a):
        """A real thread cell points at a code field whose value is code."""
        if not (0x92 <= a < 0x1FFF):
            return False
        v = rom[a] | (rom[a + 1] << 8)
        return 0x92 <= v < 0x2000

    all_addrs = sorted(set(static) | set(dynamic))
    named = [a for a in all_addrs if a in rom_refs]
    internal = [a for a in all_addrs
                if a not in rom_refs and plausible(a)]
    internal_ok = [a for a in internal
                   if a in listing_refs or a - 1 in listing_refs]
    triaged = [a for a in internal if a in TRIAGE_REJECT]
    internal_unconfirmed = [a for a in internal
                            if a not in internal_ok and a not in TRIAGE_REJECT]
    rejected = [a for a in all_addrs
                if a not in rom_refs and not plausible(a)]
    confirmed = named + internal_ok
    print(f"\nreferenced ROM code-field addresses: {len(all_addrs)}")
    print(f"  named:                {len(named)}")
    print(f"  internal confirmed:   {len(internal_ok)}")
    print(f"  internal triaged out: {len(triaged)}")
    print(f"  internal unconfirmed: {len(internal_unconfirmed)} (review)")
    print(f"  rejected inline data: {len(rejected)}")
    print(f"gate: N_confirmed={len(confirmed)} <= {GATE_N} -> "
          f"{'T2 via pinning viable' if len(confirmed) <= GATE_N else 're-scope T2'}")

    lines = ["# Synthetic ROM - T2 address contract (M0)", "",
             f"Generated by `probes/synthetic-rom/m0_contract.py` from the "
             f"preserved tapes in `resources/` on ROM "
             f"`db6efdfd82cebdfbb493d85b1a5efc3c`.", "",
             f"- Dictionary files loaded: **{len(files)}**",
             f"- Confirmed referenced ROM code-field addresses: "
             f"**{len(confirmed)}** ({len(named)} named + "
             f"{len(internal_ok)} internal)",
             f"- Internal review candidates triaged out: {len(triaged)}; "
             f"inline-data rejects: {len(rejected)}",
             f"- Unconfirmed internal candidates remaining: "
             f"{len(internal_unconfirmed)}",
             f"- Confirmed internal words: "
             f"{', '.join(f'${a:04X}' for a in internal_ok) or '(none)'}",
             f"- M0 gate (N <= {GATE_N}): "
             f"**{'PASS - T2 via pinning is viable' if len(confirmed) <= GATE_N else 'FAIL - re-scope T2'}**",
             "",
             "`static` = found by walking/parsing loaded dictionary bodies; "
             "`dyn` = the word executed when the program's entry was run.",
             "",
             "| Address | Word | static | dyn | tapes |",
             "| --- | --- | --- | --- | --- |"]
    for a in named + internal_ok + internal_unconfirmed:
        nm = rom_refs.get(a)
        if nm is None:
            nm = ("*(internal, confirmed)*" if a in internal_ok
                  else "*(internal, review)*")
        refs = static.get(a, {})
        st = sum(refs.values())
        dyn = "yes" if a in dynamic else "-"
        tapes = sorted(set(refs) | dynamic.get(a, set()))
        lines.append(f"| ${a:04X} | {nm} | {st} | {dyn} | "
                     f"{', '.join(tapes)} |")

    if triaged:
        lines += ["", "## Triage of internal candidates", "",
                  "A code field must be a word entry (a `DEFW` at a header "
                  "end), not an instruction operand, a name/header byte, a "
                  "threaded body cell or font data. Each candidate below was "
                  "checked against the listing as an address map and rejected.",
                  "", "| Address | Code value | Finding |",
                  "| --- | --- | --- |"]
        for a in sorted(triaged):
            code = rom[a] | (rom[a + 1] << 8)
            lines.append(f"| ${a:04X} | ${code:04X} | {TRIAGE_REJECT[a]} |")

    if rst_used:
        lines += ["", "## RST vectors referenced", "",
                  "| File | Vectors |", "| --- | --- |"]
        for f, vs in sorted(rst_used.items()):
            lines.append(f"| {f} | {', '.join(f'${v:02X}' for v in sorted(vs))} |")

    lines += ["", "## Reproduce", "",
              "```",
              "python3 probes/synthetic-rom/m0_contract.py <rom.bin>",
              "```", ""]

    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "contract.md"), "w") as fh:
        fh.write("\n".join(lines))
    with open(os.path.join(DOCS, "contract.json"), "w") as fh:
        json.dump({
            "rom_md5": "db6efdfd82cebdfbb493d85b1a5efc3c",
            "files": files,
            "references": {
                f"${a:04X}": {
                    "name": rom_refs.get(a),
                    "class": ("named" if a in named else
                              "internal-confirmed" if a in internal_ok else
                              "internal-unconfirmed" if a in internal_unconfirmed
                              else "rejected"),
                    "triage": TRIAGE_REJECT.get(a),
                    "static": static.get(a, {}),
                    "dynamic": sorted(dynamic.get(a, set())),
                } for a in all_addrs},
            "rst_vectors": {k: sorted(v) for k, v in rst_used.items()},
            "gate": {"n_confirmed": len(confirmed),
                     "n_named": len(named),
                     "n_internal_confirmed": len(internal_ok),
                     "limit": GATE_N,
                     "pass": len(confirmed) <= GATE_N},
        }, fh, indent=1)
    print(f"wrote {os.path.relpath(os.path.join(DOCS, 'contract.md'), ROOT)}"
          f" and contract.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
