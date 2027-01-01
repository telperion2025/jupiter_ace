#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Fetch the Jupiter Ace software archive into an external corpus directory.

The commercial tape images are *not* committed to this repository.  This
tool recreates the corpus used by ``probes/synthetic-rom/corpus_audit.py``
in a sibling directory (default ``../jupiter_ace-corpus``).

Usage:
    python3 tools/fetch_corpus.py [--dest DIR] [--workers N]

It crawls the software index and program-listing pages, follows the detail
pages, and downloads every .zip (tape images and code) it finds.  PDFs are
skipped.  The site presents a certificate chain macOS Python does not trust,
so the fetch uses an unverified SSL context; verify anything you rely on.
"""
import argparse
import concurrent.futures
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request

BASE = "https://www.jupiter-ace.co.uk/"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PAGES = [
    "software_index.html",
    "software_index_a_b.html",
    "software_index_c_d.html",
    "software_index_e_f.html",
    "software_index_i_j.html",
    "software_index_k_l.html",
    "software_index_m_n.html",
    "prog_ace-forth-cross-compiler.html",
    "index_program_listings.html",
    "software_index_mag.html",
]
CTX = ssl._create_unverified_context()


def get(url, timeout=60):
    with urllib.request.urlopen(url, context=CTX, timeout=timeout) as r:
        return r.read()


def fetch(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 4:
        return "skip"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get(url)
    open(path, "wb").write(data)
    return "ok"


def hrefs(text):
    for m in re.finditer(r'href="([^"]+)"', text, re.I):
        u = m.group(1).strip()
        if "#" in u:
            u = u.split("#", 1)[0]
        if not u or u.startswith(("mailto:", "javascript:")):
            continue
        if u.startswith(BASE):
            u = u[len(BASE):]
        if u.startswith("/"):
            u = u[1:]
        yield u


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=os.path.join(
        os.path.dirname(ROOT), "jupiter_ace-corpus"))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)
    pages = os.path.join(args.dest, "pages")
    os.makedirs(pages, exist_ok=True)

    detail = set()
    for name in PAGES:
        path = os.path.join(pages, name)
        try:
            fetch(BASE + name, path)
        except Exception as exc:
            print("page error", name, exc, file=sys.stderr)
            continue
        text = open(path, encoding="latin-1").read()
        for u in hrefs(text):
            if u.lower().endswith(".html") and u not in PAGES:
                detail.add(u)
    print(f"detail pages: {len(detail)}")

    os.makedirs(os.path.join(pages, "detail"), exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(lambda u: fetch(BASE + urllib.parse.quote(u, safe="/%[]"),
                                    os.path.join(pages, "detail", u)),
                    sorted(detail)))

    downloads = set()
    for base, _dirs, files in os.walk(pages):
        for f in files:
            if not f.endswith(".html"):
                continue
            text = open(os.path.join(base, f), encoding="latin-1").read()
            for u in hrefs(text):
                if u.lower().endswith((".zip", ".tap", ".tzx")):
                    downloads.add(u)
    print(f"download URLs: {len(downloads)}")

    def one(u):
        path = os.path.join(args.dest, "downloads", u)
        try:
            return u, fetch(BASE + urllib.parse.quote(u, safe="/%[]"), path)
        except Exception as exc:
            return u, "err: " + str(exc)[:60]

    ok = err = 0
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        for u, st in ex.map(one, sorted(downloads)):
            if st.startswith("err"):
                err += 1
                print("FAIL", u, st)
            else:
                ok += 1
    print(f"downloads: {ok} ok, {err} failed")
    print(f"corpus at {args.dest}")
    return 0 if err == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
