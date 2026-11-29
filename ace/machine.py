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

CLOCK_HZ = 3_250_000          # Z80A clock [C]
FRAME_HZ = 50                  # PAL field rate [C]
T_STATES_PER_FRAME = CLOCK_HZ // FRAME_HZ   # 65000
# Video frame structure [C: jupiter-ace.co.uk "Modifying a 50 Hz Jupiter
# Ace to 60Hz" (Edwin Blink, July 2005): a 50 Hz TV frame is 312 lines,
# the display is drawn on the first 192 lines, and the vertical sync
# pulse is generated after line 248.  312 lines x ~208.3 T = 65000 T
# exactly: the CPU clock is derived from the same video counter chain
# (one crystal; see the site's overclocking page - the mod re-taps the
# counter to double the CPU clock), so LINE_T is the unit a scanline-
# granular scheduler (design-spec TBD #1/#9) should step in.
FRAME_LINES = 312             # lines per 50 Hz TV frame [C]
DISPLAY_LINES = 192           # visible display lines [C]
VSYNC_LINE = 248              # vertical sync generated after this line [C]
LINE_T = T_STATES_PER_FRAME / FRAME_LINES   # ~208.3 T per line


class AceMachine:
    """One Jupiter Ace: CPU + partially-decoded memory + scheduler."""

    def __init__(self, rom: bytes, ram_pack_kb: int = 0,
                 strict_echoes: bool = False,
                 video_stall: int = 0) -> None:
        self.bus = AceBus(rom, ram_pack_kb=ram_pack_kb,
                          strict_echoes=strict_echoes)
        self.cpu = Z80(self.bus)
        self.total_tstates = 0
        self.frames = 0
        # TBD #2: video-priority mirror stall.  A CPU access through the
        # video-priority windows (0x2400/0x2C00) contends with the video
        # fetch; this model charges `video_stall` T-states per such access.
        # It is off by default until hardware timing measurements settle
        # the real penalty (design-spec TBD #2).
        self.video_stall = video_stall
        self.stall_tstates = 0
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

        When `video_stall` is nonzero, each access through a video-priority
        mirror adds that many T-states (TBD #2 model).
        """
        before = self.bus.video_priority_hits
        dt = self.cpu.step()
        hits = self.bus.video_priority_hits - before
        if self.video_stall and hits:
            extra = self.video_stall * hits
            self.stall_tstates += extra
            dt += extra
        return dt

    def _pulse_interrupt(self) -> None:
        """One-frame INT pulse (raises then completes acceptance)."""
        cpu = self.cpu
        cpu.int_line = True
        cpu.step()
        cpu.int_line = False

    def run_frame(self) -> None:
        """Advance the machine by one 50 Hz frame (65000 T-states).

        Issues the single video interrupt pulse first; the CPU accepts
        it at the next instruction boundary where iff1 allows.
        """
        if self.interrupts:
            self._pulse_interrupt()
        budget = self.total_tstates + T_STATES_PER_FRAME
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
