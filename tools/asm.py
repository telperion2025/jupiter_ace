#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""In-repo Z80 assembler for the synthetic ROM (M1).

Stdlib only, table-driven, two passes.  The instruction encodings are the
documented Z80 set (plus the useful undocumented IXH/IXL/IYH/IYL and SLL
forms); the tables are written from the public ISA rather than derived from
the stock ROM, keeping the clean-room boundary intact.

Supported syntax
----------------
    ; comment
    label:              ; labels are case-insensitive, may sit on their own line
    label:  LD A,(HL)
    NAME    EQU expr    ; constant (also  NAME: EQU expr)
            ORG $0000   ; set the location counter (forward only)
            DB 1,2,"AB",'C',$
            DW $1234, label, "AB"
            DS 16, $FF  ; reserve bytes (count must resolve in pass 1)
            ALIGN 256
            INCLUDE "file.asm"
            END

Expressions: decimal, `$hex`, `0xhex`, `%bin`, `0bbin`, `'c'`, symbols, `$`
(current address), unary `- + ~`, binary `+ - * / % & | ^ << >>`, parentheses.

API
---
    from tools.asm import assemble_file, Assembler, AsmError
    res = assemble_file("src/selftest.asm")
    res.data, res.listing, res.symbols

CLI
---
    python3 tools/asm.py src/selftest.asm -o build/selftest.bin \
            [--lst build/selftest.lst] [--sym build/selftest.sym] \
            [--org 0] [--fill 0]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Errors and result types
# ---------------------------------------------------------------------------

class AsmError(Exception):
    def __init__(self, message: str, file: str = "", line: int = 0,
                 text: str = ""):
        self.message = message
        self.file = file
        self.line = line
        self.text = text
        where = f"{file}:{line}" if file else f"line {line}"
        super().__init__(f"{where}: {message}" + (f"  [{text.strip()}]"
                                                   if text.strip() else ""))


@dataclass
class ListingEntry:
    address: Optional[int]
    bytes_: bytes
    file: str
    line: int
    text: str


@dataclass
class Result:
    data: bytearray
    listing: List[ListingEntry] = field(default_factory=list)
    symbols: Dict[str, int] = field(default_factory=dict)
    origin: int = 0

    @property
    def md5(self) -> str:
        return hashlib.md5(bytes(self.data)).hexdigest()

    def symbol_text(self) -> str:
        rows = []
        for name, value in sorted(self.symbols.items(), key=lambda kv: kv[1]):
            rows.append(f"{value:04X} {name}")
        return "\n".join(rows) + ("\n" if rows else "")

    def listing_text(self) -> str:
        out = []
        for e in self.listing:
            if e.address is None:
                out.append(f"        {e.text}")
            else:
                hexs = " ".join(f"{b:02X}" for b in e.bytes_)
                out.append(f"{e.address:04X}  {hexs:<14} {e.text}")
        return "\n".join(out) + ("\n" if out else "")


# ---------------------------------------------------------------------------
# Register / condition tables
# ---------------------------------------------------------------------------

REG8 = {"B": 0, "C": 1, "D": 2, "E": 3, "H": 4, "L": 5, "(HL)": 6, "A": 7}
REG8_HALF = {"IXH": (0xDD, 4), "IXL": (0xDD, 5),
             "IYH": (0xFD, 4), "IYL": (0xFD, 5)}
REG16 = {"BC": 0, "DE": 1, "HL": 2, "SP": 3}
REG16_IDX = {"IX": 0xDD, "IY": 0xFD}
REG16_IDX_RP = {"BC": 0, "DE": 1, "IX": 2, "IY": 2, "SP": 3}
RP2 = {"BC": 0, "DE": 1, "HL": 2, "AF": 3}
COND = {"NZ": 0, "Z": 1, "NC": 2, "C": 3, "PO": 4, "PE": 5, "P": 6, "M": 7}
COND_JR = {"NZ": 0, "Z": 1, "NC": 2, "C": 3}
ALU = {"ADD": 0, "ADC": 1, "SUB": 2, "SBC": 3, "AND": 4, "XOR": 5,
       "OR": 6, "CP": 7}
ROT = {"RLC": 0, "RRC": 1, "RL": 2, "RR": 3, "SLA": 4, "SRA": 5,
       "SLL": 6, "SRL": 7}
BITOPS = {"BIT": 0x40, "RES": 0x80, "SET": 0xC0}

NO_ARG = {
    "NOP": [0x00], "HALT": [0x76], "DI": [0xF3], "EI": [0xFB],
    "EXX": [0xD9], "RETI": [0xED, 0x4D],
    "RETN": [0xED, 0x45], "RLA": [0x17], "RRA": [0x1F],
    "RLCA": [0x07], "RRCA": [0x0F], "DAA": [0x27], "CPL": [0x2F],
    "CCF": [0x3F], "SCF": [0x37],
    "LDI": [0xED, 0xA0], "LDD": [0xED, 0xA8],
    "LDIR": [0xED, 0xB0], "LDDR": [0xED, 0xB8],
    "CPI": [0xED, 0xA1], "CPD": [0xED, 0xA9],
    "CPIR": [0xED, 0xB1], "CPDR": [0xED, 0xB9],
    "INI": [0xED, 0xA2], "IND": [0xED, 0xAA],
    "INIR": [0xED, 0xB2], "INDR": [0xED, 0xBA],
    "OUTI": [0xED, 0xA3], "OUTD": [0xED, 0xAB],
    "OTIR": [0xED, 0xB3], "OTDR": [0xED, 0xBB],
    "NEG": [0xED, 0x44], "RLD": [0xED, 0x6F], "RRD": [0xED, 0x67],
}


