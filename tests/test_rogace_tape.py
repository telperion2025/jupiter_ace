"""The committed ROGACE tape: layout, drift, and LOAD-and-play runs.

build/rogace.tap is made by tools/build_rogace_tape.py (no ROM needed):
a two-word dictionary file, ROGACE (: ROGACE <body> CALL ;) and ROGCODE
(the game).  The end-to-end runs play the tape into the EAR line of a
3K Ace with a 16K RAM pack, type LOAD ROGACE and ROGACE, pick dungeon 42
on the title page, take a step, quit with q y q and check that Forth is
back and working.  They run on both SYNTON builds (build/synthetic.rom,
build/synthetic-16k.rom) and, when ACE_ROM points at it, the stock ROM.
Each LOAD is about 50 seconds of emulated tape.
"""
import hashlib
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "probes", "gorillas"))

from ace import tape                               # noqa: E402
from ace_drive import Ace                          # noqa: E402
from tools import build_rogace_tape as brt        # noqa: E402

TAP = os.path.join(ROOT, "build", "rogace.tap")
TZX = os.path.join(ROOT, "build", "rogace.tzx")
STOCK_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"
SYNTON_BUF = 0x26E0          # SYNTON's input line (probes m7_games.py)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def find_stock_rom():
    for path in (os.environ.get("ACE_ROM"),
                 os.path.join(ROOT, "..", "roms", "official", "ace.rom"),
                 os.path.join(ROOT, "roms", "ace.rom"),
                 os.path.join(ROOT, "ace.rom")):
        if path and os.path.isfile(path) and \
                hashlib.md5(read_bytes(path)).hexdigest() == STOCK_MD5:
            return path
    return None


class TestRogaceTapeFile(unittest.TestCase):
    def test_no_drift(self):
        """The committed tape is what the builder makes from the source."""
        hdr, data = brt.build_files()
        self.assertEqual(read_bytes(TAP), brt.tap_bytes(hdr, data))
        self.assertEqual(read_bytes(TZX), tape.tap_to_tzx(read_bytes(TAP)))

    def test_header(self):
        (fh, header), (fd, data) = tape.tap_blocks(read_bytes(TAP))
        self.assertEqual((fh, fd), (0, 0xFF))
        self.assertEqual(header[0], 0)                   # dictionary file
        self.assertEqual(header[1:11], b"ROGACE    ")
        length, start, cur, current, context, voclnk, stkbot = (
            int.from_bytes(header[i:i + 2], "little")
            for i in range(11, 25, 2))
        self.assertEqual(length, len(data))
        self.assertEqual(start, 0x3C51)
        self.assertEqual((current, context, voclnk),
                         (0x3C4C, 0x3C4C, 0x3C4F))
        self.assertEqual(stkbot, 0x3C51 + length)
        self.assertLess(stkbot, 0x7000)                  # fits 3K + 16K
        self.assertEqual(data[cur - 0x3C51], len("ROGCODE"))

    def test_words(self):
        """ROGACE is LIT <game> CALL EXIT; ROGCODE's body is the game."""
        (_, header), (_, data) = tape.tap_blocks(read_bytes(TAP))
        mem = {0x3C51 + i: b for i, b in enumerate(data)}

        def w(a):
            return mem[a] | (mem[a + 1] << 8)

        self.assertEqual(bytes(data[:6]), b"ROGAC\xc5")
        lfa1 = 0x3C51 + 6 + 4
        self.assertEqual(w(lfa1 - 2), 0x3C49)            # FORTH link
        self.assertEqual(mem[lfa1], 6)
        self.assertEqual([w(lfa1 + 1 + 2 * i) for i in range(5)],
                         [0x0EC3, 0x1011, 0x3C74, 0x10A7, 0x04B6])
        lfa2 = lfa1 + 11 + 7 + 4
        self.assertEqual(bytes(data[lfa1 + 11 - 0x3C51:
                                    lfa1 + 18 - 0x3C51]), b"ROGCOD\xc5")
        self.assertEqual(w(lfa2 - 2), lfa1)
        self.assertEqual(w(lfa2 + 1), 0x0FEC)
        self.assertEqual(lfa2 + 3, 0x3C74)               # the game's ORG
        org, img, ram_end = brt.game_image()
        self.assertEqual(bytes(data[0x3C74 - 0x3C51:]), img)
        self.assertLess(ram_end, 0x7E00)                 # below its stack


