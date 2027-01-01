#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Generate farhaul/models.asm: ship models and the multiply table for the
Farhaul engine spike on the Jupiter Ace.

The hull designs and the convex-hull face builder are Farhaul's own, from
the Commodore 900 version (Commodore_900_software/own/farhaul900/tools/
mkships.py, house software by the same author).  Only the output format
is new: Z80 DB records sized for 7-bit fixed-point maths.

Model record:
    DB nverts, nedges, nfaces, sl, rad
                                  sl: world = model << sl (3, or 5 for
                                  the station hub); rad: radius / 16
    nverts x DB x, y, z           model units, each in -63..63
    nfaces x DB nx, ny, nz        outward normal, length ~63
             DW d                 n.p for the face's points (max)
    nedges x DB v1, v2, f1, f2    drawn when face f1 or f2 is visible
    nverts x DB m                 the mirror vertex (-x, y, z), 255 if none

Also generated: RTAB (reciprocals for projection), XSHTAB (the
transform's shift tails, patched for sl), and
the matrix-multiply routines XFORM and FDOT, whose multipliers are patched
in at run time (the square tables they read are built by START).

The glyph pools (the ring of codes and the kept letters) go to
spikepool.asm and gamepool.asm.

Usage: python3 farhaul/mkmodels.py [--out farhaul/models.asm]
"""
import argparse
import itertools
import math
import os


def sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def hull(pts):
    n = len(pts)
    faces, seen = [], set()
    for i, j, k in itertools.combinations(range(n), 3):
        nrm = cross(sub(pts[j], pts[i]), sub(pts[k], pts[i]))
        if nrm == (0, 0, 0):
            continue
        d = dot(nrm, pts[i])
        side = [dot(nrm, p) - d for p in pts]
        if all(s <= 0 for s in side):
            pass
        elif all(s >= 0 for s in side):
            nrm = (-nrm[0], -nrm[1], -nrm[2])
            side = [-s for s in side]
        else:
            continue
        on = tuple(sorted(m for m in range(n) if side[m] == 0))
        if on in seen:
            continue
        seen.add(on)
        c = [sum(pts[m][a] for m in on) / len(on) for a in range(3)]
        u = sub(pts[on[0]], c)
        w = cross(nrm, u)
        ring = sorted(on, key=lambda m: math.atan2(dot(sub(pts[m], c), w),
                                                    dot(sub(pts[m], c), u)))
        faces.append((nrm, ring))
    return faces


def model(name, pts, decals=(), sl=3):
    faces = hull(pts)
    edges = {}
    for fi, (nrm, ring) in enumerate(faces):
        for a, b in zip(ring, ring[1:] + ring[:1]):
            edges.setdefault((min(a, b), max(a, b)), []).append(fi)
    used = sorted(set(v for e in edges for v in e))
    allpts = [pts[v] for v in used]
    remap = {v: i for i, v in enumerate(used)}
    elist = [(remap[a], remap[b], fs[0], fs[1]) for (a, b), fs in edges.items()]
    for p, q in decals:
        fi = None
        for i, (nrm, ring) in enumerate(faces):
            d = dot(nrm, pts[ring[0]])
            if dot(nrm, p) == d and dot(nrm, q) == d:
                fi = i
        assert fi is not None, (name, p, q)
        for x in (p, q):
            if x not in allpts:
                allpts.append(x)
        elist.append((allpts.index(p), allpts.index(q), fi, fi))
    assert len(allpts) <= 32 and len(faces) <= 16, name
    assert all(-63 <= c <= 63 for p in allpts for c in p), name
    # radius in 16s of world units (world = model << sl)
    rad = int(math.ceil(max(math.sqrt(dot(p, p)) for p in allpts)
                        * (1 << sl) / 16))
    assert rad < 256, name
    out = ["; %s: %d vertices, %d faces, %d edges"
           % (name, len(allpts), len(faces), len(elist)),
           "M_%s:" % name.upper(),
           "        DB %d,%d,%d,%d,%d" % (len(allpts), len(elist), len(faces),
                                        sl, rad)]
    for p in allpts:
        out.append("        DB %d,%d,%d" % p)
    for nrm, ring in faces:
        L = math.sqrt(dot(nrm, nrm))
        nn = [max(-63, min(63, int(round(c * 63 / L)))) for c in nrm]
        d = max(dot(nn, pts[m]) for m in ring)
        out.append("        DB %d,%d,%d" % tuple(nn))
        out.append("        DW %d" % d)
    for e in elist:
        out.append("        DB %d,%d,%d,%d" % e)
    # mirror partner of each vertex: (-x, y, z), 255 for none
    mir = []
    for p in allpts:
        q = (-p[0], p[1], p[2])
        mir.append(allpts.index(q) if p[0] != 0 and q in allpts else 255)
    out.append("        DB " + ",".join(str(m) for m in mir))
    return "\n".join(out) + "\n"


# Farhaul's hulls (from the Commodore 900 version)
SHIPS = [
    ("kestrel", [
        (0, 0, 40), (0, 9, -8),
        (-26, 0, -24), (26, 0, -24), (-12, 7, -24), (12, 7, -24),
        (-12, -6, -24), (12, -6, -24), (-32, -2, -14), (32, -2, -14)],
     [((-8, 2, -24), (-4, 2, -24)), ((4, 2, -24), (8, 2, -24)),
      ((-8, -2, -24), (-4, -2, -24)), ((4, -2, -24), (8, -2, -24))]),
    ("mule", [
        (-10, -8, 44), (10, -8, 44), (-10, 8, 44), (10, 8, 44),
        (-16, -12, -40), (16, -12, -40), (-16, 12, -40), (16, 12, -40),
        (0, 16, 10)],
     [((-8, -6, -40), (8, -6, -40)), ((-8, 6, -40), (8, 6, -40))]),
    ("wasp", [
        (0, 0, 24), (-20, 0, -12), (20, 0, -12), (0, 7, -12), (0, -6, -12),
        (-9, 9, -14), (9, 9, -14)], []),
    ("lancer", [
        (0, 0, 38), (-22, -4, -20), (22, -4, -20), (0, 11, -20),
        (0, -9, -20), (-8, 0, -24), (8, 0, -24)], []),
    ("corsair", [
        (-38, 0, 0), (38, 0, 0), (0, 0, 34), (-16, 8, -26), (16, 8, -26),
        (-16, -8, -26), (16, -8, -26), (0, 13, -8)],
     [((-6, 0, -26), (6, 0, -26))]),
    ("canister", [
        (-5, -5, 7), (5, -5, 7), (-5, 5, 7), (5, 5, 7),
        (-5, -5, -7), (5, -5, -7), (-5, 5, -7), (5, 5, -7)], []),
    ("dart", [
        (0, 0, 14), (-2, -2, -10), (2, -2, -10), (-2, 2, -10), (2, 2, -10),
        (-6, 0, -12), (6, 0, -12)], []),
]

# The Hub, Farhaul's hexagonal drum station, at a quarter of Farhaul's
# model size and four times the scale (sl = 5), so it is the same size
# beside the ships.  The slot is on the front (+z) face.
HUB = [(int(round(60 * math.cos(a * math.pi / 3))),
        int(round(60 * math.sin(a * math.pi / 3))), z)
       for z in (20, -20) for a in range(6)]
HUB_SLOT = [((-11, -4, 20), (11, -4, 20)), ((11, -4, 20), (11, 4, 20)),
            ((11, 4, 20), (-11, 4, 20)), ((-11, 4, 20), (-11, -4, 20))]


# Codes kept for text while flying: space, digits and the characters of
# the text shown then.  Every other code is a glyph for the ships.  The
# engine test shows only its status lines; the game shows the dashboard
# and the flight messages (tests/test_farhaul_tape.py checks them).
KEEP_SPIKE = "CFGLNOPRSTY"
KEEP_GAME = "ABCDEFGHILMNOPRSTUVY.*+"


def pool(keep_text):
    keep = {32} | set(range(48, 58)) | {ord(c) for c in keep_text}
    return [c for c in range(128) if c not in keep]


def pool_asm(keep_text):
    p = pool(keep_text)
    out = ["; Generated by farhaul/mkmodels.py - do not edit.",
           "; glyph pool: every code but space, digits and " + keep_text,
           "POOLSZ  EQU %d" % len(p), "POOL:"]
    for k in range(0, len(p), 16):
        out.append("        DB " + ",".join(str(x) for x in p[k:k + 16]))
    out.append("POOLEND:")
    return "\n".join(out) + "\n"


def tables():
    out = ["; reciprocals for projection: RTAB[k] = 32767 / (128 + k)",
           "RTAB:"]
    rt = [32767 // (128 + k) for k in range(128)]
    for k in range(0, 128, 16):
        out.append("        DB " + ",".join(str(x) for x in rt[k:k + 16]))
    return "\n".join(out) + "\n"


def term(n, load, label):
    """acc HL += M*v, M patched in at label+'A'+1 and label+'S'+1.
    D holds the SQL page on entry and exit (pages SQL, SQH, NSQL, NSQH)."""
    return [
        "        %s" % load,
        "        OR A",
        "        JR Z,%sZ" % label,
        "%sA:   ADD A,0" % label,
        "        LD E,A",
        "        LD A,(DE)",
        "        ADD A,L",
        "        LD L,A",
        "        INC D",
        "        LD A,(DE)",
        "        ADC A,H",
        "        LD H,A",
        "        INC D",
        "        %s" % load,
        "%sS:   SUB 0" % label,
        "        LD E,A",
        "        LD A,(DE)",
        "        ADD A,L",
        "        LD L,A",
        "        INC D",
        "        LD A,(DE)",
        "        ADC A,H",
        "        LD H,A",
        "        LD D,SQL/256",
        "%sZ:" % label,
    ]


def xform():
    """XFORM2: C = vx, B = vy, (VZB) = vz -> CXW, CYW, CZW (camera frame,
    world units) for the object at IX, and the mirror vertex (-vx, vy, vz)
    into CXW2, CYW2, CZW2, sharing the products (Farhaul's hulls are
    symmetric).  The nine matrix entries are patched in by MKMAT, also
    generated here."""
    loads = ["LD A,C", "LD A,B", "LD A,(VZB)"]
    rows = (("CXW", "CXW2", "O_PX"), ("CYW", "CYW2", "O_PY"),
            ("CZW", "CZW2", "O_PZ"))
    ntail = [0]

    def tail():
        # >> (6 - sl): SETSL makes the first two shifts NOPs for sl = 5
        lab = "XT%d" % ntail[0]
        ntail[0] += 1
        return ["%s:" % lab] + ["        SRA H", "        RR L"] * 3

    def addp(off):
        return ["        LD A,L",
                "        ADD A,(IX+%s)" % off,
                "        LD L,A",
                "        LD A,H",
                "        ADC A,(IX+%s+1)" % off,
                "        LD H,A"]
    out = []
    out.append("XFORM2: LD D,SQL/256")
    p2 = {}
    for r, (dst, dst2, off) in enumerate(rows):
        out.append("        LD HL,0")
        for c in (1, 2):
            lab = "XU%d%d" % (r, c)
            out += term(0, loads[c], lab)
            p2[(r, c)] = (lab + "A+1", lab + "S+1")
        out.append("        LD (XSUM),HL")
        out.append("        LD HL,0")
        lab = "XU%d0" % r
        out += term(0, loads[0], lab)
        p2[(r, 0)] = (lab + "A+1", lab + "S+1")
        out += ["        LD DE,(XSUM)",
                "        PUSH HL",
                "        ADD HL,DE"] + tail() + addp(off) + [
                "        LD (%s),HL" % dst,
                "        POP DE",
                "        LD HL,(XSUM)",
                "        OR A",
                "        SBC HL,DE"] + tail() + addp(off) + [
                "        LD (%s),HL" % dst2,
                "        LD D,SQL/256"]
    out.append("        RET")
    out.append("XSHTAB: DW " + ",".join("XT%d" % i for i in range(ntail[0])))
    # MKMAT: round each of the nine 1.14 axis components to 1.0 = 64
    # (-64..63), patch it into XFORM2 and keep the transpose in MAT7T
    # (rows: side, roof, nose) for CAMOBJ
    out.append("MKMAT:")
    for r in range(3):
        for c, vec in enumerate(("O_S", "O_R", "O_N")):
            out += ["        LD L,(IX+%s+%d)" % (vec, 2 * r),
                    "        LD H,(IX+%s+%d)" % (vec, 2 * r + 1),
                    "        CALL CVT7",
                    "        LD (%s),A" % p2[(r, c)][0],
                    "        LD (%s),A" % p2[(r, c)][1],
                    "        LD (MAT7T+%d),A" % (3 * c + r)]
    out.append("        RET")
    # FDOT: C, B, (VZB) = face normal -> HL = n . C7 (C7 patched by CAMOBJ)
    out.append("FDOT:   LD D,SQL/256")
    out.append("        LD HL,0")
    fp = []
    for c in range(3):
        lab = "FT%d" % c
        out += term(c, loads[c], lab)
        fp += [lab + "A+1", lab + "S+1"]
    out.append("        RET")
    out.append("FPATCH: DW " + ",".join(fp))
    return "\n".join(out) + "\n"


def synton_font():
    """SYNTON's character set, codes $20-$7F, from src/font.asm: put back
    on exit when the ROM is not the stock one (whose font the spike
    unpacks from the ROM itself)."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    rows = []
    with open(os.path.join(root, "src", "font.asm")) as fh:
        for line in fh:
            line = line.split(";")[0].strip()
            if line.upper().startswith("DEFB"):
                rows.append(line[4:].strip())
    assert len(rows) >= 128
    out = ["; SYNTON's font, codes $20-$7F (src/font.asm)", "SFONT:"]
    out += ["        DB " + r for r in rows[32:128]]
    return "\n".join(out) + "\n"


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(here, "models.asm"))
    args = ap.parse_args()
    src = ["; Generated by farhaul/mkmodels.py - do not edit.", ""]
    src.append(tables())
    src.append(xform())
    src.append(synton_font())
    for name, pts, dec in SHIPS:
        src.append(model(name, pts, dec))
    src.append(model("hub", HUB, HUB_SLOT, sl=5))
    with open(args.out, "w") as fh:
        fh.write("\n".join(src))
    print(args.out)
    outdir = os.path.dirname(os.path.abspath(args.out))
    for fn, keep in (("spikepool.asm", KEEP_SPIKE), ("gamepool.asm", KEEP_GAME)):
        path = os.path.join(outdir, fn)
        with open(path, "w") as fh:
            fh.write(pool_asm(keep))
        print(path)


if __name__ == "__main__":
    main()
