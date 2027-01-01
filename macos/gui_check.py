# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Drive the real emulator window the way a person does (CI GUI check).

Run by ``JupiterAce.app/Contents/MacOS/JupiterAce --gui-check`` (or
``python3 macos/jupiter_ace_app.py --gui-check`` from a checkout, which
needs a display: Xvfb on Linux).  It opens the actual tkinter window
with the bundled SYNTON ROM and a 32 KB pack, then works through the
menus and the keyboard binding:

  1. boot: no warning dialog, status bar names SYNTON;
  2. Machine > Cold reset, then type ``2 3 + .`` Return -> ``5``;
  3. a shifted key whose release names another keysym ("+" pressed,
     "equal" released) leaves no Ace key stuck;
  4. File > Open ROM... SYNTON+ (16 KB) -> boots, answers ``5``;
  5. File > Open ROM... SYNTON again;
  6. About and the tape listing dialog: then keys still reach the
     machine (the focus regression); Ctrl+P pauses without typing;
     Edit > Paste types four lines; the help pages and the program
     library open; the library runs SPIRO by itself;
  7. Tape > Insert tape... coils.tap: LOAD CARD, CARD, FORGET CARD,
     LOAD COILS, RUN (the tape stops after the card and carries on);
  8. Tape > Insert tape... farhaul.tap, type LOAD FARHAUL (turbo on),
     the game loads, FARHAUL shows its title screen; then a new
     commander saved with Tape > Record SAVE and loaded back with L.

