#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Build the SYNTON 8 KB development image.

The release image is frozen; this variant adds the dev editor (insert mode,
stock cursor tiles, caps/graphics/inverse, up/down) and stores a compressed
font at $1D00 so the extra code still fits in 8 KB.

Usage: python3 tools/build_8k_dev.py [--out build/synthetic-dev.rom]
"""
import argparse
import hashlib
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from tools.asm import assemble_file  # noqa: E402

SIZE = 8192


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(
        ROOT, "build", "synthetic-dev.rom"))
    ap.add_argument("--sym", default=os.path.join(
        ROOT, "build", "synthetic-dev.sym"))
    args = ap.parse_args(argv)

    res = assemble_file(os.path.join(ROOT, "src", "romdev.asm"))
    end = res.origin + len(res.data)
    if end > SIZE:
        print(f"error: dev image ends at ${end:04X}, past 8 KB",
              file=sys.stderr)
        return 1
    image = bytes(res.data) + bytes(SIZE - len(res.data))
    with open(args.out, "wb") as fh:
        fh.write(image)
    with open(args.sym, "w") as fh:
        for name, value in sorted(res.symbols.items(), key=lambda kv: kv[1]):
            fh.write(f"{value:04X} {name}\n")
    print(f"{args.out}: {len(image)} bytes, md5 {hashlib.md5(image).hexdigest()}")
    print(f"{args.sym}: {len(res.symbols)} symbols")
    return 0


if __name__ == "__main__":
    sys.exit(main())
