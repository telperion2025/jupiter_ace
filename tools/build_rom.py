#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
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

from tools.asm import AsmError, assemble_file, eval_expr  # noqa: E402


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


def load_pins(path: str, symbols):
    """Parse `PIN <addr>, <expr> [; name]` lines into (addr, value, name)."""
    import re
    pins = []
    with open(path) as fh:
        for n, line in enumerate(fh, 1):
            code, _, comment = line.partition(";")
            code = code.strip()
            if not code:
                continue
            m = re.match(r"^PIN\s+(\S+?)\s*,\s*(\S+)\s*$", code, re.I)
            if not m:
                raise AsmError(f"{path}:{n}: bad PIN line: {line.strip()}")
            try:
                addr = eval_expr(m.group(1), symbols, 0, strict=True)
                value = eval_expr(m.group(2), symbols, 0, strict=True)
            except AsmError as exc:
                raise AsmError(f"{path}:{n}: {exc}")
            pins.append((addr & 0xFFFF, value & 0xFFFF,
                         comment.strip()))
    return pins


def apply_pins(data: bytes, pins, used) -> tuple:
    """Write the two-byte cells; `used` is [(addr, length)] of emitted code."""
    buf = bytearray(data)
    occupied = set()
    for addr, length in used:
        occupied.update(range(addr, addr + length))
    seen = set()
    for addr, value, name in pins:
        cells = {addr, addr + 1}
        if cells & occupied:
            raise AsmError(f"pin ${addr:04X} ({name}) overlaps emitted code")
        if cells & seen:
            raise AsmError(f"pin ${addr:04X} ({name}) overlaps another pin")
        if addr + 1 >= len(buf):
            raise AsmError(f"pin ${addr:04X} is outside the image")
        seen |= cells
        buf[addr] = value & 0xFF
        buf[addr + 1] = (value >> 8) & 0xFF
    return bytes(buf)


def _pin_map_text(pins, symbols) -> str:
    rev = {v: k for k, v in symbols.items()}
    rows = []
    for addr, value, name in pins:
        sym = rev.get(value, f"${value:04X}")
        rows.append(f"{addr:04X} {sym} {name}".rstrip())
    return "\n".join(rows) + ("\n" if rows else "")


def build(source: str, out: str, size: int = 8192, fill: int = 0,
          pad: bool = False, org: int = 0, lst: str = "",
          sym: str = "", mapfile: str = "", split: bool = False,
          check: bool = False, pins: str = "", pinmap: str = "") -> int:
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

    pin_list = []
    if pins:
        used = [(e.address, len(e.bytes_)) for e in res.listing
                if e.address is not None and e.bytes_]
        try:
            pin_list = load_pins(pins, res.symbols)
            data = apply_pins(data, pin_list, used)
        except AsmError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    if check:
        try:
            again_res = assemble_file(source, origin=org, fill=fill)
            again = bytes(again_res.data)
            if size and len(again) < size:
                again += bytes([fill]) * (size - len(again))
            if pin_list:
                used = [(e.address, len(e.bytes_)) for e in again_res.listing
                        if e.address is not None and e.bytes_]
                again = apply_pins(again, pin_list, used)
        except AsmError as exc:
            print(f"error (rebuild): {exc}", file=sys.stderr)
            return 1
        if again != data:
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
    if pinmap:
        _write_text(pinmap, _pin_map_text(pin_list, res.symbols))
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
    ap.add_argument("--pins", default="",
                    help="PIN file of stock-address code fields")
    ap.add_argument("--pinmap", default="",
                    help="write the applied pin map")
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
                 split=args.split, check=args.check, pins=args.pins,
                 pinmap=args.pinmap)


if __name__ == "__main__":
    sys.exit(main())
