"""Jupiter Ace machine (Stage 1: headless).

Ties the Z80 core to the AceBus with a T-state scheduler.  Clock: 3.25 MHz
Z80A; 50 Hz field rate for the UK PAL machine [C].  Scanline-
granular scheduling (design-spec §2 TBD #1 default).  Keyboard, buzzer and
cassette plumbing land in Stage 2/4/5; the hook points are the port_in /
port_out methods on the bus and the per-frame callback here.
"""

from typing import Callable, Optional

from z80.core import Z80
from ace.memory import AceBus

CLOCK_HZ = 3_250_000          # Z80A clock: 6.5 MHz crystal / 2 [C]
# Video frame structure [C], read off the Ace schematic (Bodo Wenzel's
# redraw, annotated by nocash, jupiter-ace.co.uk "Jupiter ACE 3K issue 1 &
# 2 schematics") and cross-checked against Edwin Blink's 60 Hz article:
#
# * One 6.5 MHz crystal drives a ripple counter chain.  CNT0 (the dot
#   clock / 2) is buffered into the Z80 CLK, so 1 T-state = 2 dots.
# * Horizontal: Z21C ANDs CNT5|CNT7|CNT8 (32+128+256) into the counter's
#   CLR, so a line is 416 dots = 208 T exactly.
# * Vertical: vres' = CNT12|CNT13|CNT14 (8+16+32) AND CNT17 (256) clears
#   the line counter at 312, so a frame is 312 x 208 = 64896 T
#   (50.08 Hz, not exactly 50).
# * /blank (also called VIDEN) is high only while X < 256 dots (CNT8 low)
#   and Y < 192 (Z19A/Z20B/Z25A): the display window is the first 128 T
#   of each of the first 192 lines.
# * /INT = NAND(vsync): vsync = CNT15&CNT16&vsync', i.e. lines 248-255,
#   so INT is low for 8 lines (1664 T) starting at line 248.
FRAME_HZ = 50                  # nominal PAL field rate (real: 50.08 Hz)
LINE_T = 208                  # T-states per scanline [C]
FRAME_LINES = 312             # lines per 50 Hz TV frame [C]
DISPLAY_LINES = 192           # visible display lines [C]
DISPLAY_T = 128               # display part of a line: 256 dots [C]
VSYNC_LINE = 248              # INT/vsync starts on this line [C]
T_STATES_PER_FRAME = LINE_T * FRAME_LINES   # 64896
INT_T = 8 * LINE_T            # INT held low for 8 lines (1664 T) [C]


def video_wait_states(frame_t: int) -> int:
    """Wait states for one access through a video-priority mirror.

    `frame_t` is the T-state, counted from the start of INT, at which T1 of
    the memory cycle begins.  On the Ace, /WAIT = OR(/vram.mreq,
    NAND(A10, /blank)) (schematic Z19C + Z26A): an access with A10 set
    (0x2400-0x27FF screen, 0x2C00-0x2FFF char RAM) holds the Z80 in WAIT
    for as long as the beam is in the display window.  The Z80 samples
    /WAIT on the falling edge of T2 (1.5 T after T1 starts) and of each
    inserted Tw, so the count is the number of those sample points that
    fall inside the window.  Work in dots (half T-states) to keep the
    half-cycle exact.  Result: 0 in the border/blanking, up to 128 T at
    the left edge of a display line, never more (the window ends every
    line).  Sub-T-state phase (CLK inverter, the 2n2 on /WAIT) is not
    modelled; expect +-1 T against real hardware.
    """
    dots_per_frame = 2 * T_STATES_PER_FRAME
    dot = (2 * (frame_t + VSYNC_LINE * LINE_T) + 3) % dots_per_frame
    line, x = divmod(dot, 2 * LINE_T)
    if line >= DISPLAY_LINES or x >= 2 * DISPLAY_T:
        return 0
    return (2 * DISPLAY_T - x + 1) // 2


