# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Entry point for the Mac app (JupiterAce.app).

PyInstaller freezes this script with the ``ace`` and ``z80`` packages.
The SYNTON ROM and the in-house tapes are bundled under ``build/`` inside
the app, so a double-click boots straight to the Forth prompt:

  * no ROM argument -> the ROM opened last time, and the first time the
    bundled ``build/synthetic.rom`` (SYNTON 8 KB);
  * no ``--ram`` -> the pack used last time, at first 32 KB, enough for
    every bundled tape (Machine > RAM pack still changes it);
  * Programs > Program library lists every bundled program and loads
    and starts one with a click;
  * Tape > Insert tape... and File > Open ROM... open in the bundled
    folder, which holds SYNTON (``synthetic.rom``) and SYNTON+
    (``synthetic-16k.rom``) as well as the tapes.

``--boot-check`` boots the bundled ROM headless, types ``2 3 + .`` and
checks the Ace answers ``5``, and parses every bundled tape: CI runs it inside the built app.

``--gui-check`` opens the real window and drives it through menus and
key events (see ``macos/gui_check.py``).

Any other arguments are passed to ``ace.tkfrontend`` unchanged, so
``JupiterAce.app/Contents/MacOS/JupiterAce --self-test`` runs the
headless self-test from the frozen app.  Run unfrozen it behaves the
same from a checkout (resources come from the repository root).
"""

import os
import sys


def resource_root() -> str:
    """The folder holding ``build/``: inside the app, or the repo root."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return frozen
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def app_argv(argv, root):
    """The arguments for ``ace.tkfrontend``: passed through unchanged.

    With no ROM or ``--ram`` the window boots what it booted last time
    (remembered in the user's settings), and the first time the bundled
    SYNTON with a 32 KB pack, enough for every bundled tape: main()
    points ``tkfrontend.DEFAULT_ROM`` at the bundled copy.
    """
    return list(argv)


def boot_check(root) -> int:
    """Headless smoke test of the bundled ROM and tapes (no window)."""
    from ace.frontend import translate
    from ace.machine import AceMachine
    from ace import tape
    answered = True
    for name in ("synthetic.rom", "synthetic-16k.rom"):
        with open(os.path.join(root, "build", name), "rb") as fh:
            m = AceMachine(fh.read(), ram_pack_kb=32)
        m.run(120)
        for ch in "2 3 + .\r":
            keys = translate(ch)
            for k in keys:
                m.bus.key_down(k)
            m.run(10)
            for k in reversed(keys):
                m.bus.key_up(k)
            m.run(8)
        m.run(20)
        text = m.bus.screen_text()
        lines = [bytes(b if 32 <= b < 127 else 32
                       for b in text[r * 32:r * 32 + 32]).decode().strip()
                 for r in range(24)]
        ok = any(ln.replace(" ", "").endswith("+.5") for ln in lines)
        print(f"{name}: " + " | ".join(ln for ln in lines if ln)
              + ("" if ok else "  <- no answer"))
        answered = answered and ok
    tapes = sorted(os.path.join(d, f) for d, _s, fs in
                   os.walk(os.path.join(root, "build")) for f in fs
                   if f.endswith(".tap"))
    for t in tapes:
        with open(t, "rb") as fh:
            if not list(tape.tap_blocks(fh.read())):
                print(f"empty tape: {t}")
                return 1
    print(f"tapes bundled: {len(tapes)}")
    import time
    t0 = time.monotonic()
    m.run(100)
    rate = 100 / (time.monotonic() - t0)
    print(f"host speed: {rate:.0f} emulated frames/s flat out "
          "(a real Ace runs 50)")
    if not answered or not tapes:
        print("boot check FAILED")
        return 1
    print("boot check OK")
    return 0


def main() -> int:
    root = resource_root()
    if not getattr(sys, "_MEIPASS", None):
        sys.path.insert(0, root)
    # Finder may launch with "-psn_..." on old macOS: drop it.
    argv = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    if argv == ["--boot-check"]:
        return boot_check(root)
    from ace import tkfrontend
    if argv == ["--gui-check"]:
        if getattr(sys, "_MEIPASS", None):
            import gui_check
        else:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import gui_check
        return gui_check.run(tkfrontend, root)
    tkfrontend.TAPE_DIR = os.path.join(root, "build")
    tkfrontend.ROM_DIR = os.path.join(root, "build")
    tkfrontend.DEFAULT_ROM = os.path.join(root, "build", "synthetic.rom")
    return tkfrontend.main(app_argv(argv, root))


if __name__ == "__main__":
    sys.exit(main())