# ---------------------------------------------------------------------------
# Expression evaluation
# ---------------------------------------------------------------------------

class _Unresolved(Exception):
    pass


class Expr:
    """Recursive-descent evaluator for assembler expressions."""

    _TOKEN = re.compile(r"""
        \s*(?:
            (?P<hex>\$[0-9A-Fa-f]+)
          | (?P<hex0>0[xX][0-9A-Fa-f]+)
          | (?P<bin>%[01]+)
          | (?P<bin0>0[bB][01]+)
          | (?P<dec>[0-9]+)
          | (?P<char>'(?:\\.|[^'\\])')
          | (?P<ident>[A-Za-z_.][A-Za-z0-9_.]*)
          | (?P<cur>\$)
          | (?P<op><<|>>|[-+*/%&|^~()])
        )""", re.X)

    def __init__(self, text: str, symbols: Dict[str, int], current: int,
                 strict: bool = False):
        self.text = text
        self.symbols = symbols
        self.current = current
        self.strict = strict
        self.tokens = self._tokenize(text)
        self.pos = 0

    def _tokenize(self, text):
        tokens = []
        i = 0
        while i < len(text):
            m = self._TOKEN.match(text, i)
            if not m:
                if text[i:].strip() == "":
                    break
                raise AsmError(f"bad expression near {text[i:]!r}")
            i = m.end()
            kind = m.lastgroup
            if kind is None:
                continue
            tokens.append((kind, m.group(kind)))
        return tokens

    def _peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else (None, None)

    def _next(self):
        tok = self._peek()
        self.pos += 1
        return tok

    def parse(self) -> int:
        value = self._or()
        if self.pos != len(self.tokens):
            raise AsmError(f"trailing text in expression {self.text!r}")
        return value

    def _or(self):
        v = self._xor()
        while self._peek() == ("op", "|"):
            self._next()
            v |= self._xor()
        return v

    def _xor(self):
        v = self._and()
        while self._peek() == ("op", "^"):
            self._next()
            v ^= self._and()
        return v

    def _and(self):
        v = self._shift()
        while self._peek() == ("op", "&"):
            self._next()
            v &= self._shift()
        return v

    def _shift(self):
        v = self._add()
        while self._peek() in (("op", "<<"), ("op", ">>")):
            op = self._next()[1]
            n = self._add()
            v = (v << n) if op == "<<" else (v >> n)
        return v

    def _add(self):
        v = self._mul()
        while self._peek() in (("op", "+"), ("op", "-")):
            op = self._next()[1]
            n = self._mul()
            v = v + n if op == "+" else v - n
        return v

    def _mul(self):
        v = self._unary()
        while self._peek() in (("op", "*"), ("op", "/"), ("op", "%")):
            op = self._next()[1]
            n = self._unary()
            if op == "*":
                v *= n
            elif op == "/":
                if n == 0:
                    raise AsmError("division by zero")
                v = int(v / n) if (v < 0) != (n < 0) else v // n
            else:
                if n == 0:
                    raise AsmError("modulo by zero")
                v %= n
        return v

    def _unary(self):
        kind, val = self._peek()
        if kind == "op" and val in ("-", "+", "~"):
            self._next()
            v = self._unary()
            return -v if val == "-" else (~v if val == "~" else v)
        return self._primary()

    def _primary(self):
        kind, val = self._next()
        if kind == "op" and val == "(":
            v = self._or()
            k2, v2 = self._next()
            if (k2, v2) != ("op", ")"):
                raise AsmError("missing ')' in expression")
            return v
        if kind == "hex":
            return int(val[1:], 16)
        if kind == "hex0":
            return int(val, 16)
        if kind == "bin":
            return int(val[1:], 2)
        if kind == "bin0":
            return int(val[2:], 2)
        if kind == "dec":
            return int(val, 10)
        if kind == "char":
            body = val[1:-1]
            if body.startswith("\\"):
                esc = {"n": 10, "r": 13, "t": 9, "0": 0,
                       "\\": 92, "'": 39, '"': 34}
                if body[1:] in esc:
                    return esc[body[1:]]
                raise AsmError(f"bad character escape {val!r}")
            return ord(body)
        if kind == "cur":
            return self.current
        if kind == "ident":
            key = val.upper()
            if key in self.symbols:
                return self.symbols[key]
            if self.strict:
                raise AsmError(f"undefined symbol {val!r} (needed in pass 1)")
            raise _Unresolved(val)
        raise AsmError(f"unexpected token {val!r} in expression")


