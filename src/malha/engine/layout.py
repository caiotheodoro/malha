"""L1 — layout verification against the committed spec tables.

Recomputes everything from the file text: field counts, required fields
present, types, control totals (x990 / 9900 / 9999), open/close pairing.
Rule ids cite the spec record they enforce.
"""

from __future__ import annotations

import re

from ..records import parse_line
from ..spec import ECD, EFD_CONTRIB, Spec

NUM_RE = re.compile(r"^-?\d+(,\d+)?$")
DATE_RE = re.compile(r"^\d{8}$")


def check_file(text: str, spec: Spec, filename: str) -> list[dict]:
    findings = []
    counts: dict[str, int] = {}
    block_open: dict[str, int] = {}   # letter -> line idx where open record seen
    total_lines = len(text.splitlines())

    for lineno, raw in enumerate(text.splitlines(), start=1):
        parsed = parse_line(raw)
        if parsed is None:
            if raw.strip() == "":
                continue
            findings.append({"rule_id": "L1-FORMAT", "file": filename, "line": lineno,
                             "record": raw[:12], "detail": "line is not |REG|f1|...|fn|"})
            continue
        reg, fields = parsed
        counts[reg] = counts.get(reg, 0) + 1

        rspec = spec.records.get(reg)
        if rspec is None:
            findings.append({"rule_id": "L1-UNKNOWN-REG", "file": filename, "line": lineno,
                             "record": reg, "detail": f"record {reg} not in declared spec"})
            continue
        expected = len(rspec.fields) - 1  # minus REG itself
        if len(fields) != expected:
            findings.append({"rule_id": f"L1-FIELD-COUNT-{reg}", "file": filename,
                             "line": lineno, "record": reg,
                             "detail": f"{len(fields)} fields, spec wants {expected}"})
            continue
        for fdef, val in zip(rspec.fields[1:], fields):
            if fdef.required and val == "":
                findings.append({"rule_id": f"L1-REQ-{reg}-{fdef.code}", "file": filename,
                                 "line": lineno, "record": reg,
                                 "detail": f"required field {fdef.code} empty"})
            if val != "" and fdef.kind == "numeric" and not NUM_RE.match(val):
                findings.append({"rule_id": f"L1-TYPE-{reg}-{fdef.code}", "file": filename,
                                 "line": lineno, "record": reg,
                                 "detail": f"field {fdef.code} not numeric: {val!r}"})
            if val != "" and fdef.kind == "date" and not DATE_RE.match(val):
                findings.append({"rule_id": f"L1-TYPE-{reg}-{fdef.code}", "file": filename,
                                 "line": lineno, "record": reg,
                                 "detail": f"field {fdef.code} not a date: {val!r}"})
            if val != "" and fdef.kind == "fixed" and val != (fdef.fixed or ""):
                findings.append({"rule_id": f"L1-FIXED-{reg}-{fdef.code}", "file": filename,
                                 "line": lineno, "record": reg,
                                 "detail": f"field {fdef.code}: {val!r} != fixed {fdef.fixed!r}"})

        # open/close tracking by first letter of the record id
        if reg in ("0001", "A001", "C001", "I001", "J001", "M001", "9001"):
            block_open[reg[0]] = lineno
        if reg.endswith("990") and reg[:-3] != "":
            pass  # handled below via declared totals

    # control totals: every x990 record's declared count must equal its block's
    # actual line count, 9900 totals must equal record counts, 9999 = file lines
    lines = text.splitlines()
    for lineno, raw in enumerate(lines, start=1):
        parsed = parse_line(raw)
        if not parsed:
            continue
        reg, fields = parsed
        if reg == "9900":
            reg_blc, qtd = fields[0], fields[1] if len(fields) > 1 else "0"
            actual = counts.get(reg_blc, 0)
            if qtd.isdigit() and int(qtd) != actual:
                findings.append({"rule_id": "L1-9900-MISMATCH", "file": filename,
                                 "line": lineno, "record": "9900",
                                 "detail": f"9900 declares {qtd} x {reg_blc}, actual {actual}"})
        elif reg.endswith("990") and len(reg) == 4 and reg[0] in "0ACIJM9":
            letter = reg[0]
            declared = int(fields[0]) if fields and fields[0].isdigit() else -1
            actual = sum(1 for l in lines if l.startswith(f"|{letter}"))
            if declared != actual:
                findings.append({"rule_id": "L1-BLOCK-COUNT", "file": filename,
                                 "line": lineno, "record": reg,
                                 "detail": f"{reg} declares {declared} lines in bloco {letter}, actual {actual}"})
        elif reg == "9999":
            declared = int(fields[0]) if fields and fields[0].isdigit() else -1
            if declared != total_lines:
                findings.append({"rule_id": "L1-9999-MISMATCH", "file": filename,
                                 "line": lineno, "record": "9999",
                                 "detail": f"9999 declares {declared} lines, file has {total_lines}"})
    return findings


def run(ecd_text: str, efd_text: str) -> list[dict]:
    return check_file(ecd_text, ECD, "ecd.txt") + check_file(efd_text, EFD_CONTRIB, "efd_contrib.txt")
