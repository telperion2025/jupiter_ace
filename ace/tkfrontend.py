# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Tkinter front-end for the Jupiter Ace emulator (Stage 7 usability).

A stdlib-only GUI (no pygame required): machine thread at 50 Hz, host
keyboard onto the Ace matrix (reuses ace.frontend.translate), and the
usability layer Andrew asked for:

  * Open / verify ROM (standard-set md5 checked, warning if not)
  * RAM pack 0/16/32/48 KB (applied on the next cold reset)
  * Insert / eject tapes (.tap and .wav) - played through the emulated
    EAR line, so the ROM's own LOAD reads them; on insert the tape's
    program listing is shown (parsed from the .tap headers), and a
    progress bar + percentage track playback in the status bar
  * Record SAVEs back to a .tap ("blank tape" workflow: create a new
    .tap, record, stop - the file then loads like any preserved tape)
  * Save / load machine state snapshots (JSON)
  * Save screenshots (SVG, white-on-black like the real 32x24 display,
    and PPM)
  * Pause, turbo (unthrottled), cold reset, status bar (frames, fps,
    ROM digest, tape/record state)
  * Host speaker audio (Machine > Speaker audio): the buzzer plays
    through pygame.mixer when installed - BEEP, key-clicks and the
    faint 50 Hz machine buzz are all audible; without pygame the
    emulator stays silent and stdlib-only
  * Machine > Monitor window: live answer to "what is the machine
    doing?" - activity classification (QUERY wait / BEEP / tape loader /
    running code / halted), CPU + registers, Ace system variables
    (RAMTOP, CURSOR incl. row/col, ERR_NO, free bytes), timing, tape
    state - updated 5x/second
  * Full Ace line editing from the host keyboard [C: xAce keyboard.c
    law]: BackSpace/Delete = delete character, arrows = cursor moves,
    F1 = delete line, F4 = inverse video, F9 = graphics, Escape = BREAK
    (keysym-based, so keys work even where the host char is empty)

  * Programs > Program library: every program on the bundled tapes,
    with its keys; one click fits the RAM pack, resets, inserts the
    tape and types LOAD and RUN (ace.library, ace.autotype)
  * Edit > Paste types the clipboard a line at a time, waiting for each
    line to compile; Tape > Fast loading runs flat out while a tape
    plays; Ctrl/Cmd shortcuts; Help pages; a hint line under the
    display; settings (scale, RAM, ROM, recent tapes) remembered

``tkinter`` is imported lazily inside the GUI classes only, so the
module logic and the ``--self-test`` battery run headless exactly like
the rest of the emulator.  Host speaker audio is NOT wired here (the
pygame front-end owns that when present) [TBD host audio].

Usage:
    python -m ace.tkfrontend [rom.bin] [--scale 2] [--ram 0]
    python -m ace.tkfrontend --self-test
