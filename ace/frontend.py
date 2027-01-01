# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Pygame frontend for the Jupiter Ace emulator (Stage 2).

pygame is imported lazily (only in ``main``), so the core, the renderer
and this module's logic all run headless on a stdlib-only install;
``python -m ace.frontend <rom.bin>`` on a machine with pygame opens the
window.

Host-key mapping: printable ASCII maps to the Ace matrix (see
ace.memory.AceBus.KEY_MATRIX); uppercase letters go through SHIFT;
punctuation goes through SYMBOL SHIFT, using the symbol layer recovered
empirically from the real ROM's scan tables.  The Ace simply has no
separate backspace/delete key (Forth is word-based editing), so host
Backspace is ignored.

Usage:
    python -m ace.frontend rom.bin [--scale 2] [--ram 0]
"""

import argparse
import hashlib
import sys

from ace.machine import AceMachine
from ace.video import PIX_W, PIX_H, frame_bytes

# ---------------------------------------------------------------------------
# Host keyboard -> Ace matrix
# ---------------------------------------------------------------------------

# Symbol-shift layer [C, empirically recovered 2026-11]: host char ->
# Ace key held with SYMBOL.
SYMBOL_KEYS = {
    "/": "V", "^": "H", "[": "Y", "&": "6", "%": "5", ">": "T", "}": "G",
    "?": "C", "*": "B", "-": "J", "]": "U", "'": "7", "$": "4", "<": "R",
    "{": "F", "`": "X", ",": "N", "+": "K", "(": "8", "#": "3", "\\": "D",
    ":": "Z", ".": "M", "=": "L", ";": "O", ")": "9", "@": "2", "|": "S",
    "\xa9": "I",          # Latin-1 copyright sign -> SYM+I
    "!": "1", '"': "P", "_": "0",
}

# Keys that mean "nothing else held" translations.
_SPACE = " "
_ENTER = "\r"


def translate(unicode_char: str):
    """Map one host character to a tuple of Ace key names, or None."""
    if len(unicode_char) != 1:
        return None
    ch = unicode_char
    if ch == _SPACE:
        return ("SPACE",)
    if ch in ("\r", "\n"):
        return ("ENTER",)
    if ch in SYMBOL_KEYS:
        return ("SYMBOL", SYMBOL_KEYS[ch])
    if "a" <= ch <= "z":
        return (ch.upper(),)
    if "A" <= ch <= "Z":
        return ("SHIFT", ch)
    if "0" <= ch <= "9":
        return (ch,)
    return None


# ---------------------------------------------------------------------------
# Display backends
# ---------------------------------------------------------------------------

class PygameDisplay:
    """The real window (constructed only when pygame exists)."""

    def __init__(self, scale: int = 2) -> None:
        import pygame  # lazy: headless boxes never reach this line

        pygame.init()
        pygame.display.set_caption("Jupiter Ace")
        self.w = PIX_W * scale
        self.h = PIX_H * scale
        self.screen = pygame.display.set_mode((self.w, self.h))
        self.clock = pygame.time.Clock()
        # Greyscale palette: pixel value 0 = black, 255 = white.
        self.palette = [(i, i, i) for i in range(256)]
        self.fps = 50
        self._pygame = pygame

    def pump(self):
        """Yield ('down'|'up', unicode) events; 'quit' ends the loop."""
        pygame = self._pygame
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                yield ("quit", "")
            elif ev.type == pygame.KEYDOWN:
                yield ("down", ev.unicode)
            elif ev.type == pygame.KEYUP:
                yield ("up", ev.unicode)

    def blit(self, pixels: bytes) -> None:
        pygame = self._pygame
        img = pygame.image.frombuffer(pixels, (PIX_W, PIX_H), "P")
        img.set_palette(self.palette)
        scaled = pygame.transform.scale(img, (self.w, self.h))
        self.screen.blit(scaled, (0, 0))
        pygame.display.flip()
        self.clock.tick(self.fps)


class StubDisplay:
    """Headless backend for tests: feeds scripted events, captures frames."""

    def __init__(self) -> None:
        self.events = []          # list of ('down'|'up'|'quit', char)
        self.frames = []          # captured pixel buffers

    def pump(self):
        while self.events:
            yield self.events.pop(0)

    def blit(self, pixels: bytes) -> None:
        self.frames.append(pixels)
        if len(self.frames) > 300:
            self.frames.pop(0)


# ---------------------------------------------------------------------------
# Main loop (backend-agnostic, fully testable headless)
# ---------------------------------------------------------------------------

def run(machine: AceMachine, display, max_frames: int = 0) -> int:
    """Run the machine at 50 Hz until quit or max_frames.

    Held-key bookkeeping lives on the machine object so repeated calls
    (e.g. scripted tests) behave like one continuous session.
    Returns the number of frames executed.
    """
    held = getattr(machine, "_host_held", None)
    if held is None:
        held = machine._host_held = []
    frames = 0
    running = True
    while running:
        for kind, ch in display.pump():
            if kind == "quit":
                running = False
            keys = translate(ch) if ch else None
            if kind == "down" and keys:
                for k in keys:
                    if k not in held:
                        machine.bus.key_down(k)
                        held.append(k)
            elif kind == "up" and keys:
                for k in keys:
                    if k in held:
                        machine.bus.key_up(k)
                        held.remove(k)
        machine.run_frame()
        frames += 1
        display.blit(frame_bytes(machine.bus))
        if max_frames and frames >= max_frames:
            running = False
    return frames


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Jupiter Ace (pygame frontend)")
    ap.add_argument("rom", help="8 KB ROM image, e.g. build/synthetic.rom or resources/ROM/ace.rom")
    ap.add_argument("--scale", type=int, default=2, help="window scale (default 2)")
    ap.add_argument("--ram", type=int, default=0, choices=(0, 16, 32, 48),
                    help="RAM pack size in KB (default none)")
    args = ap.parse_args(argv)

    with open(args.rom, "rb") as fh:
        rom = fh.read()
    digest = hashlib.md5(rom).hexdigest()
    if digest != "db6efdfd82cebdfbb493d85b1a5efc3c":
        print(f"warning: ROM md5 {digest} is not the standard Ace set",
              file=sys.stderr)

    machine = AceMachine(rom, ram_pack_kb=args.ram)
    backend = PygameDisplay(scale=args.scale)
    run(machine, backend)
    return 0


if __name__ == "__main__":
    sys.exit(main())
