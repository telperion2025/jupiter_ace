"""Jupiter Ace machine (Stage 1: headless).

Ties the Z80 core to the AceBus with a T-state scheduler.  Clock: 3.25 MHz
Z80A; 50 Hz field rate assumed for the UK PAL machine [S].  Scanline-
granular scheduling (design-spec §2 TBD #1 default).  Keyboard, buzzer and
cassette plumbing land in Stage 2/4/5; the hook points are the port_in /
port_out methods on the bus and the per-frame callback here.
"""

from typing import Callable, Optional

from z80.core import Z80
from ace.memory import AceBus

CLOCK_HZ = 3_250_000          # Z80A clock [C]
FRAME_HZ = 50                  # assumed PAL field rate [S][TBD]
T_STATES_PER_FRAME = CLOCK_HZ // FRAME_HZ   # 65000


class AceMachine:
    """One Jupiter Ace: CPU + partially-decoded memory + scheduler."""

    def __init__(self, rom: bytes, ram_pack_kb: int = 0,
                 strict_echoes: bool = False) -> None:
        self.bus = AceBus(rom, ram_pack_kb=ram_pack_kb,
                          strict_echoes=strict_echoes)
        self.cpu = Z80(self.bus)
        self.total_tstates = 0
        self.frames = 0
        # The Ace's INT line is driven by the video timing: exactly one
        # 50 Hz pulse per frame, accepted by IM1 (ROM does IM 1 during
        # cold start), vector 0x0038.  Golden law: xAce SIGALRM handler
        # (10 ms) + `push PC; PC=0x38` in z80.c mainloop.  [C]
        self.interrupts = True
        # Called once per emulated frame with (machine) for frontend hooks.
        self.frame_callback: Optional[Callable[["AceMachine"], None]] = None

    # ---- Scheduler ---------------------------------------------------------
    def step(self) -> int:
        """Execute one CPU instruction, return T-states consumed."""
        return self.cpu.step()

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
            dt = self.cpu.step()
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
            "screen": bytes(self.bus.screen),
            "charram": bytes(self.bus.charram),
            "userram": bytes(self.bus.userram),
            "expansion": (bytes(self.bus.expansion)
                          if self.bus.expansion is not None else None),
            "total_tstates": self.total_tstates,
            "frames": self.frames,
        }