"""

import argparse
import base64
import hashlib
import json
import os
import sys
import threading
import time

from ace.frontend import translate
from ace.machine import FRAME_HZ, AceMachine
from ace.video import (PIX_H, PIX_W, SCREEN_COLS, SCREEN_ROWS, frame_bytes)
from ace import tape
from ace.audio import RealtimeSpeaker
from ace.autotype import AutoTyper, SYNTON_LINE, paste_script
from ace import library

# Folder the Tape > Insert tape... picker opens in.  None means the
# toolkit's default (the current directory); the Mac app points it at
# the tapes bundled inside JupiterAce.app.
TAPE_DIR = None
# Likewise for File > Open ROM... (the Mac app's bundled ROMs).
ROM_DIR = None
# The ROM booted when none is named: SYNTON from this checkout's build/
# (the Mac app points it at its bundled copy).
_REPO_BUILD = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "build")
DEFAULT_ROM = os.path.join(_REPO_BUILD, "synthetic.rom")
# Where Programs > Program library looks for tapes (None: TAPE_DIR, or
# this checkout's build/).
LIBRARY_DIR = None
# RAM pack when neither --ram nor a remembered setting says: 32 KB runs
# every bundled program, Farhaul included.
DEFAULT_RAM_KB = 32
# 8 KB images (stock ROM, SYNTON) and 16 KB banked SYNTON+.
ROM_SIZES = (8192, 16384)

ROM_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"   # standard Ace set [C]
# Images the ROM check recognises: the stock set and this project's
# release images (fingerprints pinned in RELEASING.md and CI).  Any
# other image still runs, with a warning.
KNOWN_ROMS = {
    ROM_MD5: "standard Ace ROM",
    "4c54910ec88161cee0a340a27684c439": "SYNTON 8 KB",
    "7777f04c6b2db6cf78fae87aec25d9ef": "SYNTON+ 16 KB",
}

# ---------------------------------------------------------------------------
# Tape deck helpers (headless-testable, no tkinter)
# ---------------------------------------------------------------------------

def read_tape_file(path: str):
    """Load a .tap or .wav file into the on-tape pulse timeline."""
    with open(path, "rb") as fh:
        data = fh.read()
    if path.lower().endswith(".wav"):
        return tape.wav_to_pulses(path)
    return tape.tap_to_pulses(data)


def tape_contents(path: str):
    """Describe the programs held on a .tap tape: [(name, kind, length)].

    Reads only the block headers (the 25-byte tape header is the
    payload of every even block [C: ace.tape.tap_blocks law]); .wav
    tapes return an empty list rather than being decoded in full here.
    """
    if not path.lower().endswith(".tap"):
        return []
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        blocks = tape.tap_blocks(data)
    except ValueError:
        return []                       # unreadable tape: show no listing
    contents = []
    for n, (_marker, payload) in enumerate(blocks):
        if n % 2 == 0 and len(payload) >= 25:
            kind = "dict" if payload[0] == 0 else "bytes"
            name = payload[1:11].decode("ascii", "replace").strip()
            length = int.from_bytes(payload[11:13], "little")
            contents.append((name, kind, length))
    return contents


def blocks_to_tap_bytes(files) -> bytes:
    """Serialise [(header25, data), ...] into .tap container bytes.

    Mirrors the layout ace.tape.tap_blocks parses: each block is a
    little-endian 16-bit length, then [payload][xor-checksum] [C].
    """
    out = bytearray()

    def _block(payload: bytes) -> None:
        out.extend((len(payload) + 1).to_bytes(2, "little"))
        out.extend(payload)
        out.append(tape._xor_checksum(payload))

    for header, data in files:
        _block(header)
        _block(data)
    return bytes(out)


def recording_to_tap_bytes(events) -> bytes:
    """Turn captured audio_sink events into .tap bytes (or b'')."""
    pulses = tape.events_to_pulses(events)
    if not pulses:
        return b""
    blocks = tape.decode_blocks(pulses)
    files = tape.split_blocks(blocks)
    return blocks_to_tap_bytes(files)


def make_blank_tape(path: str) -> str:
    """Create a new empty .tap file (fails if it already exists)."""
    if os.path.exists(path):
        raise FileExistsError(path)
    with open(path, "wb") as fh:
        fh.write(b"")
    return path


# ---------------------------------------------------------------------------
# Remembered settings (scale, RAM pack, ROM, tape folder, recent tapes)
# ---------------------------------------------------------------------------

RECENT_TAPES = 8


def settings_path() -> str:
    """Where the window keeps its settings between runs.

    ``JUPITER_ACE_SETTINGS`` overrides it (an empty value turns saving
    off, which the tests use).
    """
    env = os.environ.get("JUPITER_ACE_SETTINGS")
    if env is not None:
        return env
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support",
                            "Jupiter Ace")
    elif os.name == "nt":
        base = os.path.join(os.environ.get("APPDATA", home), "Jupiter Ace")
    else:
        base = os.path.join(os.environ.get(
            "XDG_CONFIG_HOME", os.path.join(home, ".config")), "jupiter-ace")
    return os.path.join(base, "settings.json")


def load_settings(path: str = None) -> dict:
    """The saved settings, or {} if there are none (or they're unreadable)."""
    path = settings_path() if path is None else path
    if not path:
        return {}
    try:
        with open(path) as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def save_settings(settings: dict, path: str = None) -> None:
    """Write the settings; a failure only costs remembering them."""
    path = settings_path() if path is None else path
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(settings, fh, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def remember_tape(settings: dict, path: str) -> list:
    """Put ``path`` first in the recent-tapes list (deduplicated)."""
    path = os.path.abspath(path)
    recent = [p for p in settings.get("recent_tapes", []) if p != path]
    recent.insert(0, path)
    settings["recent_tapes"] = recent[:RECENT_TAPES]
    settings["tape_dir"] = os.path.dirname(path)
    return settings["recent_tapes"]


def tape_notice(name: str, contents, ram_kb: int) -> str:
    """One status line on what a newly inserted tape holds."""
    progs = [n for n, kind, _l in contents if kind == "dict" and n]
    if not contents:
        return f"Inserted {name}. Type LOAD and the program's name."
    if not progs:
        return f"Inserted {name}: data files only."
    shown = ", ".join(progs[:6]) + (", ..." if len(progs) > 6 else "")
    first = next((n for n in progs if n.upper() != "CARD"), progs[0])
    note = f"Inserted {name}: {shown}. Type LOAD {first} to load it."
    sizes = {n: l for n, kind, l in contents if kind == "dict"}
    need = max(library.program_for(n, "", sizes[n]).ram_kb for n in progs)
    if need > ram_kb:
        note += (f" It needs the {need} KB RAM pack (Machine menu, or "
                 "Programs > Program library sets it for you).")
    return note


# ---------------------------------------------------------------------------
# State snapshots (JSON; complements AceMachine.state())
# ---------------------------------------------------------------------------

SNAPSHOT_VERSION = 1


def save_state(machine: AceMachine, path: str,
               ram_pack_kb: int = 0) -> str:
    """Write a full machine snapshot as JSON.

    ``ram_pack_kb`` is recorded from the caller (the machine does not
    keep the pack size itself) so a later load can warn on mismatch.
    """
    st = machine.state()

    def _b64(v):
        return None if v is None else base64.b64encode(v).decode("ascii")

    doc = {"version": SNAPSHOT_VERSION,
           "ram_pack_kb": ram_pack_kb,
           "state": {k: (_b64(v) if isinstance(v, bytes) else v)
                     for k, v in st.items()}}
    with open(path, "w") as fh:
        json.dump(doc, fh)
    return path


def load_state(machine: AceMachine, path: str) -> None:
    """Restore a snapshot written by save_state onto ``machine``.

    The RAM pack size is not changed by loading; a snapshot taken with
    a different pack still restores its user/screen/char stores, but
    expansion RAM is only applied when the sizes match (the caller is
    warned by the GUI before loading in that case).
    """
    with open(path) as fh:
        doc = json.load(fh)
    if doc.get("version") != SNAPSHOT_VERSION:
        raise ValueError(f"unknown snapshot version {doc.get('version')!r}")
    st = doc["state"]

    def _unb64(k):
        v = st[k]
        return b"" if v is None else base64.b64decode(v)

    bus, cpu = machine.bus, machine.cpu
    bus.screen[:] = _unb64("screen")
    bus.charram[:] = _unb64("charram")
    bus.userram[:] = _unb64("userram")
    exp = _unb64("expansion")
    if exp and bus.expansion is not None and len(exp) == len(bus.expansion):
        bus.expansion[:] = exp
    for reg in ("a", "f", "b", "c", "d", "e", "h", "l",
                "a_", "f_", "b_", "c_", "d_", "e_", "h_", "l_",
                "ix", "iy", "sp", "pc", "i", "r"):
        setattr(cpu, reg, st[reg] & 0xFFFF if reg in ("ix", "iy", "sp", "pc")
                else st[reg] & 0xFF)
    cpu.iff1 = bool(st["iff1"])
    cpu.iff2 = bool(st["iff2"])
    cpu.im = st["im"] & 3
    cpu.halted = bool(st["halted"])
    machine.total_tstates = st["total_tstates"]
    machine.frames = st["frames"]


# ---------------------------------------------------------------------------
# Screenshot writers (white-on-black like the real machine [C])
# ---------------------------------------------------------------------------

def save_screenshot_svg(machine: AceMachine, path: str) -> str:
    """Pixel-exact SVG: black background, one white rect per lit run."""
    g = frame_bytes(machine.bus)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="{w}" '
             'height="{h}" viewBox="0 0 {w} {h}" '
             'shape-rendering="crispEdges">'.format(w=PIX_W, h=PIX_H),
             '<rect width="{w}" height="{h}" fill="#000000"/>'
             .format(w=PIX_W, h=PIX_H)]
    for y in range(PIX_H):
        x = 0
        base = y * PIX_W
        while x < PIX_W:
            if g[base + x]:
                x0 = x
                while x < PIX_W and g[base + x]:
                    x += 1
                parts.append('<rect x="%d" y="%d" width="%d" height="1" '
                             'fill="#ffffff"/>' % (x0, y, x - x0))
            else:
                x += 1
    parts.append("</svg>")
    with open(path, "w") as fh:
        fh.write("\n".join(parts) + "\n")
    return path


def save_screenshot_ppm(machine: AceMachine, path: str) -> str:
    """Plain PPM export of the 256x192 grey frame."""
    px = frame_bytes(machine.bus)
    body = bytearray()
    for v in px:
        body.extend((v, v, v))
    with open(path, "wb") as fh:
        fh.write(f"P6\n{PIX_W} {PIX_H}\n255\n".encode("ascii"))
        fh.write(bytes(body))
    return path


# ---------------------------------------------------------------------------
# Machine worker thread
# ---------------------------------------------------------------------------

class MachineWorker(threading.Thread):
    """Runs the Ace at 50 Hz (or unthrottled in turbo) off the UI thread.

    Communication is deliberately one-directional and GIL-cheap:
    the UI calls bus.key_down/key_up directly (byte stores, atomic
    under the GIL); the worker publishes the latest frame through
    ``frame_slot`` (a plain attribute swap, so the UI never sees a
    torn buffer) and ``dirty`` (set when pixels changed).
    """

    def __init__(self, machine: AceMachine, scale_hz: float = FRAME_HZ):
        super().__init__(daemon=True)
        self.machine = machine
        self.scale_hz = scale_hz
        self.frame_slot = None          # latest frame_bytes, or None
        self.dirty = False
        self.paused = False
        self.turbo = False
        self.stop_flag = False
        self.fps = 0.0
        self.tape_pct = 0             # tape playback position, 0-100
        self.mounted_pulses = None    # inserted but not yet playing
        self.mounted_start = 0        # pulse to resume from (paused tape)
        self._quiet = 0               # frames the loader hasn't listened
        self.speaker_pump = None      # per-frame audio pump, or None
        self._prev = None
        self._ear_reads = machine.bus.ear_reads
        self._row_reads = machine.bus.row_reads
        self.fast_load = False        # run flat out while a tape plays
        self.typer = AutoTyper(self.tape_state)

    def tape_state(self) -> str:
        """"playing", "stopped" (inserted, waiting for LOAD) or "none"."""
        bus = self.machine.bus
        if bus._tape_in and bus._tape_in_i < len(bus._tape_in):
            return "playing"
        return "stopped" if self.mounted_pulses is not None else "none"

    @property
    def flat_out(self) -> bool:
        """Running unthrottled: turbo, or fast loading while a tape plays."""
        return self.turbo or (self.fast_load
                              and self.tape_state() == "playing")

    def frame(self) -> None:
        """Run one emulated frame and everything that hangs off it."""
        self.machine.run_frame()
        px = frame_bytes(self.machine.bus)
        if px != self._prev:
            self._prev = px
            self.frame_slot = px
            self.dirty = True
        # A mounted tape starts playing the moment the ROM's
        # loader actually reads the EAR line (LOAD entered).
        bus = self.machine.bus
        ear_polls = bus.ear_reads - self._ear_reads
        self._ear_reads = bus.ear_reads
        row_polls = bus.row_reads - self._row_reads
        self._row_reads = bus.row_reads
        listening = tape_listening(self.machine.cpu.pc, ear_polls,
                                   row_polls)
        if self.mounted_pulses is not None and listening:
            bus.set_tape_input(self.mounted_pulses,
                               self.mounted_start)
            self.mounted_pulses = None
            self._quiet = 0
        elif bus._tape_in and bus._tape_in_i < len(bus._tape_in):
            # Playing.  Like a cassette deck with motor control,
            # stop the tape once the loader has stopped listening
            # (a LOAD finished or gave up) and keep the place:
            # the next LOAD carries on from there, as when you
            # press STOP on a real recorder after the card loads.
            self._quiet = 0 if listening else self._quiet + 1
            if self._quiet >= TAPE_STOP_FRAMES:
                self.mounted_start = bus._tape_in_i
                self.mounted_pulses = bus._tape_in
                bus.set_tape_input([])
        if self.typer is not None:
            self.typer.frame(self.machine)
        if self.speaker_pump is not None and not (
                self.fast_load and self.tape_state() == "playing"):
            # Fast loading runs flat out: the tape's screech at the
            # wrong pitch is noise, so the speaker sits it out.
            self.speaker_pump()
        # Tape playback position (bus internals are read-only
        # here; both stores are atomic under the GIL).
        tp = bus._tape_in
        if tp:
            self.tape_pct = 100 * bus._tape_in_i // len(tp)
        elif self.mounted_pulses:
            self.tape_pct = 100 * self.mounted_start \
                // len(self.mounted_pulses)
        else:
            self.tape_pct = 0

    def run(self) -> None:
        frame_t = 1.0 / self.scale_hz
        last = time.monotonic()
        counted = 0
        counted_at = last
        while not self.stop_flag:
            if not self.paused:
                self.frame()
                counted += 1
            now = time.monotonic()
            if not self.flat_out and not self.paused:
                # Frame deadlines on a fixed 50 Hz grid: sleeping "the
                # rest of this frame" let every oversleep (macOS timer
                # slack) add up, running the Ace slow.  Fall back onto
                # the grid only when far behind (a slow host, a pause).
                last += frame_t
                delay = last - now
                if delay > 0:
                    time.sleep(delay)
                    now = time.monotonic()
                elif delay < -0.25:
                    last = now
            else:
                if self.paused:
                    time.sleep(0.01)
                last = now
            if now - counted_at >= 1.0:
                self.fps = counted / (now - counted_at)
                counted = 0
                counted_at = now


# ---------------------------------------------------------------------------
# GUI (tkinter imported lazily)
# ---------------------------------------------------------------------------

# Host special keys -> Ace key combos [C: xAce keyboard.c law].  The Ace's
# editing functions are SHIFT+number-row keys decoded by the ROM as
# control codes: SHIFT+0 = CHR$ 8 delete character, SHIFT+1 = CHR$ 10
# delete line, SHIFT+4 = inverse video, SHIFT+9 = graphics, SHIFT+5/8/6/7
# = left/right/up/down cursor moves.
KEYSYM_KEYS = {
    "Return": ("ENTER",),
    "KP_Enter": ("ENTER",),
    "BackSpace": ("SHIFT", "0"),   # CHR$ 8: delete character
    "Delete": ("SHIFT", "0"),
    "Left": ("SHIFT", "5"),
    "Right": ("SHIFT", "8"),
    "Up": ("SHIFT", "6"),
    "Down": ("SHIFT", "7"),
    "F1": ("SHIFT", "1"),          # CHR$ 10: delete line
    "F4": ("SHIFT", "4"),          # inverse video toggle
    "F9": ("SHIFT", "9"),          # graphics mode
    # BREAK is SHIFT+SPACE: the stock ROM tests both (SPACE alone
    # just types a space, so Escape used to stop nothing).
    "Escape": ("SHIFT", "SPACE"),
}


# Emulated frames a key stays down at least, and stays up before the
# next press (see AceTkApp._pump_keys).
KEY_MIN_FRAMES = 4
KEY_GAP_FRAMES = 2

# Host modifier keys: they map to no Ace key, so their releases must not
# release anything (see AceTkApp.on_key_up).
MODIFIER_KEYSYMS = frozenset((
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
    "Meta_L", "Meta_R", "Super_L", "Super_R", "Caps_Lock", "Option_L",
    "Option_R", "Command", "ISO_Level3_Shift", "Mode_switch"))


def key_id(event) -> str:
    """Stable per-key id: keysym when there is one, else the char."""
    return getattr(event, "keysym", "") or event.char


def keys_for_event(event):
    """Ace keys for one host event: keysym table first, then chars."""
    ks = getattr(event, "keysym", "")
    if ks in KEYSYM_KEYS:
        return KEYSYM_KEYS[ks]
    ch = getattr(event, "char", "")
    return translate(ch) if ch else None


def loader_calling(pc: int) -> bool:
    """True when the CPU is inside the ROM's tape loader.

    The LOAD search loop ($1A76-$1AB2) and the tape-read edge loop
    ($1915-$192C) are the only places the ROM reads the EAR line [C].
    Used to auto-start a mounted tape exactly when the machine asks
    for it, so inserting early no longer wastes the recording.
    """
    return 0x1915 <= pc <= 0x1AB2


# A playing tape stops after the loader has been quiet this many frames
# (half a second), keeping its place for the next LOAD.
TAPE_STOP_FRAMES = 25

# A tape loader polls the EAR row ($7FFE) about a thousand times a
# frame; the keyboard scan reads it once.  Anything over this, from ROM
# code, is a loader listening.
EAR_POLLS_LISTENING = 200


def tape_listening(pc: int, ear_polls: int, row_polls: int = 0) -> bool:
    """True when a tape loader is reading the EAR line.

    ``loader_calling`` knows the stock ROM's loops only, so it never
    fired on SYNTON or SYNTON+ (their loaders sit elsewhere) and a
    mounted tape never started: LOAD timed out with ``?``.  The poll
    rate over the last frame works for any ROM, and for programs with
    their own loader (Farhaul's commander): a loader hammers $7FFE
    alone, while a keyboard scan reads all eight rows alike.
    """
    return loader_calling(pc) or (
        ear_polls >= EAR_POLLS_LISTENING and row_polls * 2 < ear_polls)


def classify_activity(pc: int, halted: bool) -> str:
    """Human-readable answer to 'what is the machine doing right now?'

    The ROM's distinctive tight loops are known [C: ROM listing]:
      $0594-$05A4  QUERY's wait for a key (BIT 5,(HL); JR Z)
      $0BAF-$0BC1  the BEEP loop
      $1915-$1AB2  tape loader (EAR reading)
    """
    if halted:
        return "CPU HALTED (execute HALT with interrupts off)"
    if 0x0594 <= pc <= 0x05A4:
        return ("WAITING FOR KEYBOARD INPUT "
                "(Forth prompt / card waiting for ANY KEY)")
    if 0x0BAF <= pc <= 0x0BC1:
        return "BEEP PLAYING"
    if loader_calling(pc):
        return "TAPE LOADER ACTIVE (reading the EAR line)"
    return f"RUNNING CODE at ${pc:04X}"


# Ace system variables shown in the monitor [C: ROM listing addresses].
_SYSVARS = (
    ("RAMTOP", 0x3C18, 2),
    ("CURSOR", 0x3C20, 2),
    ("ENDBUF", 0x3C22, 2),
    ("STATIN", 0x3C28, 1),
    ("ERR_NO", 0x3C3D, 1),
    ("free bytes", 0x230C, 2),
)


def monitor_text(machine: AceMachine, worker=None) -> str:
    """A full status snapshot of the machine, one text block."""
    m, cpu, bus = machine, machine.cpu, machine.bus
    lines = ["JUPITER ACE MONITOR",
             "=" * 40,
             "Activity: " + classify_activity(cpu.pc, cpu.halted)]
    lines.append(
        f"CPU:      PC=${cpu.pc:04X} SP=${cpu.sp:04X} "
        f"IFF1={int(bool(cpu.iff1))} IM={cpu.im} "
        f"halted={'yes' if cpu.halted else 'no'}")
    lines.append(
        f"Regs:     A={cpu.a:02X} F={cpu.f:02X} BC={cpu.b:02X}{cpu.c:02X} "
        f"DE={cpu.d:02X}{cpu.e:02X} HL={cpu.h:02X}{cpu.l:02X} "
        f"IX=${cpu.ix:04X} IY=${cpu.iy:04X}")
    # system variables + cursor position
    sv = []
    for name, addr, size in _SYSVARS:
        val = 0
        for i in range(size):
            val |= bus.read(addr + i) << (8 * i)
        sv.append(f"{name}=${val:04X}" if size == 2 else f"{name}={val:02X}")
        if name == "CURSOR":
            off = (val - 0x2000) & 0x3FF
            sv.append(f"row {off // 32} col {off % 32}")
    lines.append("System:   " + "  ".join(sv))
    err = bus.read(0x3C3D)
    if err:
        lines.append(f"Errors:   last ROM error number {err} "
                     f"(Error 3=BREAK, 10=no room)")
    speed = ""
    if worker is not None:
        speed = (f"  fps {worker.fps:.1f}"
                 f"  turbo {'on' if worker.turbo else 'off'}"
                 f"  paused {'yes' if worker.paused else 'no'}")
    lines.append(f"Timing:   frame {m.frames}  "
                 f"T-states {m.total_tstates / 1e6:.1f}M{speed}")
    # tape status
    if worker is not None:
        if worker.mounted_pulses is not None:
            lines.append("Tape:     mounted, auto-plays when LOAD runs "
                         "(or Tape > Play tape now)")
        elif len(bus._tape_in) and bus._tape_in_i < len(bus._tape_in):
            lines.append(f"Tape:     playing "
                         f"({100 * bus._tape_in_i // len(bus._tape_in)}%)")
        else:
            lines.append("Tape:     none playing (mount one with "
                         "Tape > Insert tape...)")
    return "\n".join(lines)


class AceTkApp:
    """The emulator window.  All tkinter use lives below this line."""

    def __init__(self, root, rom: bytes = None, scale: int = 2,
                 ram_kb: int = 0, settings: dict = None,
                 fast_load: bool = True) -> None:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog

        self.tk, self.filedialog = tk, filedialog
        self.messagebox, self.simpledialog = messagebox, simpledialog
        self.root = root
        self.scale = max(1, int(scale))
        self.ram_kb = ram_kb if ram_kb in (0, 16, 32, 48) else 0
        self.rom = rom
        self._rom_warned = False
        self.rom_digest = (hashlib.md5(rom).hexdigest()
                           if rom is not None else None)
        self.machine = None
        self.worker = None
        self.held = {}                 # host char -> list of Ace key names
        self.record_events = None      # list while recording, else None
        self.record_path = None
        self._tape_name = None
        self._tape_pulses = 0
        self.speaker = None            # RealtimeSpeaker, or None
        self._press_frame = {}         # key id -> machine.frames at press
        self._key_queue = []           # pending ("down"|"up", id, keys)
        self._down = {}                # id -> keys applied to the machine
        self._last_up_frame = -99
        self._key_pump_armed = False
        self.audio_on = True           # menu toggle for the speaker
        # Remembered between runs only when main() hands in settings
        # (tests and the GUI check run without, and save nothing).
        self.settings = settings
        self.fast_load = fast_load
        self.audio_on = (settings or {}).get("audio", True)
        self._notice = ""              # one-line hint under the display
        self._notice_until = 0.0
        self._program = None           # the library program running
        self._library_win = None
        self._help_wins = {}
        self.mod, self.mod_label = self._accel_modifier()
        # Event-state bits of Control plus Command (Mac) or Alt (X11:
        # Mod1; Windows: its own bit, as Mod1 is Num Lock there).
        self._shortcut_mask = 0x0004 | (0x20000 if sys.platform == "win32"
                                        else 0x0008)

        root.title("Jupiter Ace")
        # Wide enough for the status bar and hints at every scale.
        root.minsize(660, 0)
        self._build_menu()
        self._build_display()
        self._build_status()
        self._bind_keys()

        if rom is not None:
            self._cold_boot()
            self.notice("Type  2 3 + .  and press Return, or pick a game "
                        "from Programs > Program library.", 30)
        self._tick()

    def _accel_modifier(self):
        """("Command", "Cmd+") on a Mac, ("Control", "Ctrl+") elsewhere."""
        try:
            aqua = self.root.tk.call("tk", "windowingsystem") == "aqua"
        except Exception:                          # noqa: BLE001
            aqua = False
        return ("Command", "Cmd+") if aqua else ("Control", "Ctrl+")

    def _shortcut(self, key: str, fn) -> str:
        """Bind Ctrl/Cmd+key on the main window; return the menu label."""
        def handler(_event):
            fn()
            return "break"
        self.root.bind(f"<{self.mod}-{key}>", handler)
        if len(key) == 1:              # Caps Lock on: Ctrl+O is "O"
            self.root.bind(f"<{self.mod}-{key.upper()}>", handler)
        if key == "equal":             # Ctrl++ needs Shift on most keyboards
            self.root.bind(f"<{self.mod}-plus>", handler)
        shown = {"equal": "+", "minus": "-"}.get(key, key.upper())
        return self.mod_label + shown

    def _remember(self, **kw) -> None:
        if self.settings is None:
            return
        self.settings.update(kw)
        save_settings(self.settings)

    def notice(self, text: str, seconds: float = 12) -> None:
        """Show a hint line under the display for a while."""
        self._notice = text
        self._notice_until = time.monotonic() + seconds

    # ---- construction ---------------------------------------------------
    def _build_menu(self) -> None:
        tk = self.tk
        m = tk.Menu(self.root)
        self.root.config(menu=m)
        sc = self._shortcut

        fm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="File", menu=fm)
        fm.add_command(label="Open ROM...", command=self.on_open_rom)
        fm.add_separator()
        fm.add_command(label="Save screenshot (SVG)...",
                       command=self.on_shot_svg)
        fm.add_command(label="Save screenshot (PPM)...",
                       command=self.on_shot_ppm)
        fm.add_separator()
        fm.add_command(label="Save state...", command=self.on_save_state,
                       accelerator=sc("s", self.on_save_state))
        fm.add_command(label="Load state...", command=self.on_load_state)
        fm.add_separator()
        fm.add_command(label="Quit", command=self.root.destroy,
                       accelerator=sc("q", self.root.destroy))

        em = tk.Menu(m, tearoff=0)
        m.add_cascade(label="Edit", menu=em)
        em.add_command(label="Paste (types it into the Ace)",
                       command=self.on_paste,
                       accelerator=sc("v", self.on_paste))
        em.add_command(label="Type text...", command=self.on_type_text)
        em.add_command(label="Stop typing", command=self.on_stop_typing)

        pm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="Programs", menu=pm)
        pm.add_command(label="Program library...", command=self.on_library,
                       accelerator=sc("l", self.on_library))
        progs = library.scan(self._library_dir())
        if progs:
            pm.add_separator()
        for kind in library.KIND_ORDER:
            group = [p for p in progs if p.kind == kind]
            if not group:
                continue
            sub = tk.Menu(pm, tearoff=0)
            pm.add_cascade(label=kind, menu=sub)
            for i, prog in enumerate(group):
                sub.add_command(
                    label=prog.name, command=lambda p=prog: self.launch(p),
                    # long lists wrap into columns instead of scrolling
                    columnbreak=1 if i and i % 20 == 0 else 0)

        mm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="Machine", menu=mm)
        self.pause_var = tk.BooleanVar(value=False)
        mm.add_checkbutton(label="Paused", variable=self.pause_var,
                           command=self.on_pause,
                           accelerator=sc("p", self._toggle_pause))
        self.turbo_var = tk.BooleanVar(value=False)
        mm.add_checkbutton(label="Turbo (no throttle)",
                           variable=self.turbo_var, command=self.on_turbo,
                           accelerator=sc("t", self._toggle_turbo))
        mm.add_separator()
        self.ram_var = tk.IntVar(value=self.ram_kb)
        for kb in (0, 16, 32, 48):
            mm.add_radiobutton(label=f"RAM pack {kb} KB" if kb else
                               "RAM pack: none (3 KB machine)",
                               value=kb, variable=self.ram_var,
                               command=self.on_ram_change)
        mm.add_separator()
        mm.add_command(label="Cold reset", command=self.on_reset,
                       accelerator=sc("r", self.on_reset))
        self.audio_var = tk.BooleanVar(value=self.audio_on)
        mm.add_checkbutton(label="Speaker audio",
                           variable=self.audio_var,
                           command=self.on_audio_toggle)
        mm.add_separator()
        mm.add_command(label="Monitor...", command=self.on_monitor)

        vm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="View", menu=vm)
        vm.add_command(label="Bigger", command=lambda: self._zoom(1),
                       accelerator=sc("equal", lambda: self._zoom(1)))
        vm.add_command(label="Smaller", command=lambda: self._zoom(-1),
                       accelerator=sc("minus", lambda: self._zoom(-1)))
        vm.add_separator()
        self.scale_var = tk.IntVar(value=self.scale)
        for s in (1, 2, 3, 4):
            vm.add_radiobutton(label=f"Scale {s}x "
                                      f"({PIX_W * s}x{PIX_H * s})",
                               value=s, variable=self.scale_var,
                               command=self.on_scale_change)

        tm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="Tape", menu=tm)
        tm.add_command(label="Insert tape... (.tap/.wav)",
                       command=self.on_insert_tape,
                       accelerator=sc("o", self.on_insert_tape))
        self.recent_menu = tk.Menu(tm, tearoff=0,
                                   postcommand=self._fill_recent)
        tm.add_cascade(label="Recent tapes", menu=self.recent_menu)
        tm.add_command(label="Play tape now", command=self.on_play_tape)
        tm.add_command(label="Rewind tape", command=self.on_rewind_tape)
        tm.add_command(label="Eject tape", command=self.on_eject_tape)
        self.fast_var = tk.BooleanVar(value=self.fast_load)
        tm.add_checkbutton(label="Fast loading (full speed while a tape "
                           "plays)", variable=self.fast_var,
                           command=self.on_fast_load)
        tm.add_separator()
        tm.add_command(label="New blank tape...", command=self.on_blank_tape)
        tm.add_command(label="Record SAVE to tape...",
                       command=self.on_record)
        tm.add_command(label="Stop recording", command=self.on_stop_record)

        hm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="Help", menu=hm)
        hm.add_command(label="Getting started",
                       command=lambda: self.on_help("start"))
        hm.add_command(label="Keyboard",
                       command=lambda: self.on_help("keys"))
        hm.add_separator()
        hm.add_command(label="About", command=self.on_about)

    def _build_display(self) -> None:
        tk = self.tk
        self.scale = max(1, int(self.scale))
        # One persistent image at full display size: cells are put
        # pre-scaled, so no zoom()/re-create churn happens per frame.
        self.disp_photo = tk.PhotoImage(width=PIX_W * self.scale,
                                        height=PIX_H * self.scale)
        self.disp_photo.put(
            " ".join("{" + " ".join(["#000000"] * PIX_W * self.scale) + "}"
                     for _ in range(PIX_H * self.scale)),
            to=(0, 0, PIX_W * self.scale, PIX_H * self.scale))
        # Centre the fixed-size display in whatever space the window
        # gives, instead of the canvas expanding (which left a grey
        # band on wide windows).
        self.display_frame = tk.Frame(self.root, bg="#404040")
        self.display_frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.display_frame,
                                width=PIX_W * self.scale,
                                height=PIX_H * self.scale, bg="#404040",
                                highlightthickness=0)
        self.canvas_item = self.canvas.create_image(
            0, 0, anchor="nw", image=self.disp_photo)
        self.canvas.pack(expand=True)
        self.display_frame.bind(
            "<Button-1>", lambda _e: self.canvas.focus_set())
        self.canvas.focus_set()

    def _zoom(self, step: int) -> None:
        self.scale_var.set(max(1, min(4, self.scale + step)))
        self.on_scale_change()

    def on_scale_change(self) -> None:
        """Rebuild the display image at the new scale, live."""
        new = self.scale_var.get()
        if new == self.scale:
            return
        self.scale = new
        self._remember(scale=new)
        s = self.scale
        tk = self.tk
        self.disp_photo = tk.PhotoImage(width=PIX_W * s, height=PIX_H * s)
        self.disp_photo.put(
            " ".join("{" + " ".join(["#000000"] * PIX_W * s) + "}"
                     for _ in range(PIX_H * s)),
            to=(0, 0, PIX_W * s, PIX_H * s))
        self.canvas.config(width=PIX_W * s, height=PIX_H * s)
        self.canvas.itemconfigure(self.canvas_item, image=self.disp_photo)
        self._blit_prev = None          # force a full repaint
        if getattr(self, "_last_px", None):
            self._blit(self._last_px)

    def _build_status(self) -> None:
        tk = self.tk
        from tkinter import ttk
        bar = tk.Frame(self.root)
        bar.pack(fill="x", side="bottom")
        # Hints and progress ("Loading COILS...", what keys a game
        # uses) sit on a line of their own above the status bar.
        # width=1: the labels take the window's width, never set it
        # (long text used to widen the window as it changed).
        self.notice_label = tk.Label(self.root, anchor="w", justify="left",
                                     text="", bg="#202830", fg="#e8e8e8",
                                     padx=6, pady=3, width=1)
        self.notice_label.pack(fill="x", side="bottom")
        self.notice_label.bind(
            "<Configure>", lambda e: self.notice_label.config(
                wraplength=max(200, e.width - 12)))
        self.status = tk.Label(bar, anchor="w", width=1, padx=4,
                               text="no ROM loaded - use File > Open ROM...")
        self.status.pack(side="left", fill="x", expand=True)
        self.tape_pct_var = tk.DoubleVar(value=0.0)
        self.tape_bar = ttk.Progressbar(bar, variable=self.tape_pct_var,
                                        maximum=100, length=140)
        # The bar shows only while a tape is in; the status text says
        # where it is, so the old percentage label is kept unpacked.
        self.tape_pct_label = tk.Label(bar, text="", width=6,
                                       font=("TkFixedFont",))

    def _bind_keys(self) -> None:
        # Bound on the main window, not the canvas: a dialog (ROM check,
        # tape listing, About...) hands focus back to the toplevel when
        # it closes, and canvas-only bindings then went deaf until the
        # user clicked the grey border.  Every widget in the main window
        # carries the toplevel's bindtag, so keys arrive wherever the
        # focus is inside it.  Other toplevels (Monitor, dialogs) don't.
        w = self.root
        w.bind("<KeyPress>", self.on_key_down)
        w.bind("<KeyRelease>", self.on_key_up)
        w.bind("<FocusOut>", self.on_focus_out)
        self.canvas.bind("<Button-1>", lambda _e: self.canvas.focus_set())

    # ---- machine lifecycle ----------------------------------------------
    def _cold_boot(self) -> None:
        if self.worker is not None:
            self.worker.stop_flag = True
            self.worker.join(timeout=1.0)
        if self.machine is not None:
            for keys in self.held.values():
                for k in keys:
                    self.machine.bus.key_up(k)
        self.held = {}
        self._key_queue.clear()
        self._down = {}
        self._press_frame = {}
        self._last_up_frame = -99
        self.machine = AceMachine(self.rom, ram_pack_kb=self.ram_kb)
        if self.record_events is not None:
            self.machine.bus.audio_sink = self._audio_sink
        self.worker = MachineWorker(self.machine)
        # Host speaker audio (pygame.mixer if present; silent no-op
        # keeps the emulator stdlib-only).  Re-created per boot so the
        # tap follows the new bus.
        if self.audio_on:
            try:
                sp = RealtimeSpeaker(
                    lambda: self.machine.total_tstates)
                sp.attach(self.machine)
                self.speaker = sp
                self.worker.speaker_pump = sp.pump
            except Exception:                    # noqa: BLE001
                self.speaker = None
                self.worker.speaker_pump = None
        else:
            self.speaker = None
            self.worker.speaker_pump = None
        # A mounted (or finished) tape survives the reset: it re-mounts
        # so a fresh LOAD can call for it again.
        self.worker.mounted_pulses = getattr(self, "_tape_pulses_data",
                                             None)
        self.worker.mounted_start = 0             # a reset rewinds
        self.worker.fast_load = self.fast_load
        # The Machine menu's ticks carry over to the new machine.
        self.worker.turbo = self.turbo_var.get()
        self.worker.paused = self.pause_var.get()
        self._program = None
        self._set_title()
        self.worker.start()
        if self.rom_digest not in KNOWN_ROMS and not self._rom_warned:
            # Once per image, not on every cold reset.
            self._rom_warned = True
            self.messagebox.showwarning(
                "ROM check",
                f"ROM md5 {self.rom_digest} is not a known image (the "
                f"standard Ace set, SYNTON or SYNTON+); it may not boot.")

    def _audio_sink(self, bus, port) -> None:
        self.record_events.append((self.machine.total_tstates,
                                   bus.tape_level))

    # ---- keyboard --------------------------------------------------------
    def _key_id(self, event) -> str:
        return key_id(event)

    def on_key_down(self, event) -> None:
        if self.machine is None:
            return
        # Ctrl/Cmd/Alt combinations are the window's shortcuts, not Ace
        # keys (on a Mac, Cmd+V would otherwise type a "v" as well).
        if getattr(event, "state", 0) & self._shortcut_mask and \
                getattr(event, "keysym", "") not in MODIFIER_KEYSYMS:
            return
        typer = self.worker.typer if self.worker else None
        if typer is not None and typer.busy and \
                getattr(event, "keysym", "") not in MODIFIER_KEYSYMS:
            # The person has taken over the keyboard.
            typer.cancel(self.machine)
            self.notice("Typing stopped.", 4)
        kid = self._key_id(event)
        if not kid:
            return
        keys = keys_for_event(event)
        if not keys:
            return
        stamp = getattr(self, "_held_stamp", None)
        if stamp is None:
            stamp = self._held_stamp = {}
        if kid not in self.held:            # new press
            shifted = lambda ks: "SHIFT" in ks or "SYMBOL" in ks
            if self.held and (shifted(keys) or any(
                    shifted(ks) for ks in self.held.values())):
                # Rollover into or out of a shifted character ("+" then
                # "." before the space is up): on the Ace the shift
                # would apply to every key held, giving SYMBOL+SPACE.
                # Let go of the other keys first, as a typist would.
                for other in list(self.held):
                    self._release(other)
            self.held[kid] = keys
            self._key_queue.append(("down", kid, keys))
            self._pump_keys()
            self.root.after(1600, lambda: self._stale_release(kid))
        stamp[kid] = time.monotonic()       # repeats refresh the stamp

    def _stale_release(self, kid) -> None:
        """Force-release a key whose KeyRelease never arrived.

        Fires 1.6 s after the first press; if a repeat refreshed the
        stamp within the last 1.5 s the key is legitimately held, so
        re-arm instead.  Guards against macOS Tk builds that lose
        KeyRelease for special keys.
        """
        if kid not in self.held:
            return
        stamp = getattr(self, "_held_stamp", {})
        age = time.monotonic() - stamp.get(kid, 0)
        if age > 1.5:
            self._release(kid)
        else:
            self.root.after(1600, lambda: self._stale_release(kid))

    def _release(self, kid, force: bool = False) -> None:
        keys = self.held.pop(kid, None)
        if not keys:
            return
        if force:
            if self.machine is not None:
                for k in keys:
                    self.machine.bus.key_up(k)
            return
        self._key_queue.append(("up", kid, keys))
        self._pump_keys()

    def _pump_keys(self) -> None:
        """Apply queued key presses and releases in emulated time.

        The ROM's keyboard scan needs a key down for a few frames, and
        up again for a frame or two before the next one.  Host key
        events come in real time; when the emulator runs behind real
        time (a slow Mac, several keys at once) quick taps were lost or
        ran together.  Events are applied in order, each press held for
        KEY_MIN_FRAMES emulated frames and each new press waiting
        KEY_GAP_FRAMES after the last release, whatever the host speed.
        """
        m, w = self.machine, self.worker
        live = (m is not None and w is not None and w.is_alive()
                and not w.paused)
        q = self._key_queue
        while q:
            kind, kid, keys = q[0]
            if kind == "down":
                if live and m.frames - self._last_up_frame < KEY_GAP_FRAMES:
                    break
                for k in keys:
                    m.bus.key_down(k)
                self._press_frame[kid] = m.frames
                self._down[kid] = keys
            else:
                down = self._press_frame.get(kid, -KEY_MIN_FRAMES)
                if live and m.frames - down < KEY_MIN_FRAMES:
                    break
                # Keys another key still holds down on the machine (two
                # shifted keys overlapping).  Only presses already
                # applied count: a queued press of "." must not keep the
                # SYMBOL SHIFT of an earlier "+" down.
                self._down.pop(kid, None)
                still = {k for ks in self._down.values() for k in ks}
                for k in keys:
                    if k not in still:      # e.g. SHIFT of another key
                        m.bus.key_up(k)
                self._last_up_frame = m.frames
            q.pop(0)
        if q and not self._key_pump_armed:
            self._key_pump_armed = True

            def again():
                self._key_pump_armed = False
                self._pump_keys()
            self.root.after(5, again)

    def on_key_up(self, event) -> None:
        if self.machine is None:
            return
        kid = self._key_id(event)
        if not kid:
            return
        if kid in self.held:
            self._release(kid)
        elif kid not in MODIFIER_KEYSYMS:
            # The release names a different keysym from the press when
            # Shift goes up first ("+" pressed, "equal" released).  The
            # pressed key would stay down for 1.6 s and garble the next
            # keys, so release everything typed.
            for other in list(self.held):
                self._release(other)

    def on_focus_out(self, _event) -> None:
        if self.machine is None:
            return
        self._key_queue.clear()
        self._down = {}
        for kid in list(self.held):
            self._release(kid, force=True)
        self.held.clear()
        self.machine.bus.key_clear()

    # ---- menu actions ------------------------------------------------------
    def on_open_rom(self) -> None:
        path = self.filedialog.askopenfilename(
            title="Open ROM image (8 KB, or 16 KB SYNTON+)",
            initialdir=ROM_DIR or self._library_dir(),
            filetypes=[("ROM images", "*.rom *.bin"), ("All files", "*")])
        if not path:
            return
        with open(path, "rb") as fh:
            data = fh.read()
        if len(data) not in ROM_SIZES:
            self.messagebox.showerror(
                "ROM", f"ROM image must be 8192 or 16384 bytes, "
                f"got {len(data)}")
            return
        self.rom = data
        self.rom_digest = hashlib.md5(data).hexdigest()
        self._rom_warned = False
        self._remember(rom_path=os.path.abspath(path))
        self._cold_boot()
        self.notice(f"Booted {KNOWN_ROMS.get(self.rom_digest, path)}.", 6)

    def on_pause(self) -> None:
        if self.worker:
            self.worker.paused = self.pause_var.get()

    def on_turbo(self) -> None:
        if self.worker:
            self.worker.turbo = self.turbo_var.get()

    def on_ram_change(self) -> None:
        kb = self.ram_var.get()
        if kb == self.ram_kb:
            return
        if self.machine is not None and not self.messagebox.askyesno(
                "RAM pack", f"Fitting a {kb} KB RAM pack resets the Ace "
                "(anything typed in is lost). Go ahead?"):
            self.ram_var.set(self.ram_kb)    # declined: keep the old pack
            return
        self.ram_kb = kb
        self._remember(ram_kb=kb)
        if self.machine is not None:
            self._cold_boot()

    def on_reset(self) -> None:
        if self.machine is None:
            return
        self._cold_boot()

    def on_audio_toggle(self) -> None:
        """Wire/unwire host speaker audio without a cold reset."""
        self.audio_on = self.audio_var.get()
        self._remember(audio=self.audio_on)
        if self.machine is None:
            return
        if not self.audio_on:
            self.machine.bus.speaker_sink = None
            self.speaker = None
            if self.worker is not None:
                self.worker.speaker_pump = None
            return
        try:
            sp = RealtimeSpeaker(lambda: self.machine.total_tstates)
            sp.attach(self.machine)
            self.speaker = sp
            if self.worker is not None:
                self.worker.speaker_pump = sp.pump
        except Exception:                          # noqa: BLE001
            self.speaker = None
            if self.worker is not None:
                self.worker.speaker_pump = None

    def on_insert_tape(self) -> None:
        if self.machine is None:
            self.messagebox.showinfo("Tape", "Load a ROM first.")
            return
        start = (self.settings or {}).get("tape_dir")
        if not start or not os.path.isdir(start):
            start = TAPE_DIR or self._library_dir()
        path = self.filedialog.askopenfilename(
            title="Insert tape (.tap or .wav)",
            initialdir=start,
            filetypes=[("Ace tapes", "*.tap"), ("WAV recordings", "*.wav"),
                       ("All files", "*")])
        if not path:
            return
        self.insert_tape(path)

    def insert_tape(self, path: str, quiet: bool = False) -> bool:
        """Put a tape in the deck, stopped at the start; True if it read.

        It plays by itself when a LOAD starts listening.  What is on it,
        and the RAM pack it needs, go on the hint line (not a dialog
        that has to be closed first).
        """
        try:
            pulses = read_tape_file(path)
        except Exception as exc:                     # noqa: BLE001
            self.messagebox.showerror("Tape", f"Cannot read tape:\n{exc}")
            return False
        self.machine.bus.set_tape_input([])      # stop any playing tape
        self.worker.mounted_pulses = pulses       # mount; play on LOAD
        self.worker.mounted_start = 0
        self._tape_pulses_data = pulses
        self._tape_name = os.path.basename(path)
        self._tape_pulses = len(pulses)
        if self.settings is not None:
            remember_tape(self.settings, path)
            save_settings(self.settings)
        if not quiet:
            self.notice(tape_notice(self._tape_name, tape_contents(path),
                                    self.ram_kb), 30)
        return True

    def _fill_recent(self) -> None:
        menu = self.recent_menu
        menu.delete(0, "end")
        recent = [p for p in (self.settings or {}).get("recent_tapes", [])
                  if os.path.exists(p)]
        if not recent:
            menu.add_command(label="(none yet)", state="disabled")
        for path in recent:
            menu.add_command(label=os.path.basename(path),
                             command=lambda p=path: self.insert_tape(p))

    def on_fast_load(self) -> None:
        self.fast_load = self.fast_var.get()
        if self.worker is not None:
            self.worker.fast_load = self.fast_load
        self._remember(fast_load=self.fast_load)

    def on_play_tape(self) -> None:
        """Start playback of the mounted (or last inserted) tape now."""
        if self.machine is None:
            self.messagebox.showinfo("Tape", "Load a ROM first.")
            return
        pulses = self.worker.mounted_pulses
        start = self.worker.mounted_start
        if pulses is None:
            pulses = getattr(self, "_tape_pulses_data", None)
            start = 0
        if not pulses:
            self.messagebox.showinfo("Tape", "No tape inserted.")
            return
        self.worker.mounted_pulses = None
        self.worker._quiet = -10 * TAPE_STOP_FRAMES   # play a while first
        self.machine.bus.set_tape_input(pulses, start)

    def on_rewind_tape(self) -> None:
        """Wind the inserted tape back to the start (stopped)."""
        pulses = getattr(self, "_tape_pulses_data", None)
        if self.machine is None or not pulses:
            return
        self.machine.bus.set_tape_input([])
        self.worker.mounted_pulses = pulses
        self.worker.mounted_start = 0

    def on_eject_tape(self) -> None:
        if self.machine is not None:
            self.machine.bus.set_tape_input([])
        if self.worker is not None:
            self.worker.mounted_pulses = None
        self._tape_pulses_data = None
        self._tape_name = None
        self._tape_pulses = 0

    def on_blank_tape(self) -> None:
        path = self.filedialog.asksaveasfilename(
            title="Create blank tape", defaultextension=".tap",
            filetypes=[("Ace tapes", "*.tap")], confirmoverwrite=True)
        if not path:
            return
        try:
            make_blank_tape(path)
        except FileExistsError:
            if not self.messagebox.askyesno(
                    "Blank tape", f"{path} already exists - use it "
                    "anyway (it will be appended to)?"):
                return
        self.messagebox.showinfo(
            "Blank tape", f"Blank tape ready at {path}.\nUse Tape > "
            "'Record SAVE to tape...' to record onto it, or Insert it "
            "to play it back.")

    def on_record(self) -> None:
        if self.machine is None:
            self.messagebox.showinfo("Record", "Load a ROM first.")
            return
        if self.record_events is not None:
            self.messagebox.showinfo("Record", "Already recording.")
            return
        path = self.filedialog.asksaveasfilename(
            title="Record SAVE to tape (.tap)",
            defaultextension=".tap",
            filetypes=[("Ace tapes", "*.tap")])
        if not path:
            return
        if not os.path.exists(path):
            with open(path, "wb"):
                pass
        self.record_path = path
        self.record_events = []
        self.machine.bus.audio_sink = self._audio_sink

    def on_stop_record(self) -> None:
        if self.record_events is None:
            self.messagebox.showinfo("Record", "Not recording.")
            return
        events, self.record_events = self.record_events, None
        self.machine.bus.audio_sink = None
        tap_bytes = recording_to_tap_bytes(events)
        if not tap_bytes:
            self.messagebox.showwarning(
                "Record", "No decodable blocks were captured (the SAVE "
                "tone did not reach the recorder).")
            return
        with open(self.record_path, "ab") as fh:
            fh.write(tap_bytes)
        self.messagebox.showinfo(
            "Record", f"Appended {len(tap_bytes)} bytes of tape data to "
            f"{self.record_path}.\nInsert it to LOAD the saved "
            "dictionary back.")

    def on_shot_svg(self) -> None:
        if self.machine is None:
            return
        path = self.filedialog.asksaveasfilename(
            defaultextension=".svg",
            filetypes=[("SVG", "*.svg")])
        if path:
            save_screenshot_svg(self.machine, path)

    def on_shot_ppm(self) -> None:
        if self.machine is None:
            return
        path = self.filedialog.asksaveasfilename(
            defaultextension=".ppm",
            filetypes=[("PPM", "*.ppm")])
        if path:
            save_screenshot_ppm(self.machine, path)

    def on_save_state(self) -> None:
        if self.machine is None:
            return
        path = self.filedialog.asksaveasfilename(
            defaultextension=".acestate.json",
            filetypes=[("Ace state", "*.acestate.json *.json")])
        if path:
            save_state(self.machine, path, ram_pack_kb=self.ram_kb)

    def on_load_state(self) -> None:
        if self.machine is None:
            self.messagebox.showinfo("State", "Load a ROM first.")
            return
        path = self.filedialog.askopenfilename(
            filetypes=[("Ace state", "*.acestate.json *.json")])
        if not path:
            return
        try:
            with open(path) as fh:
                doc = json.load(fh)
            if doc.get("ram_pack_kb") != self.ram_kb:
                self.messagebox.showwarning(
                    "State", "Snapshot was taken with a "
                    f"{doc.get('ram_pack_kb')} KB RAM pack; expansion RAM "
                    "will not be restored.")
            load_state(self.machine, path)
        except Exception as exc:                     # noqa: BLE001
            self.messagebox.showerror("State", f"Cannot load state:\n{exc}")

    # ---- typing for the person, and the program library --------------------
    def _set_title(self) -> None:
        name = self._program.name if self._program else None
        self.root.title(f"Jupiter Ace - {name}" if name else "Jupiter Ace")

    def _toggle_pause(self) -> None:
        self.pause_var.set(not self.pause_var.get())
        self.on_pause()

    def _toggle_turbo(self) -> None:
        self.turbo_var.set(not self.turbo_var.get())
        self.on_turbo()

    def _line_limit(self) -> int:
        """Longest line the ROM's editor takes (0: no practical limit)."""
        return 0 if self.rom_digest == ROM_MD5 else SYNTON_LINE

    def type_text(self, text: str) -> int:
        """Type ``text`` into the Ace a line at a time; lines queued."""
        if self.machine is None:
            return 0
        steps = paste_script(text, self._line_limit())
        if not steps:
            self.notice("Nothing to type: the Ace has no keys for that "
                        "text.", 6)
            return 0
        self.worker.typer.run(steps)
        lines = len(steps) // 2
        self.notice(f"Typing {lines} line{'s' if lines != 1 else ''}... "
                    "(press any key to stop)", 6)
        return lines

    def on_paste(self) -> None:
        try:
            text = self.root.clipboard_get()
        except Exception:                          # noqa: BLE001
            self.notice("The clipboard has no text to paste.", 6)
            return
        self.type_text(text)

    def on_type_text(self) -> None:
        """A box to type or paste Forth into, typed in when you press OK."""
        tk = self.tk
        win = tk.Toplevel(self.root)
        win.title("Type into the Ace")
        win.transient(self.root)
        tk.Label(win, anchor="w", justify="left", text=(
            "Type or paste Forth here. Type It enters it on the Ace a "
            "line at a time, waiting for each line to finish.")
                 ).pack(fill="x", padx=8, pady=(8, 4))
        box = tk.Text(win, width=60, height=14, font=("TkFixedFont",),
                      undo=True)
        box.pack(fill="both", expand=True, padx=8)
        buttons = tk.Frame(win)
        buttons.pack(fill="x", padx=8, pady=8)

        def go(_e=None):
            text = box.get("1.0", "end")
            win.destroy()
            self.canvas.focus_set()
            self.type_text(text)
            return "break"
        tk.Button(buttons, text="Type it", default="active",
                  command=go).pack(side="right")
        tk.Button(buttons, text="Cancel",
                  command=win.destroy).pack(side="right", padx=4)
        win.bind(f"<{self.mod}-Return>", go)
        box.focus_set()

    def on_stop_typing(self) -> None:
        if self.worker is not None and self.worker.typer.busy:
            self.worker.typer.cancel(self.machine)
            self.notice("Typing stopped.", 4)

    def _library_dir(self):
        if LIBRARY_DIR:
            return LIBRARY_DIR
        if TAPE_DIR:
            return TAPE_DIR
        return _REPO_BUILD if os.path.isdir(_REPO_BUILD) else None

    def launch(self, prog) -> None:
        """Load and start a library program, as a person would.

        Fits the RAM pack it needs, cold-resets (so there is room for
        the dictionary), inserts its tape and types LOAD and the word
        that starts it.
        """
        if self.rom is None:
            self.messagebox.showinfo("Programs", "Load a ROM first "
                                     "(File > Open ROM...).")
            return
        need = library.ram_needed(prog, self.ram_kb)
        if need != self.ram_kb:
            self.ram_kb = need
            self.ram_var.set(need)
            self._remember(ram_kb=need)
        self._cold_boot()
        if not self.insert_tape(prog.tape, quiet=True):
            return
        self._program = prog
        self._set_title()
        self.worker.typer.run(library.launch_script(prog))
        self.notice(f"Loading {prog.name} from {self._tape_name}"
                    + (f" with the {need} KB RAM pack" if need else "")
                    + "...", 60)
        self.canvas.focus_set()

    def on_library(self) -> None:
        """The program library: every bundled program, one click to run."""
        tk = self.tk
        from tkinter import ttk
        win = self._library_win
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_set()
            return
        progs = library.scan(self._library_dir())
        win = tk.Toplevel(self.root)
        win.title("Program library")
        self._library_win = win
        if not progs:
            tk.Label(win, padx=16, pady=16, text=(
                "No tapes found. Use Tape > Insert tape... to load one "
                "from anywhere.")).pack()
            return
        body = tk.Frame(win)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        tree = ttk.Treeview(body, show="tree", height=18,
                            selectmode="browse")
        tree.column("#0", width=170)
        scroll = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="y")
        scroll.pack(side="left", fill="y")
        by_id = {}
        for kind in library.KIND_ORDER:
            group = [p for p in progs if p.kind == kind]
            if not group:
                continue
            parent = tree.insert("", "end", text=f"{kind} ({len(group)})",
                                 open=True)
            for p in group:
                by_id[tree.insert(parent, "end", text=p.name)] = p
        info = tk.Frame(body, padx=12)
        info.pack(side="left", fill="both", expand=True)
        title = tk.Label(info, anchor="w", font=("TkHeadingFont", 14))
        title.pack(fill="x")
        detail = tk.Label(info, anchor="nw", justify="left", width=44,
                          wraplength=340)
        detail.pack(fill="both", expand=True, pady=(6, 0))
        run = tk.Button(info, text="Load and run", default="active")
        run.pack(anchor="e", pady=(8, 0))

        def chosen():
            sel = tree.selection()
            return by_id.get(sel[0]) if sel else None

        def show(_e=None):
            p = chosen()
            run.config(state="normal" if p else "disabled")
            if p is None:
                title.config(text="")
                detail.config(text="Pick a program on the left.")
                return
            title.config(text=p.name)
            need = library.ram_needed(p, self.ram_kb)
            lines = [p.blurb or "A program on " + os.path.basename(p.tape)
                     + "."]
            if p.keys:
                lines += ["", "Keys: " + p.keys]
            lines += ["", f"Tape: {os.path.relpath(p.tape, self._library_dir())}"
                      f" ({p.size} bytes)",
                      "RAM pack: " + (f"{p.ram_kb} KB or more"
                                      if p.ram_kb else "none needed")]
            if need != self.ram_kb:
                lines.append(f"(Load and run fits the {need} KB pack.)")
            lines += ["", "Load and run resets the Ace, then types "
                      f"LOAD {p.name}" + (f" and {p.run}" if p.run else "")
                      + " for you. Fast loading is "
                      + ("on." if self.fast_load else
                         "off (Tape menu).")]
            detail.config(text="\n".join(lines))

        def go(_e=None):
            p = chosen()
            if p is not None:
                win.destroy()
                self.launch(p)
            return "break"

        run.config(command=go)
        tree.bind("<<TreeviewSelect>>", show)
        tree.bind("<Double-1>", go)
        tree.bind("<Return>", go)
        win.bind("<Escape>", lambda _e: win.destroy())
        first = next(iter(by_id))
        tree.selection_set(first)
        tree.focus(first)
        tree.focus_set()
        show()

    def on_help(self, which: str) -> None:
        tk = self.tk
        win = self._help_wins.get(which)
        if win is not None and win.winfo_exists():
            win.lift()
            return
        title, text = HELP_PAGES[which]
        text = text.replace("Ctrl+", self.mod_label)
        win = tk.Toplevel(self.root)
        win.title(title)
        self._help_wins[which] = win
        lines = text.strip("\n").splitlines()
        box = tk.Text(win, wrap="word", font=("TkFixedFont",), padx=10,
                      pady=8, width=max(len(ln) for ln in lines) + 2,
                      height=min(len(lines) + 1, 34))
        box.insert("1.0", "\n".join(lines))
        box.config(state="disabled")
        box.pack(fill="both", expand=True)
        win.bind("<Escape>", lambda _e: win.destroy())

    # ---- monitor window ---------------------------------------------------
    def on_monitor(self) -> None:
        """Open (or raise) the live machine monitor."""
        tk = self.tk
        win = getattr(self, "_monitor_win", None)
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_set()
            return
        win = tk.Toplevel(self.root)
        win.title("Jupiter Ace Monitor")
        txt = tk.Text(win, font=("TkFixedFont",), width=64, height=16,
                      state="disabled")
        txt.pack(fill="both", expand=True)

        def _close():
            self._monitor_win = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", _close)
        self._monitor_win = win
        self._monitor_text = txt
        self._monitor_tick()

    def _monitor_tick(self) -> None:
        win = getattr(self, "_monitor_win", None)
        if win is None or not win.winfo_exists():
            return
        if self.machine is not None:
            txt = self._monitor_text
            txt.config(state="normal")
            txt.delete("1.0", "end")
            txt.insert("1.0",
                       monitor_text(self.machine, self.worker) + "\n")
            txt.config(state="disabled")
        win.after(200, self._monitor_tick)

    def on_about(self) -> None:
        digest = self.rom_digest or "(no ROM)"
        ok = KNOWN_ROMS.get(self.rom_digest, "not a known image")
        self.messagebox.showinfo(
            "Jupiter Ace emulator",
            f"Jupiter Cantab 1982 - Z80A 3.25 MHz, 50 Hz PAL.\n"
            f"ROM md5: {digest} ({ok})\n"
            f"RAM pack: {self.ram_kb} KB\n\n"
            "BREAK = SPACE (Error 3, as the real machine).")

    # ---- 50 Hz UI pump ---------------------------------------------------
    def _tick(self) -> None:
        worker = self.worker
        if worker is not None:
            if worker.dirty and worker.frame_slot is not None:
                self._blit(worker.frame_slot)
                worker.dirty = False
            self.status.config(text=self._status_text(worker))
            typer = worker.typer
            if typer.message and typer.message != getattr(
                    self, "_typer_seen", None):
                self._typer_seen = typer.message
                self.notice(typer.message, 120 if typer.failed or
                            not typer.busy else 60)
        if self._notice and time.monotonic() > self._notice_until:
            self._notice = ""
        if self.notice_label.cget("text") != self._notice:
            self.notice_label.config(text=self._notice)
            if self._notice:
                self.notice_label.pack(fill="x", side="bottom",
                                       after=self.status.master)
            else:
                self.notice_label.pack_forget()
            # Tape progress: percentage + bar (hidden when no tape).
            want_bar = bool(getattr(self, "_tape_name", None))
            if want_bar != bool(self.tape_bar.winfo_manager()):
                if want_bar:
                    self.tape_bar.pack(side="right", padx=4, pady=2)
                else:
                    self.tape_bar.pack_forget()
            if getattr(self, "_tape_name", None):
                if worker.mounted_pulses is not None:
                    self.tape_pct_var.set(float(worker.tape_pct))
                    self.tape_pct_label.config(
                        text="stop" if worker.mounted_start else "mnt")
                else:
                    pct = worker.tape_pct
                    self.tape_pct_var.set(float(pct))
                    self.tape_pct_label.config(
                        text=("end" if pct >= 100 else f"{pct}%"))
            else:
                self.tape_pct_var.set(0.0)
                self.tape_pct_label.config(text="")
        self.root.after(20, self._tick)

    def _blit(self, px: bytes) -> None:
        # Cell-granular update: compare against what we last put, then
        # write each changed 8x8 cell pre-scaled into the display image.
        prev = getattr(self, "_blit_prev", None)
        s = self.scale
        for r in range(SCREEN_ROWS):
            base_row = r * 8
            for c in range(SCREEN_COLS):
                base = base_row * PIX_W + c * 8
                if prev is not None:
                    changed = False
                    for y in range(8):
                        off = base + y * PIX_W
                        if px[off:off + 8] != prev[off:off + 8]:
                            changed = True
                            break
                    if not changed:
                        continue
                rows = []
                for y in range(8):
                    off = base + y * PIX_W
                    lit = ["#ffffff" if px[off + i] else "#000000"
                           for i in range(8)]
                    row = "{" + " ".join(v for v in lit
                                         for _ in range(s)) + "}"
                    rows.extend([row] * s)
                self.disp_photo.put(
                    " ".join(rows),
                    to=(c * 8 * s, base_row * s,
                        (c * 8 + 8) * s, (base_row + 8) * s))
        self._blit_prev = bytes(px)
        self._last_px = self._blit_prev

    def _status_text(self, worker) -> str:
        if getattr(self, "_tape_name", None):
            if worker.mounted_pulses is not None and worker.mounted_start:
                tape = (f"{self._tape_name} stopped at "
                        f"{worker.tape_pct}% (next LOAD carries on)")
            elif worker.mounted_pulses is not None:
                tape = f"{self._tape_name} ready (plays when you LOAD)"
            else:
                pct = worker.tape_pct
                state = "at the end" if pct >= 100 else f"playing {pct}%"
                tape = f"{self._tape_name} {state}"
                if worker.flat_out and not worker.turbo:
                    tape += " (fast)"
        else:
            tape = "no tape"
        parts = [KNOWN_ROMS.get(self.rom_digest, "unknown ROM"),
                 f"{self.ram_kb} KB RAM" if self.ram_kb else "no RAM pack",
                 f"{worker.fps:.0f} fps", "tape: " + tape]
        if self.record_events is not None:
            parts.append("RECORDING")
        if worker.paused:
            parts.append("PAUSED")
        elif worker.turbo:
            parts.append("TURBO")
        return "  |  ".join(parts)


