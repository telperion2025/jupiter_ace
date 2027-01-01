# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Farhaul for the Jupiter Ace (farhaul/farhaul.asm), played in the
emulator through farhaul/play.py: the galaxy against a Python model of
Farhaul's rules, the docked pages, trading and equipment, flight, combat,
docking, jumps, the end of a ship, and the commander saved to tape and
read back.
"""
import os
import re
import sys
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from ace import tape                       # noqa: E402
from farhaul.play import Game              # noqa: E402
from farhaul import mkmodels               # noqa: E402

ROM = os.path.join(ROOT, "build", "synthetic.rom")
SYLT = "KAVEORANTILUMOSEDARIONELBAZUNOFIARISTEYAHONEUSRAMEOLKIPAENSAUREX"
GTAB = [(20, -2, 3), (34, -3, 7), (26, -1, 7), (48, -3, 15), (22, -2, 3),
        (70, 5, 15), (30, -2, 7), (44, 3, 7), (84, 6, 15), (110, 8, 15),
        (96, 6, 31), (180, -8, 63)]


def xorshift(x):
    x ^= (x << 7) & 0xFFFF
    x ^= x >> 9
    x ^= (x << 8) & 0xFFFF
    return x


def chart(n):
    """Farhaul's genchart (trade.s): the 64 systems of chart n."""
    seed = (n * 0x3C91 + 0x5A17) & 0xFFFF
    out = []
    for _ in range(64):
        seed = xorshift(seed)
        x, y = seed & 255, (seed >> 8) & 127
        seed = xorshift(seed)
        r = seed
        e, g = r & 7, (r >> 3) & 7
        t = ((r >> 6) & 7) + 1 + ((7 - e) >> 1)
        seed = xorshift(seed)
        syl = [seed & 31, (seed >> 5) & 31]
        if r & 0x200:
            syl.append((seed >> 10) & 31)
        name = "".join(SYLT[2 * s:2 * s + 2] for s in syl)
        out.append(dict(x=x, y=y, e=e, g=g, t=t, name=name))
    return out


def sdist(a, b):
    dx, dy = abs(a["x"] - b["x"]), abs(a["y"] - b["y"])
    big, small = max(dx, dy), min(dx, dy)
    return min(255, (big + (3 * small >> 3)) * 2)


@unittest.skipUnless(os.path.exists(ROM), "build/synthetic.rom missing")
class FarhaulCase(unittest.TestCase):
    def new_game(self):
        g = Game(open(ROM, "rb").read())
        g.press("N")
        g.m.run(20)
        return g

    def launch(self, g, clear=True):
        g.press("L")
        g.m.run(10)
        if clear:
            osz = g.sym["OSZ"]
            for b in range(osz * g.sym["MAXOBJ"]):
                g.w8("OBJS", 0, b)
            g.w8("PSPD", 0)

    def credits(self, g):
        return g.r16("CRED") | g.r8("CRED", 2) << 16


