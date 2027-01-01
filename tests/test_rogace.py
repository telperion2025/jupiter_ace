# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""ROGACE battery (phase 0-2): bare-Z80 harness on the Ace emulator.

Runs the real rogace.bin image (rog/rogace.asm, SYNTON assembler) on the
project's Jupiter Ace emulator (16 KB RAM pack at $4000, zero ROM with a
park stub at $0000 for QUIT) with a byte-exact Python twin of the PRNG,
map generator, movement, gold, monsters and rendering (seeds 1-7), plus scripted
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


# monster table (rogace.asm MTAB, exact): dmin,dmax,hp,arm,hit,dmg,exp,special
MTAB = [
    (4, 7, 8, 13, 1, 3, 4, 0), (1, 4, 2, 12, 0, 2, 1, 3),
    (5, 12, 10, 13, 2, 5, 6, 0), (22, 26, 30, 18, 6, 14, 40, 0),
    (1, 3, 2, 9, 0, 2, 1, 0), (7, 13, 12, 14, 2, 6, 7, 0),
    (16, 26, 25, 17, 5, 12, 22, 0), (1, 5, 5, 10, 1, 4, 2, 0),
    (18, 26, 24, 17, 5, 11, 20, 0), (1, 3, 2, 8, 0, 2, 1, 0),
    (1, 3, 4, 8, 0, 3, 1, 0), (3, 8, 3, 12, 0, 1, 3, 1),
    (4, 9, 6, 13, 1, 3, 4, 0), (5, 10, 5, 12, 1, 3, 5, 1),
    (1, 4, 5, 9, 1, 4, 2, 0), (10, 16, 12, 14, 2, 6, 8, 0),
    (8, 14, 10, 14, 2, 6, 8, 0), (6, 12, 8, 13, 2, 5, 5, 2),
    (1, 6, 3, 10, 0, 3, 1, 0), (8, 16, 15, 14, 3, 7, 9, 0),
    (12, 20, 18, 15, 3, 8, 12, 0), (14, 22, 20, 16, 4, 9, 15, 0),
    (14, 22, 14, 15, 3, 7, 11, 0), (16, 26, 22, 16, 4, 10, 18, 0),
    (10, 18, 16, 15, 3, 8, 12, 0), (2, 8, 8, 11, 1, 5, 4, 0),
]
W8 = [(-1, 0), (1, 0), (-1, -1), (1, -1),
      (-1, 1), (1, 1), (0, -1), (0, 1)]   # wander steps (rogace.asm W8)
MNAMES = ["aquator", "bat", "centaur", "dragon", "emu", "flytrap", "griffin",
          "hobgoblin", "stalker", "jackal", "kobold", "leprechaun", "mimic",
          "nymph", "orc", "phantom", "quasit", "rattlesnake", "snake", "troll",
          "umber hulk", "vampire", "wraith", "xorn", "yeti", "zombie"]

# item table (rogace.asm ITAB, exact): kind, p1, p2, pad
# kind 1: p1 = hit bonus, p2 = dmg bonus; kind 2: p1 = armour class;
# kind 3: p1 = potion code (1 heal, 2 extra heal, 3 strength)
ITAB = [
    (1, 0, 1, 0), (1, 1, 3, 0), (1, 2, 5, 0),
    (2, 2, 0, 0), (2, 3, 0, 0), (2, 4, 0, 0), (2, 5, 0, 0),
    (2, 6, 0, 0), (2, 7, 0, 0),
    (3, 1, 0, 0), (3, 2, 0, 0), (3, 3, 0, 0),
    (4, 1, 0, 0), (4, 2, 0, 0), (5, 1, 0, 0), (5, 2, 0, 0),
    (6, 1, 0, 0), (6, 2, 0, 0), (7, 1, 0, 0), (8, 0, 0, 0),
]
INAMES = ["mace", "long sword", "two-handed sword", "leather armour",
          "ring mail", "scale mail", "chain mail", "banded mail",
          "plate mail", "potion of healing", "potion of extra healing",
          "potion of strength", "scroll of teleportation", "scroll of sleep",
          "wand of drain life", "wand of fire bolts", "ring of protection",
          "ring of strength", "food ration", "amulet of yendor"]
# appearance names (rogace.asm APOOL): unidentified potions, scrolls,
# wands and rings go by these; offset k = (dungeon number / 6^k) mod 6
APOOL = [["red", "blue", "green", "pink", "grey", "amber"],
         ["zok", "abra", "xyzzy", "nitro", "fubar", "elbib"],
         ["oak", "bone", "iron", "brass", "maple", "ivory"],
         ["ruby", "jade", "opal", "onyx", "pearl", "topaz"]]