class RogaceOnTheAce:
    """One machine: boot, LOAD ROGACE from the tape, play, quit."""

    def __init__(self, rom, stock):
        self.stock = stock
        self.ace = Ace(rom, ram_pack_kb=16, boot_frames=150)

    def text(self):
        raw = self.ace.m.bus.screen_text()
        return ["".join(chr(b) if 32 <= b < 127 else " "
                        for b in raw[r * 32:(r + 1) * 32])
                for r in range(24)]

    def line(self, text, settle=12):
        if self.stock:
            self.ace.feed(text, settle)
            return
        bus = self.ace.m.bus
        for i, ch in enumerate(text):
            bus.write(SYNTON_BUF + i, ord(ch))
        end = SYNTON_BUF + len(text)
        bus.write(end, 0xA0)
        self.ace.write16(0x3C1C, end)
        bus.key_down("ENTER")
        self.ace.m.run(6)
        bus.key_up("ENTER")
        self.ace.m.run(settle)

    def key(self, k, up=10):
        self.ace.m.bus.key_down(k)
        self.ace.m.run(4)
        self.ace.m.bus.key_up(k)
        self.ace.m.run(up)


class TapeRun:
    ROM = None
    STOCK = False

    @classmethod
    def setUpClass(cls):
        cls.run_ = RogaceOnTheAce(read_bytes(cls.ROM), cls.STOCK)
        r = cls.run_
        r.line("LOAD ROGACE", settle=2)
        r.ace.m.bus.set_tape_input(tape.tap_to_pulses(read_bytes(TAP)))
        r.ace.m.run(3300)
        cls.after_load = r.text()
        cls.stkbot = r.ace.here

    def test_play(self):
        r = self.run_
        self.assertEqual(self.stkbot, 0x3C51 + len(
            tape.tap_blocks(read_bytes(TAP))[1][1]), "LOAD ROGACE failed")
        r.line("ROGACE", settle=2)
        r.ace.m.run(20)
        self.assertEqual(r.text()[2].strip(), "R O G A C E")
        for k in ("4", "2"):
            r.key(k)
        self.assertEqual(r.text()[21].strip(), "dungeon 42")
        r.key("ENTER", up=60)
        rows = r.text()
        self.assertEqual(rows[0].strip(), "welcome to the dungeons of doom!")
        self.assertTrue(rows[23].startswith("F:1 H:12/12 S:16 G:0"))
        self.assertIn("@", "".join(rows[1:22]))
        r.key("S")                          # search: a turn passes
        r.key("Q")
        self.assertEqual(r.text()[0].strip(), "really quit? (y/n)")
        r.key("Y")
        rows = r.text()
        self.assertTrue(rows[0].startswith("you quit score:"))
        self.assertEqual(rows[22].strip(), "dungeon 42  n:new game q:quit")
        r.key("Q", up=20)
        rows = r.text()
        self.assertNotIn("dungeon 42", "".join(rows))   # screen restored
        self.assertEqual(r.ace.err, 0xFF)
        r.line("2 3 + .", settle=30)
        rows = [x for x in r.text() if x.strip()]
        self.assertTrue(any(x.startswith("2 3 + .") and "5" in x[7:]
                            for x in rows), rows)


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "build",
                                                 "synthetic.rom")),
                     "build/synthetic.rom missing")
class TestTapeSynton(TapeRun, unittest.TestCase):
    ROM = os.path.join(ROOT, "build", "synthetic.rom")


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "build",
                                                 "synthetic-16k.rom")),
                     "build/synthetic-16k.rom missing")
class TestTapeSynton16(TapeRun, unittest.TestCase):
    ROM = os.path.join(ROOT, "build", "synthetic-16k.rom")


@unittest.skipUnless(find_stock_rom(),
                     "stock Ace ROM not available (set ACE_ROM)")
class TestTapeStock(TapeRun, unittest.TestCase):
    ROM = find_stock_rom()
    STOCK = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