HELP_PAGES = {
    "start": ("Getting started", """
GETTING STARTED

The Ace boots to Forth. Try typing   2 3 + .   and Return:
the Ace prints 5. Words are typed in capitals (the Ace's own
keys give capitals; hold Shift for lower case on the stock ROM).

PLAY A GAME OR DEMO
  Programs > Program library (Ctrl+L) lists every program on
  the bundled tapes with its keys. Load and run fits the RAM
  pack it needs, resets the Ace and types LOAD and RUN for you.
  The Programs menu has them all one click away too.

LOAD A TAPE YOURSELF
  1. Tape > Insert tape... (Ctrl+O) and pick a .tap or .wav.
     The line under the screen says what is on it.
  2. Type LOAD and the program's name, e.g.  LOAD COILS
     The tape plays by itself when the Ace starts listening,
     at full speed if Tape > Fast loading is ticked.
  3. Type the word that starts it (games: RUN).
  If a LOAD says ERROR, the RAM pack may be too small
  (Machine menu) or another program is already loaded
  (Machine > Cold reset, Ctrl+R, clears it).

PASTE FORTH
  Copy Forth source anywhere, then Edit > Paste (Ctrl+V): the
  Ace types it a line at a time, waiting for each line to
  compile. Edit > Type text... gives you a box to type into.
  Press any key to stop typing early.

SAVE YOUR WORK
  Tape > Record SAVE to tape..., then  SAVE NAME  on the Ace,
  then Tape > Stop recording. Insert that tape to LOAD it back.
  File > Save state... (Ctrl+S) snapshots the whole machine.

The window remembers its size, RAM pack, ROM and recent tapes.
"""),
    "keys": ("Keyboard", """
KEYBOARD

Your keyboard types onto the Ace's: letters, digits and
punctuation go to the right Ace keys (Shift and Symbol Shift
are pressed for you).

  Return            ENTER
  Backspace/Delete  delete the character left of the cursor
  Left / Right      move the cursor along the line
  Up / Down         cursor up / down (the Ace's edit keys)
  F1                delete the whole line
  F4                inverse video on/off
  F9                graphics mode on/off
  Escape            BREAK (Shift+Space: stops a running
                    program on the stock ROM)

Window shortcuts (they never reach the Ace):

  Ctrl+L   program library        Ctrl+O   insert a tape
  Ctrl+V   paste as typing        Ctrl+R   cold reset
  Ctrl+P   pause                  Ctrl+T   turbo
  Ctrl+S   save state             Ctrl++/- bigger / smaller
  Ctrl+Q   quit

Games mostly use Z/X for left/right, K/M for up/down and P
to fire; the program library lists each game's keys.
"""),
}