def eval_expr(text: str, symbols: Dict[str, int], current: int = 0,
              strict: bool = False, unresolved_zero: bool = False) -> int:
    try:
        return Expr(text, symbols, current, strict).parse()
    except _Unresolved:
        if unresolved_zero:
            return 0
        raise


# ---------------------------------------------------------------------------
# Operand parsing
# ---------------------------------------------------------------------------

@dataclass
class Operand:
    kind: str          # r, rp, rp2, idxrp, idxmem, mem, ind, imm, cc, af2
    code: int = 0
    pfx: int = 0
    expr: str = ""
    name: str = ""


def _split_operands(text: str) -> List[str]:
    parts, depth, quote, cur = [], 0, None, []
    for ch in text:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
            cur.append(ch)
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def parse_operand(text: str) -> Operand:
    t = text.strip()
    up = t.upper()
    if up in REG8:
        return Operand("r", REG8[up], name=up)
    if up in REG8_HALF:
        pfx, code = REG8_HALF[up]
        return Operand("r", code, pfx, name=up)
    if up in REG16:
        return Operand("rp", REG16[up], name=up)
    if up in REG16_IDX:
        return Operand("idxrp", REG16_IDX[up], name=up)
    if up in RP2:
        return Operand("rp2", RP2[up], name=up)
    if up in COND:
        return Operand("cc", COND[up], name=up)
    if up == "AF'":
        return Operand("af2", name=up)
    if up in ("I", "R"):
        return Operand("ireg", name=up)
    if t.startswith("(") and t.endswith(")"):
        inner = t[1:-1].strip()
        iu = inner.upper()
        if iu in ("BC", "DE", "SP", "C"):
            return Operand("ind", name=iu)
        for idx in ("IX", "IY"):
            m = re.match(rf"^{idx}\s*([+-])\s*(.+)$", inner, re.I)
            if m:
                return Operand("idxmem",
                               pfx=0xDD if idx == "IX" else 0xFD,
                               expr=f"0{m.group(1)}({m.group(2)})",
                               name=f"({inner})")
            if iu == idx:
                return Operand("idxmem",
                               pfx=0xDD if idx == "IX" else 0xFD, expr="0",
                               name=f"({idx})")
        return Operand("mem", expr=inner, name=t)
    return Operand("imm", expr=t, name=t)


# ---------------------------------------------------------------------------
# Assembler
# ---------------------------------------------------------------------------

@dataclass
class _Line:
    file: str
    number: int
    text: str
    label: Optional[str]
    mnemonic: Optional[str]
    operands: List[str]


