# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Draw the Mac app icon (macos/icon.png, 1024x1024) from SYNTON's font.

Boots build/synthetic.rom headless and paints "ACE" with the Ace's own
glyphs, white on black like the real display, with a flashing-cursor
block after it.  Stdlib only (zlib PNG writer), deterministic.

    python3 macos/make_icon.py
"""

import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SIZE = 1024
MARGIN = 100            # transparent edge, like other macOS icons
RADIUS = 180            # rounded-square corner


def png(width, height, rgba_rows) -> bytes:
    raw = b"".join(b"\x00" + bytes(r) for r in rgba_rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def main() -> int:
    from ace.machine import AceMachine
    with open(os.path.join(ROOT, "build", "synthetic.rom"), "rb") as fh:
        m = AceMachine(fh.read())
    m.run(60)
    glyphs = [m.bus.glyph(ord(c)) for c in "ACE"]
    glyphs.append(bytes([0xFF] * 8))           # cursor block
    # 4 cells of 8 px; one Ace pixel = SCALE icon pixels.
    scale = 24
    text_w, text_h = 4 * 8 * scale, 8 * scale
    x0 = (SIZE - text_w) // 2
    y0 = (SIZE - text_h) // 2

    def lit(x, y):
        gx, gy = (x - x0) // scale, (y - y0) // scale
        if not (0 <= gx < 32 and 0 <= gy < 8) or x < x0 or y < y0:
            return False
        return bool(glyphs[gx // 8][gy] & (0x80 >> (gx % 8)))

    def inside(x, y):
        lo, hi = MARGIN, SIZE - MARGIN - 1
        if not (lo <= x <= hi and lo <= y <= hi):
            return False
        cx = min(max(x, lo + RADIUS), hi - RADIUS)
        cy = min(max(y, lo + RADIUS), hi - RADIUS)
        return (x - cx) ** 2 + (y - cy) ** 2 <= RADIUS ** 2

    rows = []
    for y in range(SIZE):
        row = bytearray()
        for x in range(SIZE):
            if not inside(x, y):
                row += b"\x00\x00\x00\x00"
            elif lit(x, y):
                row += b"\xff\xff\xff\xff"
            else:
                row += b"\x10\x10\x10\xff"
        rows.append(row)
    out = os.path.join(ROOT, "macos", "icon.png")
    with open(out, "wb") as fh:
        fh.write(png(SIZE, SIZE, rows))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