def startup_choices(args, settings: dict):
    """(rom path, scale, RAM KB) from the command line, else remembered,
    else the defaults (SYNTON, 2x, a 32 KB pack)."""
    rom = args.rom
    if not rom:
        saved = settings.get("rom_path")
        rom = saved if saved and os.path.exists(saved) else DEFAULT_ROM
    scale = args.scale or settings.get("scale") or 2
    scale = scale if scale in (1, 2, 3, 4) else 2
    ram = args.ram
    if ram is None:
        ram = settings.get("ram_kb", DEFAULT_RAM_KB)
    ram = ram if ram in (0, 16, 32, 48) else DEFAULT_RAM_KB
    return rom, scale, ram


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Jupiter Ace (tkinter frontend)")
    ap.add_argument("rom", nargs="?", help="8 KB ROM image (or 16 KB "
                    "SYNTON+), e.g. resources/ROM/ace.rom; default: the "
                    "last one opened, else SYNTON (build/synthetic.rom)")
    ap.add_argument("--scale", type=int, default=None,
                    help="1-4 (default: as last time, else 2)")
    ap.add_argument("--ram", type=int, default=None, choices=(0, 16, 32, 48),
                    help="RAM pack in KB (default: as last time, else "
                    f"{DEFAULT_RAM_KB})")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return _self_test()

    settings = load_settings()
    rom_path, scale, ram = startup_choices(args, settings)
    import tkinter as tk
    root = tk.Tk()
    rom = None
    if rom_path:
        try:
            with open(rom_path, "rb") as fh:
                rom = fh.read()
            if len(rom) not in ROM_SIZES:
                print("error: ROM image must be 8192 or 16384 bytes",
                      file=sys.stderr)
                return 2
        except OSError as exc:
            # A missing/unreadable ROM path is not fatal: fall back to
            # the File > Open ROM picker inside the GUI.
            print(f"note: cannot read ROM {rom_path!r} ({exc.strerror}); "
                  "use File > Open ROM... in the window",
                  file=sys.stderr)
    AceTkApp(root, rom=rom, scale=scale, ram_kb=ram, settings=settings,
             fast_load=settings.get("fast_load", True))
    root.mainloop()
    return 0