class Assembler:
    """Two-pass Z80 assembler."""

    def __init__(self, fill: int = 0, max_passes: int = 2):
        self.fill = fill & 0xFF
        self.symbols: Dict[str, int] = {}
        self.listing: List[ListingEntry] = []
        self.data = bytearray()

    # ---- source loading ------------------------------------------------
    def _read_lines(self, path: str, seen: Optional[List[str]] = None,
                    state: Optional[dict] = None):
        """Expand INCLUDEs and conditionals into (file, number, text) tuples.

        Conditionals: IFDEF name / IFNDEF name / ELSE / ENDIF.  A name counts
        as defined once an EQU line assigning it has been seen in an active
        branch (the prelude ``SYNTON16 EQU 1`` is the intended use).
        """
        seen = seen or []
        state = state or {"defined": set(), "cond": []}
        base = len(state["cond"])
        apath = os.path.abspath(path)
        if apath in seen:
            raise AsmError(f"recursive INCLUDE of {path!r}")
        lines = []
        try:
            with open(path, "r") as fh:
                raw = fh.readlines()
        except OSError as exc:
            raise AsmError(f"cannot read {path!r}: {exc}")

        def active():
            return all(p and c for p, c in state["cond"])

        for n, line in enumerate(raw, 1):
            line = line.rstrip("\r\n")
            instr = self._strip_comment(line)
            m = re.match(r'^\s*IFDEF\s+(\w+)\s*$', instr, re.I)
            if m:
                parent = active()
                state["cond"].append(
                    (parent, m.group(1).upper() in state["defined"]))
                continue
            m = re.match(r'^\s*IFNDEF\s+(\w+)\s*$', instr, re.I)
            if m:
                parent = active()
                state["cond"].append(
                    (parent, m.group(1).upper() not in state["defined"]))
                continue
            if re.match(r'^\s*ELSE\s*$', instr, re.I):
                if not state["cond"]:
                    raise AsmError("ELSE without IFDEF")
                parent, taken = state["cond"][-1]
                state["cond"][-1] = (parent, not taken)
                continue
            if re.match(r'^\s*ENDIF\s*$', instr, re.I):
                if not state["cond"]:
                    raise AsmError("ENDIF without IFDEF")
                state["cond"].pop()
                continue
            if not active():
                continue
            m = re.match(r'^\s*(\w+)\s+EQU\s+', instr, re.I)
            if m:
                state["defined"].add(m.group(1).upper())
            m = re.match(r'^\s*INCLUDE\s+"([^"]+)"\s*$', instr, re.I)
            if m:
                inc = os.path.join(os.path.dirname(path) or ".", m.group(1))
                lines.extend(self._read_lines(inc, seen + [apath], state))
            else:
                lines.append((path, n, line))
        if len(state["cond"]) != base:
            raise AsmError(f"unterminated IFDEF in {path!r}")
        return lines

    @staticmethod
    def _strip_comment(line: str) -> str:
        quote = None
        for i, ch in enumerate(line):
            if quote:
                if ch == quote:
                    quote = None
            elif ch in "'\"":
                quote = ch
            elif ch == ";":
                return line[:i]
        return line

    def _parse_line(self, file, number, text) -> _Line:
        body = self._strip_comment(text).strip()
        label = None
        m = re.match(r"^([A-Za-z_.][A-Za-z0-9_.]*)\s*:\s*(.*)$", body)
        if m:
            label = m.group(1).upper()
            body = m.group(2).strip()
        if not body:
            return _Line(file, number, text, label, None, [])
        if not label:
            m = re.match(r"^([A-Za-z_.][A-Za-z0-9_.]*)\s+(EQU)\b\s*(.*)$",
                         body, re.I)
            if m:
                return _Line(file, number, text, m.group(1).upper(),
                             "EQU", _split_operands(m.group(3)))
        parts = body.split(None, 1)
        mnem = parts[0].upper()
        rest = parts[1].strip() if len(parts) > 1 else ""
        ops = _split_operands(rest) if rest else []
        return _Line(file, number, text, label, mnem, ops)

    # ---- helpers -------------------------------------------------------
    def _eval(self, text, current, strict=False, unresolved_zero=False):
        return eval_expr(text, self.symbols, current, strict,
                         unresolved_zero)

    @staticmethod
    def _byte(value, what="value"):
        if not -128 <= value <= 255:
            raise AsmError(f"{what} out of 8-bit range: {value}")
        return value & 0xFF

    @staticmethod
    def _word(value, what="value"):
        if not -32768 <= value <= 65535:
            raise AsmError(f"{what} out of 16-bit range: {value}")
        return value & 0xFFFF

    @staticmethod
    def _need(ops, count, mnem):
        if len(ops) != count:
            raise AsmError(f"{mnem} needs {count} operand(s), got {len(ops)}")

    # ---- instruction encoding ------------------------------------------
    def encode(self, mnem: str, ops: List[str], addr: int,
               strict_values: bool = False) -> bytes:
        op = [parse_operand(o) for o in ops]
        if strict_values:
            def ev(e):
                return self._eval(e, addr, strict=True)
        else:
            def ev(e):
                return self._eval(e, addr, unresolved_zero=True)

        def b(e):
            return self._byte(ev(e))

        def w(e):
            return self._word(ev(e))

        def rel(e):
            target = self._word(ev(e), "JR target")
            off = target - (addr + 2)
            if strict_values and not -128 <= off <= 127:
                raise AsmError(f"relative jump out of range ({off:+d})")
            return off & 0xFF

        if mnem in NO_ARG:
            self._need(ops, 0, mnem)
            return bytes(NO_ARG[mnem])

        if mnem == "LD":
            return self._enc_ld(op, ev, b, w)
        if mnem in ALU:
            return self._enc_alu(mnem, op, ev, b)
        if mnem in ROT:
            return self._enc_rot(mnem, op, ev)
        if mnem in BITOPS:
            return self._enc_bit(mnem, op, ev)
        if mnem in ("INC", "DEC"):
            return self._enc_incdec(mnem, op, ev, b, w)
        if mnem == "JP":
            self._need(ops, len(ops), mnem)
            if len(op) == 1:
                raw = ops[0].strip().upper()
                if raw == "(HL)":
                    return bytes([0xE9])
                if raw == "(IX)":
                    return bytes([0xDD, 0xE9])
                if raw == "(IY)":
                    return bytes([0xFD, 0xE9])
                return bytes([0xC3]) + w(op[0].expr).to_bytes(2, "little")
            if len(op) == 2 and op[0].name in COND:
                return bytes([0xC2 + COND[op[0].name] * 8]) + \
                    w(op[1].expr).to_bytes(2, "little")
            raise AsmError("JP takes nn or cc,nn")
        if mnem == "JR":
            if len(op) == 1:
                return bytes([0x18, rel(op[0].expr)])
            if len(op) == 2 and op[0].name in COND_JR:
                return bytes([0x20 + COND_JR[op[0].name] * 8,
                              rel(op[1].expr)])
            raise AsmError("JR takes e or NZ/Z/NC/C,e")
        if mnem == "DJNZ":
            self._need(ops, 1, mnem)
            return bytes([0x10, rel(op[0].expr)])
        if mnem == "CALL":
            if len(op) == 1:
                return bytes([0xCD]) + w(op[0].expr).to_bytes(2, "little")
            if len(op) == 2 and op[0].name in COND:
                return bytes([0xC4 + COND[op[0].name] * 8]) + \
                    w(op[1].expr).to_bytes(2, "little")
            raise AsmError("CALL takes nn or cc,nn")
        if mnem == "RET":
            if not op:
                return bytes([0xC9])
            if len(op) == 1 and op[0].name in COND:
                return bytes([0xC0 + COND[op[0].name] * 8])
            raise AsmError("RET takes no operand or cc")
        if mnem == "RST":
            self._need(ops, 1, mnem)
            v = ev(op[0].expr)
            if v not in range(0, 64, 8):
                raise AsmError(f"RST target must be 0,8,...,56 (got {v})")
            return bytes([0xC7 + v])
        if mnem in ("PUSH", "POP"):
            self._need(ops, 1, mnem)
            o = op[0]
            base = 0xC5 if mnem == "PUSH" else 0xC1
            if o.kind in ("rp", "rp2"):
                return bytes([base + o.code * 0x10])
            if o.kind == "idxrp":
                d = 0xE5 if mnem == "PUSH" else 0xE1
                return bytes([o.code, d])
            raise AsmError(f"{mnem} needs BC/DE/HL/AF/IX/IY")
        if mnem == "EX":
            if len(op) == 2 and op[0].name == "DE" and op[1].name == "HL":
                return bytes([0xEB])
            if len(op) == 2 and op[0].kind == "rp2" and op[0].name == "AF" \
                    and op[1].kind == "af2":
                return bytes([0x08])
            if len(op) == 2 and op[0].name == "SP" and op[1].name == "HL":
                return bytes([0xE3])
            if len(op) == 2 and op[0].name == "SP" and op[1].kind == "idxrp":
                return bytes([op[1].code, 0xE3])
            raise AsmError("EX takes DE,HL / AF,AF' / (SP),HL/IX/IY")
        if mnem == "IM":
            self._need(ops, 1, mnem)
            v = ev(op[0].expr)
            table = {0: 0x46, 1: 0x56, 2: 0x5E}
            if v not in table:
                raise AsmError("IM takes 0, 1 or 2")
            return bytes([0xED, table[v]])
        if mnem in ("IN", "OUT"):
            return self._enc_inout(mnem, op, ev, b)
        raise AsmError(f"unknown instruction {mnem!r}")

    # ---- LD ------------------------------------------------------------
    def _enc_ld(self, op, ev, b, w):
        if len(op) != 2:
            raise AsmError("LD needs two operands")
        dst, src = op
        # r, r'
        if dst.kind == "r" and src.kind == "r":
            if dst.code == 6 and src.code == 6:
                raise AsmError("LD (HL),(HL) is HALT")
            pfx = dst.pfx or src.pfx
            if dst.pfx and src.pfx and dst.pfx != src.pfx:
                raise AsmError("cannot mix IX and IY halves")
            if pfx:
                # cannot mix an index half with a plain H/L/(HL)
                if (dst.pfx and not src.pfx and src.code in (4, 5, 6)) or \
                   (src.pfx and not dst.pfx and dst.code in (4, 5, 6)):
                    raise AsmError("cannot mix IXH/IXL with H/L/(HL)")
            return bytes(([pfx] if pfx else []) + [0x40 + dst.code * 8 + src.code])
        # r, n
        if dst.kind == "r" and src.kind == "imm":
            pfx = dst.pfx
            base = 0x06 + dst.code * 8
            return bytes(([pfx] if pfx else []) + [base, b(src.expr)])
        # (HL), n is r,n with code 6
        # A,(BC)/(DE)
        if dst.kind == "r" and src.kind == "ind":
            if dst.code == 7 and src.name == "BC":
                return bytes([0x0A])
            if dst.code == 7 and src.name == "DE":
                return bytes([0x1A])
        if dst.kind == "ind" and src.kind == "r" and src.code == 7:
            if dst.name == "BC":
                return bytes([0x02])
            if dst.name == "DE":
                return bytes([0x12])
        # A,(nn) / (nn),A
        if dst.kind == "r" and dst.code == 7 and src.kind == "mem":
            return bytes([0x3A]) + w(src.expr).to_bytes(2, "little")
        if dst.kind == "mem" and src.kind == "r" and src.code == 7:
            return bytes([0x32]) + w(dst.expr).to_bytes(2, "little")
        # rp, nn
        if dst.kind == "rp" and src.kind == "imm":
            return bytes([0x01 + dst.code * 0x10]) + \
                w(src.expr).to_bytes(2, "little")
        if dst.kind == "idxrp" and src.kind == "imm":
            return bytes([dst.code, 0x21]) + w(src.expr).to_bytes(2, "little")
        # HL,(nn) / (nn),HL
        if dst.kind == "rp" and dst.code == 2 and src.kind == "mem":
            return bytes([0x2A]) + w(src.expr).to_bytes(2, "little")
        if dst.kind == "mem" and src.kind == "rp" and src.code == 2:
            return bytes([0x22]) + w(dst.expr).to_bytes(2, "little")
        # IX/IY,(nn) and (nn),IX/IY
        if dst.kind == "idxrp" and src.kind == "mem":
            return bytes([dst.code, 0x2A]) + w(src.expr).to_bytes(2, "little")
        if dst.kind == "mem" and src.kind == "idxrp":
            return bytes([src.code, 0x22]) + w(dst.expr).to_bytes(2, "little")
        # rp,(nn) / (nn),rp for BC/DE/SP
        if dst.kind == "rp" and dst.code != 2 and src.kind == "mem":
            return bytes([0xED, 0x4B + dst.code * 0x10]) + \
                w(src.expr).to_bytes(2, "little")
        if dst.kind == "mem" and src.kind == "rp" and src.code != 2:
            return bytes([0xED, 0x43 + src.code * 0x10]) + \
                w(dst.expr).to_bytes(2, "little")
        # SP,HL / SP,IX / SP,IY
        if dst.kind == "rp" and dst.code == 3 and src.kind == "rp" \
                and src.code == 2:
            return bytes([0xF9])
        if dst.kind == "rp" and dst.code == 3 and src.kind == "idxrp":
            return bytes([src.code, 0xF9])
        # A,I / A,R / I,A / R,A
        if dst.kind == "r" and dst.code == 7 and src.kind == "ireg":
            return bytes([0xED, 0x57 if src.name == "I" else 0x5F])
        if dst.kind == "ireg" and src.kind == "r" and src.code == 7:
            return bytes([0xED, 0x47 if dst.name == "I" else 0x4F])
        # (IX+d),r / r,(IX+d)
        if dst.kind == "idxmem" and src.kind == "r":
            if src.pfx:
                raise AsmError("cannot store an index half in (IX+d)")
            return bytes([dst.pfx, 0x70 + src.code, b(dst.expr)])
        if dst.kind == "r" and src.kind == "idxmem":
            if dst.pfx:
                raise AsmError("cannot load an index half from (IX+d)")
            return bytes([src.pfx, 0x46 + dst.code * 8, b(src.expr)])
        # (IX+d),n
        if dst.kind == "idxmem" and src.kind == "imm":
            return bytes([dst.pfx, 0x36, b(dst.expr), b(src.expr)])
        raise AsmError("unsupported LD form")

    # ---- ALU -----------------------------------------------------------
    def _enc_alu(self, mnem, op, ev, b):
        code = ALU[mnem]
        if mnem in ("ADD", "ADC", "SBC") and len(op) == 2:
            dst, src = op
            if dst.kind == "idxrp" and mnem == "ADD" and \
                    src.kind in ("rp", "idxrp"):
                if src.kind == "idxrp" and src.code != dst.code:
                    raise AsmError("ADD IX,IY is not encodable")
                rp = REG16_IDX_RP.get(src.name)
                if rp is None:
                    raise AsmError("ADD IX/IY takes BC/DE/IX/IY/SP")
                return bytes([dst.code, 0x09 + rp * 0x10])
            if dst.kind == "rp" and dst.code == 2 and mnem == "ADD" \
                    and src.kind == "rp":
                return bytes([0x09 + src.code * 0x10])
            if dst.kind == "rp" and dst.code == 2 and mnem in ("ADC", "SBC") \
                    and src.kind == "rp":
                return bytes([0xED, (0x4A if mnem == "ADC" else 0x42) +
                              src.code * 0x10])
            if dst.kind != "r" or dst.code != 7:
                raise AsmError(f"{mnem} needs A as the destination")
        else:
            if len(op) == 1:
                dst, src = Operand("r", 7), op[0]
            else:
                raise AsmError(f"{mnem} needs one operand or A,operand")
        if src.kind == "r":
            if src.pfx:
                if mnem not in ("ADD", "ADC", "SBC"):
                    pass
                return bytes([src.pfx, 0x80 + code * 8 + src.code])
            return bytes([0x80 + code * 8 + src.code])
        if src.kind == "imm":
            return bytes([0xC6 + code * 8, b(src.expr)])
        if src.kind == "idxmem":
            return bytes([src.pfx, 0x86 + code * 8, b(src.expr)])
        raise AsmError(f"unsupported {mnem} operand")

    # ---- rotates / shifts ---------------------------------------------
    def _enc_rot(self, mnem, op, ev):
        if len(op) != 1:
            raise AsmError(f"{mnem} needs one operand")
        o = op[0]
        code = ROT[mnem]
        if o.kind == "r":
            return bytes([0xCB, code * 8 + o.code])
        if o.kind == "idxmem":
            return bytes([o.pfx, 0xCB, self._byte(ev(o.expr)),
                          code * 8 + 6])
        raise AsmError(f"unsupported {mnem} operand")

    # ---- BIT / RES / SET ----------------------------------------------
    def _enc_bit(self, mnem, op, ev):
        if len(op) != 2:
            raise AsmError(f"{mnem} needs n,operand")
        n = ev(op[0].expr)
        if not 0 <= n <= 7:
            raise AsmError("bit number must be 0-7")
        o = op[1]
        base = BITOPS[mnem] + n * 8
        if o.kind == "r":
            return bytes([0xCB, base + o.code])
        if o.kind == "idxmem":
            return bytes([o.pfx, 0xCB, self._byte(ev(o.expr)), base + 6])
        raise AsmError(f"unsupported {mnem} operand")

    # ---- INC / DEC -----------------------------------------------------
    def _enc_incdec(self, mnem, op, ev, b, w):
        if len(op) != 1:
            raise AsmError(f"{mnem} needs one operand")
        o = op[0]
        inc = mnem == "INC"
        if o.kind == "r":
            return bytes(([o.pfx] if o.pfx else []) +
                         [(0x04 if inc else 0x05) + o.code * 8])
        if o.kind == "rp":
            return bytes([(0x03 if inc else 0x0B) + o.code * 0x10])
        if o.kind == "idxrp":
            return bytes([o.code, 0x23 if inc else 0x2B])
        if o.kind == "idxmem":
            return bytes([o.pfx, 0x34 if inc else 0x35, b(o.expr)])
        raise AsmError(f"unsupported {mnem} operand")

    # ---- IN / OUT ------------------------------------------------------
    def _enc_inout(self, mnem, op, ev, b):
        if len(op) != 2:
            raise AsmError(f"{mnem} needs two operands")
        a, c = op
        if mnem == "IN":
            if a.kind == "r" and a.code == 7 and c.kind == "mem":
                return bytes([0xDB, b(c.expr)])
            if a.kind == "r" and c.kind == "ind" and c.name == "C":
                if a.code == 6:
                    return bytes([0xED, 0x70])
                return bytes([0xED, 0x40 + a.code * 8])
        else:
            if a.kind == "mem" and c.kind == "r" and c.code == 7:
                return bytes([0xD3, b(a.expr)])
            if a.kind == "ind" and a.name == "C" and c.kind == "r":
                if c.code == 6:
                    return bytes([0xED, 0x71])
                return bytes([0xED, 0x41 + c.code * 8])
            if a.kind == "ind" and a.name == "C" and c.kind == "imm" \
                    and ev(c.expr) == 0:
                return bytes([0xED, 0x71])
        raise AsmError(f"unsupported {mnem} form")


