#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Audit the downloaded Jupiter Ace corpus against SYNTON.

For every dictionary file in every .tap: LOAD it on the synthetic ROM,
walk the dictionary, and flag

  * load failures,
  * header code values that are not ours,
  * thread cells that are still stock code-field addresses (unrelocated),
  * thread cells in the stock ROM range that are not in the relocation
    table (unknown stock words).

Results are JSON lines plus a summary.  Run with a worker pool.
"""
import argparse
import json
import multiprocessing as mp
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "probes", "synthetic-rom"))
sys.path.insert(0, os.path.join(REPO, "probes", "gorillas"))

from ace import tape                              # noqa: E402
import m6_audit as A                              # noqa: E402

ROM_PATH = os.environ.get("CORPUS_ROM",
                          os.path.join(REPO, "build", "synthetic.rom"))
FIXUPS = os.environ.get("CORPUS_FIXUPS",
                        os.path.join(REPO, "src", "fixups.asm"))
MAP = os.environ.get("CORPUS_MAP",
                     os.path.join(REPO, "build", "synthetic.map"))

G = {}


def init():
    rom = open(ROM_PATH, "rb").read()
    sym = {}
    for line in open(MAP):
        p = line.split()
        if len(p) == 2:
            sym[p[1]] = int(p[0], 16)
    stock_keys = set()
    section = None
    for line in open(FIXUPS):
        line = line.split(";", 1)[0].strip()
        if line.startswith("FIX_TAB:"):
            section = "fix"
            continue
        if line.startswith("CODE_TAB:"):
            section = "code"
            continue
        if section == "fix" and line.upper().startswith("DEFW $"):
            a = int(line.split()[1].rstrip(",")[1:], 16)
            if a != 0xFFFF:
                stock_keys.add(a)
    code_ok = {sym[n] for n in
               ("DOCOLON", "P_DOBODY", "P_DOCONST", "P_VOC",
                "C_2LITERAL") if n in sym}
    ours = {sym[n] + 1 for n in sym if n.startswith("W_")}
    ours |= {v for n, v in sym.items() if n.startswith("H_")}
    operand = {sym[n] for n in
               ("H_LIT", "H_BRANCH", "H_SBRANCH", "H_QBRANCH",
                "H_SQBRANCH", "H_SLOOP", "H_PLOOP") if n in sym}
    G.update(rom=rom, sym=sym, stock_keys=stock_keys, code_ok=code_ok,
             ours=ours,
             operand=operand,
             flit=sym.get("H_FLIT16"),
             string_cf=sym["H_STRING"],
             byte_cf=sym["H_BLIT"],
             exit_cf=sym.get("W_EXIT", sym["H_EXIT"] - 1) + 1)


def audit_one(task):
    path, name, sha = task
    try:
        state = A.audit_tap(G["rom"], path, name, None)
    except Exception as exc:
        return {"path": path, "name": name, "sha": sha, "ok": False,
                "error": "exception: " + str(exc)[:80]}
    if not state.get("ok"):
        return {"path": path, "name": name, "sha": sha, "ok": False,
                "error": state.get("error", "load failed")}
    words = state["words"]
    mem = state["mem"]
    stk = state["stk"]
    problems = []
    ram_cfa = {L + 1 for _n, L, _c in words}
    for wname, L, code in words:
        if code < 0x2000 and code not in G["code_ok"]:
            problems.append(("header", wname, code, 0))
        if code != G["sym"]["DOCOLON"]:
            continue
        idx = words.index((wname, L, code))
        if idx == 0:
            nxt = stk
        else:
            pl = words[idx - 1][1]
            nxt = pl - 4 - (mem(pl) & 0x3F)
        for addr, w, kind in A.parse_thread(
                mem, L + 3, nxt, None, G["operand"], G["string_cf"],
                G["exit_cf"], G["byte_cf"], G["flit"]):
            if kind != "cell":
                continue
            if w in G["ours"] or w in ram_cfa:
                continue
            if w < 0x2000:
                where = "unrelocated" if w in G["stock_keys"] else "unknown"
                problems.append((where, wname, w, addr))
    return {"path": path, "name": name, "sha": sha, "ok": True,
            "words": len(words), "problems": problems}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("catalog", nargs="?",
                    default="jupiter_ace-corpus/catalog.json")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--rom", default="")
    ap.add_argument("--map", default="")
    ap.add_argument("--fixups", default="")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    global ROM_PATH, MAP, FIXUPS
    if args.rom:
        ROM_PATH = args.rom
        os.environ["CORPUS_ROM"] = args.rom
    if args.map:
        MAP = args.map
        os.environ["CORPUS_MAP"] = args.map
    if args.fixups:
        FIXUPS = args.fixups
        os.environ["CORPUS_FIXUPS"] = args.fixups
    cat = json.load(open(args.catalog))
    base = os.path.dirname(os.path.abspath(args.catalog))
    taps = {}
    for c in cat:
        if c["file"].lower().endswith(".tap"):
            taps.setdefault(c["sha256"], c)
    tasks = []
    for sha, c in taps.items():
        raw_path = c["path"]
        if not os.path.isabs(raw_path):
            raw_path = os.path.join(base, raw_path)
        raw = open(raw_path, "rb").read()
        try:
            blocks = list(tape.tap_blocks(raw))
        except Exception:
            continue
        for mk, payload in blocks:
            if mk != 0 or not payload or payload[0] != 0:
                continue
            name = payload[1:11].decode("ascii", "replace").strip()
            if name:
                path = c["path"]
                if not os.path.isabs(path):
                    path = os.path.join(base, path)
                tasks.append((path, name, sha))
    if args.only:
        names = {x.strip().upper() for x in args.only.split(",") if x.strip()}
        tasks = [t for t in tasks if t[1].upper() in names]
    print(f"tapes={len(taps)} dictionaries={len(tasks)}", flush=True)
    workers = args.workers
    results = []
    with mp.Pool(workers, initializer=init) as pool:
        for i, r in enumerate(pool.imap_unordered(audit_one, tasks), 1):
            results.append(r)
            if i % 25 == 0:
                fails = sum(1 for x in results if not x["ok"])
                print(f"{i}/{len(tasks)} loads, {fails} failures",
                      flush=True)
    out_path = os.path.join(os.path.dirname(args.catalog), "audit_results.json")
    with open(out_path, "w") as fh:
        json.dump(results, fh)
    fails = [r for r in results if not r["ok"]]
    unknown = {}
    unrel = {}
    headers = {}
    for r in results:
        if not r["ok"]:
            continue
        for kind, wname, w, addr in r["problems"]:
            d = {"unrelocated": unrel, "unknown": unknown,
                 "header": headers}[kind]
            key = (w, wname)
            d[key] = d.get(key, 0) + 1
    print(f"\nloads {len(results)-len(fails)} ok, {len(fails)} failed")
    print(f"unknown stock cells: {sum(unknown.values())} in "
          f"{len({k[0] for k in unknown})} addresses")
    for (w, wn), n in sorted(unknown.items(), key=lambda x: -x[1])[:30]:
        print(f"  ${w:04X} {wn}: {n}")
    print(f"unrelocated cells: {sum(unrel.values())} in "
          f"{len({k[0] for k in unrel})} addresses")
    for (w, wn), n in sorted(unrel.items(), key=lambda x: -x[1])[:20]:
        print(f"  ${w:04X} {wn}: {n}")
    print(f"unknown headers: {sum(headers.values())}")
    for (w, wn), n in sorted(headers.items(), key=lambda x: -x[1])[:20]:
        print(f"  ${w:04X} {wn}: {n}")
    for r in fails[:25]:
        print(f"FAIL {os.path.basename(r['path'])}:{r['name']} {r['error']}")


if __name__ == "__main__":
    main()
