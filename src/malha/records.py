"""Pipe-delimited SPED record render/parse, spec-driven.

Render: `render(spec, reg_id, {CODE: value})` -> `|REG|...|`
Parse:  `parse_line(spec, line)` -> `(reg_id, {CODE: raw_str})` + violations

SPED conventions honored: line opens and closes with `|`, dates DDMMYYYY,
numerics with comma decimals (precision per spec, default 2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .spec import RecordSpec, Spec

DATE_RE = re.compile(r"^\d{8}$")
NUM_RE = re.compile(r"^-?\d+(,\d+)?$")


def fmt_date(d: date) -> str:
    return d.strftime("%d%m%Y")


def fmt_num(v: Decimal, precision: int = 2) -> str:
    s = f"{v:.{precision}f}"
    return s.replace(".", ",")


def render_record(spec: Spec, reg_id: str, values: dict) -> str:
    """Render one record line. Missing optional fields render empty."""
    rec: RecordSpec = spec.records[reg_id]
    parts = []
    for f in rec.fields:
        if f.kind == "fixed":
            parts.append(f.fixed or "")
            continue
        v = values.get(f.code)
        if v is None and f.required and f.kind == "numeric":
            v = Decimal(0)  # required numeric slot we don't model -> zero
        if v is None:
            parts.append("")
        elif f.kind == "date":
            parts.append(fmt_date(v) if isinstance(v, date) else str(v))
        elif f.kind == "numeric":
            dv = v if isinstance(v, Decimal) else Decimal(str(v))
            prec = f.precision if f.precision is not None else (0 if dv == int(dv) else 2)
            parts.append(fmt_num(dv, prec))
        else:
            parts.append(str(v))
    return "|" + "|".join(parts) + "|"


@dataclass
class ParsedReg:
    line: int          # 1-based line number in the source file
    reg: str
    fields: list[str]  # post-REG positional fields
    raw: str


def parse_line(line: str) -> tuple[str, list[str]] | None:
    """Parse one pipe-delimited line -> (reg, fields) or None if malformed."""
    if not line.startswith("|") or not line.endswith("|"):
        return None
    toks = line[1:-1].split("|")
    if not toks or not toks[0]:
        return None
    return toks[0], toks[1:]


def parse_file(text: str) -> list[ParsedReg]:
    out: list[ParsedReg] = []
    for i, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        p = parse_line(line)
        if p is not None:
            out.append(ParsedReg(line=i, reg=p[0], fields=p[1], raw=line))
    return out


def dec(s: str) -> Decimal:
    """Parse SPED comma-decimal numeric to Decimal."""
    if not s:
        return Decimal(0)
    return Decimal(s.replace(",", "."))
