#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Headless driver for the Gorillas probes and acceptance runs.

The Ace's editor owns the bottom line of video RAM (0x26E0-0x26FF) and the
parser reads a logical line from L_HALF+1.  Rather than typing 32 keys per
line (which is slow and depends on debounce timing), we write the line into
the input buffer and press only ENTER, reproducing the editor state exactly:
text, then the 0xA0 cursor glyph at CURSOR, with ENDBUF one past it.  The
ROM's DEL-CURSOR then erases the glyph and LINE interprets the text.

Everything else is the real ROM doing the real work: no shortcuts in the
interpreter, compiler or tape code.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from ace.machine import AceMachine            # noqa: E402
from ace.video import frame_bytes            # noqa: E402

ROM_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"

# System variables (ROM listing, docs/jupiter-ace/design-spec.md §3).
INSCRN = 0x3C1E
CURSOR = 0x3C20
ENDBUF = 0x3C22
L_HALF = 0x3C24
STATIN = 0x3C28
STKBOT = 0x3C37
SPARE = 0x3C3B
ERR_NO = 0x3C3D
FLAGS = 0x3C3E

BUF = 0x26E0
CURSOR_GLYPH = 0xA0
LINE_MAX = 30          # 31 buffer bytes minus the leading zero

SCREEN_COLS, SCREEN_ROWS = 32, 24
PIX_W, PIX_H = 256, 192

# The QUERY wait loop: the machine is idle here, waiting for a key.
QUERY_PC = (0x059B, 0x059D)


def load_rom(path):
    rom = open(path, "rb").read()
    import hashlib
    md5 = hashlib.md5(rom).hexdigest()
    if md5 != ROM_MD5:
        print(f"warning: ROM md5 {md5} is not the standard Ace set",
              file=sys.stderr)
    return rom


class Ace:
    """A booted Ace plus the line-injection tooling the probes share."""

    def __init__(self, rom, ram_pack_kb=0, boot_frames=120):
        self.m = AceMachine(rom, ram_pack_kb=ram_pack_kb)
        self.m.run(boot_frames)

    # ---- system variables ------------------------------------------------
    def read16(self, addr):
        return self.m.bus.read(addr) | (self.m.bus.read(addr + 1) << 8)

    def write16(self, addr, value):
        self.m.bus.write(addr, value & 0xFF)
        self.m.bus.write(addr + 1, (value >> 8) & 0xFF)

    @property
    def err(self):
        return self.m.bus.read(ERR_NO)

    @property
    def here(self):
        return self.read16(STKBOT)

    @property
    def spare(self):
        return self.read16(SPARE)

    def free_bytes(self):
        ramtop = self.read16(0x3C18)      # RAMTOP (0x4000 stock, 0x8000 +16K)
        return ramtop - self.spare

    # ---- input -----------------------------------------------------------
    def idle(self):
        return self.m.cpu.pc in QUERY_PC

    def wait_idle(self, max_frames=20000):
        for _ in range(max_frames):
            if self.idle():
                return True
            self.m.run(1)
        return False

    def inject(self, line, settle=12):
        """Feed one logical line to the interpreter via the input buffer."""
        self.feed(line, settle)
        self.wait_idle()

    def feed(self, line, settle=12):
        """Feed a line and press ENTER without waiting for the prompt."""
        text = line[:LINE_MAX]
        for i in range(32):
            self.m.bus.write(BUF + i, 0x20)
        self.m.bus.write(BUF, 0x00)
        for i, ch in enumerate(text):
            self.m.bus.write(BUF + 1 + i, ord(ch))
        end = BUF + 1 + len(text)
        self.m.bus.write(end, CURSOR_GLYPH)
        self.write16(INSCRN, BUF)
        self.write16(CURSOR, end)
        self.write16(ENDBUF, end + 1)
        self.m.bus.key_down("ENTER")
        self.m.run(6)
        self.m.bus.key_up("ENTER")
        self.m.run(settle)

    def define(self, *lines):
        """Inject a multi-line definition and raise on error."""
        for line in lines:
            if len(line) > LINE_MAX:
                raise ValueError(f"line too long ({len(line)}): {line!r}")
            self.inject(line)
            if self.err != 0xFF:
                raise RuntimeError(
                    f"ROM error {self.err} on line {line!r}")

    # ---- output ----------------------------------------------------------
    def screen(self):
        return bytes(self.m.bus.screen_text())

    def text(self):
        return "".join(chr(b) if 32 <= b < 127 else " "
                       for b in self.screen())

    def lines(self):
        t = self.text()
        return [t[r * 32:(r + 1) * 32] for r in range(24)]

    def ink_bbox(self):
        g = frame_bytes(self.m.bus)
        xs = [x for y in range(PIX_H) for x in range(PIX_W)
              if g[y * PIX_W + x]]
        ys = [y for y in range(PIX_H) for x in range(PIX_W)
              if g[y * PIX_W + x]]
        if not xs:
            return None
        return (min(xs), min(ys), max(xs), max(ys))

    def svg(self, path, scale=3):
        """Write the current frame as a crisp white-on-black SVG."""
        g = frame_bytes(self.m.bus)
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{PIX_W * scale}" height="{PIX_H * scale}" '
            f'viewBox="0 0 {PIX_W} {PIX_H}" shape-rendering="crispEdges">',
            '<rect width="256" height="192" fill="#000000"/>',
        ]
        for y in range(PIX_H):
            x = 0
            while x < PIX_W:
                if g[y * PIX_W + x]:
                    x0 = x
                    while x < PIX_W and g[y * PIX_W + x]:
                        x += 1
                    parts.append(
                        f'<rect x="{x0}" y="{y}" width="{x - x0}" '
                        f'height="1" fill="#ffffff"/>')
                else:
                    x += 1
        parts.append("</svg>")
        with open(path, "w") as fh:
            fh.write("\n".join(parts))
        return sum(1 for b in g if b)

    def chunky_art(self, rows=46):
        """Render the 64x46 chunky grid as ASCII (y=0 at the bottom)."""
        g = frame_bytes(self.m.bus)
        out = []
        for cy in range(rows - 1, -1, -1):
            line = ""
            for cx in range(64):
                px = cx * 4 + 2
                py = 186 - cy * 4
                if 0 <= py < PIX_H:
                    line += "#" if g[py * PIX_W + px] else "."
                else:
                    line += "."
            out.append(line)
        return "\n".join(out)

    def ascii_art(self, rows=24, cols=32):
        """The screen as mosaic-aware ASCII (# = lit quadrant)."""
        out = []
        s = self.screen()
        for r in range(rows):
            line = ""
            for c in range(cols):
                raw = s[r * 32 + c]
                code = raw & 0x7F
                if 0x10 <= code <= 0x17:
                    lit = (code != 0x10) ^ bool(raw & 0x80)
                    line += "#" if lit else "."
                elif 0x41 <= code <= 0x5A:
                    line += chr(code)
                elif 0x30 <= code <= 0x39:
                    line += chr(code)
                else:
                    line += " "
            out.append(line)
        return "\n".join(out)