class AceMachine:
    """One Jupiter Ace: CPU + partially-decoded memory + scheduler."""

    def __init__(self, rom: bytes, ram_pack_kb: int = 0,
                 strict_echoes: bool = False,
                 video_wait: bool = False) -> None:
        self.bus = AceBus(rom, ram_pack_kb=ram_pack_kb,
                          strict_echoes=strict_echoes)
        self.cpu = Z80(self.bus)
        self.total_tstates = 0
        self.frames = 0
        # Video-priority mirror wait (design-spec TBD #2, settled from the
        # schematic): see `video_wait_states`.  Off by default for now:
        # the SYNTON ROM keeps its tape state at $2710/$2711 (video-priority
        # mirror), so with the wait on its SAVE/LOAD pulses jitter by up to
        # 128 T, exactly as they would on a real Ace.  The stock ROM passes
        # SAVE/LOAD/BEEP acceptance with it on.  Pass video_wait=True.
        self.video_wait = video_wait
        self.stall_tstates = 0
        # T-state at which the current frame's INT started; the beam
        # position for the wait model is measured from here.
        self.frame_start = 0
        self._frame_origin: Optional[int] = None
        # The Ace's INT line is driven by the video timing: exactly one
        # 50 Hz pulse per frame, accepted by IM1 (ROM does IM 1 during
        # cold start), vector 0x0038.  Golden law: xAce SIGALRM handler
        # (10 ms) + `push PC; PC=0x38` in z80.c mainloop.  [C]
        self.interrupts = True
        # Called once per emulated frame with (machine) for frontend hooks.
        self.frame_callback: Optional[Callable[["AceMachine"], None]] = None

    # ---- Scheduler ---------------------------------------------------------
    def step(self) -> int:
        """Execute one CPU instruction, return T-states consumed.

        With `video_wait` on, each access through a video-priority mirror
        adds the wait states the real /WAIT logic would insert at that beam
        position.  The CPU core has no per-cycle bus timing, so the k-th of
        n such accesses in an instruction is placed in the instruction's
        last n memory cycles (3 T each), which is where operand and data
        accesses sit for nearly every Z80 instruction.  Code executed from
        the mirror itself (M1 fetches) is placed the same way and may be
        off by a few T.
        """
        before = self.bus.video_priority_hits
        dt = self.cpu.step()
        hits = self.bus.video_priority_hits - before
        if self.video_wait and hits:
            start = self.total_tstates - self.frame_start
            extra = 0
            for k in range(hits):
                offset = max(0, dt - 3 * (hits - k))
                extra += video_wait_states(start + offset + extra)
            self.stall_tstates += extra
            dt += extra
        return dt

    def _pulse_interrupt(self) -> int:
        """INT pulse: raise the line for one instruction boundary.

        Returns the T-states of the step taken (the 13 T IM1 acceptance,
        or an ordinary instruction if interrupts are disabled), which the
        caller adds to the clock.
        """
        cpu = self.cpu
        cpu.int_line = True
        dt = self.step()
        cpu.int_line = False
        return dt

    def run_frame(self) -> None:
        """Advance the machine by one video frame (64896 T-states).

        The frame starts when INT goes low (line 248 of the video
        counter).  Frame boundaries are anchored to a fixed 64896 T grid
        so instruction overrun does not drift the beam phase.
        """
        if self._frame_origin is None:
            self._frame_origin = self.total_tstates
        self.frame_start = (self._frame_origin
                            + self.frames * T_STATES_PER_FRAME)
        if self.interrupts:
            dt = self._pulse_interrupt()
            self.total_tstates += dt
            self.bus.tick(dt)
        budget = self.frame_start + T_STATES_PER_FRAME
        while self.total_tstates < budget:
            dt = self.step()
            self.total_tstates += dt
            self.bus.tick(dt)     # advance tape-input (EAR) playback
        self.frames += 1
        if self.frame_callback is not None:
            self.frame_callback(self)

    def run(self, frames: int) -> None:
        for _ in range(frames):
            self.run_frame()

    # ---- Snapshot (design-spec §9; refined Stage 7) ------------------------
    def state(self) -> dict:
        c = self.cpu
        return {
            "version": 1,
            "a": c.a, "f": c.f, "b": c.b, "c": c.c, "d": c.d, "e": c.e,
            "h": c.h, "l": c.l, "a_": c.a_, "f_": c.f_, "b_": c.b_,
            "c_": c.c_, "d_": c.d_, "e_": c.e_, "h_": c.h_, "l_": c.l_,
            "ix": c.ix, "iy": c.iy, "sp": c.sp, "pc": c.pc,
            "i": c.i, "r": c.r, "iff1": c.iff1, "iff2": c.iff2,
            "im": c.im, "halted": c.halted,
            "rom_bank": self.bus.rom_bank,
            "screen": bytes(self.bus.screen),
            "charram": bytes(self.bus.charram),
            "userram": bytes(self.bus.userram),
            "expansion": (bytes(self.bus.expansion)
                          if self.bus.expansion is not None else None),
            "total_tstates": self.total_tstates,
            "frames": self.frames,
        }
