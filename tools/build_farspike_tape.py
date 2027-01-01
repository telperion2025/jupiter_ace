#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the FHSPIKE tape: build/fhspike.tap and build/fhspike.tzx.

The Farhaul engine spike (farhaul/fhspike.asm), packaged the way
tools/build_rogace_tape.py packages ROGACE: one ordinary dictionary file,
saved from $3C51, that a 3K Ace with a 16K RAM pack loads with

    LOAD FHSPIKE
    FHSPIKE

Two words, built here in the stock ROM's own form (no ROM needed):

    : FHSPIKE 15476 CALL ;     thread: LIT $3C74, CALL, EXIT
    FHCODE                     a CREATE-style word ($0FEC) whose body is
                               farhaul/fhspike.asm, ORG $3C74, up to its
                               TAPEEND label

See tools/build_rogace_tape.py for why the code sits in a word of its own
(SYNTON's LOAD relocation).  The spike's RAM past TAPEEND is not on the
tape; START clears it.

Usage: python3 tools/build_farspike_tape.py [--out-dir build]
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from ace import tape                       # noqa: E402
from tools.asm import assemble_file        # noqa: E402

DICT_START = 0x3C51         # first free dictionary byte on every Ace
NAME = "FHSPIKE"             # the file and the word you type
CODE_NAME = "FHCODE"       # the word holding the machine code

# stock ROM addresses (docs/synthetic-rom/contract.json, src/fixups.asm)
DOCOLON = 0x0EC3            # colon-word code value
DOBODY = 0x0FEC             # CREATE-style code value (pushes the body)
LIT = 0x1011                # 16-bit literal
CALL = 0x10A7               # CALL ( addr -- )
EXIT = 0x04B6               # the cell ';' compiles
FORTH_LINK = 0x3C49         # link of the first user word (FORTH vocab)
CURRENT = CONTEXT = 0x3C4C
VOCLNK = 0x3C4F


def w16(v):
    return bytes((v & 0xFF, (v >> 8) & 0xFF))


def game_image(source=None):
    """(org, bytes up to TAPEEND, end of all RAM cells)."""
    res = assemble_file(source or os.path.join(ROOT, "farhaul", "fhspike.asm"))
    sym = {k.upper(): v for k, v in res.symbols.items()}
    org = sym["START"]
    cut = sym["TAPEEND"] - org
    return org, bytes(res.data[:cut]), org + len(res.data)


def header(name, link):
    """Name (last char bit 7), length field (patched later), link."""
    raw = name.encode("ascii")
    return bytearray(raw[:-1] + bytes([raw[-1] | 0x80]) + w16(0)
                     + w16(link) + bytes([len(raw)]))


def dictionary(org, img, name=NAME, code_name=CODE_NAME):
    """The dictionary bytes from $3C51 and the top word's length field."""
    out = bytearray()

    def word(name, link, cf, body):
        h = header(name, link)
        lfa = DICT_START + len(out) + len(h) - 1
        size = len(h) - len(name) + 2 + len(body)
        h[len(name):len(name) + 2] = w16(size)   # all but the name
        out.extend(h + w16(cf) + body)
        return lfa

    thread = w16(LIT) + w16(org) + w16(CALL) + w16(EXIT)
    lfa1 = word(name, FORTH_LINK, DOCOLON, thread)
    body_at = DICT_START + len(out) + len(code_name) + 7
    if body_at != org:
        raise SystemExit("the code's ORG must be $%04X (it is $%04X)"
                         % (body_at, org))
    lfa2 = word(code_name, lfa1, DOBODY, img)
    return bytes(out), lfa2


def build_files():
    org, img, ram_end = game_image()
    data, lfa = dictionary(org, img)
    end = DICT_START + len(data)
    if ram_end > 0x7C00:                     # ISR $7C7C, IM 2 table $7D00
        raise SystemExit("FHSPIKE RAM cells overrun the 16K pack")
    hdr = tape.header(NAME, 0, len(data), DICT_START, current_word=lfa,
                      current=CURRENT, context=CONTEXT, voclnk=VOCLNK,
                      stkbot=end)
    return hdr, data


def tap_bytes(hdr, data):
    out = bytearray()
    for payload in (hdr, data):
        out += (len(payload) + 1).to_bytes(2, "little")
        out += payload
        out.append(tape._xor_checksum(payload))
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "build"))
    args = ap.parse_args()
    hdr, data = build_files()
    tap = tap_bytes(hdr, data)
    os.makedirs(args.out_dir, exist_ok=True)
    tap_path = os.path.join(args.out_dir, "fhspike.tap")
    tzx_path = os.path.join(args.out_dir, "fhspike.tzx")
    with open(tap_path, "wb") as fh:
        fh.write(tap)
    with open(tzx_path, "wb") as fh:
        fh.write(tape.tap_to_tzx(tap))
    print("%s: dictionary $%04X-$%04X (%d bytes)"
          % (tap_path, DICT_START, DICT_START + len(data) - 1, len(data)))
    print(tzx_path)


if __name__ == "__main__":
    main()