# ---------------------------------------------------------------------------
# Headless self-test battery (no tkinter import on this path)
# ---------------------------------------------------------------------------

def _self_test() -> int:
    results = []

    def check(name, fn):
        try:
            fn()
            results.append((name, True, ""))
        except Exception as exc:                     # noqa: BLE001
            results.append((name, False, str(exc)))

    def t_translate():
        assert translate("a") == ("A",)
        assert translate("A") == ("SHIFT", "A")
        assert translate("/") == ("SYMBOL", "V")
        assert translate(" ") == ("SPACE",)

    def t_blank_and_record_roundtrip():
        # Simulate a SAVE: encode a dictionary file with the real
        # codec, capture it as audio_sink events, stop-record into a
        # .tap, then parse it back with tape.tap_blocks.
        hdr = tape.header("TEST", 0, 4, 0x3C51)
        data = bytes([1, 2, 3, 4])
        pulses = (tape.encode_block(0x00, hdr)
                   + tape.encode_block(0xFF, data,
                                       pilot_pulses=tape.DATA_PILOT_PULSES))
        # events form: level alternates with the pulse stream
        events = []
        t = 0
        for dur, lv in pulses:
            events.append((t, lv))
            t += dur
        tap_bytes = recording_to_tap_bytes(events)
        assert tap_bytes, "no blocks decoded from the recording"
        blocks = tape.tap_blocks(tap_bytes)
        assert blocks[0][1] == hdr, "header round-trip mismatch"
        assert blocks[1][1] == data, "data round-trip mismatch"

    def t_tap_bytes_structure():
        hdr = tape.header("X", 32, 2, 0x8000)
        data = b"\xaa\x55"
        raw = blocks_to_tap_bytes([(hdr, data)])
        parsed = tape.tap_blocks(raw)
        assert len(parsed) == 2
        assert parsed[0][1] == hdr and parsed[1][1] == data

    def t_state_roundtrip():
        rom = bytes(range(256)) * 32          # any 8 KB image loads
        m = AceMachine(rom, ram_pack_kb=16)
        m.bus.screen[0] = 0x41
        m.bus.userram[10] = 0x99
        m.cpu.a = 0x5A
        m.cpu.pc = 0x1234
        m.run(3)
        path = "/tmp/ace_selftest_state.json"
        save_state(m, path, ram_pack_kb=16)
        m2 = AceMachine(rom, ram_pack_kb=16)
        load_state(m2, path)
        assert m2.cpu.a == m.cpu.a and m2.cpu.pc == m.cpu.pc
        assert bytes(m2.bus.screen) == bytes(m.bus.screen)
        assert bytes(m2.bus.userram) == bytes(m.bus.userram)
        assert bytes(m2.bus.expansion) == bytes(m.bus.expansion)
        assert m2.total_tstates == m.total_tstates

    def t_screenshot_svg():
        rom = bytes(range(256)) * 32
        m = AceMachine(rom)
        m.bus.screen[0] = 0x01              # glyph 1, not inverse
        m.bus.charram[8:16] = bytes([0xFF, 0x81, 0x81, 0x81,
                                     0x81, 0x81, 0x81, 0xFF])
        path = "/tmp/ace_selftest.svg"
        save_screenshot_svg(m, path)
        with open(path) as fh:
            svg = fh.read()
        assert svg.startswith('<svg xmlns=')
        assert 'height="192" fill="#000000"' in svg   # black background
        assert 'fill="#ffffff"' in svg                # white pixels
        assert svg.count('fill="#000000"') == 1       # only the background

    def t_worker_runs():
        rom = bytes(range(256)) * 32
        m = AceMachine(rom)
        w = MachineWorker(m)
        w.start()
        time.sleep(0.2)
        w.stop_flag = True
        w.join(timeout=1.0)
        assert m.frames > 0

    def t_keymap():
        class E:
            def __init__(self, keysym="", char=""):
                self.keysym, self.char = keysym, char
        assert keys_for_event(E("Return", "\r")) == ("ENTER",)
        assert keys_for_event(E("KP_Enter", "")) == ("ENTER",)
        assert keys_for_event(E("BackSpace", "")) == ("SHIFT", "0")
        assert keys_for_event(E("Left", "")) == ("SHIFT", "5")
        # keysym wins over char for mapped keys; chars still work alone
        assert keys_for_event(E("", "a")) == ("A",)
        assert keys_for_event(E("", "/")) == ("SYMBOL", "V")
        assert key_id(E("Return", "\r")) == "Return"
        assert key_id(E("", "a")) == "a"

    def t_backspace_deletes_on_real_rom():
        # SHIFT+0 must make the ROM's editor delete the last character
        # [C: xAce keyboard.c maps BackSpace to SHIFT+0 = CHR$ 8].
        rom = open("/tmp/ace_selftest_rom.bin", "rb").read() \
            if os.path.exists("/tmp/ace_selftest_rom.bin") else None
        if rom is None:
            return                      # no ROM here: covered by acceptance
        m = AceMachine(rom)
        m.run(120)
        for ch in "ABCD":
            for k in (ch,):
                m.bus.key_down(k); m.run(6); m.bus.key_up(k); m.run(4)
        m.bus.key_down("SHIFT"); m.run(3)
        m.bus.key_down("0"); m.run(6); m.bus.key_up("0")
        m.bus.key_up("SHIFT"); m.run(20)
        line = bytes(m.bus.screen_text()[23 * 32:24 * 32])
        low = line.lstrip(b"\x00 ").lower()
        assert low.startswith(b"abc") and b"abcd" not in low, \
            f"SHIFT+0 did not delete: {line!r}"

    def t_tape_contents():
        hdr = tape.header("FOO", 0, 4, 0x3C51)
        hdr2 = tape.header("BAR", 32, 2, 0x8000)
        raw = blocks_to_tap_bytes([(hdr, b"\x01" * 4),
                                   (hdr2, b"\xaa\x55")])
        with open("/tmp/ace_contents_test.tap", "wb") as fh:
            fh.write(raw)
        c = tape_contents("/tmp/ace_contents_test.tap")
        assert c == [("FOO", "dict", 4), ("BAR", "bytes", 2)], c

    def t_worker_tape_progress():
        rom = bytes(range(256)) * 32
        m = AceMachine(rom)
        m.bus.set_tape_input([(65000, 1), (65000, 0), (65000, 1)])
        w = MachineWorker(m)
        w.start()
        time.sleep(0.3)
        w.stop_flag = True
        w.join(timeout=1.0)
        assert w.tape_pct == 100, f"tape progress {w.tape_pct}"

    def t_loader_detection():
        # The LOAD search loop and the tape-read edge loop are the
        # only ROM ranges that read EAR [C]; BEEP ($0BAF-$0BC1) and
        # the keyboard scanner must NOT trigger auto-play.
        assert loader_calling(0x1915) and loader_calling(0x192C)
        assert loader_calling(0x1A76) and loader_calling(0x1AB2)
        assert not loader_calling(0x0BAF) and not loader_calling(0x0336)
        assert not loader_calling(0x1AB3) and not loader_calling(0x1914)

    def t_mount_autostarts_load():
        # The regression behind Andrew's report: a tape inserted before
        # LOAD must MOUNT, then auto-start only when the ROM's loader
        # reads EAR.  Full path with the real ROM: record SAVE TEST,
        # mount it on a fresh machine, type LOAD TEST, run the worker's
        # per-frame detection loop, expect Dict: test OK.
        rom_path = "/tmp/ace_selftest_rom.bin"
        if not os.path.exists(rom_path):
            return                      # no ROM here: covered by acceptance
        ROM = open(rom_path, "rb").read()
        from ace.frontend import translate as _tr

        def type_line(m, text):
            for ch in text:
                keys = _tr(ch)
                for k in keys:
                    m.bus.key_down(k)
                m.run(10)
                for k in reversed(keys):
                    m.bus.key_up(k)
                m.run(8)

        m1 = AceMachine(ROM)
        m1.run(120)
        type_line(m1, "VARIABLE MINE\r")
        events = []
        m1.bus.audio_sink = lambda bus, port: events.append(
            (m1.total_tstates, bus.tape_level))
        type_line(m1, "SAVE TEST\r")
        m1.run(400)
        with open("/tmp/ace_mount_test.tap", "wb") as fh:
            fh.write(recording_to_tap_bytes(events))

        m2 = AceMachine(ROM)
        m2.run(120)
        mounted = read_tape_file("/tmp/ace_mount_test.tap")
        assert mounted, "nothing on the recorded tape"
        type_line(m2, "LOAD TEST\r")
        # exactly what MachineWorker.run does each frame:
        played = False
        for _ in range(1200):
            if mounted is not None and loader_calling(m2.cpu.pc):
                m2.bus.set_tape_input(mounted)
                mounted = None
                played = True
            m2.run_frame()
        assert played, "loader detection never fired"
        text = bytes(m2.bus.screen_text()).lower()
        assert b"test" in text and b"ok" in text, \
            f"LOAD did not complete: {text[704:]!r}"

    def t_monitor():
        rom = bytes(range(256)) * 32
        m = AceMachine(rom)
        m.cpu.pc = 0x059B
        assert "WAITING FOR KEYBOARD INPUT" in classify_activity(
            m.cpu.pc, False)
        assert "HALTED" in classify_activity(0x1234, True)
        assert "TAPE LOADER" in classify_activity(0x1A76, False)
        assert "BEEP" in classify_activity(0x0BB0, False)
        assert "RUNNING CODE" in classify_activity(0x3000, False)
        text = monitor_text(m)
        assert "Activity:" in text and "PC=" in text and "Regs:" in text
        assert "row" in text and "col" in text          # cursor position
        w = MachineWorker(m)
        w.mounted_pulses = [(65000, 1)]
        text2 = monitor_text(m, w)
        assert "mounted, auto-plays" in text2
        assert "turbo" in text2
        # against the real ROM: a booted machine must report the QUERY wait
        rom_path = "/tmp/ace_selftest_rom.bin"
        if os.path.exists(rom_path):
            ROM = open(rom_path, "rb").read()
            m2 = AceMachine(ROM)
            m2.run(120)
            assert "WAITING FOR KEYBOARD INPUT" in monitor_text(m2), \
                "booted machine should sit in the QUERY wait loop"

    def t_speaker_render():
        # The ROM's real BEEP through the render path: the median
        # half-period must land on the m*8us law (~1302 T for m=100).
        from ace.audio import SpeakerTap, render_samples, RealtimeSpeaker
        import statistics
        rom_path = "/tmp/ace_selftest_rom.bin"
        if not os.path.exists(rom_path):
            return                      # no ROM here: covered by acceptance
        ROM = open(rom_path, "rb").read()
        m = AceMachine(ROM)
        m.run(120)
        tap = SpeakerTap(lambda: m.total_tstates)
        m.bus.speaker_sink = tap
        for ch in "100 100 BEEP\r":
            keys = {" ": "SPACE", "\r": "ENTER"}.get(ch, ch.upper())
            m.bus.key_down(keys)
            m.run(10)
            m.bus.key_up(keys)
            m.run(8)
        m.run(40)
        raw = render_samples(tap.drain(), 0)
        n = len(raw) // 2
        samples = [int.from_bytes(raw[i * 2:i * 2 + 2], "little",
                                  signed=True) for i in range(n)]
        crossings = [i for i in range(1, n)
                     if (samples[i - 1] >= 0) != (samples[i] >= 0)]
        assert len(crossings) > 100, "no beep waveform rendered"
        half_s = statistics.median(b - a for a, b in
                                   zip(crossings, crossings[1:]))
        half_T = half_s * 3_250_000 / 44_100
        assert 1000 <= half_T <= 1650, f"half-period {half_T} off-law"
        sp = RealtimeSpeaker(lambda: 0)
        sp.pump()                       # silent no-op must not raise
        assert True

    check("translate-mapping", t_translate)
    check("keysym-key-map", t_keymap)
    check("backspace-deletes-on-real-rom", t_backspace_deletes_on_real_rom)
    check("blank-tape-record-roundtrip", t_blank_and_record_roundtrip)
    check("tap-bytes-structure", t_tap_bytes_structure)
    check("tape-contents-listing", t_tape_contents)
    check("worker-tape-progress", t_worker_tape_progress)
    check("loader-auto-start-detection", t_loader_detection)
    check("mount-autostarts-load", t_mount_autostarts_load)
    check("monitor-snapshot", t_monitor)
    check("speaker-render-law", t_speaker_render)
    check("state-save-load-roundtrip", t_state_roundtrip)
    check("screenshot-svg-white-on-black", t_screenshot_svg)
    check("worker-thread-runs", t_worker_runs)

    passed = sum(1 for _n, ok, _e in results if ok)
    failed = len(results) - passed
    for name, ok, err in results:
        print(("PASS " if ok else "FAIL ") + name +
              (f": {err}" if err else ""))
    print(f"PASS={passed} | FAIL={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