class TestGalaxy(FarhaulCase):
    def test_charts_match_farhaul(self):
        g = self.new_game()
        for n in range(4):
            g.w8("CHART", n)
            ref = chart(n)
            self.run_genchart(g)
            for i, s in enumerate(ref):
                self.assertEqual(g.r8("SYSX", i), s["x"])
                self.assertEqual(g.r8("SYSY", i), s["y"])
                self.assertEqual(g.r8("SYSE", i), s["e"])
                self.assertEqual(g.r8("SYSG", i), s["g"])
                self.assertEqual(g.r8("SYST", i), s["t"])
                syl = [g.r8("SYSN", 4 * i + k) for k in range(3)]
                name = "".join(SYLT[2 * c:2 * c + 2] for c in syl if c != 255)
                self.assertEqual(name, s["name"], (n, i))

    def run_genchart(self, g):
        """Call GENCHART on the running machine and wait for it."""
        cpu = g.m.cpu
        stop = 0xBF90
        g.m.bus.write(stop, 0x18)
        g.m.bus.write(stop + 1, 0xFE)
        cpu.sp = (cpu.sp - 2) & 0xFFFF
        g.m.bus.write(cpu.sp, stop & 255)
        g.m.bus.write(cpu.sp + 1, stop >> 8)
        saved = cpu.pc
        cpu.pc = g.sym["GENCHART"]
        for _ in range(50):
            g.m.run(2)
            if cpu.pc == stop:
                break
        self.assertEqual(cpu.pc, stop)
        cpu.pc = saved

    def test_status_and_market(self):
        g = self.new_game()
        ref = chart(0)
        rows = g.text()
        self.assertEqual(rows[0].strip(), "DOCKED AT " + ref[0]["name"])
        self.assertIn("CREDITS    100 CR", rows[6])
        self.assertIn("FUEL       7.0 LY", rows[7])
        self.assertIn("MISSILES   3", rows[12])
        g.press("2")
        rows = g.text()
        self.assertEqual(rows[0].strip(), "MARKET AT " + ref[0]["name"])
        e = ref[0]["e"]
        for i, (base, ch, mask) in enumerate(GTAB):
            p = g.r16("PRICE", 2 * i)
            lo = max(1, base + ch * e)
            self.assertTrue(lo <= p <= lo + mask, (i, p))
            name, price = rows[3 + i][2:15].strip(), int(rows[3 + i][15:21])
            self.assertEqual(price, p)
        self.assertTrue(rows[3].startswith(">"))
        # buy a tonne of grain, sell it back
        p = g.r16("PRICE")
        g.press("B")
        self.assertEqual(self.credits(g), 100 - p)
        self.assertEqual(g.r8("HELD"), 1)
        self.assertEqual(g.r8("CARGO"), 1)
        g.press("N")
        self.assertEqual(self.credits(g), 100)
        self.assertEqual(g.r8("HELD"), 0)
        # S X move the choice
        g.press("X")
        g.press("X")
        self.assertTrue(g.text()[5].startswith(">"))

    def test_equipment_and_refuel(self):
        g = self.new_game()
        g.w16("CRED", 9000)
        g.w8("SYST", 7, g.r8("CURSYS"))
        g.press("4")
        for _ in range(5):
            g.press("X")
        g.press("B")
        self.assertEqual(g.r8("EQF"), 16)
        self.assertEqual(self.credits(g), 4000)
        self.assertIn("FITTED", g.text()[20])
        g.press("S")                        # ECM system
        g.press("B")
        self.assertEqual(g.r8("EQF"), 16 + 8)
        g.press("1")
        self.assertIn("ECM SYSTEM", "".join(g.text()))
        g.w8("FUEL", 20)
        g.press("F")
        self.assertEqual(g.r8("FUEL"), 70)
        self.assertEqual(self.credits(g), 3400 - 50)

    def test_chart_choice(self):
        g = self.new_game()
        ref = chart(0)
        g.press("3")
        sel = g.r8("SELSYS")
        others = [i for i in range(64) if i != 0]
        near = min(others, key=lambda i: sdist(ref[0], ref[i]))
        self.assertEqual(sdist(ref[0], ref[sel]), sdist(ref[0], ref[near]))
        rows = g.text()
        self.assertIn(ref[sel]["name"], rows[18])
        d = sdist(ref[0], ref[sel])
        self.assertIn("%d.%d LY" % (d // 10, d % 10), rows[19])
        g.press("8")
        sel2 = g.r8("SELSYS")
        self.assertGreater(ref[sel2]["x"], ref[sel]["x"])


class TestFlight(FarhaulCase):
    def test_launch_screen(self):
        g = self.new_game()
        self.launch(g, clear=False)
        g.m.run(50)
        rows = g.text()
        self.assertEqual(rows[16].strip(), "SPEED")
        self.assertIn("MISSILES 3", rows[21])
        self.assertEqual(rows[23].strip(), "CLEAN")
        objs = g.objs()
        self.assertEqual(objs[0]["model"], "M_HUB")
        self.assertLess(objs[0]["z"], 0)            # behind us
        self.assertGreater(g.r16("FRAMENO"), 20)    # a second of flying

    def test_dock(self):
        g = self.new_game()
        self.launch(g)
        g.place(0, "M_HUB", 0, 0, 1400, g.sym["AI_STATION"], nose=-1)
        g.w8("PSPD", 8)
        g.m.run(400)
        self.assertTrue(g.text()[0].startswith(" DOCKED AT"), g.text()[0])

    def test_hit_station(self):
        g = self.new_game()
        self.launch(g)
        g.place(0, "M_HUB", 0, 0, 1400, g.sym["AI_STATION"], nose=1)
        g.w8("PSPD", 8)
        g.m.run(300)
        self.assertEqual(g.r8("PSPD"), 0)
        self.assertGreater(g.objs()[0]["z"], 200)

    def test_turning(self):
        g = self.new_game()
        self.launch(g)
        g.place(1, "M_MULE", 0, 0, 4000, 0)
        g.hold(["L"], 25)                   # roll right: x, y turn
        o = g.objs()[0]
        self.assertEqual((o["x"], o["z"]), (0, 4000))
        g.hold(["S"], 25)                   # climb: what is ahead drops
        o = g.objs()[0]
        self.assertLess(o["y"], -500)
        self.assertLess(o["z"], 4000)

    def test_kill_pirate(self):
        g = self.new_game()
        self.launch(g)
        g.place(2, "M_MULE", 0, 0, 2500, g.sym["AI_PIRATE"])
        g.hold(["A"], 60)
        self.assertEqual(g.r16("KILLS"), 1)
        self.assertGreater(self.credits(g), 129)
        self.assertTrue(g.text()[0].startswith(" BOUNTY"))

    def test_shoot_trader_offends(self):
        g = self.new_game()
        self.launch(g)
        g.place(2, "M_MULE", 0, 0, 2500, g.sym["AI_TRADER"])
        g.hold(["A"], 60)
        self.assertGreaterEqual(g.r8("LEGAL"), 32)
        self.assertEqual(g.text()[23].strip(), "OFFENDER")

    def test_missile_and_ecm(self):
        g = self.new_game()
        self.launch(g)
        g.place(2, "M_CORSAIR", 0, 0, 5000, g.sym["AI_NONE"])
        g.press("M", frames=3, after=3)
        self.assertEqual(g.r8("NMISS"), 2)
        self.assertIn("M_DART", [o["model"] for o in g.objs()])
        g.m.run(400)
        self.assertNotIn("M_CORSAIR", [o["model"] for o in g.objs()
                                       if not o["ex"]])
        self.assertEqual(g.r16("KILLS"), 0)     # not a pirate: no bounty
        # an enemy missile, and the ECM
        g.w8("EQF", 8)
        g.place(3, "M_DART", 0, 0, 6000, g.sym["AI_MISSILE"], nose=-1)
        g.w8("OBJS", 255, 3 * g.sym["OSZ"] + g.sym["O_TG"])
        g.press("E", frames=3, after=3)
        self.assertEqual(g.objs()[-1]["ex"] > 0, True)

    def test_destroyed(self):
        g = self.new_game()
        g.w16("CRED", 500)
        self.launch(g)
        g.w16("CRED", 50)
        g.w8("ENERGY", 10)
        g.w8("FSH", 0)
        g.place(2, "M_CORSAIR", 0, 0, 1500, g.sym["AI_PIRATE"], nose=-1)
        g.m.run(300)
        self.assertIn("DESTROYED", "".join(g.text()))
        g.press("SPACE")
        g.m.run(20)
        self.assertTrue(g.text()[0].startswith(" DOCKED AT"))
        self.assertEqual(self.credits(g), 500)  # as last docked

    def test_hyperspace(self):
        g = self.new_game()
        ref = chart(0)
        sel = g.r8("SELSYS")
        self.launch(g)
        g.press("H")
        g.m.run(40)
        self.assertEqual(g.r8("CURSYS"), sel)
        self.assertEqual(g.r8("FUEL"), 70 - sdist(ref[0], ref[sel]))
        objs = g.objs()
        self.assertEqual(objs[0]["model"], "M_HUB")
        self.assertGreater(objs[0]["z"], 10000)
        g.press("H")
        self.assertIn("CHOOSE A SYSTEM", g.text()[0])

    def test_galactic_jump(self):
        g = self.new_game()
        self.launch(g)
        g.press("G")
        self.assertIn("NOT FITTED", g.text()[0])
        g.w8("EQF", 16)
        g.press("G")
        g.m.run(40)
        self.assertEqual(g.r8("CHART"), 1)
        self.assertEqual(g.r8("EQF"), 0)
        self.assertEqual(g.r8("SELSYS"), g.r8("CURSYS"))
        self.assertIn("REACHED CHART 2", g.text()[0])

    def test_quit(self):
        g = self.new_game()
        self.launch(g)
        g.press("SHIFT", "Q")
        g.m.run(20)
        self.assertEqual(g.m.cpu.pc & 0xFFFE, 0xBF80)


class TestTape(FarhaulCase):
    def test_save_and_load(self):
        g = self.new_game()
        g.w16("CRED", 4321)
        g.w8("HELD", 7, 3)
        g.w8("KILLS", 17)
        events = []
        g.m.bus.audio_sink = lambda bus, port: events.append(
            (g.m.total_tstates, bus.tape_level))
        g.press("S")
        g.m.run(700)
        g.m.bus.audio_sink = None
        self.assertIn("SAVED", g.text()[20])
        pulses = tape.events_to_pulses(events)
        files = tape.split_blocks(tape.decode_blocks(pulses))
        self.assertEqual(len(files), 1)
        hdr, data = files[0]
        self.assertEqual(hdr[0], 32)
        self.assertEqual(hdr[1:11], b"FARHAUL   ")
        n = g.sym["CMDLEN"]
        self.assertEqual(len(data), n)
        self.assertEqual(data, bytes(g.r8("CMDR", i) for i in range(n)))
        # a new machine reads it back from the title page
        h = Game(open(ROM, "rb").read())
        h.press("L")
        h.m.bus.set_tape_input(pulses)
        h.m.run(900)
        self.assertTrue(h.text()[0].startswith(" DOCKED AT"), h.text())
        self.assertEqual(h.r16("CRED"), 4321)
        self.assertEqual(h.r8("HELD", 3), 7)
        self.assertEqual(h.r8("KILLS"), 17)

    def test_load_stops_on_space(self):
        h = Game(open(ROM, "rb").read())
        h.press("L")
        self.assertIn("LOAD A COMMANDER", "".join(h.text()))
        h.press("SPACE", frames=120)
        h.m.run(20)
        self.assertIn("F A R H A U L", h.text()[2])


class TestFlightText(unittest.TestCase):
    def test_only_kept_characters(self):
        """While flying only KEEP_GAME, space and digits keep their
        glyphs: the flight text must use nothing else."""
        src = open(os.path.join(ROOT, "farhaul", "fhfight.asm")).read()
        block = src[src.index("; FLIGHT-TEXT-BEGIN"):
                    src.index("; FLIGHT-TEXT-END")]
        keep = set(mkmodels.KEEP_GAME) | set(" 0123456789")
        for s in re.findall(r'"([^"]*)"', block):
            self.assertTrue(set(s) <= keep, s)
        pool = mkmodels.pool(mkmodels.KEEP_GAME)
        for c in keep:
            self.assertNotIn(ord(c), pool)


if __name__ == "__main__":
    unittest.main(verbosity=2)