# ---------------------------------------------------------------------------
# Two-pass driver
# ---------------------------------------------------------------------------

def assemble_lines(asm: Assembler, lines: List[Tuple[str, int, str]],
                   origin: int = 0) -> Result:
    parsed = [asm._parse_line(f, n, t) for (f, n, t) in lines]

    # Pass 1: symbols and addresses.  A leading ORG sets the image origin
    # when nothing has been emitted yet, so snippets do not get a zero prefix.
    pc = origin
    base = origin
    emitted = False
    asm.symbols = {}
    for ln in parsed:
        if ln.label:
            if ln.label in asm.symbols:
                raise AsmError(f"duplicate label {ln.label}", ln.file,
                               ln.number, ln.text)
            if ln.mnemonic == "EQU":
                if len(ln.operands) != 1:
                    raise AsmError("EQU needs one expression", ln.file,
                                   ln.number, ln.text)
                asm.symbols[ln.label] = asm._eval(
                    ln.operands[0], pc, strict=True)
                continue
            asm.symbols[ln.label] = pc
        if not ln.mnemonic:
            continue
        m = ln.mnemonic
        try:
            if m == "EQU":
                raise AsmError("EQU needs a label")
            if m == "ORG":
                if len(ln.operands) != 1:
                    raise AsmError("ORG needs one expression", ln.file,
                                   ln.number, ln.text)
                v = asm._eval(ln.operands[0], pc, strict=True)
                if emitted and v < pc:
                    raise AsmError("ORG cannot move backwards "
                                   f"(${v:04X} < ${pc:04X})", ln.file,
                                   ln.number, ln.text)
                if not emitted and pc == base:
                    base = v
                pc = v
                continue
            if m in ("DB", "DEFB"):
                pc += _count_db(ln.operands, asm, pc)
                emitted = True
                continue
            if m in ("DW", "DEFW"):
                pc += _count_dw(ln.operands, asm, pc)
                emitted = True
                continue
            if m in ("DS", "DEFS"):
                n = _ds_count(ln.operands, asm, pc)
                pc += n
                emitted = emitted or n > 0
                continue
            if m == "ALIGN":
                if len(ln.operands) != 1:
                    raise AsmError("ALIGN needs one expression", ln.file,
                                   ln.number, ln.text)
                n = asm._eval(ln.operands[0], pc, strict=True)
                if n <= 0:
                    raise AsmError("ALIGN must be positive", ln.file,
                                   ln.number, ln.text)
                new_pc = (pc + n - 1) // n * n
                emitted = emitted or new_pc != pc
                pc = new_pc
                continue
            if m == "END":
                break
            pc += len(asm.encode(m, ln.operands, pc))
            emitted = True
        except AsmError as exc:
            if not exc.file:
                exc.file, exc.line, exc.text = ln.file, ln.number, ln.text
            raise
        except Exception as exc:  # pragma: no cover - defensive
            raise AsmError(f"internal error: {exc}", ln.file, ln.number,
                           ln.text)

    size = pc - base
    data = bytearray([asm.fill]) * max(0, size)

    # Pass 2: emit.
    pc = origin
    asm.listing = []
    for ln in parsed:
        entry = ListingEntry(None, b"", ln.file, ln.number, ln.text)
        if ln.label and ln.mnemonic != "EQU":
            pass
        if not ln.mnemonic:
            asm.listing.append(entry)
            continue
        m = ln.mnemonic
        try:
            if m == "EQU":
                asm.listing.append(entry)
                continue
            if m == "ORG":
                v = asm._eval(ln.operands[0], pc, strict=True)
                if v < pc and pc > base:
                    raise AsmError("ORG cannot move backwards "
                                   f"(${v:04X} < ${pc:04X})", ln.file,
                                   ln.number, ln.text)
                pc = v
                asm.listing.append(entry)
                continue
            if m == "END":
                asm.listing.append(entry)
                break
            if m in ("DB", "DEFB"):
                chunk = _emit_db(ln.operands, asm, pc)
            elif m in ("DW", "DEFW"):
                chunk = _emit_dw(ln.operands, asm, pc)
            elif m in ("DS", "DEFS"):
                n = _ds_count(ln.operands, asm, pc)
                fill = asm.fill
                if len(ln.operands) > 1:
                    fill = asm._byte(asm._eval(ln.operands[1], pc))
                chunk = bytes([fill]) * n
            elif m == "ALIGN":
                n = asm._eval(ln.operands[0], pc, strict=True)
                target = (pc + n - 1) // n * n
                chunk = bytes([asm.fill]) * (target - pc)
            else:
                chunk = asm.encode(m, ln.operands, pc, strict_values=True)
        except AsmError as exc:
            if not exc.file:
                exc.file, exc.line, exc.text = ln.file, ln.number, ln.text
            raise
        if pc - base + len(chunk) > len(data):
            raise AsmError("output overran pass-1 size", ln.file,
                           ln.number, ln.text)
        data[pc - base:pc - base + len(chunk)] = chunk
        entry.address, entry.bytes_ = pc, chunk
        asm.listing.append(entry)
        pc += len(chunk)

    asm.data = data
    return Result(data=data, listing=asm.listing, symbols=dict(asm.symbols),
                  origin=base)


