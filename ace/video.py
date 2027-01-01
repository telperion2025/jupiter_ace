# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Jupiter Ace video renderer (Stage 2, headless / stdlib-only).

The Ace's video path is pure TTL (no ULA): the screen store addresses a
glyph in the RAM-resident character generator, each glyph byte is one
dot-row, and bit 7 of a screen byte selects inverse video.  [C]

    screen byte:  bit 7    = inverse video
                  bits 0-6 = glyph 0..127
    glyph byte:   bit 7    = leftmost pixel (of 8)

`frame_glyphs` exposes the rendering inputs (tests / debugging);
`frame_bytes` renders to a 256x192 buffer of 8-bit grey values
(0 = black, 255 = white), one byte per pixel, ready for the frontend
(pygame `image.frombuffer(..., 'P')` with a 2-colour palette).
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from ace.memory import AceBus

SCREEN_COLS = 32
SCREEN_ROWS = 24
PIX_W, PIX_H = SCREEN_COLS * 8, SCREEN_ROWS * 8   # 256 x 192

# _PIX[b] = the 8 one-byte-pixels shown by glyph-row byte b (1 = white).
def _build_pix() -> list:
    pix = []
    for b in range(256):
        row = bytearray(8)
        for i in range(8):
            row[i] = 255 if (b << i) & 0x80 else 0
        pix.append(bytes(row))
    return pix

_PIX = _build_pix()


def frame_cells(bus: "AceBus") -> list:
    """The 32x24 screen codes with inverse bit applied to the glyphs.

    Returns 24 rows of 32 (code, glyph_bytes) tuples; in `glyph_bytes`
    the glyph has already been XORed with 0xFF for inverse cells.
    """
    text = bus.screen_text()
    out = []
    for r in range(SCREEN_ROWS):
        row = []
        for c in range(SCREEN_COLS):
            code = text[r * SCREEN_COLS + c]
            g = bus.glyph(code & 0x7F)
            if code & 0x80:
                g = bytes(x ^ 0xFF for x in g)
            row.append((code, g))
        out.append(row)
    return out


def frame_bytes(bus: "AceBus") -> bytes:
    """256x192 pixel bytes (8bpp grey, 0/255) for one frame."""
    cells = frame_cells(bus)
    # Expand each glyph row to 8 pixel bytes via the 256-entry LUT.
    lines = []
    for row in cells:
        # 8 pixel rows of the character row, each 256 pixels wide.
        rowlines = [[] for _ in range(8)]
        for _code, g in row:
            for y in range(8):
                rowlines[y].append(_PIX[g[y]])
        for y in range(8):
            lines.append(b"".join(rowlines[y]))
    return b"".join(lines)
