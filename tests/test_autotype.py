# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Typing for the person, the program library and remembered settings.

Headless: the tkinter window is not opened.  The launches run the real
machine (SYNTON, and the stock ROM when it is present) through
``MachineWorker.frame``, the same per-frame path the window's thread
runs, with fast loading on.
"""

import os
import tempfile
import unittest

from ace import library
from ace.autotype import AutoTyper, paste_lines, paste_script
from ace.machine import AceMachine
from ace import tkfrontend
from ace.tkfrontend import MachineWorker, read_tape_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
SYNTON = os.path.join(BUILD, "synthetic.rom")
STOCK = os.path.join(ROOT, "resources", "ROM", "ace.rom")


def rows(machine):
    raw = machine.bus.screen_text()
    return ["".join(chr(b & 127) if 32 <= (b & 127) < 127 else " "
                    for b in raw[r * 32:(r + 1) * 32]).rstrip()
            for r in range(24)]


def boot(rom_path, ram_kb=16):
    with open(rom_path, "rb") as fh:
        m = AceMachine(fh.read(), ram_pack_kb=ram_kb)
    return m, MachineWorker(m)


def run_until_idle(worker, limit=20000):
    while worker.typer.busy and worker.machine.frames < limit:
        worker.frame()


class TestPasteLines(unittest.TestCase):
    def test_blank_lines_tabs_and_unknown_chars(self):
        self.assertEqual(paste_lines("2 3 +\t.\r\n\n  \n1 .\n"),
                         ["2 3 + .", "1 ."])
        self.assertEqual(paste_lines("caf\u00e9 ."), ["caf ."])

    def test_long_lines_break_at_spaces_for_synton(self):
        src = ": STARS 0 DO 42 EMIT LOOP CR ; 5 STARS"
        out = paste_lines(src, 31)
        self.assertTrue(all(len(ln) <= 31 for ln in out))
        self.assertEqual(" ".join(out), src)
        self.assertEqual(paste_lines(src), [src])     # stock: no limit

    def test_script_waits_before_every_line(self):
        self.assertEqual(paste_script("A\nB"),
                         [("ready",), ("type", "A\r"),
                          ("ready",), ("type", "B\r")])


class TestTyping(unittest.TestCase):
    def check_paste(self, rom_path, limit):
        m, w = boot(rom_path)
        w.typer.run([("learn",)] + paste_script(
            ": X 1000 0 DO LOOP ;\n: W 30 0 DO X LOOP 7 . ;\nW\n"
            "2 3 + .", limit))
        run_until_idle(w)
        for _ in range(30):
            w.frame()
        text = " ".join(rows(m)).replace(" ", "")
        self.assertIn("W7", text)          # waited for W before typing on
        self.assertIn("23+.5", text, rows(m))

    def test_paste_waits_for_each_line_synton(self):
        self.check_paste(SYNTON, 31)

    @unittest.skipUnless(os.path.exists(STOCK), "stock ROM not present")
    def test_paste_waits_for_each_line_stock(self):
        self.check_paste(STOCK, 0)

    def test_cancel_lets_go_of_keys(self):
        m, w = boot(SYNTON)
        w.typer.run([("learn",), ("type", "ABC")])
        while not w.typer._pending:
            w.frame()
        w.frame()
        w.typer.cancel(m)
        self.assertFalse(w.typer.busy)
        self.assertEqual(set(m.bus.keyports), {0xFF & ~0})  # all up


class TestLibrary(unittest.TestCase):
    def test_scan_finds_every_bundled_program(self):
        progs = {p.name: p for p in library.scan(BUILD)}
        for name in ("COILS", "SPIRO", "FARHAUL", "ROGACE", "DIAG"):
            self.assertIn(name, progs)
        self.assertNotIn("CARD", progs)
        self.assertEqual(progs["FARHAUL"].ram_kb, 32)
        self.assertEqual(progs["COILS"].run, "RUN")
        self.assertEqual(progs["SPIRO"].skip, ["BASES"])
        unknown = [p.name for p in progs.values() if p.name not in
                   library.KNOWN]
        self.assertEqual(unknown, [])

    def test_ram_needed_keeps_a_big_enough_pack(self):
        p = library.Program("X", "x.tap", ram_kb=16)
        self.assertEqual(library.ram_needed(p, 0), 16)
        self.assertEqual(library.ram_needed(p, 48), 48)

    def launch(self, rom_path, name, expect):
        prog = {p.name: p for p in library.scan(BUILD)}[name]
        m, w = boot(rom_path, library.ram_needed(prog, 0))
        w.fast_load = True
        w.mounted_pulses = read_tape_file(prog.tape)
        w.typer.run(library.launch_script(prog))
        run_until_idle(w)
        for _ in range(150):
            w.frame()
        self.assertFalse(w.typer.failed, w.typer.message)
        self.assertTrue(any(expect in r for r in rows(m)), rows(m))

    def test_launch_coils_synton(self):
        self.launch(SYNTON, "COILS", "SPEED 1-9")

    def test_launch_spiro_skips_bases(self):
        self.launch(SYNTON, "SPIRO", "SPIRO")

    @unittest.skipUnless(os.path.exists(STOCK), "stock ROM not present")
    def test_launch_coils_stock(self):
        self.launch(STOCK, "COILS", "SPEED 1-9")

    def test_wrong_tape_reports_instead_of_hanging(self):
        m, w = boot(SYNTON)
        w.typer.run(library.launch_script(
            library.Program("NOTHERE", "none.tap", run="RUN")))
        run_until_idle(w)
        self.assertTrue(w.typer.failed)
        self.assertIn("didn't start", w.typer.message)


class TestSettings(unittest.TestCase):
    def test_roundtrip_and_recent_tapes(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "settings.json")
            self.assertEqual(tkfrontend.load_settings(path), {})
            s = {"scale": 3}
            for i in range(12):
                tkfrontend.remember_tape(s, os.path.join(d, f"t{i}.tap"))
            tkfrontend.remember_tape(s, os.path.join(d, "t5.tap"))
            tkfrontend.save_settings(s, path)
            back = tkfrontend.load_settings(path)
            self.assertEqual(back["scale"], 3)
            self.assertEqual(len(back["recent_tapes"]),
                             tkfrontend.RECENT_TAPES)
            self.assertTrue(back["recent_tapes"][0].endswith("t5.tap"))
            self.assertEqual(back["tape_dir"], d)
            with open(path, "w") as fh:
                fh.write("not json")
            self.assertEqual(tkfrontend.load_settings(path), {})

    def test_startup_choices(self):
        class A:
            rom = None
            scale = None
            ram = None
        rom, scale, ram = tkfrontend.startup_choices(A, {})
        self.assertEqual((rom, scale, ram),
                         (tkfrontend.DEFAULT_ROM, 2,
                          tkfrontend.DEFAULT_RAM_KB))
        rom, scale, ram = tkfrontend.startup_choices(
            A, {"scale": 4, "ram_kb": 0, "rom_path": "/nonexistent.rom"})
        self.assertEqual((rom, scale, ram),
                         (tkfrontend.DEFAULT_ROM, 4, 0))
        A.ram, A.scale = 48, 1
        self.assertEqual(tkfrontend.startup_choices(A, {"ram_kb": 0})[1:],
                         (1, 48))

    def test_tape_notice_names_programs_and_ram(self):
        note = tkfrontend.tape_notice(
            "coils.tap", tkfrontend.tape_contents(
                os.path.join(BUILD, "games", "coils.tap")), 0)
        self.assertIn("LOAD COILS", note)
        self.assertIn("16 KB RAM pack", note)
        self.assertNotIn("RAM pack", tkfrontend.tape_notice(
            "demos.tap", tkfrontend.tape_contents(
                os.path.join(BUILD, "demos", "demos.tap")), 0))


if __name__ == "__main__":
    unittest.main()