def _count_db(ops, asm, pc):
    n = 0
    for o in ops:
        if _is_string(o):
            n += len(_string_bytes(o))
        else:
            n += 1
    return n


def _count_dw(ops, asm, pc):
    n = 0
    for o in ops:
        if _is_string(o) and len(_string_bytes(o)) != 2:
            raise AsmError("DW string must be exactly 2 characters")
        n += 2
    return n


def _ds_count(ops, asm, pc):
    if not ops:
        raise AsmError("DS needs a count")
    n = asm._eval(ops[0], pc, strict=True)
    if n < 0:
        raise AsmError("DS count must be non-negative")
    return n


def _is_string(text: str) -> bool:
    t = text.strip()
    return len(t) >= 2 and t[0] == '"' and t[-1] == '"'


def _string_bytes(text: str) -> bytes:
    body = text.strip()[1:-1]
    out = bytearray()
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            esc = {"n": 10, "r": 13, "t": 9, "0": 0, "\\": 92,
                   '"': 34, "'": 39}
            nxt = body[i + 1]
            if nxt in esc:
                out.append(esc[nxt])
                i += 2
                continue
        out.append(ord(ch) & 0xFF)
        i += 1
    return bytes(out)


def _emit_db(ops, asm, pc):
    out = bytearray()
    addr = pc
    for o in ops:
        if _is_string(o):
            chunk = _string_bytes(o)
            out.extend(chunk)
            addr += len(chunk)
        else:
            out.append(asm._byte(asm._eval(o, addr, strict=True)))
            addr += 1
    return bytes(out)


