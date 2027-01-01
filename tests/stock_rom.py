# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Find the standard Jupiter Ace ROM for the tests that run on it.

The stock 8 KB image is kept in resources/ROM/ace.rom for historical
accuracy (see resources/NOTICE.md), so these tests run on a plain clone.
ACE_ROM overrides it.  If the file is ever removed (a rights holder can
ask for that), find() returns None and the stock-ROM tests skip.
"""
import hashlib
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
STOCK_MD5 = "db6efdfd82cebdfbb493d85b1a5efc3c"
COMMITTED = os.path.join(ROOT, "resources", "ROM", "ace.rom")


def find():
    """Path of an md5-verified stock ROM, or None."""
    for path in (os.environ.get("ACE_ROM"), COMMITTED):
        if not path or not os.path.isfile(path):
            continue
        with open(path, "rb") as fh:
            if hashlib.md5(fh.read()).hexdigest() == STOCK_MD5:
                return path
    return None
