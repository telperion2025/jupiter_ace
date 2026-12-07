"""ROGACE battery (phase 0/1): bare-Z80 harness on the Ace emulator.

Runs the real rogace.bin image (rog/rogace.asm, SYNTON assembler) on the
project's Jupiter Ace emulator (16 KB RAM pack at $4000, zero ROM with a
park stub at $0000 for QUIT) with a byte-exact Python twin of the PRNG,
map generator, movement, gold and rendering (seeds 1-7), plus scripted
keyboard walks through the Ace matrix ports.

Run: python3 tests/test_rogace.py [TestClass.testName ...]
"""

import os
import sys
import unittest
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ace.machine import AceMachine          # noqa: E402
from tools.asm import assemble_file         # noqa: E402

IMG = None
SYM = None


def build():
    global IMG, SYM
    if IMG is None:
        res = assemble_file(os.path.join(ROOT, "rog", "rogace.asm"))
        IMG = bytes(res.data)
        SYM = {k.lower(): v for k, v in res.symbols.items()}
    return IMG, SYM


# ---------------------------------------------------------------------------
# Twin: byte-exact model of the Ace realisation (core-spec 2 + 6)
# ---------------------------------------------------------------------------
class Twin:
    GTAB = " .##+>"
    MAPW, MAPH = 30, 21

    def __init__(self, seed=1):
        if seed == 0:
            seed = 1
        self.seed = seed & 0xFFFF
        self.depth = 1
        self.hp = 12
        self.maxhp = 12
        self.strc = 16
        self.lvl = 1
        self.expl = 0
        self.gold = 0
        self.px = self.py = 0
        self.msg = "welcome to the dungeons of doom!"
        self.map = [[0] * self.MAPW for _ in range(self.MAPH)]
        self.slot_rooms = {}
        self.goldt = []                     # (x, y, val)
        self.genmap()

    def rand(self, n):
        self.seed = (self.seed * 25173 + 13849) & 0xFFFF
        return self.seed % n

    def coin(self):
        self.seed = (self.seed * 25173 + 13849) & 0xFFFF
        return self.seed & 1

    def _cell_in(self, slot):
        rx, ry, rw, rh = self.slot_rooms[slot]
        self.px_ = rx + 1 + self.rand(rw - 2)
        self.py_ = ry + 1 + self.rand(rh - 2)

    def genmap(self):
        for s in range(9):
            if s > 0 and self.rand(8) == 7:
                continue
            w = 4 + self.rand(5)
            h = 3 + self.rand(4)
            x = (s % 3) * 10 + self.rand(10 - w)
            y = (s // 3) * 7 + self.rand(7 - h)
            self.slot_rooms[s] = (x, y, w, h)
            for iy in range(y, y + h):
                for ix in range(x, x + w):
                    ring = (ix == x or ix == x + w - 1 or
                            iy == y or iy == y + h - 1)
                    self.map[iy][ix] = 2 if ring else 1

        def mark(x, y):
            t = self.map[y][x]
            if t == 0:
                self.map[y][x] = 3
            elif t == 2:
                self.map[y][x] = 4

        def hline(x1, x2, y):
            if x1 <= x2:
                for x in range(x1, x2 + 1):
                    mark(x, y)
            else:
                for x in range(x1, x2 - 1, -1):
                    mark(x, y)

        def vline(x, y1, y2):
            if y1 <= y2:
                for y in range(y1, y2 + 1):
                    mark(x, y)
            else:
                for y in range(y1, y2 - 1, -1):
                    mark(x, y)

        def link_h(a, b):
            ax, ay, aw, ah = self.slot_rooms[a]
            bx, by, bw, bh = self.slot_rooms[b]
            lay, lby = ay + ah // 2, by + bh // 2
            lax, lbx = ax + aw - 1, bx
            if self.coin():
                hline(lax, lbx, lay)
                vline(lbx, lay, lby)
            else:
                vline(lax, lay, lby)
                hline(lax, lbx, lby)

        def link_v(a, b):
            ax, ay, aw, ah = self.slot_rooms[a]
            bx, by, bw, bh = self.slot_rooms[b]
            lax, lbx = ax + aw // 2, bx + bw // 2
            lay, lby = ay + ah - 1, by
            if self.coin():
                hline(lax, lbx, lay)
                vline(lbx, lay, lby)
            else:
                vline(lax, lay, lby)
                hline(lax, lbx, lby)

        for s in range(9):
            if s not in self.slot_rooms:
                continue
            band_end = (s // 3) * 3 + 2
            t = s + 1
            while t <= band_end:
                if t in self.slot_rooms:
                    link_h(s, t)
                    break
                t += 1
            if s + 3 <= 8 and (s + 3) in self.slot_rooms:
                link_v(s, s + 3)

        # stairs
        rooms = sorted(self.slot_rooms)
        if len(rooms) > 1:
            kth = 1 + self.rand(len(rooms) - 1)
        else:
            kth = 0
        self._cell_in(rooms[kth])
        self.map[self.py_][self.px_] = 5

        # gold: 4+RAND(5) piles of 2+RAND(23)
        n = 4 + self.rand(5)
        for _ in range(n):
            kth = self.rand(len(rooms))
            self._cell_in(rooms[kth])
            self.goldt.append((self.px_, self.py_, 2 + self.rand(23)))

        # player: centre of room 0 (slot 0 always present)
        rx, ry, rw, rh = self.slot_rooms[0]
        self.px = rx + rw // 2
        self.py = ry + rh // 2

    def glyph(self, x, y):
        if (x, y) == (self.px, self.py):
            return '@'
        for (gx, gy, val) in self.goldt:
            if (gx, gy) == (x, y):
                return ','
        return self.GTAB[self.map[y][x]]

    def screen(self):
        rows = []
        rows.append(self.msg.ljust(32)[:32])
        for y in range(21):
            rows.append(" " + "".join(self.glyph(x, y) for x in range(30))
                        + " ")
        rows.append(" " * 32)
        status = ("F:%d H:%d/%d S:%d G:%d L:%d"
                  % (self.depth, self.hp, self.maxhp,
                     self.strc, self.gold, self.lvl))
        rows.append(status.ljust(32)[:32])
        return rows

    def frame(self):
        return "\n".join(self.screen())

    def apply(self, key):
        d = {"h": (-1, 0), "l": (1, 0), "k": (0, -1), "j": (0, 1),
             "y": (-1, -1), "u": (1, -1), "b": (-1, 1), "n": (1, 1)}
        if key in d:
            dx, dy = d[key]
            nx, ny = self.px + dx, self.py + dy
            t = self.map[ny][nx]
            if t in (0, 2):
                return                      # blocked: nothing happens
            self.px, self.py = nx, ny
            for i, (gx, gy, val) in enumerate(self.goldt):
                if (gx, gy) == (self.px, self.py):
                    self.gold += val
                    self.msg = "you found %d gold" % val
                    self.goldt.pop(i)
                    break


def plan_gold(tw, limit=60):
    """BFS from the player to the nearest gold pile."""
    target = set((gx, gy) for (gx, gy, val) in tw.goldt)
    start = (tw.px, tw.py)
    q = deque([(start, [])])
    seen = {start}
    while q:
        (x, y), path = q.popleft()
        if (x, y) in target:
            return path
        if len(path) >= limit:
            return None
        for key, (dx, dy) in (("h", (-1, 0)), ("l", (1, 0)),
                              ("k", (0, -1)), ("j", (0, 1)),
                              ("y", (-1, -1)), ("u", (1, -1)),
                              ("b", (-1, 1)), ("n", (1, 1))):
            nx, ny = x + dx, y + dy
            if 0 <= nx < tw.MAPW and 0 <= ny < tw.MAPH and \
                    tw.map[ny][nx] not in (0, 2) and (nx, ny) not in seen:
                seen.add((nx, ny))
                q.append(((nx, ny), path + [key]))
    return None


def plan_stroll(tw, n=5):
    """Any n-step walk (re-tracing allowed) for movement testing."""
    path = []
    x, y = tw.px, tw.py
    d = [("h", -1, 0), ("l", 1, 0), ("k", 0, -1), ("j", 0, 1)]
    for _ in range(200):
        if len(path) >= n:
            return path
        key, dx, dy = d[(x * 7 + y * 13 + len(path)) % 4]
        nx, ny = x + dx, y + dy
        if 0 <= nx < tw.MAPW and 0 <= ny < tw.MAPH and \
                tw.map[ny][nx] not in (0, 2):
            path.append(key)
            x, y = nx, ny
    return path


# ---------------------------------------------------------------------------
# Harness: the real image on the emulator, scripted through the matrix
# ---------------------------------------------------------------------------
BOOT_T = 1200000          # T-states for boot (CLS + genmap + frame)
STEP_T = 260000           # T-states per keypress half (press / release)

PARK_ROM = bytearray(8192)
PARK_ROM[0] = 0x18
PARK_ROM[1] = 0xFE        # JR -2: the QUIT landing stub


class Game:
    def __init__(self, seed=1):
        img, sym = build()
        self.sym = sym
        self.m = AceMachine(bytes(PARK_ROM), ram_pack_kb=16)
        for i, b in enumerate(img):
            self.m.bus.write(0x4000 + i, b)
        if seed != 1:
            self.poke16("SEED", seed)
        self.m.cpu.pc = 0x4000
        self.run_t(BOOT_T)
        self.run_until_getk()     # frame complete: game idle in GETK

    def run_until_getk(self):
        """Step until PC is inside GETK: the frame just before it is done."""
        lo = self._addr("GETK")
        hi = self._addr("WAITKEY")
        pc = self.m.cpu.pc
        t = 0
        while not (lo <= pc < hi) and t < 4000000:
            t += self.m.step()
            pc = self.m.cpu.pc
        assert lo <= pc < hi, "run_until_getk: game did not reach GETK"

    def run_until_waitkey(self):
        """Step until PC is inside WAITKEY (the pressed key was consumed)."""
        lo = self._addr("WAITKEY")
        hi = lo + 40
        pc = self.m.cpu.pc
        t = 0
        while not (lo <= pc < hi) and t < 4000000:
            t += self.m.step()
            pc = self.m.cpu.pc
        assert lo <= pc < hi, "run_until_waitkey: game did not consume"

    def run_t(self, n):
        t = 0
        while t < n:
            t += self.m.step()

    def _addr(self, name):
        return self.sym[name.lower()]

    def poke8(self, name, v):
        self.m.bus.write(self._addr(name), v & 0xFF)

    def poke16(self, name, v):
        a = self._addr(name)
        self.m.bus.write(a, v & 0xFF)
        self.m.bus.write(a + 1, (v >> 8) & 0xFF)

    def cell8(self, name):
        return self.m.bus.read(self._addr(name))

    def cell16(self, name):
        a = self._addr(name)
        return self.m.bus.read(a) | (self.m.bus.read(a + 1) << 8)

    def screen(self):
        raw = self.m.bus.screen_text()
        rows = []
        for r in range(24):
            row = raw[r * 32:(r + 1) * 32]
            rows.append("".join(chr(c) if 32 <= c < 127 else
                               ("\x00" if c == 0 else "?") for c in row))
        return rows

    def frame(self):
        return "\n".join(self.screen())

    KEY = {"h": "H", "j": "J", "k": "K", "l": "L", "y": "Y", "u": "U",
           "b": "B", "n": "N", "q": "Q", "s": "S", "x": "X", " ": "SPACE"}

    def key(self, ch):
        """One press: hold until consumed (WAITKEY), release, next frame."""
        self.m.bus.key_down(self.KEY[ch])
        self.run_until_waitkey()
        self.m.bus.key_up(self.KEY[ch])
        self.run_until_getk()

    def script(self, keys):
        for ch in keys:
            self.key(ch)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class RogAce(unittest.TestCase):

    def compare_frame(self, g, tw):
        gs, ts = g.screen(), tw.screen()
        for r in range(24):
            self.assertEqual(gs[r], ts[r],
                             "row %d\nasm : %r\ntwin: %r" % (r, gs[r], ts[r]))

    def test_boot_frame(self):
        g = Game(seed=1)
        tw = Twin(seed=1)
        self.compare_frame(g, tw)

    def test_map_seeds(self):
        for seed in (1, 2, 3, 4, 5, 6, 7):
            g = Game(seed=seed)
            tw = Twin(seed=seed)
            gs, ts = g.screen(), tw.screen()
            for r in range(1, 22):
                self.assertEqual(gs[r], ts[r],
                                 "seed %d row %d\nasm : %r\ntwin: %r"
                                 % (seed, r, gs[r], ts[r]))

    def test_determinism(self):
        g1, g2 = Game(seed=1), Game(seed=1)
        self.assertEqual(g1.frame(), g2.frame())

    def test_seeds_differ(self):
        g1, g2 = Game(seed=1), Game(seed=2)
        self.assertNotEqual(g1.frame(), g2.frame())

    def test_seed_cell_vs_twin(self):
        for seed in (1, 2, 3, 1234):
            g = Game(seed=seed)
            tw = Twin(seed=seed)
            self.assertEqual(g.cell16("SEED"), tw.seed,
                             "seed %d diverged" % seed)

    def test_seed_default(self):
        g = Game(seed=1)
        tw = Twin(seed=1)
        self.assertEqual(g.cell16("SEED"), tw.seed)

    def test_seed_zero_is_one(self):
        g = Game()
        g.poke16("SEED", 0)
        g.m.cpu.pc = g._addr("START")
        g.run_t(BOOT_T)
        g.run_until_getk()
        tw = Twin(seed=1)
        self.compare_frame(g, tw)

    def test_movement(self):
        for seed in (1, 2, 3):
            g = Game(seed=seed)
            tw = Twin(seed=seed)
            path = plan_stroll(tw, n=5)
            for ch in path:
                g.key(ch)
                tw.apply(ch)
                self.assertEqual((g.cell8("PX"), g.cell8("PY")),
                                  (tw.px, tw.py), "seed %d" % seed)
                self.compare_frame(g, tw)

    def test_blocked(self):
        g = Game(seed=1)
        tw = Twin(seed=1)
        dirs = [("h", (-1, 0)), ("l", (1, 0)), ("k", (0, -1)), ("j", (0, 1)),
                ("y", (-1, -1)), ("u", (1, -1)), ("b", (-1, 1)), ("n", (1, 1))]
        # walk (any free direction) until a blocked step exists, try it
        for _ in range(40):
            blocked = [k for k, (dx, dy) in dirs
                       if tw.map[tw.py + dy][tw.px + dx] in (0, 2)]
            if blocked:
                before = g.frame()
                g.key(blocked[0])
                self.assertEqual(g.cell8("PX"), tw.px)
                self.assertEqual(g.cell8("PY"), tw.py)
                self.assertEqual(g.frame(), before)
                return
            free = [k for k, (dx, dy) in dirs
                    if tw.map[tw.py + dy][tw.px + dx] not in (0, 2)]
            k = free[0]
            g.key(k)
            tw.apply(k)
        self.fail("never found a wall to bump in 40 steps")

    def test_unknown_key(self):
        g = Game(seed=1)
        before = g.frame()
        g.key("x")             # 'x' is no phase-0/1 command
        self.assertEqual(g.frame(), before)
        self.assertEqual(g.cell16("GOLDL"), 0)

    def test_rest_space(self):
        g = Game(seed=1)
        before = g.frame()
        g.key(" ")
        self.assertEqual(g.frame(), before)

    def test_gold_pickup(self):
        found = None
        for seed in range(1, 30):
            tw = Twin(seed=seed)
            path = plan_gold(tw, limit=25)
            if path is not None and len(path) > 1:
                found = (seed, tw, path)
                break
        self.assertIsNotNone(found, "no short gold walk in seeds 1..29")
        seed, tw, path = found
        g = Game(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
        self.assertEqual(g.cell16("GOLDL"), tw.gold)
        self.assertEqual(g.frame(), tw.frame())

    def test_status_line(self):
        g = Game(seed=1)
        tw = Twin(seed=1)
        self.assertEqual(g.screen()[23], tw.screen()[23])

    def test_quit(self):
        g = Game(seed=1)
        g.m.bus.key_down("Q")
        for _ in range(40):
            g.run_t(100000)
            if g.m.cpu.pc < 0x4000:
                break
        g.m.bus.key_up("Q")
        self.assertEqual(g.m.cpu.pc, 0x0000)
        self.assertIn("thanks for playing rogace", g.screen()[0])


if __name__ == "__main__":
    names = sys.argv[1:]
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    if names:
        for n in names:
            suite.addTests(loader.loadTestsFromName(
                "tests.test_rogace.RogAce." + n))
    else:
        suite.addTests(loader.loadTestsFromTestCase(RogAce))
    unittest.TextTestRunner(verbosity=2).run(suite)
