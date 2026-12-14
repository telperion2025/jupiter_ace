#!/usr/bin/env python3
"""Generate farhaul/models.asm: ship models and the multiply table for the
Farhaul engine spike on the Jupiter Ace.

The hull designs and the convex-hull face builder are Farhaul's own, from
the Commodore 900 version (Commodore_900_software/own/farhaul900/tools/
mkships.py, house software by the same author).  Only the output format
is new: Z80 DB records sized for 7-bit fixed-point maths.

Model record:
    DB nverts, nedges, nfaces
    nverts x DB x, y, z           model units, each in -63..63
    nfaces x DB nx, ny, nz        outward normal, length ~63
             DW d                 n.p for the face's points (max)
    nedges x DB v1, v2, f1, f2    drawn when face f1 or f2 is visible

Multiply table: SQL/SQH, two 256-byte pages, entry i (a signed byte) =
floor(i*i/4).  a*b = sq(a+b) - sq(a-b) for a, b in -64..63.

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


def model(name, pts, decals=()):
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
    out = ["; %s: %d vertices, %d faces, %d edges"
           % (name, len(allpts), len(faces), len(elist)),
           "M_%s:" % name.upper(),
           "        DB %d,%d,%d" % (len(allpts), len(elist), len(faces))]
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
]


def sqtab():
    lo, hi = [], []
    for i in range(256):
        s = i - 256 if i >= 128 else i
        v = (s * s) // 4
        lo.append(v & 255)
        hi.append(v >> 8)
    out = ["        ALIGN 256", "SQL:"]
    for k in range(0, 256, 16):
        out.append("        DB " + ",".join(str(x) for x in lo[k:k + 16]))
    out.append("SQH:")
    for k in range(0, 256, 16):
        out.append("        DB " + ",".join(str(x) for x in hi[k:k + 16]))
    return "\n".join(out) + "\n"


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(here, "models.asm"))
    args = ap.parse_args()
    src = ["; Generated by farhaul/mkmodels.py - do not edit.", ""]
    src.append(sqtab())
    for name, pts, dec in SHIPS:
        src.append(model(name, pts, dec))
    with open(args.out, "w") as fh:
        fh.write("\n".join(src))
    print(args.out)


if __name__ == "__main__":
    main()