KFIRST = [9, 12, 14, 16]
IGLYPH = {1: ")", 2: "[", 3: "!", 4: "?", 5: "/", 6: "=", 7: "%", 8: '"'}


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
        self.gseed = self.seed              # the dungeon number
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
        self.mon = []                       # [[type,hp,x,y], ...]
        self.items = [None] * 6             # [[type,x,y], ...]
        self.pack = [None] * 8              # item type per pack slot
        self.waux = [255] * 8               # wand charges per pack slot
        self.wpn = -1                       # wielded weapon type
        self.armr = -1                      # worn armour type
        self.ring = -1                      # worn ring type
        self.hung = 200                     # hunger counter (0 = starving)
        self.slp = 0                        # frozen-monster turns
        self.inv = False                    # inventory screen showing
        self.pending = None                 # 'w'/'o'/'f' awaiting a letter
        self.quitq = False                  # 'q' asked "really quit?"
        self.known = set()                  # identified item types
        v = self.gseed
        self.appr = []
        for _ in range(4):
            self.appr.append(v % 6)
            v //= 6
        self.tslot = None                   # 't': waiting for a direction
        self.dead = False
        self.turn = 0                     # phase 5: regen counter
        self.scored = False
        self.genmap()
        self.see()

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
        # level-scoped state: the map, rooms, gold, monsters, items and
        # sleep all reset; stats/gold/pack/equipment/hunger persist
        self.map = [[0] * self.MAPW for _ in range(self.MAPH)]
        self.seen = [[False] * self.MAPW for _ in range(self.MAPH)]
        self.slot_rooms = {}
        self.goldt = []
        self.mon = []
        self.items = [None] * 6
        self.traps = [None] * 8
        self.slp = 0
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
        if self.depth == 26:             # phase 4: the amulet, no stairs
            slot = next((i for i in range(6) if self.items[i] is None),
                        None)
            if slot is not None:
                self.items[slot] = [19, self.px_, self.py_]
        else:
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

        # monsters: 2+RAND(3) spawns (rogace.asm GMMP block, exact)
        n = 2 + self.rand(3)
        for _ in range(n):
            elig = [t for t in range(26)
                    if MTAB[t][0] <= self.depth <= MTAB[t][1]]
            t = elig[self.rand(len(elig))]
            while True:
                kth = self.rand(len(rooms))
                rx, ry, rw, rh = self.slot_rooms[rooms[kth]]
                x = rx + 1 + self.rand(rw - 2)
                y = ry + 1 + self.rand(rh - 2)
                if (x, y) != (self.px, self.py):
                    break
            self.mon.append([t, MTAB[t][2], x, y])

        # items: 1+RAND(3) spawns, type RAND(12) (rogace.asm GMIP block)
        n = 1 + self.rand(3)
        for _ in range(n):
            t = self.rand(19)
            slot = next((i for i in range(6) if self.items[i] is None),
                        None)
            if slot is None:                # no free floor slot: skip item
                continue
            while True:
                kth = self.rand(len(rooms))
                rx, ry, rw, rh = self.slot_rooms[rooms[kth]]
                x = rx + 1 + self.rand(rw - 2)
                y = ry + 1 + self.rand(rh - 2)
                if (x, y) != (self.px, self.py):
                    break
            self.items[slot] = [t, x, y]

        # phase 5 traps: n = 1+RAND(2), type 1+RAND(2) (1 dart,
        # 2 trap door), first free of 8 slots (rogace.asm GTRP block)
        n = 1 + self.rand(2)
        for _ in range(n):
            t = 1 + self.rand(2)
            slot = next((i for i in range(8)
                         if self.traps[i] is None), None)
            if slot is None:               # no free slot: skip trap
                continue
            while True:
                kth = self.rand(len(rooms))
                rx, ry, rw, rh = self.slot_rooms[rooms[kth]]
                x = rx + 1 + self.rand(rw - 2)
                y = ry + 1 + self.rand(rh - 2)
                if (x, y) != (self.px, self.py):
                    break
            self.traps[slot] = [x, y, t, 0]

    # ---- item names (rogace.asm ITNAME) ----
    def iname(self, t):
        kind = ITAB[t][0]
        if t in self.known or not 3 <= kind <= 6:
            return INAMES[t]
        c = kind - 3
        word = APOOL[c][(self.appr[c] + t - KFIRST[c]) % 6]
        if c == 1:
            return "scroll '%s'" % word
        return word + [" potion", "", " wand", " ring"][c]

    def kill(self, m, prefix):
        """rogace.asm KILLC: dead, exp, level up at EXPL >= LVL*10."""
        m[1] = 0
        self.msg = prefix + MNAMES[m[0]]
        self.expl += MTAB[m[0]][6]
        if self.expl >= self.lvl * 10:
            self.lvl += 1
            self.maxhp += 2
            self.hp = self.maxhp
            self.msg = "you feel stronger now"

    def throw(self, i, dx, dy):
        """rogace.asm DTHROW, after the letter and the direction."""
        t = self.pack[i]
        self.pack[i] = None
        self.waux[i] = 255
        if t not in self.pack:
            if self.wpn == t:
                self.wpn = -1
            if self.armr == t:
                self.armr = -1
        self.msg = ""
        tx, ty = self.px, self.py
        for _ in range(10):
            nx, ny = tx + dx, ty + dy
            if self.map[ny][nx] in (0, 2):
                break
            tx, ty = nx, ny
            m = self.monster_at(tx, ty)
            if m is not None:
                kind, p1, p2 = ITAB[t][:3]
                roll = 1 + self.rand(20) + self.lvl + (p1 if kind == 1
                                                       else 0)
                if roll < MTAB[m[0]][3]:
                    self.msg = "you miss the " + MNAMES[m[0]]
                    break
                span = self.strc // 2 + p2 if kind == 1 else 2
                dmg = 1 + self.rand(span)
                if m[1] - dmg <= 0:
                    self.kill(m, "you killed the ")
                else:
                    m[1] -= dmg
                    self.msg = "you hit the " + MNAMES[m[0]]
                break
        slot = next((k for k in range(6) if self.items[k] is None), None)
        if slot is not None:
            self.items[slot] = [t, tx, ty]
        self.mturn()

    def search(self):
        """rogace.asm DSEARCH: adjacent hidden traps, RAND(2) = 0."""
        found = False
        for tr in self.traps:
            if (tr is not None and abs(tr[0] - self.px) <= 1
                    and abs(tr[1] - self.py) <= 1 and not tr[3]):
                if self.rand(2) == 0:
                    tr[3] = 1
                    found = True
        if found:
            self.msg = "you found a trap"
        self.mturn()

    # ---- monster helpers ----
    def monster_at(self, x, y):
        for m in self.mon:
            if m[1] > 0 and m[2] == x and m[3] == y:
                return m
        return None

    def _mfree(self, x, y):
        if self.map[y][x] in (0, 2):
            return False
        if self.monster_at(x, y) is not None:
            return False
        return (x, y) != (self.px, self.py)

    def _ac(self):
        """Armour class bonus (rogace.asm MTATT: ITAB[ARMR]+1,
        ring of protection +1)."""
        v = ITAB[self.armr][1] if self.armr >= 0 else 0
        if self.ring >= 0 and ITAB[self.ring][:2] == (6, 1):
            v += 1
        return v

    def mturn(self):
        """One monster turn for every living monster (rogace.asm MTURN)."""
        # phase 5 regen: every 4th turn heal 1 hp (up to maxhp)
        self.turn += 1
        if (self.turn % 4 == 0 and not self.dead
                and self.hp < self.maxhp):
            self.hp += 1
        # hunger (phase 3b): tick each turn; at zero, starve
        if self.hung > 0:
            self.hung -= 1
            if self.hung == 100:         # phase 5 warnings
                self.msg = "you are starting to feel hungry"
            elif self.hung == 50:
                self.msg = "you feel weak with hunger"
        else:
            self.hp -= 1
            if self.hp == 0:
                self.dead = True
                self.msg = "you died"
            else:
                self.msg = "you faint from hunger"
        # scroll of sleep: monsters freeze while slp > 0
        if self.slp > 0:
            self.slp -= 1
            if self.slp > 0:
                return
        for m in self.mon:
            if m[1] == 0:
                continue
            t, hp, mx, my = m
            row = MTAB[t]
            ddx = self.px - mx
            ddy = self.py - my
            if abs(ddx) <= 1 and abs(ddy) <= 1 and (ddx or ddy):
                # attack (rogace.asm MTATT, exact RNG order, armour counts)
                roll = 1 + self.rand(20) + row[4]
                if roll < 10 + self.lvl + self._ac():
                    self.msg = "the %s misses" % MNAMES[t]
                    continue
                dmg = 1 + self.rand(row[5])
                if row[7] == 1:                     # steal
                    self.gold = 0
                    m[1] = 0
                    self.msg = "the %s stole your gold" % MNAMES[t]
                    continue
                newhp = self.hp - dmg
                if newhp <= 0:                      # HP is not stored on death
                    self.dead = True
                    self.msg = "you died"
                elif row[7] == 2:                   # drain
                    self.strc = max(1, self.strc - 1)
                    self.msg = "you feel weaker now"
                else:
                    self.hp = newhp
                    self.msg = "the %s hits" % MNAMES[t]
                continue
            # move (rogace.asm MTMOV, exact)
            dx = (self.px > mx) - (self.px < mx)
            dy = (self.py > my) - (self.py < my)
            if row[7] == 3 and self.coin() == 0:    # randwalk (bats)
                w = W8[self.rand(8)]
                nx, ny = mx + w[0], my + w[1]
                if 0 <= nx < self.MAPW and 0 <= ny < self.MAPH                         and self._mfree(nx, ny):
                    m[2], m[3] = nx, ny
            else:
                for sx, sy in ((dx, dy), (dx, 0), (0, dy)):
                    if sx == 0 and sy == 0:
                        continue
                    nx, ny = mx + sx, my + sy
                    if 0 <= nx < self.MAPW and 0 <= ny < self.MAPH                             and self._mfree(nx, ny):
                        m[2], m[3] = nx, ny
                        break

    def pattack(self, m):
        """Player attacks monster (rogace.asm PATTACK, weapon counts)."""
        t = m[0]
        row = MTAB[t]
        name = MNAMES[t]
        whit = ITAB[self.wpn][1] if self.wpn >= 0 else 0
        wdmg = ITAB[self.wpn][2] if self.wpn >= 0 else 0
        roll = 1 + self.rand(20) + self.lvl + whit
        if roll < row[3]:
            self.msg = "you miss the %s" % name
        else:
            rstr = 2 if (self.ring >= 0 and
                         ITAB[self.ring][:2] == (6, 2)) else 0
            dmg = 1 + self.rand(self.strc // 2 + wdmg + rstr)
            newhp = m[1] - dmg
            if newhp <= 0:
                m[1] = 0
                self.msg = "you killed the %s" % name
                self.expl += row[6]
                if self.expl >= self.lvl * 10:
                    self.lvl += 1
                    self.maxhp += 2
                    self.hp = self.maxhp
                    self.msg = "you feel stronger now"
            else:
                m[1] = newhp
                self.msg = "you hit the %s" % name
        self.mturn()

    # ---- fog of war (rogace.asm CURROOM / SEEMARK / VISXY) ----
    def lit_room(self):
        """The room holding the player, walls and doors included."""
        for slot in range(9):
            if slot in self.slot_rooms:
                rx, ry, rw, rh = self.slot_rooms[slot]
                if rx <= self.px < rx + rw and ry <= self.py < ry + rh:
                    return (rx, ry, rw, rh)
        return None

    def visible(self, x, y):
        if abs(x - self.px) <= 1 and abs(y - self.py) <= 1:
            return True
        r = self.lit_room()
        return (r is not None and r[0] <= x < r[0] + r[2]
                and r[1] <= y < r[1] + r[3])

    def see(self):
        """FRAME's SEEMARK: remember everything now in view."""
        for y in range(self.MAPH):
            for x in range(self.MAPW):
                if self.visible(x, y):
                    self.seen[y][x] = True

    def reveal(self):
        """Test hook: the whole level remembered (no fog)."""
        self.seen = [[True] * self.MAPW for _ in range(self.MAPH)]

    def glyph(self, x, y):
        if (x, y) == (self.px, self.py):
            return '@'
        if self.visible(x, y):
            for m in self.mon:
                if m[1] > 0 and m[2] == x and m[3] == y:
                    return chr(ord('a') + m[0])
        if not self.seen[y][x]:
            return ' '
        for it in self.items:
            if it is not None and it[1] == x and it[2] == y:
                return IGLYPH[ITAB[it[0]][0]]
        for (gx, gy, val) in self.goldt:
            if (gx, gy) == (x, y):
                return ','
        for tr in self.traps:            # phase 5: discovered traps
            if tr is not None and tr[0] == x and tr[1] == y and tr[3]:
                return '^'
        return self.GTAB[self.map[y][x]]

    def screen(self):
        if self.inv:                       # DINV: CLS + pack listing
            rows = ["inventory:".ljust(32)]
            for i in range(8):
                if self.pack[i] is None:
                    rows.append(" " * 32)
                else:
                    t = self.pack[i]
                    line = " %c) %s" % (ord("a") + i, self.iname(t))
                    if t == self.wpn:
                        line += " (in hand)"
                    elif t == self.armr:
                        line += " (worn)"
                    rows.append(line.ljust(32)[:32])
            rows.extend([" " * 32] * (24 - 9))
            return rows
        rows = []
        rows.append(self.msg.ljust(32)[:32])
        for y in range(21):
            rows.append(" " + "".join(self.glyph(x, y) for x in range(30))
                        + " ")
        if self.scored:                    # DDEATH end row
            rows.append(("dungeon %d  n:new game q:quit"
                         % self.gseed).ljust(32)[:32])
        else:
            rows.append(" " * 32)
        status = ("F:%d H:%d/%d S:%d G:%d L:%d E:%d"
                  % (self.depth, self.hp, self.maxhp,
                     self.strc, self.gold, self.lvl, self.expl))
        rows.append(status.ljust(32)[:32])
        return rows

    def frame(self):
        return "\n".join(self.screen())

    KEYS = {"h": (-1, 0), "l": (1, 0), "k": (0, -1), "j": (0, 1),
            "y": (-1, -1), "u": (1, -1), "b": (-1, 1), "n": (1, 1)}

    def apply(self, key):
        """One keystroke (wrapper: appends the score line at death,
        then FRAME's fog-of-war update)."""
        r = self._apply(key)
        self.see()
        if self.dead and not self.scored:
            self.msg = self.msg + " score: %d" % self.gold
            self.scored = True
        return r

    def _execute(self, mode, i):
        """Carry out a confirmed selection
        (rogace.asm DWIELD/DWEAR/DQUAFF/DREAD/DZAP/DRING/DEAT)."""
        t = self.pack[i]
        if mode == "w":
            self.wpn = t
            self.msg = "you are wielding the " + INAMES[t]
        elif mode == "o":
            self.armr = t
            self.msg = "you are wearing the " + INAMES[t]
        elif mode == "r":                  # read a scroll
            code = ITAB[t][1]
            self.pack[i] = None
            self.known.add(t)
            if code == 2:                  # sleep: freeze 3+RAND(3) turns
                self.slp = 3 + self.rand(3)
                self.msg = "the monsters fall asleep"
            else:                          # teleport to a monster-free cell
                rooms = sorted(self.slot_rooms)
                while True:
                    kth = self.rand(len(rooms))
                    self._cell_in(rooms[kth])
                    if self.monster_at(self.px_, self.py_) is None:
                        break
                self.px, self.py = self.px_, self.py_
                self.msg = "you feel a wrenching sensation"
        elif mode == "z":                  # zap the nearest living monster
            best = None
            for m in self.mon:
                if m[1] <= 0:
                    continue
                d = abs(m[2] - self.px) + abs(m[3] - self.py)
                if best is None or d < best[0]:
                    best = (d, m)          # first slot wins ties
            if best is None:
                self.msg = "your wand fizzles"
            else:
                m = best[1]
                self.known.add(t)          # zapped at something
                self.waux[i] -= 1          # spend one charge
                if ITAB[t][1] == 2:        # fire: 2+RAND(16)
                    dmg = 2 + self.rand(16)
                else:                      # drain: 1+RAND(8)
                    dmg = 1 + self.rand(8)
                if m[1] - dmg <= 0:
                    m[1] = 0
                    self.msg = "you destroyed the " + MNAMES[m[0]]
                    self.expl += MTAB[m[0]][6]
                    if self.expl >= self.lvl * 10:
                        self.lvl += 1
                        self.maxhp += 2
                        self.hp = self.maxhp
                        self.msg = "you feel stronger now"
                else:
                    m[1] -= dmg
                    self.msg = "your wand hits the " + MNAMES[m[0]]
                if self.waux[i] == 0:      # empty wand: remove
                    self.pack[i] = None
                    self.waux[i] = 255
        elif mode == "p":                  # put on a ring (old one lost)
            self.pack[i] = None
            self.ring = t
            self.known.add(t)
            self.msg = "you put on the " + self.iname(t)
        elif mode == "e":                  # eat: HUNG+150 clamp 255
            self.pack[i] = None
            self.hung = min(self.hung + 150, 255)
            self.msg = "that tasted delicious"
        else:                              # quaff: potion code from ITAB
            code = ITAB[t][1]
            self.pack[i] = None
            self.known.add(t)
            if code == 2:                  # extra heal: MAXHP+1, 1+RAND(16)
                self.maxhp += 1
                self.hp = min(self.hp + 1 + self.rand(16), self.maxhp)
                self.msg = "you feel much better now"
            elif code == 3:                # strength
                self.strc += 1
                self.msg = "you feel strong"
            else:                          # heal: 1+RAND(8), clamp
                self.hp = min(self.hp + 1 + self.rand(8), self.maxhp)
                self.msg = "you feel better now"
        self.mturn()
        return True

    def _apply(self, key):
        """One keystroke. Returns True if the game consumed a turn."""
        if self.dead:
            return False
        if self.quitq:                     # DQUIT: y quits, else carry on
            self.quitq = False
            if key == "y":
                self.msg = "you quit"
                self.dead = True
            else:
                self.msg = ""
            return False
        if self.inv:                       # any key dismisses the pack view
            self.inv = False
            return False
        if self.tslot is not None:         # DTHROW: the direction key
            if key == "x":
                self.tslot = None
                self.msg = "never mind"
                return False
            if key in self.KEYS:
                i, self.tslot = self.tslot, None
                self.throw(i, *self.KEYS[key])
                return True
            return False                   # anything else: still waiting
        if self.pending is not None:       # GETITEM: letter selection
            mode = self.pending
            if key == "x":                 # cancel
                self.pending = None
                self.msg = "never mind"
                return False
            if len(key) == 1 and "a" <= key <= "h":
                i = ord(key) - ord("a")
                if self.pack[i] is not None and mode == "t":
                    self.pending = None
                    self.tslot = i
                    self.msg = "which direction?"
                    return False
                if self.pack[i] is not None:
                    kind = ITAB[self.pack[i]][0]
                    if kind == {"w": 1, "o": 2, "f": 3, "r": 4, "z": 5,
                                "p": 6, "e": 7}[mode]:
                        self.pending = None
                        return self._execute(mode, i)
            return False                   # ignored key: GETITEM keeps polling
        if key == "q":                     # DQUIT asks first
            self.quitq = True
            self.msg = "really quit? (y/n)"
            return False
        if key == "i":                     # inventory: no turn, no msg
            self.inv = True
            return False
        if key == "w":
            if not any(p is not None and ITAB[p][0] == 1 for p in self.pack):
                self.msg = "you have no weapon"
                return False
            self.pending = "w"
            return False
        if key == "o":
            if not any(p is not None and ITAB[p][0] == 2 for p in self.pack):
                self.msg = "you have no armour"
                return False
            self.pending = "o"
            return False
        if key == "f":
            if not any(p is not None and ITAB[p][0] == 3 for p in self.pack):
                self.msg = "you have no potion"
                return False
            self.pending = "f"
            return False
        if key == "r":
            if not any(p is not None and ITAB[p][0] == 4 for p in self.pack):
                self.msg = "you have no scroll"
                return False
            self.pending = "r"
            return False
        if key == "z":
            if not any(p is not None and ITAB[p][0] == 5 for p in self.pack):
                self.msg = "you have no wand"
                return False
            self.pending = "z"
            return False
        if key == "p":
            if not any(p is not None and ITAB[p][0] == 6 for p in self.pack):
                self.msg = "you have no ring"
                return False
            self.pending = "p"
            return False
        if key == "e":
            if not any(p is not None and ITAB[p][0] == 7 for p in self.pack):
                self.msg = "you have no food"
                return False
            self.pending = "e"
            return False
        if key == "g":                # descend [CP/M '>']
            if self.map[self.py][self.px] != 5:
                self.msg = "you see no stairs here"
                return False
            self.depth += 1
            self.genmap()
            self.msg = "welcome to level %d" % self.depth
            return False                   # fresh level: no monster turn
        if key == "a":                # ascend [CP/M '<']
            if self.map[self.py][self.px] != 5:
                self.msg = "you see no stairs here"
                return False
            if self.depth == 1:
                if any(p == 19 for p in self.pack):
                    self.msg = ("you escaped with the "
                                "amulet of yendor")
                    self.dead = True        # DFLG=2: the win frame
                    return False
                self.msg = "there is nothing up there"
                return False
            self.depth -= 1
            self.genmap()
            self.msg = "welcome to level %d" % self.depth
            return False
        if key == " ":                     # rest: pass a turn
            self.mturn()
            return True
        if key == "s":                     # search
            self.search()
            return True
        if key == "t":                     # throw
            if all(p is None for p in self.pack):
                self.msg = "you have nothing to throw"
                return False
            self.pending = "t"
            return False
        if key in self.KEYS:
            dx, dy = self.KEYS[key]
            nx, ny = self.px + dx, self.py + dy
            m = self.monster_at(nx, ny)
            if m is not None:               # bump-attack (a turn)
                self.pattack(m)
                return True
            if self.map[ny][nx] in (0, 2):
                return                      # blocked: nothing happens
            self.px, self.py = nx, ny
            for i, (gx, gy, val) in enumerate(self.goldt):
                if (gx, gy) == (self.px, self.py):
                    self.gold += val
                    self.msg = "you found %d gold" % val
                    self.goldt.pop(i)
                    break
            # item pickup (rogace.asm TAKEITM: first floor slot at the
            # player, one item per step, pack-full message wins over gold)
            s = next((k for k in range(6)
                      if self.items[k] is not None
                      and tuple(self.items[k][1:]) == (self.px, self.py)),
                     None)
            if s is not None:
                free = next((k for k in range(8) if self.pack[k] is None),
                            None)
                if free is None:
                    self.msg = "your pack is full"
                else:
                    self.pack[free] = self.items[s][0]
                    self.items[s] = None
                    if ITAB[self.pack[free]][0] == 5:    # wand: charges
                        self.waux[free] = 4 + self.rand(5)
                    self.msg = "you found a " + self.iname(self.pack[free])
            # phase 5 trap (rogace.asm TRIG): dart or trap door
            for tr in self.traps:
                if (tr is not None and tr[0] == self.px
                        and tr[1] == self.py):
                    tr[3] = 1                      # discovered
                    if tr[2] == 2:                  # trap door: new level
                        self.depth += 1
                        self.genmap()
                        self.msg = "you fell through a trap door"
                        return True                 # no monster turn
                    dmg = 1 + self.rand(6)          # dart
                    self.hp -= dmg
                    if self.hp <= 0:
                        self.hp = 0
                        self.dead = True
                        self.msg = "you died"
                    else:
                        self.msg = "a dart hits you"
                    break
            self.mturn()
            return True
        return False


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


def plan_stairs(tw, limit=60):
    """BFS from the player to the nearest staircase cell (terrain 5)."""
    target = set((x, y) for y in range(tw.MAPH) for x in range(tw.MAPW)
                 if tw.map[y][x] == 5)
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
    def __init__(self, seed=1, title=False):
        img, sym = build()
        self.sym = sym
        self.m = AceMachine(bytes(PARK_ROM), ram_pack_kb=16)
        org = sym["start"]
        cut = sym["tapeend"] - org
        # the tape image as LOAD leaves it; the RAM cells past TAPEEND
        # are not on the tape, so they start as junk here (the game must
        # set every one before use)
        for i, b in enumerate(img):
            self.m.bus.write(org + i, b if i < cut else 0xA5)
        if not title:
            self.poke16("FSEED", seed)    # fixed seed: no title page
        self.m.cpu.pc = org
        self.run_t(BOOT_T)
        self.run_until_getk()     # frame complete: game idle in GETK

    def reveal(self):
        """Test hook: mark the whole level seen (no fog), then redraw."""
        a = self._addr("SEEN")
        for i in range(630):
            self.m.bus.write(a + i, 1)

    def at_end(self):
        """The DDEATH end row is polling for n (new game) / q (quit)."""
        lo, hi = self._addr("ENDK"), self._addr("ENDKX")
        t = 0
        while t < 400000:
            if lo <= self.m.cpu.pc < hi:
                return True
            t += self.m.step()
        return False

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
        hi = self._addr("WAITEND")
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
           "b": "B", "n": "N", "q": "Q", "s": "S", "x": "X", " ": "SPACE",
           "i": "I", "w": "W", "o": "O", "f": "F",
           "a": "A", "c": "C", "d": "D", "e": "E", "g": "G",
           "r": "R", "z": "Z", "p": "P", "t": "T", "v": "V", "m": "M"}

    def key(self, ch):
        """One press: hold until consumed (WAITKEY), release, next frame."""
        self.m.bus.key_down(self.KEY[ch])
        self.run_until_waitkey()
        self.m.bus.key_up(self.KEY[ch])
        self.run_until_getk()

    def script(self, keys):
        for ch in keys:
            self.key(ch)

    def inv_press(self):
        """Open the inventory screen: press and release 'i'; DINV then
        waits for the dismissing key."""
        self.m.bus.key_down("I")
        self.run_until_waitkey()
        self.m.bus.key_up("I")
        self.run_until_getk()

    def inv_release(self):
        """Dismiss the inventory with a key: MAIN's next FRAME redraws
        the game."""
        self.key("v")

    def select_press(self, cmd, letter):
        """Drive GETITEM: press cmd (enters selection), then a letter."""
        self.m.bus.key_down(self.KEY[cmd])
        lo = self._addr("GETITEM")
        hi = self._addr("GIESC") + 3
        pc = self.m.cpu.pc
        t = 0
        while not (lo <= pc < hi) and t < 2000000:
            t += self.m.step()
            pc = self.m.cpu.pc
        assert lo <= pc < hi, "select_press: never reached GETITEM"
        self.m.bus.key_up(self.KEY[cmd])
        # let the GI0 release guard see the quiet keyboard before the
        # selection letter goes down (it loops while any key is held)
        lo1 = self._addr("GI1")
        pc = self.m.cpu.pc
        t = 0
        while not (lo1 <= pc < hi) and t < 2000000:
            t += self.m.step()
            pc = self.m.cpu.pc
        assert lo1 <= pc < hi, "select_press: never reached GI1"
        if letter is None:                 # cancel path stays in GETITEM
            self.m.bus.key_down("X")
            self.run_until_waitkey()
            self.m.bus.key_up("X")
        else:
            self.m.bus.key_down(self.KEY[letter])
            self.run_until_waitkey()
            self.m.bus.key_up(self.KEY[letter])
        self.run_until_getk()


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

    def test_title_typed_number(self):
        g = Game(title=True)
        self.assertIn("R O G A C E", g.frame())
        for ch in "123":
            g.m.bus.key_down(ch)
            g.run_t(200000)
            g.m.bus.key_up(ch)
            g.run_t(200000)
        self.assertIn("dungeon 123", g.screen()[21])
        g.m.bus.key_down("ENTER")
        g.run_until_waitkey()
        g.m.bus.key_up("ENTER")
        g.run_until_getk()
        self.assertEqual(g.cell16("GSEED"), 123)
        self.compare_frame(g, Twin(seed=123))

    def test_title_random_seed(self):
        seeds = set()
        for hold in (150000, 400000, 900000):
            g = Game(title=True)
            g.run_t(hold)                  # the player takes a while
            g.m.bus.key_down("SPACE")
            g.run_until_waitkey()
            g.m.bus.key_up("SPACE")
            g.run_until_getk()
            seed = g.cell16("GSEED")
            seeds.add(seed)
            self.assertEqual(g.screen()[0].rstrip(),
                             "welcome to the dungeons of doom!")
            self.compare_frame(g, Twin(seed=seed))
        self.assertEqual(len(seeds), 3, "the title wait must vary the seed")

    # ------------------------------------------------------------------
    # Fog of war: the lit room and the 8 neighbours are in view; what
    # was seen is remembered (terrain, items, gold, found traps), and
    # monsters show only while in view.
    # ------------------------------------------------------------------
    def test_fog_start(self):
        for seed in (1, 2, 3):
            g, tw = Game(seed=seed), Twin(seed=seed)
            self.compare_frame(g, tw)
            rx, ry, rw, rh = tw.slot_rooms[0]
            rows = g.screen()
            for y in range(21):
                for x in range(30):
                    if rows[1 + y][1 + x] != " ":
                        self.assertTrue(rx <= x < rx + rw and
                                        ry <= y < ry + rh,
                                        "seed %d: (%d,%d) drawn outside "
                                        "the start room" % (seed, x, y))

    def test_fog_walk(self):
        """Walk to the stairs: the frames follow the twin, the rooms
        left behind stay drawn, monsters out of view are not."""
        for seed in range(1, 12):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=40)
            if not path or len(path) < 8:
                continue
            g = Game(seed=seed)
            corridor = False
            for ch in path:
                g.key(ch)
                tw.apply(ch)
                if tw.dead or tw.depth != 1:
                    break
                self.compare_frame(g, tw)
                if tw.lit_room() is None:
                    corridor = True
                    rows = g.screen()
                    rx, ry, rw, rh = tw.slot_rooms[0]
                    self.assertEqual(rows[1 + ry][1 + rx], "#",
                                     "the start room is remembered")
                    for m in tw.mon:
                        if m[1] and max(abs(m[2] - tw.px),
                                        abs(m[3] - tw.py)) > 1:
                            self.assertNotEqual(
                                rows[1 + m[3]][1 + m[2]],
                                chr(ord("a") + m[0]))
            if corridor:
                return
        self.fail("no corridor walk found")

    def test_fog_new_level(self):
        """A new level starts dark again."""
        for seed in range(1, 30):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=40)
            if path is None:
                continue
            g = Game(seed=seed)
            for ch in path + ["g"]:
                g.key(ch)
                tw.apply(ch)
                if tw.dead:
                    break
            if tw.dead or tw.depth != 2:
                continue
            self.compare_frame(g, tw)
            seen = sum(r.count(True) for r in tw.seen)
            rx, ry, rw, rh = tw.slot_rooms[0]
            self.assertLessEqual(seen, rw * rh + 9)
            return
        self.fail("no seed reached depth 2")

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
        # phase 2: rest passes a turn (monsters move); twin must match
        for key in (" ", "s"):
            g = Game(seed=1)
            tw = Twin(seed=1)
            g.key(key)
            tw.apply(key)
            self.compare_frame(g, tw)
            self.assertEqual(g.cell8("MNUM"), len(tw.mon))

    def mon_bytes(self, g, tw):
        a = g.sym["monst"]
        n = g.cell8("MNUM")
        self.assertEqual(n, len(tw.mon))
        for i in range(n):
            row = [g.m.bus.read(a + 4 * i + j) for j in range(4)]
            self.assertEqual(row, list(tw.mon[i]),
                             "monster slot %d: asm %r twin %r"
                             % (i, row, tw.mon[i]))

    def test_monster_cells_vs_twin(self):
        for seed in (1, 2, 3):
            g = Game(seed=seed)
            tw = Twin(seed=seed)
            self.mon_bytes(g, tw)
            self.compare_frame(g, tw)

    def plan_adjacent(self, tw, limit=40):
        """BFS from the player to any cell adjacent to a living monster."""
        mons = [(m[2], m[3]) for m in tw.mon if m[1] > 0]
        if not mons:
            return None
        target = set()
        for (mx, my) in mons:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (dx or dy) and tw.map[my + dy][mx + dx] not in (0, 2):
                        target.add((mx + dx, my + dy))
        start = (tw.px, tw.py)
        if start in target:
            return []
        q = deque([(start, [])])
        seen = {start}
        while q:
            (x, y), path = q.popleft()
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
                    npath = path + [key]
                    if (nx, ny) in target:
                        return npath
                    q.append(((nx, ny), npath))
        return None

    def attack_key(self, tw, m):
        dx, dy = m[2] - tw.px, m[3] - tw.py
        return {(-1, 0): "h", (1, 0): "l", (0, -1): "k", (0, 1): "j",
                (-1, -1): "y", (1, -1): "u", (-1, 1): "b",
                (1, 1): "n"}[(dx, dy)]

    def hunt_script(self, tw, maxkeys=70):
        """Greedy: walk to the nearest living monster, bump-attack it."""
        keys = []
        for _ in range(maxkeys):
            if tw.dead:
                return keys, "died"
            alive = [m for m in tw.mon if m[1] > 0]
            if not alive:
                return keys, "cleared"
            adj = [m for m in alive
                   if abs(m[2] - tw.px) <= 1 and abs(m[3] - tw.py) <= 1
                   and (m[2] != tw.px or m[3] != tw.py)]
            if adj:
                m = adj[0]
                key = self.attack_key(tw, m)
            else:
                path = self.plan_adjacent(tw)
                if not path:
                    return keys, "stuck"
                key = path[0]
            keys.append(key)
            tw.apply(key)
        return keys, "timeout"

    def test_monster_hunt(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            keys, how = self.hunt_script(tw)
            if how == "cleared" and 5 <= len(keys) <= 45:
                found = (seed, tw, keys)
                break
        self.assertIsNotNone(found, "no short monster-clear walk in seeds")
        seed, tw, keys = found
        g = Game(seed=seed)
        tw2 = Twin(seed=seed)
        for ch in keys:
            g.key(ch)
            tw2.apply(ch)
            self.compare_frame(g, tw2)
            self.mon_bytes(g, tw2)
        self.assertEqual(g.cell16("EXPL"), tw2.expl)
        self.assertGreater(tw2.expl, 0)
        # every monster dead: no letters left on the playfield
        self.assertNotIn("died", tw2.msg)

    def test_level_up(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            tw.expl = 9
            keys, how = self.hunt_script(tw)
            if how == "cleared" and len(keys) <= 45 and tw.lvl == 2:
                found = (seed, tw, keys)
                break
        self.assertIsNotNone(found, "no short level-up walk in seeds")
        seed, tw, keys = found
        g = Game(seed=seed)
        g.poke16("EXPL", 9)
        tw2 = Twin(seed=seed)
        tw2.expl = 9
        for ch in keys:
            g.key(ch)
            tw2.apply(ch)
            self.compare_frame(g, tw2)
        self.assertEqual(g.cell8("LVL"), 2)
        self.assertEqual(g.cell8("LVL"), tw2.lvl)

    def test_death(self):
        found = None
        for seed in range(1, 60):
            tw = Twin(seed=seed)
            keys, how = self.hunt_script(tw)
            if how == "died" and len(keys) <= 60:
                found = (seed, tw, keys)
                break
        self.assertIsNotNone(found, "no short death script in seeds")
        seed, tw, keys = found
        g = Game(seed=seed)
        tw2 = Twin(seed=seed)
        for ch in keys[:-1]:
            g.key(ch)
            tw2.apply(ch)
            self.compare_frame(g, tw2)
        # the killing press: DDEATH runs (frame + score line), then the
        # game exits to the ROM - the normal frame loop never resumes
        ch = keys[-1]
        g.m.bus.key_down(g.KEY[ch])
        g.run_until_waitkey()
        g.m.bus.key_up(g.KEY[ch])
        g.run_t(300000)
        tw2.apply(ch)
        self.assertEqual(g.cell8("DFLG"), 1)
        self.assertEqual(g.frame(), tw2.frame())
        self.assertEqual(g.screen()[0].rstrip(),
                         ("you died score: %d" % tw2.gold))
        # the end row waits for n (new game) or q (back to Forth)
        self.assertTrue(g.at_end())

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
        tw = Twin(seed=1)
        g.key("q")                         # asks first
        tw.apply("q")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].rstrip(), "really quit? (y/n)")
        g.key("x")                         # anything but y: carry on
        tw.apply("x")
        self.compare_frame(g, tw)
        g.key("q")
        tw.apply("q")
        g.m.bus.key_down("Y")              # y: the end screen
        g.run_until_waitkey()
        g.m.bus.key_up("Y")
        g.run_t(300000)
        tw.apply("y")
        self.assertTrue(g.at_end())
        self.assertEqual(g.cell8("DFLG"), 3)
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].rstrip(), "you quit score: 0")
        self.assertEqual(g.screen()[22].rstrip(),
                         "dungeon 1  n:new game q:quit")
        g.m.bus.key_down("Q")              # q: back to the caller
        g.run_until_waitkey()
        g.m.bus.key_up("Q")
        for _ in range(40):
            g.run_t(20000)
            if g.m.cpu.pc < g._addr("START"):
                break
        self.assertEqual(g.m.cpu.pc, 0x0000)   # JP (IY): the park stub
        self.assertEqual(g.m.cpu.sp, g.cell16("SAVSP"))

    def test_new_game(self):
        g = Game(seed=5)
        g.key("q")
        g.m.bus.key_down("Y")
        g.run_until_waitkey()
        g.m.bus.key_up("Y")
        g.run_t(300000)
        self.assertTrue(g.at_end())
        g.key("n")                         # fixed seed: same dungeon again
        self.compare_frame(g, Twin(seed=5))

    # ------------------------------------------------------------------
    # Phase 3: items - spawn, pickup, pack, selection, inventory screen
    # ------------------------------------------------------------------
    def pack_bytes(self, g):
        a = g.sym["invt"]
        return [g.m.bus.read(a + i) for i in range(8)]

    def item_bytes(self, g, tw):
        a = g.sym["itmt"]
        data = [g.m.bus.read(a + i) for i in range(18)]
        twin = []
        for it in tw.items:
            twin.extend(it if it is not None else [255, 255, 255])
        return data, twin

    def test_item_spawn_vs_twin(self):
        for seed in (1, 2, 3):
            g, tw = Game(seed=seed), Twin(seed=seed)
            data, twin = self.item_bytes(g, tw)
            self.assertEqual(data, twin, "seed %d: %r vs %r"
                             % (seed, data, twin))

    def test_item_glyphs_on_screen(self):
        # every floor item draws its ITAB-kind glyph (boot frame compare)
        for seed in (1, 2, 3):
            g, tw = Game(seed=seed), Twin(seed=seed)
            self.compare_frame(g, tw)
            g.reveal()                     # lift the fog, then redraw
            tw.reveal()
            g.key("v")                     # not a command: just a frame
            tw.apply("v")
            self.compare_frame(g, tw)
            for it in tw.items:
                if it is not None:
                    self.assertEqual(
                        g.screen()[1 + it[2]][1 + it[1]],
                        IGLYPH[ITAB[it[0]][0]])

    def plan_item(self, tw, kind=None, limit=60):
        """BFS from the player to the nearest floor item (optionally by
        ITAB kind). Returns (path, item) or None."""
        cands = [(k, it) for k, it in enumerate(tw.items)
                 if it is not None and (kind is None
                                         or ITAB[it[0]][0] == kind)]
        if not cands:
            return None
        target = set((it[1], it[2]) for k, it in cands)
        start = (tw.px, tw.py)
        q = deque([(start, [])])
        seen = {start}
        while q:
            (x, y), path = q.popleft()
            if (x, y) in target:
                return path, (x, y)
            if len(path) >= limit:
                return None
            for key, (dx, dy) in (("h", (-1, 0)), ("l", (1, 0)),
                                  ("k", (0, -1)), ("j", (0, 1)),
                                  ("y", (-1, -1)), ("u", (1, -1)),
                                  ("b", (-1, 1)), ("n", (1, 1))):
                nx, ny = x + dx, y + dy
                if 0 <= nx < tw.MAPW and 0 <= ny < tw.MAPH and \
                        tw.map[ny][nx] not in (0, 2) and \
                        (nx, ny) not in seen:
                    seen.add((nx, ny))
                    q.append(((nx, ny), path + [key]))
        return None

    def give(self, g, tw, slot, itype, charges=None):
        """Put an item in pack slot a+slot of both worlds. Wands get a
        known charge count (the pickup RNG does not run here)."""
        g.m.bus.write(g.sym["invt"] + slot, itype)
        tw.pack[slot] = itype
        if charges is not None:
            g.m.bus.write(g.sym["waux"] + slot, charges)
            tw.waux[slot] = charges

    def test_pickup(self):
        found = None
        for seed in range(1, 60):
            scratch = Twin(seed=seed)
            r = self.plan_item(scratch)
            if not (r and 3 <= len(r[0]) <= 25):
                continue
            for ch in r[0]:        # traps/monsters can block the walk
                scratch.apply(ch)
            if (not scratch.dead and scratch.depth == 1
                    and any(p is not None for p in scratch.pack)):
                found = (seed, r[0])
                break
        self.assertIsNotNone(found, "no clean item walk in seeds 1..59")
        seed, path = found
        g, tw2 = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw2.apply(ch)
            self.compare_frame(g, tw2)
        self.assertEqual(
            self.pack_bytes(g),
            [255 if p is None else p for p in tw2.pack])
        self.assertTrue(any(p is not None for p in tw2.pack))

    def test_pack_full(self):
        found = None
        for seed in range(1, 60):
            scratch = Twin(seed=seed)
            r = self.plan_item(scratch)
            if not (r and 2 <= len(r[0]) <= 25):
                continue
            for i in range(8):
                scratch.pack[i] = 0      # pre-filled: no room
            for ch in r[0]:
                scratch.apply(ch)
            if (not scratch.dead and scratch.depth == 1
                    and scratch.msg == "your pack is full"):
                found = (seed, r[0])
                break
        self.assertIsNotNone(found, "no clean pack-full walk")
        seed, path = found
        g, tw2 = Game(seed=seed), Twin(seed=seed)
        for i in range(8):                      # pack pre-filled: no room
            self.give(g, tw2, i, 0)             # maces everywhere
        for ch in path:
            g.key(ch)
            tw2.apply(ch)
            self.compare_frame(g, tw2)
        self.assertEqual(tw2.msg, "your pack is full")
        # the item is still on the floor
        self.assertTrue(any(it is not None and (it[1], it[2]) == (tw2.px,
                                                                tw2.py)
                        for it in tw2.items))

    def test_wield(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 1)                  # long sword in slot a
        g.select_press("w", "a")
        self.assertTrue(tw.apply("w") is False)
        self.assertTrue(tw.apply("a"))
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("WPN"), 1)
        self.assertIn("you are wielding the long sword", g.screen()[0])

    def test_wear(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 3)                  # leather armour in slot a
        g.select_press("o", "a")
        tw.apply("o")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("ARMR"), 3)
        self.assertEqual(g.screen()[0].strip(), "you are wearing the leather armo")

    def test_quaff_heal(self):
        for code, itype, probe in ((1, 9, "HP"), (2, 10, "MAXHP"),
                                  (3, 11, "STRC")):
            g, tw = Game(seed=1), Twin(seed=1)
            if code == 1:                       # hurt first so heal shows
                g.poke8("HP", 4)
                tw.hp = 4
            self.give(g, tw, 0, itype)
            g.select_press("f", "a")
            tw.apply("f")
            tw.apply("a")
            self.compare_frame(g, tw)
            self.assertEqual(g.cell8(probe), getattr(tw, probe.lower()))
            self.assertEqual(g.cell8("HP"), tw.hp)
            self.assertEqual(
            self.pack_bytes(g),
            [255 if p is None else p for p in tw.pack])  # potion consumed

    def test_select_cancel(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 1)
        seed_before = g.cell16("SEED")
        g.select_press("w", None)               # 'x' cancels
        tw.apply("w")
        tw.apply("x")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].strip(), "never mind")
        self.assertEqual(g.cell16("SEED"), seed_before)    # no turn

    def test_no_weapon_no_armour_no_potion(self):
        g, tw = Game(seed=1), Twin(seed=1)
        seed_before = g.cell16("SEED")
        for key, msg in (("w", "you have no weapon"),
                         ("o", "you have no armour"),
                         ("f", "you have no potion")):
            g.key(key)
            tw.apply(key)
            self.compare_frame(g, tw)
            self.assertEqual(g.screen()[0].strip(), msg)
        self.assertEqual(g.cell16("SEED"), seed_before)

    def test_inventory_screen(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 1)                  # long sword
        self.give(g, tw, 3, 9)                  # potion of healing
        g.inv_press()
        tw.apply("i")
        self.assertEqual(g.screen(), tw.screen())
        self.assertIn("a) long sword", g.screen()[1])
        # unidentified: the potion goes by this game's colour
        self.assertIn("d) " + tw.iname(9), g.screen()[4])
        self.assertNotIn("healing", g.screen()[4])
        self.assertEqual(g.screen()[23].strip(), "")    # status row blanked
        g.inv_release()
        tw.inv = False
        self.compare_frame(g, tw)

    # ------------------------------------------------------------------
    # Identification, equipment marks, searching, throwing
    # ------------------------------------------------------------------
    def inv_rows(self, g, tw):
        g.inv_press()
        tw.apply("i")
        rows = g.screen()
        self.assertEqual(rows, tw.screen())
        g.inv_release()
        tw.apply("v")                      # the dismissing key (no-op)
        return rows

    def test_appearance_names(self):
        """Each game names its potions/scrolls/wands/rings from the
        dungeon number; the inventory shows them until identified."""
        names = set()
        for seed in (1, 7, 100, 1234, 4321, 65535):
            g, tw = Game(seed=seed), Twin(seed=seed)
            for slot, t in enumerate((9, 11, 12, 13, 14, 15, 16, 17)):
                self.give(g, tw, slot, t)
            rows = self.inv_rows(g, tw)
            for slot, t in enumerate((9, 11, 12, 13, 14, 15, 16, 17)):
                self.assertEqual(rows[1 + slot][4:].rstrip(), tw.iname(t))
                self.assertNotEqual(tw.iname(t), INAMES[t])
            names.add(tuple(rows[1:9]))
            self.compare_frame(g, tw)
        self.assertGreater(len(names), 3)

    def test_identify_by_use(self):
        g, tw = Game(seed=3), Twin(seed=3)
        self.give(g, tw, 0, 9)                  # potion of healing
        self.give(g, tw, 1, 9)                  # and another
        self.give(g, tw, 2, 16)                 # ring of protection
        self.give(g, tw, 3, 1)                  # long sword (known)
        g.select_press("f", "a")
        tw.apply("f")
        tw.apply("a")
        self.compare_frame(g, tw)
        g.select_press("p", "c")
        tw.apply("p")
        tw.apply("c")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].rstrip(),
                         "you put on the ring of protection"[:32])
        g.select_press("w", "d")
        tw.apply("w")
        tw.apply("d")
        self.compare_frame(g, tw)
        rows = self.inv_rows(g, tw)
        self.assertEqual(rows[2].rstrip(), " b) potion of healing")
        self.assertEqual(rows[4].rstrip(), " d) long sword (in hand)")
        self.assertEqual(g.cell8("KNOWN") + 0, 0)
        self.assertEqual(g.m.bus.read(g.sym["known"] + 9), 1)
        self.assertEqual(g.m.bus.read(g.sym["known"] + 16), 1)

    def test_worn_mark(self):
        g, tw = Game(seed=2), Twin(seed=2)
        self.give(g, tw, 0, 5)                  # scale mail
        g.select_press("o", "a")
        tw.apply("o")
        tw.apply("a")
        rows = self.inv_rows(g, tw)
        self.assertEqual(rows[1].rstrip(), " a) scale mail (worn)")

    def place_trap(self, g, tw, slot, x, y, kind=1):
        a = g.sym["trapt"] + 4 * slot
        for i, v in enumerate((x, y, kind, 0)):
            g.m.bus.write(a + i, v)
        tw.traps[slot] = [x, y, kind, 0]

    def test_search(self):
        for seed in (1, 2, 3):
            g, tw = Game(seed=seed), Twin(seed=seed)
            self.place_trap(g, tw, 6, tw.px + 1, tw.py)
            self.place_trap(g, tw, 7, tw.px, tw.py + 1, 2)
            for _ in range(12):
                g.key("s")
                tw.apply("s")
                self.compare_frame(g, tw)
                if tw.dead or (tw.traps[6][3] and tw.traps[7][3]):
                    break
            self.assertTrue(tw.traps[6][3] and tw.traps[7][3],
                            "seed %d: searching never found the traps"
                            % seed)
            self.assertEqual(g.screen()[1 + tw.py][2 + tw.px], "^")

    def test_search_message(self):
        g, tw = Game(seed=4), Twin(seed=4)
        self.place_trap(g, tw, 7, tw.px - 1, tw.py - 1)
        for _ in range(12):
            g.key("s")
            tw.apply("s")
            self.compare_frame(g, tw)
            if tw.traps[7][3]:
                break
        self.assertTrue(tw.traps[7][3])
        self.assertIn(g.screen()[0].rstrip(),
                      ("you found a trap",) +
                      tuple("the %s %s" % (n, v) for n in MNAMES
                            for v in ("hits", "misses")) +
                      ("you feel weaker now",))

    def lane(self, tw, n):
        """A direction with n floor cells from the player."""
        for key, (dx, dy) in sorted(tw.KEYS.items()):
            if all(tw.map[tw.py + dy * k][tw.px + dx * k] in (1, 3, 4, 5)
                   for k in range(1, n + 1)):
                return key, dx, dy
        return None

    def place_monster(self, g, tw, slot, mtype, hp, x, y):
        a = g.sym["monst"] + 4 * slot
        for i, v in enumerate((mtype, hp, x, y)):
            g.m.bus.write(a + i, v)
        tw.mon[slot] = [mtype, hp, x, y]

    def test_throw_hits(self):
        done = 0
        for seed in range(1, 30):
            tw = Twin(seed=seed)
            ln = self.lane(tw, 2)
            if ln is None:
                continue
            key, dx, dy = ln
            g = Game(seed=seed)
            self.give(g, tw, 0, 2)              # two-handed sword
            for k in range(1, len(tw.mon)):     # only our target lives
                self.place_monster(g, tw, k, 0, 0, 0, 0)
            self.place_monster(g, tw, 0, 25, 30, tw.px + 2 * dx,
                               tw.py + 2 * dy)  # a tough zombie
            g.select_press("w", "a")
            tw.apply("w")
            tw.apply("a")
            g.select_press("t", "a")
            tw.apply("t")
            tw.apply("a")
            self.compare_frame(g, tw)
            self.assertEqual(g.screen()[0].rstrip(), "which direction?")
            target = (tw.mon[0][2], tw.mon[0][3])   # it may have stepped
            g.key(key)
            tw.apply(key)
            self.compare_frame(g, tw)
            self.assertEqual(g.cell8("WPN"), 255)     # thrown: not wielded
            self.assertIsNone(tw.pack[0])
            landed = [it for it in tw.items if it is not None and it[0] == 2]
            self.assertTrue(landed)
            self.assertEqual(tuple(landed[0][1:]), target)
            done += 1
            if done == 4:
                return
        self.fail("not enough lanes")

    def test_throw_into_wall_and_cancel(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 18)                 # food ration
        seed0 = g.cell16("SEED")
        g.select_press("t", None)               # x at the letter
        tw.apply("t")
        tw.apply("x")
        self.compare_frame(g, tw)
        g.select_press("t", "a")
        tw.apply("t")
        tw.apply("a")
        g.key("x")                              # x at the direction
        tw.apply("x")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].rstrip(), "never mind")
        self.assertEqual(g.cell16("SEED"), seed0)   # no turn passed
        g.select_press("t", "a")                # throw it at the wall
        tw.apply("t")
        tw.apply("a")
        g.key("h")
        tw.apply("h")
        self.compare_frame(g, tw)
        it = next(i for i in tw.items if i is not None and i[0] == 18)
        self.assertNotIn(tw.map[it[2]][it[1] - 1], (1, 3, 4, 5),
                         "it stops at the wall")
        self.assertEqual(g.screen()[1 + it[2]][1 + it[1]], "%")

    def test_nothing_to_throw(self):
        g, tw = Game(seed=1), Twin(seed=1)
        g.key("t")
        tw.apply("t")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].rstrip(), "you have nothing to throw")

    def test_fuzz_play(self):
        """Random play with every command, frame-compared each key."""
        import copy
        import random
        kinds = {"w": 1, "o": 2, "f": 3, "r": 4, "z": 5, "p": 6, "e": 7}
        for seed in (1, 2, 3, 4, 5, 6):
            rnd = random.Random(seed)
            g, tw = Game(seed=seed), Twin(seed=seed)
            for t in (1, 4, 9, 12, 13, 14, 16, 18):    # a varied pack
                slot = next(k for k in range(8) if tw.pack[k] is None)
                self.give(g, tw, slot, t, 5 if t == 14 else None)
            for step in range(160):
                if tw.dead:
                    break
                if tw.inv:
                    g.inv_release()
                    tw.apply("v")
                elif tw.quitq:
                    g.key("x")
                    tw.apply("x")
                elif tw.tslot is not None:
                    k = rnd.choice("hjklyubnx")
                    g.key(k)
                    tw.apply(k)
                else:
                    k = rnd.choice("hjklyubnhjklyubn sstwofrzpegaiqv")
                    probe = copy.deepcopy(tw)
                    probe.apply(k)
                    if k == "i":
                        g.inv_press()
                        tw.apply("i")
                    elif probe.pending is not None:
                        ok = [chr(97 + i) for i in range(8)
                              if tw.pack[i] is not None and
                              (k == "t" or ITAB[tw.pack[i]][0] == kinds[k])]
                        letter = rnd.choice(ok + [None])
                        g.select_press(k, letter)
                        tw.apply(k)
                        tw.apply(letter or "x")
                    else:
                        g.key(k)
                        tw.apply(k)
                gs, ts = g.screen(), tw.screen()
                self.assertEqual(gs, ts, "seed %d step %d key %r\n%s\n%s"
                                 % (seed, step, k, "\n".join(gs),
                                    "\n".join(ts)))

    def wrong_kind_then_cancel(self, g, cmd, letter):
        """Press cmd, then a letter of the wrong kind (GETITEM must keep
        polling), then 'x' to cancel."""
        g.m.bus.key_down(g.KEY[cmd])
        lo = g._addr("GETITEM")
        hi = g._addr("GIESC") + 3
        pc = g.m.cpu.pc
        t = 0
        while not (lo <= pc < hi) and t < 2000000:
            t += g.m.step()
            pc = g.m.cpu.pc
        assert lo <= pc < hi, "never reached GETITEM"
        g.m.bus.key_up(g.KEY[cmd])
        lo1 = g._addr("GI1")
        pc = g.m.cpu.pc
        t = 0
        while not (lo1 <= pc < hi) and t < 2000000:
            t += g.m.step()
            pc = g.m.cpu.pc
        assert lo1 <= pc < hi, "never reached GI1"
        g.m.bus.key_down(g.KEY[letter])
        g.run_t(50000)                      # polled and ignored
        assert lo <= g.m.cpu.pc < hi, "GETITEM should still be polling"
        g.m.bus.key_up(g.KEY[letter])
        g.m.bus.key_down("X")
        g.run_until_waitkey()
        g.m.bus.key_up("X")
        g.run_until_getk()

    def test_wrong_kind_ignored(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 9)                  # potion in slot a
        self.give(g, tw, 1, 0)                  # mace in slot b (passes gate)
        seed_before = g.cell16("SEED")
        self.wrong_kind_then_cancel(g, "w", "a")  # wield: potion ignored
        tw.apply("w")
        tw.apply("a")                           # ignored: pending stays
        tw.apply("x")                           # cancel
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("WPN"), 255)   # unchanged
        self.assertEqual(g.screen()[0].strip(), "never mind")
        self.assertEqual(g.cell16("SEED"), seed_before)  # no turn



    # ------------------------------------------------------------------
    # Phase 3b: scrolls, wands, rings, food + hunger
    # ------------------------------------------------------------------
    def test_scroll_teleport(self):
        seed = None
        for s in range(1, 40):
            scratch = Twin(seed=s)
            scratch.pack[0] = 12
            scratch.apply("r")
            scratch.apply("a")
            if (not scratch.dead and scratch.depth == 1
                    and scratch.msg == "you feel a wrenching sensation"):
                seed = s
                break
        self.assertIsNotNone(seed)
        g, tw = Game(seed=seed), Twin(seed=seed)
        self.give(g, tw, 0, 12)                 # scroll of teleportation
        old = (tw.px, tw.py)
        g.select_press("r", "a")
        tw.apply("r")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.assertEqual((g.cell8("PX"), g.cell8("PY")), (tw.px, tw.py))
        self.assertNotEqual((tw.px, tw.py), old)   # actually moved
        self.assertEqual(g.screen()[0].strip(),
                         "you feel a wrenching sensation")

    def test_scroll_sleep(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 13)                 # scroll of sleep
        g.select_press("r", "a")
        tw.apply("r")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("SLP"), tw.slp)
        self.assertTrue(2 <= tw.slp <= 4,
                        "SLP after the read turn: 3+RAND(3) - 1")
        self.assertEqual(g.screen()[0].strip(),
                         "the monsters fall asleep")
        # frozen: a rest turn ticks the counter and skips monsters
        before = [list(m) for m in tw.mon]
        g.key("s")
        tw.apply("s")
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("SLP"), tw.slp)
        self.assertEqual([list(m) for m in tw.mon], before)

    def test_wand_zap(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 14, charges=9)      # wand of drain life
        g.select_press("z", "a")
        tw.apply("z")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.mon_bytes(g, tw)
        self.assertEqual(g.m.bus.read(g.sym["waux"]), tw.waux[0])
        self.assertTrue(tw.msg.startswith("your wand hits the ")
                        or tw.msg.startswith("you destroyed the "))

    def test_wand_empty_removed(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 14, charges=1)      # one charge
        g.select_press("z", "a")
        tw.apply("z")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.assertEqual(g.m.bus.read(g.sym["invt"]), 255)   # wand gone
        self.assertEqual(g.m.bus.read(g.sym["waux"]), 255)
        self.assertEqual(tw.pack[0], None)

    def test_wand_fizzle(self):
        g, tw = Game(seed=1), Twin(seed=1)
        for m in tw.mon:
            m[1] = 0                            # no living monsters
        n = g.cell8("MNUM")
        for i in range(n):
            g.m.bus.write(g.sym["monst"] + 4 * i + 1, 0)
        self.give(g, tw, 0, 15, charges=9)      # wand of fire bolts
        g.select_press("z", "a")
        tw.apply("z")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].strip(), "your wand fizzles")
        # fizzle spends no charge
        self.assertEqual(g.m.bus.read(g.sym["waux"]), 9)

    def test_ring_put_on(self):
        g, tw = Game(seed=1), Twin(seed=1)
        self.give(g, tw, 0, 16)                 # ring of protection
        g.select_press("p", "a")
        tw.apply("p")
        tw.apply("a")
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("RING"), 16)
        # 33 chars: cut by the Ace 32-column law
        self.assertEqual(g.screen()[0].strip(),
                         "you put on the ring of protectio")

    def test_eat(self):
        g, tw = Game(seed=1), Twin(seed=1)
        g.poke8("HUNG", 10)                     # nearly starving
        tw.hung = 10
        self.give(g, tw, 0, 18)                 # food ration
        g.select_press("e", "a")
        tw.apply("e")
        tw.apply("a")
        self.compare_frame(g, tw)
        # HUNG+150 then the turn ticks one: 10+150-1 = 159
        self.assertEqual(g.cell8("HUNG"), 159)
        self.assertEqual(g.screen()[0].strip(), "that tasted delicious")

    def test_starve_faint_and_death(self):
        g, tw = Game(seed=1), Twin(seed=1)
        g.poke8("HUNG", 0)
        tw.hung = 0
        g.key("s")
        tw.apply("s")
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("HP"), 11)
        self.assertEqual(g.screen()[0].strip(), "you faint from hunger")
        g.poke8("HP", 1)
        tw.hp = 1
        g.poke8("HUNG", 0)
        tw.hung = 0
        # the killing press: DDEATH renders and exits to the ROM park
        g.m.bus.key_down("S")
        g.run_until_waitkey()
        g.m.bus.key_up("S")
        g.run_t(300000)
        tw.apply("s")
        self.assertEqual(g.screen()[0].rstrip(), "you died score: 0")
        self.assertEqual(g.cell8("DFLG"), 1)
        self.assertTrue(g.at_end())

    def test_no_scroll_wand_ring_food(self):
        g, tw = Game(seed=1), Twin(seed=1)
        seed_before = g.cell16("SEED")
        for key, msg in (("r", "you have no scroll"),
                         ("z", "you have no wand"),
                         ("p", "you have no ring"),
                         ("e", "you have no food")):
            g.key(key)
            tw.apply(key)
            self.compare_frame(g, tw)
            self.assertEqual(g.screen()[0].strip(), msg)
        self.assertEqual(g.cell16("SEED"), seed_before)    # no turns


    # -- phase 4: stairs, descend/ascend, amulet, win -----------------

    def test_descend(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=30)
            if path and 0 < len(path) <= 22:
                scratch = Twin(seed=seed)
                for ch in path:
                    scratch.apply(ch)
                if not scratch.dead and \
                        scratch.map[scratch.py][scratch.px] == 5:
                    found = (seed, path)
                    break
        self.assertIsNotNone(found, "no short stairs walk in seeds 1..39")
        seed, path = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        g.key("g")
        tw.apply("g")
        self.assertEqual(g.cell8("DEPTH"), 2)
        self.assertEqual(tw.depth, 2)
        self.assertEqual(g.screen()[0].rstrip(), "welcome to level 2")
        self.compare_frame(g, tw)
        d, t = self.item_bytes(g, tw)
        self.assertEqual(d, t)
        self.mon_bytes(g, tw)

    def test_descend_not_on_stairs(self):
        for seed in range(1, 20):
            tw = Twin(seed=seed)
            if tw.map[tw.py][tw.px] != 5:
                break
        g, tw = Game(seed=seed), Twin(seed=seed)
        seed0 = g.cell16("SEED")
        g.key("g")
        tw.apply("g")
        self.assertEqual(g.screen()[0].rstrip(),
                         "you see no stairs here")
        self.assertEqual(g.cell16("SEED"), seed0)   # no turn, no RNG
        self.assertEqual(g.cell8("DEPTH"), 1)
        self.compare_frame(g, tw)

    def test_ascend_deeper(self):
        found = None
        for seed in range(1, 60):
            scratch = Twin(seed=seed)
            p1 = plan_stairs(scratch, limit=30)
            if not (p1 and 0 < len(p1) <= 18):
                continue
            for ch in p1:
                scratch.apply(ch)
            if scratch.dead or \
                    scratch.map[scratch.py][scratch.px] != 5:
                continue
            scratch.apply("g")
            p2 = plan_stairs(scratch, limit=30)
            if p2 and 0 < len(p2) <= 18:
                for ch in p2:
                    scratch.apply(ch)
                if not scratch.dead and \
                        scratch.map[scratch.py][scratch.px] == 5:
                    found = (seed, p1, p2)
                    break
        self.assertIsNotNone(found, "no two-level walk found")
        seed, p1, p2 = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in p1:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        g.key("g")
        tw.apply("g")
        self.compare_frame(g, tw)
        for ch in p2:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        g.key("a")
        tw.apply("a")
        self.assertEqual(g.cell8("DEPTH"), 1)
        self.assertEqual(tw.depth, 1)
        self.assertEqual(g.screen()[0].rstrip(), "welcome to level 1")
        self.compare_frame(g, tw)

    def test_ascend_no_amulet(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=30)
            if path and 0 < len(path) <= 18:
                scratch = Twin(seed=seed)
                for ch in path:
                    scratch.apply(ch)
                if not scratch.dead and \
                        scratch.map[scratch.py][scratch.px] == 5:
                    found = (seed, path)
                    break
        self.assertIsNotNone(found)
        seed, path = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        seed0 = g.cell16("SEED")
        g.key("a")
        tw.apply("a")
        self.assertEqual(g.screen()[0].rstrip(),
                         "there is nothing up there")
        self.assertEqual(g.cell16("SEED"), seed0)   # no turn
        self.assertEqual(g.cell8("DEPTH"), 1)
        self.compare_frame(g, tw)

    def test_win(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=30)
            if path and 0 < len(path) <= 20:
                scratch = Twin(seed=seed)
                scratch.pack[0] = 19
                for ch in path:
                    scratch.apply(ch)
                if not scratch.dead and \
                        scratch.map[scratch.py][scratch.px] == 5:
                    found = (seed, path)
                    break
        self.assertIsNotNone(found)
        seed, path = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        self.give(g, tw, 0, 19)               # the amulet of yendor
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        # the winning press: DDEATH renders the win frame + score, then
        # the game exits to the ROM park stub (DFLG = 2)
        g.m.bus.key_down(g.KEY["a"])
        g.run_until_waitkey()
        g.m.bus.key_up(g.KEY["a"])
        g.run_t(300000)
        tw.apply("a")
        self.assertEqual(g.cell8("DFLG"), 2)
        self.assertEqual(g.frame(), tw.frame())
        self.assertEqual(g.screen()[0].rstrip(),
                         ("you escaped with the amulet of yendor"
                          " score: %d" % tw.gold)[:32].rstrip())
        self.assertTrue(g.at_end())

    def test_amulet_depth_26(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=30)
            if path and 0 < len(path) <= 18:
                scratch = Twin(seed=seed)
                for ch in path:
                    scratch.apply(ch)
                if not scratch.dead and \
                        scratch.map[scratch.py][scratch.px] == 5:
                    found = (seed, path)
                    break
        self.assertIsNotNone(found)
        seed, path = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        # poke both worlds to depth 25, then descend into level 26
        g.poke8("DEPTH", 25)
        tw.depth = 25
        g.key("g")
        tw.apply("g")
        self.assertEqual(g.cell8("DEPTH"), 26)
        self.assertEqual(tw.depth, 26)
        d, t = self.item_bytes(g, tw)
        self.assertEqual(d, t)
        self.assertEqual(d[0], 19)             # amulet in ITMT slot 0
        # no stairs on level 26 (the amulet is the way out)
        self.assertFalse(any(c == 5 for row in tw.map for c in row))
        self.compare_frame(g, tw)              # amulet glyph '"' visible

    # -- phase 5: traps, regen, hunger warnings, status exp ------------

    def trap_bytes(self, g, tw):
        a = g.sym["trapt"]
        data = [g.m.bus.read(a + i) for i in range(32)]
        twin = []
        for tr in tw.traps:
            twin.extend(tr if tr is not None else [255] * 4)
        return data, twin

    def test_trap_spawn_vs_twin(self):
        for seed in (1, 2, 3, 4, 5):
            g, tw = Game(seed=seed), Twin(seed=seed)
            data, twin = self.trap_bytes(g, tw)
            self.assertEqual(data, twin, "seed %d: %r vs %r"
                             % (seed, data, twin))

    def plan_trap(self, tw, kind=None, limit=60):
        """BFS from the player to the nearest trap (optionally by type)."""
        cands = [(tr[0], tr[1]) for tr in tw.traps
                 if tr is not None and (kind is None or tr[2] == kind)]
        if not cands:
            return None
        target = set(cands)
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
                        tw.map[ny][nx] not in (0, 2) and \
                        (nx, ny) not in seen:
                    seen.add((nx, ny))
                    q.append(((nx, ny), path + [key]))
        return None

    def test_dart_trap(self):
        found = None
        for seed in range(1, 40):
            scratch = Twin(seed=seed)
            path = self.plan_trap(scratch, kind=1)
            if not (path and 1 <= len(path) <= 20):
                continue
            hp0 = scratch.hp
            for ch in path:
                scratch.apply(ch)
            if (not scratch.dead and scratch.depth == 1
                    and scratch.msg == "a dart hits you"
                    and scratch.hp < hp0):
                found = (seed, path, hp0)
                break
        self.assertIsNotNone(found, "no clean dart walk in seeds 1..39")
        seed, path, hp0 = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].strip(), "a dart hits you")
        self.assertLess(tw.hp, hp0)
        # discovered: step off the trap (player glyph wins while on it),
        # then the '^' glyph marks the cell
        inv = {"h": "l", "l": "h", "k": "j", "j": "k", "y": "n",
               "u": "b", "b": "u", "n": "y"}
        tx, ty = tw.px, tw.py
        back = inv[path[-1]]
        g.key(back)
        tw.apply(back)
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[1 + ty][1 + tx], "^")
        data, twin = self.trap_bytes(g, tw)
        self.assertEqual(data, twin)

    def test_trap_door(self):
        found = None
        for seed in range(1, 40):
            scratch = Twin(seed=seed)
            path = self.plan_trap(scratch, kind=2)
            if not (path and 1 <= len(path) <= 20):
                continue
            for ch in path:
                scratch.apply(ch)
            if (not scratch.dead and scratch.depth == 2
                    and scratch.msg == "you fell through a trap door"):
                found = (seed, path)
                break
        self.assertIsNotNone(found, "no clean trap-door walk")
        seed, path = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        self.assertEqual(g.cell8("DEPTH"), 2)
        self.assertEqual(g.screen()[0].strip(),
                         "you fell through a trap door")
        # the new level has fresh traps
        data, twin = self.trap_bytes(g, tw)
        self.assertEqual(data, twin)

    def test_regen(self):
        found = None
        for seed in range(1, 30):
            scratch = Twin(seed=seed)
            scratch.hp = 6
            for _ in range(8):        # 8 rest turns: no damage taken?
                scratch.apply("s")
                if scratch.hp < 6:
                    break
            if not scratch.dead and scratch.hp >= 8:
                found = seed
                break
        self.assertIsNotNone(found, "no safe rest seed")
        g, tw = Game(seed=found), Twin(seed=found)
        g.poke8("HP", 6)
        tw.hp = 6
        for _ in range(8):
            g.key("s")
            tw.apply("s")
        self.compare_frame(g, tw)
        self.assertEqual(g.cell8("HP"), 8)     # +1 at turns 4 and 8
        self.assertEqual(tw.turn, 8)

    def test_hunger_warnings(self):
        g, tw = Game(seed=1), Twin(seed=1)
        g.poke8("HUNG", 101)
        tw.hung = 101
        g.key("s")
        tw.apply("s")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].strip(),
                         "you are starting to feel hungry")
        g.poke8("HUNG", 51)
        tw.hung = 51
        g.key("s")
        tw.apply("s")
        self.compare_frame(g, tw)
        self.assertEqual(g.screen()[0].strip(),
                         "you feel weak with hunger")

    def test_status_exp(self):
        g, tw = Game(seed=1), Twin(seed=1)
        g.poke16("EXPL", 1234)
        tw.expl = 1234
        g.key("s")                       # any turn redraws the status
        tw.apply("s")
        self.compare_frame(g, tw)
        self.assertIn("E:1234", g.screen()[23])

    def test_level_persistence(self):
        found = None
        for seed in range(1, 40):
            tw = Twin(seed=seed)
            path = plan_stairs(tw, limit=30)
            if path and 0 < len(path) <= 18:
                scratch = Twin(seed=seed)
                for ch in path:
                    scratch.apply(ch)
                if not scratch.dead and \
                        scratch.map[scratch.py][scratch.px] == 5:
                    found = (seed, path)
                    break
        self.assertIsNotNone(found)
        seed, path = found
        g, tw = Game(seed=seed), Twin(seed=seed)
        for ch in path:
            g.key(ch)
            tw.apply(ch)
            self.compare_frame(g, tw)
        # gear and gold survive the level change
        self.give(g, tw, 0, 1)                # mace
        self.give(g, tw, 1, 2)                # leather armour
        g.poke8("WPN", 1)                # mace type (WPN holds types)
        tw.wpn = 1
        g.poke8("ARMR", 2)                # leather armour type
        tw.armr = 2
        pack0 = self.pack_bytes(g)
        gold0 = g.cell16("GOLDL")
        g.key("g")
        tw.apply("g")
        self.assertEqual(g.cell8("WPN"), 1)
        self.assertEqual(g.cell8("ARMR"), 2)
        self.assertEqual(self.pack_bytes(g), pack0)
        self.assertEqual(g.cell16("GOLDL"), gold0)
        self.compare_frame(g, tw)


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