def _emit_dw(ops, asm, pc):
    out = bytearray()
    addr = pc
    for o in ops:
        if _is_string(o):
            chunk = _string_bytes(o)
            if len(chunk) != 2:
                raise AsmError("DW string must be exactly 2 characters")
            out.extend(chunk[::-1])          # little-endian word
            addr += 2
        else:
            v = asm._word(asm._eval(o, addr, strict=True))
            out.extend(v.to_bytes(2, "little"))
            addr += 2
    return bytes(out)


def assemble_file(path: str, origin: int = 0, fill: int = 0) -> Result:
    asm = Assembler(fill=fill)
    lines = asm._read_lines(path)
    return assemble_lines(asm, lines, origin=origin)


def assemble_text(text: str, origin: int = 0, fill: int = 0) -> Result:
    """Assemble source held in a string (tests, snippets)."""
    asm = Assembler(fill=fill)
    lines = [("<text>", n, line)
             for n, line in enumerate(text.splitlines(), 1)]
    return assemble_lines(asm, lines, origin=origin)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="Z80 assembler (SYNTON M1)")
    ap.add_argument("source")
    ap.add_argument("-o", "--out", default="a.bin")
    ap.add_argument("--lst", default="")
    ap.add_argument("--sym", default="")
    ap.add_argument("--org", default="0")
    ap.add_argument("--fill", default="0")
    args = ap.parse_args(argv)

    try:
        origin = eval_expr(args.org, {}, 0, strict=True)
        fill = eval_expr(args.fill, {}, 0, strict=True)
        res = assemble_file(args.source, origin=origin, fill=fill)
    except AsmError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "wb") as fh:
        fh.write(res.data)
    if args.lst:
        with open(args.lst, "w") as fh:
            fh.write(res.listing_text())
    if args.sym:
        with open(args.sym, "w") as fh:
            fh.write(res.symbol_text())
    print(f"{args.out}: {len(res.data)} bytes, md5 {res.md5}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
