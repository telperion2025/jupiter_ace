#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Gorillas probe 1.3 - interpreted-Forth throughput on the real ROM.

Design-spec docs/gorillas/design-spec.md, Phase 1 step 1.3 and the
performance budget in section 4: "target >= 25 steps/s on the emulated
3.25 MHz machine."  The benchmark step has the shape of a real physics
step: two variable reads, a multiply/divide pair and a store each for
the two axes, then a PLOT.

Verifier:
  PASS speed : a PLOT-bearing step fits the 25 steps/s budget
               (<= 130000 T-states per step; 1 s = 3.25M T).

Usage: python3 probes/gorillas/1_3_speed.py /path/to/ace.rom
"""
import sys

from ace_drive import Ace, load_rom

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (": " + detail if detail else ""))


def timed(ace, line, idle_line="0"):
    """Run one line at the prompt; return the T-states it consumed.

    The ENTER/settle overhead is common to every measurement and cancels
    in the differences we report.
    """
    ace.inject(idle_line, settle=1)
    ace.wait_idle()
    before = ace.m.total_tstates
    ace.inject(line, settle=1)
    ace.wait_idle()
    return ace.m.total_tstates - before


def main():
    rom = load_rom(sys.argv[1] if len(sys.argv) > 1 else "ace.rom")
    ace = Ace(rom)
    ace.define("INVIS")

    # Loop cost: 1+ plus the DO..LOOP overhead.
    ace.define(": SPIN", "0 1000 0 DO", "1+ LOOP DROP ;")
    ace.define(": SPIN2", "0 2000 0 DO", "1+ LOOP DROP ;")
    t1000 = timed(ace, "SPIN")
    t2000 = timed(ace, "SPIN2")
    per_loop = (t2000 - t1000) / 1000
    print(f"  DO..LOOP + 1+ : {per_loop:.1f} T  (raw {t1000} / {t2000})")

    # A physics-shaped step: two axes, mul/div, store, one PLOT.
    ace.define("VARIABLE BX")
    ace.define("VARIABLE BY")
    ace.define(": STEP", "BX @ 9 * 10 / BX !",
               "BY @ 9 * 10 / BY !",
               "BX @ BY @ 1 PLOT ;")
    ace.define(": STEPS 30 BX ! 40 BY !", "0 100 0 DO STEP LOOP ;")
    ace.define(": STEPS2 30 BX ! 40 BY !", "0 200 0 DO STEP LOOP ;")
    t100 = timed(ace, "STEPS")
    t200 = timed(ace, "STEPS2")
    per_step = (t200 - t100) / 100
    print(f"  physics step (2 mul/div + PLOT): {per_step:.0f} T "
          f"(raw {t100} / {t200})")
    if ace.err != 0xFF:
        print(f"  ROM error {ace.err} during the benchmark")

    frames_per_step = per_step / 65000
    print(f"  = {frames_per_step:.3f} frames/step; "
          f"{50 / frames_per_step:.0f} steps/s at 50 Hz")
    budget = 3_250_000 / 25          # T-states allowed per step for 25/s
    check("speed", 0 < per_step <= budget,
          f"{per_step:.0f} T/step vs {budget:.0f} T budget "
          f"({50 / frames_per_step:.0f} steps/s)")

    print(f"  HERE={ace.here:04X} SPARE={ace.spare:04X} "
          f"free~{ace.free_bytes()} bytes")

    passed = sum(results)
    print(f"PASS={passed} | FAIL={len(results) - passed}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
