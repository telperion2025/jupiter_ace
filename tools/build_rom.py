#!/usr/bin/env python3
"""Build driver for the synthetic ROM (SYNTON M1).

Assembles a source tree with tools/asm.py, enforces the image size, and
writes the image plus listing, symbols, pin map and the 2x4K stock-socket
split.  Deterministic: `--check` reassembles and compares.

Usage
-----
    python3 tools/build_rom.py src/selftest.asm --out build/selftest.bin \
            --size 0
    python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
            --size 8192 --split --check

Exit status is non-zero on any error, including a size mismatch.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))

from tools.asm import AsmError, assemble_file  # noqa: E402


def _write(path: str, data: bytes):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def _write_text(path: str, text: str):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def _map_text(res) -> str:
    rows = [f"{v:04X} {n}" for n, v in
            sorted(res.symbols.items(), key=lambda kv: (kv[1], kv[0]))]
    return "\n".join(rows) + ("\n" if rows else "")


def build(source: str, out: str, size: int = 8192, fill: int = 0,
          pad: bool = False, org: int = 0, lst: str = "",
          sym: str = "", mapfile: str = "", split: bool = False,
          check: bool = False) -> int:
    try:
        res = assemble_file(source, origin=org, fill=fill)
    except AsmError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    data = bytes(res.data)
    if size:
        if len(data) < size:
            if not pad:
                print(f"error: image is {len(data)} bytes, expected {size} "
                      f"(use --pad to fill)", file=sys.stderr)
                return 1
            data = data + bytes([fill]) * (size - len(data))
        elif len(data) > size:
            print(f"error: image is {len(data)} bytes, exceeds {size}",
                  file=sys.stderr)
            return 1

    if check:
        try:
            again = bytes(assemble_file(source, origin=org, fill=fill).data)
        except AsmError as exc:
            print(f"error (rebuild): {exc}", file=sys.stderr)
            return 1
        if again != bytes(res.data):
            print("error: non-deterministic build", file=sys.stderr)
            return 1
        if os.path.exists(out):
            with open(out, "rb") as fh:
                if fh.read() != data:
                    print(f"error: {out} is out of date", file=sys.stderr)
                    return 1

    _write(out, data)
    if lst:
        _write_text(lst, res.listing_text())
    if sym:
        _write_text(sym, res.symbol_text())
    if mapfile:
        _write_text(mapfile, _map_text(res))
    if split:
        if len(data) != 0x2000:
            print("error: --split needs an 8192-byte image", file=sys.stderr)
            return 1
        root, ext = os.path.splitext(out)
        _write(f"{root}-a{ext or '.rom'}", data[:0x1000])
        _write(f"{root}-b{ext or '.rom'}", data[0x1000:])

    md5 = hashlib.md5(data).hexdigest()
    print(f"{out}: {len(data)} bytes, md5 {md5}")
    if res.origin:
        print(f"  origin ${res.origin:04X}, "
              f"{len(res.symbols)} symbols")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="SYNTON ROM build driver")
    ap.add_argument("source")
    ap.add_argument("--out", default="build/synthetic.rom")
    ap.add_argument("--size", default="8192",
                    help="required image size in bytes (0 = any)")
    ap.add_argument("--fill", default="0")
    ap.add_argument("--pad", action="store_true",
                    help="pad a short image with --fill")
    ap.add_argument("--org", default="0")
    ap.add_argument("--lst", default="")
    ap.add_argument("--sym", default="")
    ap.add_argument("--map", default="")
    ap.add_argument("--split", action="store_true",
                    help="write 2x4K stock-socket halves")
    ap.add_argument("--check", action="store_true",
                    help="verify a deterministic, up-to-date build")
    args = ap.parse_args(argv)
    try:
        size = int(args.size, 0)
        fill = int(args.fill, 0)
        org = int(args.org, 0)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return build(args.source, args.out, size=size, fill=fill, pad=args.pad,
                 org=org, lst=args.lst, sym=args.sym, mapfile=args.map,
                 split=args.split, check=args.check)


if __name__ == "__main__":
    sys.exit(main())