Only the file pickers are answered by the script, and the message boxes
are recorded instead of blocking.  Any warning or error box, or any
exception in a Tk callback, fails the check.  Keys go in as Tk key
events on the focused widget, through the window's own bindings.
"""

import os
import sys
import time

KEYSYMS = {" ": "space", "+": "plus", ".": "period", "\r": "Return",
           "=": "equal", "-": "minus"}


def run(tkfrontend, root_dir) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    build = os.path.join(root_dir, "build")
    boxes, errors, picks = [], [], []

    def box(kind, ret=None):
        def f(title=None, message=None, **_kw):
            boxes.append((kind, title, message))
            print(f"  [{kind}] {title}: {(message or '').splitlines()[0][:70]}")
            return ret
        return f
    messagebox.showwarning = box("warning")
    messagebox.showerror = box("error")
    messagebox.showinfo = box("info", "ok")
    messagebox.askyesno = box("askyesno", True)
    filedialog.askopenfilename = lambda **kw: picks.pop(0) if picks else ""
    filedialog.asksaveasfilename = filedialog.askopenfilename

    import threading
    import traceback

    def thread_error(args):
        text = "".join(traceback.format_exception(
            args.exc_type, args.exc_value, args.exc_traceback))
        print(f"  [thread {args.thread.name if args.thread else '?'}] "
              + text, flush=True)
        errors.append(f"thread: {args.exc_type.__name__}: {args.exc_value}")
    threading.excepthook = thread_error

    root = tk.Tk()
    def callback_error(et, ev, tb):
        print("  [callback] " + "".join(
            traceback.format_exception(et, ev, tb)), flush=True)
        errors.append(f"{et.__name__}: {ev}")
    root.report_callback_exception = callback_error
    with open(os.path.join(build, "synthetic.rom"), "rb") as fh:
        app = tkfrontend.AceTkApp(root, rom=fh.read(), scale=2, ram_kb=32)

    def menu_item(menu_label, item_prefix):
        bar = root.nametowidget(root["menu"])
        for i in range(bar.index("end") + 1):
            if bar.type(i) == "cascade" and \
                    bar.entrycget(i, "label") == menu_label:
                sub = root.nametowidget(bar.entrycget(i, "menu"))
                for j in range(sub.index("end") + 1):
                    if sub.type(j) != "separator" and sub.entrycget(
                            j, "label").startswith(item_prefix):
                        return sub, j
        raise AssertionError(f"no menu item {menu_label} > {item_prefix}")

    def invoke(menu_label, item_prefix):
        sub, j = menu_item(menu_label, item_prefix)
        sub.invoke(j)

    def screen():
        raw = app.machine.bus.screen_text()
        return ["".join(chr(b & 127) if 32 <= (b & 127) < 127 else " "
                        for b in raw[r * 32:(r + 1) * 32]).rstrip()
                for r in range(24)]

    def target():
        return root.focus_get() or root

    def press(ks):
        target().event_generate("<KeyPress>", keysym=ks, when="tail")

    def release(ks):
        target().event_generate("<KeyRelease>", keysym=ks, when="tail")

    failures = []

    def check(cond, what):
        print(("PASS " if cond else "FAIL ") + what, flush=True)
        if not cond:
            failures.append(what)
            print("  screen: " + " | ".join(r for r in screen() if r.strip()))

    def no_bad_boxes(what):
        bad = [b for b in boxes if b[0] in ("warning", "error")]
        check(not bad and not errors,
              f"{what}: no warning/error dialogs or callback errors"
              + (f" (got {bad + errors})" if bad or errors else ""))
        boxes.clear()
        errors.clear()

    def steps():
        # generator: yields milliseconds to wait before the next step
        def typed(text):
            for ch in text:
                ks = KEYSYMS.get(ch, ch)
                press(ks)
                yield 90
                release(ks)
                yield 70

        def settle(frames=25):
            # Keys are applied in emulated time: wait for the queue to
            # drain, then for the machine to run its answer.
            t_end = time.monotonic() + 60
            while app._key_queue and time.monotonic() < t_end:
                yield 50
            f0 = app.machine.frames
            while app.machine.frames - f0 < frames and \
                    time.monotonic() < t_end:
                yield 50

        def answered():
            return any(r.replace(" ", "").endswith("+.5") for r in screen())

        # A desktop gives the launched app keyboard focus; a bare X server
        # (Xvfb, no window manager) or a CI session may not.
        root.lift()
        root.focus_force()
        yield 2500
        no_bad_boxes("boot")
        check("SYNTON 8 KB" in app.status.cget("text"),
              "status bar names SYNTON 8 KB")
        # Speed depends on the host (CI's Intel Mac VMs manage ~30):
        # reported, not checked.
        print(f"NOTE machine speed {app.worker.fps:.1f} frames/s "
              "(a real Ace runs 50)", flush=True)

        invoke("Machine", "Cold reset")
        yield 2500
        no_bad_boxes("cold reset")
        yield from typed("2 3 + .\r")
        yield from settle()
        check(answered(), "typing 2 3 + . after a reset answers 5")

        # Shift released first: the release keysym differs ("equal").
        press("plus")
        yield 90
        release("equal")
        yield 300
        check(not app.held, "no key stuck after a shifted release")
        yield from settle(5)

        # Rollover: "." (SYMBOL+M) pressed before the space is let go.
        yield from typed("\r7 8 +")
        press("space")
        yield 60
        press("period")
        yield 90
        release("space")
        yield 30
        release("period")
        yield 70
        yield from typed("\r")
        yield from settle()
        check(any(r.replace(" ", "").endswith("78+.15") for r in screen()),
              "rolled-over keys (space still down when . is pressed) type "
              "7 8 + . -> 15")

        picks.append(os.path.join(build, "synthetic-16k.rom"))
        invoke("File", "Open ROM")
        yield 2500
        no_bad_boxes("Open ROM SYNTON+")
        check("SYNTON+ 16 KB" in app.status.cget("text"),
              "status bar names SYNTON+ 16 KB")
        yield from typed("2 3 + .\r")
        yield from settle()
        check(answered(), "SYNTON+ answers 5")

        picks.append(os.path.join(build, "synthetic.rom"))
        invoke("File", "Open ROM")
        yield 2500
        no_bad_boxes("Open ROM SYNTON")

        invoke("Help", "About")
        yield 200
        boxes.clear()
        # A real dialog hands focus back to the main window, not the
        # display canvas: put it there, as macOS does, before typing.
        root.focus_set()
        yield 200
        yield from typed("1 .\r")
        yield from settle()
        check(any(r.replace(" ", "").endswith("1.1") for r in screen()),
              "keys still reach the machine after a dialog")

        # Window shortcuts (Cmd on a Mac, Ctrl elsewhere) don't type onto
        # the Ace.
        target().event_generate(f"<{app.mod}-p>", when="tail")
        yield 300
        check(app.worker.paused, "Ctrl+P pauses")
        target().event_generate(f"<{app.mod}-p>", when="tail")
        yield 300
        check(not app.worker.paused, "Ctrl+P again resumes")
        yield from settle(10)
        check(not any(r.rstrip().endswith("p") for r in screen()),
              "the shortcut typed nothing on the Ace")

        # Edit > Paste types the clipboard a line at a time, waiting
        # for each line to finish (a 1 s busy loop in the middle).
        root.clipboard_clear()
        root.clipboard_append(": X 1000 0 DO LOOP ;\n"
                              ": W 30 0 DO X LOOP 7 . ;\nW\n4 5 + .\n")
        invoke("Edit", "Paste")
        t_end = time.monotonic() + 120
        while app.worker.typer.busy and time.monotonic() < t_end:
            yield 200
        yield from settle(30)
        flat = " ".join(screen()).replace(" ", "")
        check("W7" in flat and "45+.9" in flat,
              "Edit > Paste typed four lines, waiting for each")

        # Help pages and the library window open (and close).
        invoke("Help", "Keyboard")
        invoke("Help", "Getting started")
        yield 300
        check(len([w for w in root.winfo_children()
                   if isinstance(w, tk.Toplevel)]) >= 2,
              "Help > Keyboard and Getting started open")
        for w in root.winfo_children():
            if isinstance(w, tk.Toplevel):
                w.destroy()
        target().event_generate(f"<{app.mod}-l>", when="tail")
        yield 500
        win = app._library_win
        check(win is not None and win.winfo_exists(),
              "Ctrl+L opens the program library")
        if win is not None and win.winfo_exists():
            win.destroy()
        root.focus_force()
        yield 300

        # One click from the library: SPIRO (third program on the demo
        # tape) loads and runs with the RAM pack left alone.
        from ace import library
        progs = {p.name: p for p in library.scan(build)}
        app.launch(progs["SPIRO"])
        t_end = time.monotonic() + 300
        while app.worker.typer.busy and time.monotonic() < t_end:
            yield 500
        yield from settle(80)
        check(not app.worker.typer.failed and any(
            "SPIRO" in r for r in screen()),
              "Programs: SPIRO loads and runs by itself "
              f"({app.worker.typer.message})")
        check(app.ram_kb == 32 and "SPIRO" in root.title(),
              "the launch kept the 32 KB pack and titled the window")
        no_bad_boxes("program library")

        # A game tape the way games/README.md says: card, then game.
        # The tape must stop after the card and carry on for the game.
        invoke("Machine", "Cold reset")
        yield 1500
        picks.append(os.path.join(build, "games", "coils.tap"))
        invoke("Tape", "Insert tape")
        yield 300
        no_bad_boxes("Insert coils.tap")
        invoke("Machine", "Turbo")
        yield from typed("LOAD CARD\r")
        t_end = time.monotonic() + 300
        while time.monotonic() < t_end and not any(
                "LOAD CARD OK" in r for r in screen()):
            yield 500
        yield from settle(40)
        check(any("LOAD CARD OK" in r for r in screen()), "LOAD CARD")
        check(app.worker.mounted_pulses is not None
              and app.worker.mounted_start > 0,
              "the tape stopped after the card, keeping its place")
        yield from typed("CARD\r")
        yield from settle(60)
        # Wait until the card is fully drawn (no change for 50 frames),
        # as a reader would, before pressing a key to leave it.
        last, same_from = None, app.machine.frames
        t_end = time.monotonic() + 120
        while time.monotonic() < t_end:
            now = screen()
            if now != last:
                last, same_from = now, app.machine.frames
            elif app.machine.frames - same_from >= 50:
                break
            yield 100
        check(any("COILS" in r for r in screen()), "CARD shows the card")
        yield from typed(" ")
        yield from settle(25)
        yield from typed("FORGET CARD\r")
        yield from typed("LOAD COILS\r")
        while time.monotonic() < t_end + 300 and not any(
                "LOAD COILS OK" in r for r in screen()):
            yield 500
        yield from settle(40)
        check(any("LOAD COILS OK" in r for r in screen()),
              "LOAD COILS carries on from where the card stopped")
        yield from typed("RUN\r")
        yield from settle(100)
        check(any("SPEED" in r for r in screen()), "RUN asks for a speed")
        invoke("Machine", "Turbo")
        invoke("Machine", "Cold reset")
        yield 1500
        no_bad_boxes("COILS")

        tapes = [os.path.join(d, f) for d, _s, fs in os.walk(build)
                 for f in fs if f.endswith(".tap")]
        check(os.path.join(build, "farhaul.tap") in tapes,
              f"farhaul.tap is bundled ({len(tapes)} tapes)")
        picks.append(os.path.join(build, "farhaul.tap"))
        invoke("Tape", "Insert tape")
        yield 300
        no_bad_boxes("Insert farhaul.tap")
        invoke("Machine", "Turbo")           # the checkbutton toggles on
        check(app.worker.turbo, "Machine > Turbo turns turbo on")
        yield from typed("LOAD FARHAUL\r")
        yield from settle(5)
        start = time.monotonic()
        deadline = start + 600
        last_note = start
        while time.monotonic() < deadline:
            yield 500
            if time.monotonic() - last_note >= 20:
                last_note = time.monotonic()
                print(f"  loading: {app.worker.tape_pct}% at "
                      f"{app.worker.fps:.0f} frames/s (turbo)", flush=True)
            if app.worker.mounted_pulses is None and \
                    app.worker.tape_pct >= 100:
                break
        yield 1500
        check(app.worker.tape_pct >= 100, "farhaul.tap played to the end"
              f" ({time.monotonic() - start:.0f} s in turbo)")
        no_bad_boxes("LOAD FARHAUL")
        check(not any("ERROR" in r.upper() for r in screen()),
              "LOAD FARHAUL gave no error")
        yield from typed("FARHAUL\r")
        yield from settle(100)
        check(screen()[2].strip() == "F A R H A U L",
              "FARHAUL shows its title screen")

        # The commander on tape: save with Tape > Record, load it back.
        yield from typed("n")
        yield from settle(80)
        check(screen()[0].startswith(" DOCKED AT"), "N starts a commander")
        import tempfile
        cmdr = os.path.join(tempfile.mkdtemp(), "commander.tap")
        picks.append(cmdr)
        invoke("Tape", "Record SAVE")
        yield from typed("s")
        t_end = time.monotonic() + 120
        while time.monotonic() < t_end and not any(
                "SAVED" in r for r in screen()):
            yield 500
        yield from settle(20)
        check(any("SAVED" in r for r in screen()),
              "S saves the commander (COMMANDER SAVED TO TAPE)")
        invoke("Tape", "Stop recording")
        yield 200
        no_bad_boxes("record the commander")
        check(os.path.exists(cmdr) and os.path.getsize(cmdr) > 30,
              "the recorded commander tape has data")
        yield from typed("q")
        yield from settle(40)
        yield from typed("FARHAUL\r")
        yield from settle(100)
        picks.append(cmdr)
        invoke("Tape", "Insert tape")
        yield 300
        no_bad_boxes("insert the commander tape")
        yield from typed("l")
        t_end = time.monotonic() + 120
        while time.monotonic() < t_end and not screen()[0].startswith(
                " DOCKED AT"):
            yield 500
        yield from settle(20)
        check(screen()[0].startswith(" DOCKED AT"),
              "L loads the commander back from the tape")
        yield from typed("q")
        yield from settle(40)
        invoke("Machine", "Turbo")
        check(not app.worker.turbo, "Machine > Turbo turns it off again")
        no_bad_boxes("FARHAUL")

    gen = steps()

    def pump():
        try:
            ms = next(gen)
        except StopIteration:
            root.quit()
            return
        except Exception as exc:                  # noqa: BLE001
            failures.append(f"check crashed: {exc!r}")
            print(f"FAIL check crashed: {exc!r}")
            root.quit()
            return
        root.after(ms, pump)

    root.after(100, pump)
    root.mainloop()
    if errors:
        failures.extend(errors)
    print(f"gui check: {'OK' if not failures else 'FAILED'} "
          f"({len(failures)} failure(s))")
    return 1 if failures else 0
