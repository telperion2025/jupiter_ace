# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Type text into the emulated Ace, frame by frame (no tkinter).

The front-end uses this for Edit > Paste and for the program library,
which types ``LOAD COILS`` and ``RUN`` for you.  It drives the Ace's
own keyboard matrix, exactly as a person at the keys would, so it works
with any ROM.

Typing has to wait for the Ace: keys pressed while Forth is compiling a
line, or while a tape loads, would be lost.  The typer learns where the
ROM sits while it waits at the prompt (the program counter at the end
of each frame, sampled just after boot) and waits for the machine to
come back there before it types the next line.  That needs no
knowledge of the ROM, so the stock ROM, SYNTON and SYNTON+ all work.

A script is a list of steps:

  ("learn",)        wait until the idle loop has been learned
  ("ready",)        wait until the Ace is back at the prompt
  ("type", text)    press each key of ``text`` (``\\r`` is ENTER)
  ("loaded", name)  wait for a tape to play and stop again (LOAD done)
  ("wait", frames)  just let the machine run
  ("note", text)    post ``text`` as the typer's message
"""

from collections import deque

from ace.frontend import translate

# Frames a key is held, and left up before the next one.  Both ROMs
# read the keyboard once a frame; four and four is reliable for both,
# including the same key twice ("LOOP").
KEY_DOWN_FRAMES = 4
KEY_UP_FRAMES = 4

# Frames after a cold boot before the prompt is certainly up.
BOOT_FRAMES = 110
# Frames sampled to learn the idle loop.
LEARN_FRAMES = 12
# Consecutive idle frames that count as "back at the prompt".
READY_FRAMES = 3
# A LOAD that never starts the tape has failed (no tape, wrong name
# typed, or an error before the loader): give up after this long.
LOAD_START_FRAMES = 400

# SYNTON's line editor takes 31 characters a line; the stock ROM's
# takes as many as fit on the screen.
SYNTON_LINE = 31

ERR_NO = 0x3C3D           # Ace system variable: $FF means no error


def typeable(ch: str) -> bool:
    """True if ``ch`` has an Ace key (or is a line break)."""
    return ch in "\r\n" or translate(ch) is not None


def paste_lines(text: str, max_len: int = 0):
    """Split pasted text into lines the Ace's editor will take.

    Tabs become spaces, characters with no Ace key are dropped, blank
    lines are skipped.  With ``max_len`` (SYNTON's 31), a longer line is
    broken at spaces: Forth reads words, not lines, so a colon
    definition carries on over the break.  A single word longer than
    the limit is left whole (the editor will refuse it, as it would
    from the keyboard).
    """
    out = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = "".join(ch for ch in raw.replace("\t", " ")
                       if translate(ch) is not None).strip()
        if not line:
            continue
        if not max_len or len(line) <= max_len:
            out.append(line)
            continue
        cur = ""
        for word in line.split():
            if cur and len(cur) + 1 + len(word) > max_len:
                out.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}" if cur else word
        if cur:
            out.append(cur)
    return out


def paste_script(text: str, max_len: int = 0):
    """Steps that type ``text`` a line at a time, waiting in between."""
    steps = []
    for line in paste_lines(text, max_len):
        steps += [("ready",), ("type", line + "\r")]
    return steps


class AutoTyper:
    """Runs a typing script; ``frame`` is called once per emulated frame.

    ``tape_state`` is a callable returning "playing" while a tape plays
    into the EAR line, else anything else.  The typer's ``message`` is a
    short line for the status bar; ``done``/``failed`` tell the caller
    how the last script ended.
    """

    def __init__(self, tape_state=None) -> None:
        self.steps = deque()
        self.tape_state = tape_state or (lambda: "idle")
        self.idle_pcs = set()
        self.message = ""
        self.failed = False
        self._pending = deque()      # ("down"|"up", keys, frames)
        self._wait = 0
        self._count = 0
        self._seen_play = False

    # ---- control --------------------------------------------------------
    @property
    def busy(self) -> bool:
        return bool(self.steps or self._pending)

    def run(self, steps) -> None:
        """Queue a script after whatever is already running."""
        self.failed = False
        self.steps.extend(steps)

    def cancel(self, machine=None) -> None:
        """Stop typing; let go of any key the typer holds."""
        for kind, keys, _n in self._pending:
            if kind == "up" and machine is not None:
                for k in keys:
                    machine.bus.key_up(k)
        self._pending.clear()
        self.steps.clear()
        self._count = 0

    # ---- per frame --------------------------------------------------------
    def frame(self, machine) -> None:
        # Learn the prompt's idle loop just after every cold boot, by
        # itself: a paste or a launch later needs it.
        if BOOT_FRAMES <= machine.frames < BOOT_FRAMES + LEARN_FRAMES:
            self.idle_pcs.add(machine.cpu.pc)
        if self._pending:
            self._key_frame(machine)
            return
        while self.steps:
            if not self._step(machine):
                return               # step still waiting
            self.steps.popleft()
            self._count = 0
            if self._pending:
                return               # a key went down this frame

    def _key_frame(self, machine) -> None:
        kind, keys, n = self._pending[0]
        if n > 0:
            self._pending[0] = (kind, keys, n - 1)
            return
        self._pending.popleft()
        if kind == "up":
            for k in reversed(keys):
                machine.bus.key_up(k)
        elif kind == "down":
            for k in keys:
                machine.bus.key_down(k)

    def _idle(self, machine) -> bool:
        return machine.cpu.pc in self.idle_pcs

    def _step(self, machine) -> bool:
        """Advance the head step; True when it has finished."""
        step = self.steps[0]
        op = step[0]
        if op == "learn":
            return machine.frames >= BOOT_FRAMES + LEARN_FRAMES
        if op == "ready":
            if not self.idle_pcs:    # never learned: wait a second
                self._count += 1
                return self._count >= 50
            self._count = self._count + 1 if self._idle(machine) else 0
            return self._count >= READY_FRAMES
        if op == "wait":
            self._count += 1
            return self._count >= step[1]
        if op == "note":
            self.message = step[1]
            return True
        if op == "type":
            for ch in step[1]:
                keys = translate("\r" if ch == "\n" else ch)
                if not keys:
                    continue
                self._pending.append(("down", keys, 0))
                self._pending.append(("up", keys, KEY_DOWN_FRAMES - 1))
                self._pending.append(("gap", (), KEY_UP_FRAMES - 1))
            if self._pending:
                self._key_frame(machine)   # first key goes down now
            return True
        if op == "loaded":
            playing = self.tape_state() == "playing"
            if playing:
                self._seen_play = True
                self._count = 0
                return False
            if self._seen_play:
                self._seen_play = False
                return True
            self._count += 1
            if self._count >= LOAD_START_FRAMES:
                self.message = (f"{step[1]}: the tape didn't start - is "
                                "the right tape inserted?")
                self.failed = True
                self.steps.clear()
                return False
            return False
        if op == "check":
            # After a LOAD: the ROM's error number is $FF when it went well.
            err = machine.bus.read(ERR_NO)
            if err != 0xFF and err != 0:
                self.message = f"{step[1]}: the Ace reported ERROR {err}"
                self.failed = True
                self.steps.clear()
                return False
            return True
        raise ValueError(f"unknown typing step {op!r}")
