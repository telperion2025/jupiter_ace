#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the ROGACE tape: build/rogace.tap and build/rogace.tzx.

The tape holds one ordinary Ace dictionary file named ROGACE, saved from
$3C51 like any SAVEd program, so a 3K Ace with a 16K RAM pack loads it
with a plain

    LOAD ROGACE
    ROGACE

The dictionary has two words, built here in the stock ROM's own form (no
ROM is needed to make it):

    : ROGACE 15476 CALL ;      thread: LIT $3C74, CALL, EXIT
    ROGCODE                    a CREATE-style word ($0FEC) whose body is
                               the game: rog/rogace.asm, ORG $3C74, up to
                               its TAPEEND label

The game is entered through CALL and leaves with JP (IY), the CALL
convention of both the stock ROM and SYNTON.  The machine code sits in a
word of its own because SYNTON's LOAD relocates stock dictionaries by
walking every colon body cell by cell up to the next header: a colon word
must not carry machine code.  ROGCODE's code value is a stock one, so
SYNTON relocates the file (ROGACE's three ROM cells), and it is not a
colon word, so its body is left alone.  The game's RAM cells past TAPEEND
are not on the tape: they lie in free memory above the dictionary and the
game sets each one before use.

Usage: python3 tools/build_rogace_tape.py [--out-dir build]
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from ace import tape                       # noqa: E402
from tools.asm import assemble_file        # noqa: E402

DICT_START = 0x3C51         # first free dictionary byte on every Ace
NAME = "ROGACE"             # the file and the word you type
CODE_NAME = "ROGCODE"       # the word holding the machine code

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


def game_image():
    """(org, bytes up to TAPEEND, end of all RAM cells)."""
    res = assemble_file(os.path.join(ROOT, "rog", "rogace.asm"))
    sym = {k.upper(): v for k, v in res.symbols.items()}
    org = sym["START"]
    cut = sym["TAPEEND"] - org
    return org, bytes(res.data[:cut]), org + len(res.data)


def header(name, link):
    """Name (last char bit 7), length field (patched later), link."""
    raw = name.encode("ascii")
    return bytearray(raw[:-1] + bytes([raw[-1] | 0x80]) + w16(0)
                     + w16(link) + bytes([len(raw)]))


def dictionary(org, img):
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
    lfa1 = word(NAME, FORTH_LINK, DOCOLON, thread)
    body_at = DICT_START + len(out) + len(CODE_NAME) + 7
    if body_at != org:
        raise SystemExit("rogace.asm ORG must be $%04X (it is $%04X)"
                         % (body_at, org))
    lfa2 = word(CODE_NAME, lfa1, DOBODY, img)
    return bytes(out), lfa2


def build_files():
    org, img, ram_end = game_image()
    data, lfa = dictionary(org, img)
    end = DICT_START + len(data)
    if ram_end > 0x7E00:                     # game stack: $7F00 down
        raise SystemExit("ROGACE RAM cells overrun the 16K pack")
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
    tap_path = os.path.join(args.out_dir, "rogace.tap")
    tzx_path = os.path.join(args.out_dir, "rogace.tzx")
    with open(tap_path, "wb") as fh:
        fh.write(tap)
    with open(tzx_path, "wb") as fh:
        fh.write(tape.tap_to_tzx(tap))
    print("%s: dictionary $%04X-$%04X (%d bytes)"
          % (tap_path, DICT_START, DICT_START + len(data) - 1, len(data)))
    print(tzx_path)


if __name__ == "__main__":
    main()
