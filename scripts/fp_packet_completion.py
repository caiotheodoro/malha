"""What was still unchecked about the blinded packet of the false-positive review: the form
of an answer sheet, the order of the items, whether the redaction is the same everywhere a
reviewer reads, and whether a packet can be handed over as one file with one hash. It asks
nobody anything and produces no verdict.

    uv run python scripts/fp_packet_completion.py                  # write the offline files
    uv run python scripts/fp_packet_completion.py --check          # fail if a committed file is stale
    uv run python scripts/fp_packet_completion.py verify           # offline: every file current, receipt valid
    uv run python scripts/fp_packet_completion.py live --packets <dir>    # the two built packets
    uv run python scripts/fp_packet_completion.py sheet <file.csv>        # one answer sheet against the schema
    uv run python scripts/fp_packet_completion.py archive --role first --packet <dir> --out <file.tar>
    uv run python scripts/fp_packet_completion.py unpack --role first --archive <file.tar> --out <new dir>

docs/DECISIONS.md D144. D116 fixed what a packet holds and D137 put damaged packets to the
packet check. `fp_machine_dry_run.py packets` builds both packets with real scan images
and writes PACKET_RECEIPT.json. Five things were left.

1. **The answer sheet had a checker and no schema.** `check_v22_fp_verdicts.py` says what
   is wrong with a filed sheet; nothing stated its form as data. `ANSWER_SHEET_SCHEMA.json`
   is a JSON Schema of a row and of the attestation, generated from the checker's own
   constants. A blank sheet and a sheet of placeholder codes must pass both; each of a list
   of defects must be refused by both. Where the schema is stricter the file says so.
2. **Nothing checked the order.** The order of the items is a hash rank (D064). Here it is
   recomputed from the item ids, the reliability sheet is checked to be the primary one
   with rows left out, and the association of position with each column a reviewer sees
   and each column of the key is measured by permutation. The same statistic on an order
   sorted by that column is the control. The p-values are reported and not gated: the
   order is issued and would not be redrawn.
3. **Redaction was checked page by page, not for consistency.** The view must be the
   issued text with a front part removed, applying it twice must change nothing, an item
   on both sheets must read the same on both, and a file in both packets must be the same
   file.
4. **A scan image was checked by hash only.** With the packets at hand every image is
   parsed: chunk checksums, no text, time or EXIF chunk, no arm name and no local path in
   the bytes. Every page and handout is searched for a local path and for a value of the
   key's arm, cell, category and stratum columns.
5. **A packet was a directory.** `archive` writes it as one tar file whose bytes depend
   on the files only; the receipt holds one hash per packet (no per-page hash, D102).
   `unpack` refuses a member that leaves the directory, a link, and a packet that does not
   verify.

This script opens `sheets/key.csv` (order statistics, and the values searched for in a
packet). It writes aggregates only: no item id, no code, no count of codes, no per-item
label. Placeholder sheets are written in a temporary directory under an id that starts
with `dryrun_`, which the intake checker refuses in the repository's verdict directory.
No file of `fp_protocol.INSTRUMENT_FILES` and no issued file is edited.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib.util
import io
import json
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_packet_completion.py"
SCHEMA = "malha-v22-fp-packet-completion-1"
SHEET_SCHEMA_ID = "malha-v22-fp-answer-sheet-1"
DECISION = "D144"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/packet_completion"
SHEET_SCHEMA = f"{OUT_DIR}/ANSWER_SHEET_SCHEMA.json"
OFFLINE = f"{OUT_DIR}/OFFLINE_CHECKS.json"
OFFLINE_MD = f"{OUT_DIR}/OFFLINE_CHECKS.md"
LIVE = f"{OUT_DIR}/LIVE_PACKET_CHECKS.json"
LIVE_MD = f"{OUT_DIR}/LIVE_PACKET_CHECKS.md"
README = f"{OUT_DIR}/README.md"
KEY = FP / "sheets" / "key.csv"

DRY_ID = "dryrun_packet_completion"
DRY_DATE = "2000-01-01"
LABEL = ("DRY RUN placeholder written by scripts/fp_packet_completion.py; not a verdict, "
         "not a judgment")
N_PERM = 2000
PERM_SEED = "malha-v22-fp-packet-completion-order-1"
ISSUED_COLS = ["pool", "noise", "claimed_class", "seed"]        # what a reviewer sees
KEY_COLS = ["arm", "cell", "category", "origin", "reliability_subsample"]
KEY_VALUE_COLS = ["arm", "cell", "category", "stratum"]         # searched for in a packet
PNG_SIG = b"\x89PNG\r\n\x1a\n"
PNG_ALLOWED = {"IHDR", "PLTE", "IDAT", "IEND", "tRNS", "gAMA", "sRGB", "pHYs", "bKGD", "sBIT"}
PNG_METADATA = {"tEXt", "zTXt", "iTXt", "eXIf", "tIME"}
LOCAL_PATH = re.compile(r"/(?:home|Users|tmp|root|mnt|var)/[\w.-]+")
TEXT_SUFFIXES = (".html", ".md", ".json", ".txt", ".csv")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha(p.read_bytes())


# ---------------------------------------------------------------------------
# 1. the answer sheet as a schema
# ---------------------------------------------------------------------------
def answer_sheet_schema() -> dict:
    C = _load("check_v22_fp_verdicts")
    codes = "|".join(re.escape(c) for c in C.CODES)
    text = {"type": "string"}
    row = {c: text for c in C.SHEET_COLUMNS}
    date = r"^\s*\d{4}-\d{2}-\d{2}\s*$"
    base = {"type": "object", "required": C.SHEET_COLUMNS, "additionalProperties": False}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": SHEET_SCHEMA_ID,
        "title": "A filed answer sheet of the false-positive hand audit, and its attestation",
        "description": (
            "A sheet is the issued CSV with five columns filled by a person. Every cell is "
            "text. A row is either not judged (empty verdict) or judged (a code of the "
            "codebook, the auditor, an ISO date and what was opened). This file is generated "
            "from the constants of scripts/check_v22_fp_verdicts.py; that script stays the "
            "intake check. The schema states the form; it holds no verdict."),
        "x-generated-by": SCRIPT, "x-decision": DECISION,
        "x-derived-from": {
            "scripts/check_v22_fp_verdicts.py": _sha_file(REPO / "scripts/check_v22_fp_verdicts.py"),
            "scripts/build_v22_fp_audit.py": _sha_file(REPO / "scripts/build_v22_fp_audit.py")},
        "x-columns-in-order": C.SHEET_COLUMNS,
        "x-issued-columns": C.ISSUED, "x-filled-columns": C.FILLED,
        "type": "object", "required": ["columns", "rows"], "additionalProperties": False,
        "properties": {
            "columns": {"const": C.SHEET_COLUMNS},
            "rows": {"type": "array", "items": {"$ref": "#/$defs/row"}},
            "attestation": {"$ref": "#/$defs/attestation"}},
        "$defs": {
            "row": {"oneOf": [{"$ref": "#/$defs/row_not_judged"},
                              {"$ref": "#/$defs/row_judged"}]},
            "row_not_judged": {**base, "properties": {**row, "verdict": {
                "type": "string", "pattern": r"^\s*$"}}},
            "row_judged": {**base, "properties": {
                **row,
                "verdict": {"type": "string", "pattern": rf"^\s*(?:{codes})\s*$"},
                "auditor": {"type": "string", "pattern": r"^\s*[A-Za-z0-9_.-]+\s*$"},
                "date": {"type": "string", "pattern": date},
                "evidence_checked": {"type": "string", "pattern": r"\S"}}},
            "attestation": {
                "type": "object", "required": C.ATTEST_KEYS,
                "properties": {
                    "auditor": {"type": "string", "pattern": r"^[A-Za-z0-9_.-]+$"},
                    "sheet": {"enum": sorted(C.SHEETS)},
                    "sheet_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                    "judged_by_a_person": {"const": True},
                    "opened_key_or_truth_before_finishing": {"type": "boolean"},
                    "model_assistance": {"type": "string", "pattern": r"\S"},
                    "read_a_claim_outside_the_blind_view": {"type": "boolean"},
                    "signed_on": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}}},
        },
        "x-cross-checks": [
            "the rows are the rows of one issued sheet, in the issued order, none twice",
            "every issued column of every row is byte for byte the issued value",
            "a judged row's auditor is the file name without `.csv`",
            "the file name does not name a model or a program",
            ("a sheet with a judged row has `<auditor>.attest.json` beside it; its auditor is "
            "the file name, its sheet and sheet_sha256 are the issued sheet's"),
            "a dry-run or fixture id is refused in the repository's verdict directory",
        ],
        "x-stricter-than-the-intake-check": [
            ("attestation: the two yes/no answers must be booleans and model_assistance a "
            "non-empty string; the intake check accepts any non-null value and warns"),
            "attestation: auditor must match the id pattern before it is compared",
        ],
        "x-not-in-the-schema": (
            "the warnings W01-W10 of the intake check: they are questions for the auditor "
            "and reject nothing"),
    }


def _type_ok(v, t: str) -> bool:
    return {"string": isinstance(v, str), "object": isinstance(v, dict),
            "array": isinstance(v, list), "boolean": isinstance(v, bool),
            "null": v is None}[t]


def schema_errors(v, s: dict, root: dict, at: str = "$") -> list[str]:
    """The part of JSON Schema this file uses: $ref to $defs, type, const, enum, pattern,
    required, properties, additionalProperties false, items, oneOf."""
    if "$ref" in s:
        return schema_errors(v, root["$defs"][s["$ref"].rsplit("/", 1)[1]], root, at)
    errs = []
    unknown = {k for k in s if not k.startswith(("$", "x-"))} - {
        "type", "const", "enum", "pattern", "required", "properties", "additionalProperties",
        "items", "oneOf", "title", "description"}
    if unknown:
        raise ValueError(f"schema keyword not supported here: {sorted(unknown)}")
    if "oneOf" in s:
        n = sum(not schema_errors(v, alt, root, at) for alt in s["oneOf"])
        if n != 1:
            errs.append(f"{at}: matches {n} of {len(s['oneOf'])} alternatives, not one")
    if "type" in s and not _type_ok(v, s["type"]):
        return errs + [f"{at}: not a {s['type']}"]
    if "const" in s and not (v == s["const"] and type(v) is type(s["const"])):
        errs.append(f"{at}: not the required value")
    if "enum" in s and v not in s["enum"]:
        errs.append(f"{at}: not one of the allowed values")
    if "pattern" in s and isinstance(v, str) and not re.search(s["pattern"], v):
        errs.append(f"{at}: does not match the pattern")
    if isinstance(v, dict):
        errs += [f"{at}: `{k}` is missing or null" for k in s.get("required", [])
                 if v.get(k) is None]
        props = s.get("properties", {})
        if s.get("additionalProperties") is False:
            errs += [f"{at}: `{k}` is not a column" for k in v if k not in props]
        for k, sub in props.items():
            if v.get(k) is not None:
                errs += schema_errors(v[k], sub, root, f"{at}.{k}")
    if isinstance(v, list) and "items" in s:
        for i, x in enumerate(v):
            errs += schema_errors(x, s["items"], root, f"{at}[{i}]")
    return errs


def sheet_problems(path: Path, schema: dict | None = None) -> list[str]:
    """Errors of one filed sheet under the schema and its cross-checks. Reads the filed
    sheet, its attestation and the issued sheets; never the key."""
    C = _load("check_v22_fp_verdicts")
    schema = schema or answer_sheet_schema()
    stem = path.stem
    cols, rows = C.read_csv(path)
    if cols != C.SHEET_COLUMNS:
        return ["the columns are not the issued columns in the issued order"]
    if any(None in r or None in r.values() for r in rows):
        return ["a line has more or fewer cells than the header"]
    doc = {"columns": cols, "rows": rows}
    errs = schema_errors(doc, schema, schema)
    judged = [r for r in rows if r["verdict"].strip()]
    if C.looks_like_a_model(stem):
        errs.append("the file name names a model or a program")
    if stem.startswith(C.REHEARSAL_PREFIXES) and path.parent.resolve() == C.VERDICTS.resolve():
        errs.append("a dry-run or fixture id in the repository's verdict directory")
    issued = C.issued_sheets()
    ids = [r["fp_id"] for r in rows]
    if len(set(ids)) != len(ids):
        errs.append("an item appears twice")
    sheet = next((n for n, s in issued.items() if set(ids) == set(s["rows"])), None)
    if sheet is None:
        return errs + ["the rows are not the rows of an issued sheet"]
    src = issued[sheet]
    if ids != src["order"]:
        errs.append("the rows are not in the issued order")
    if any(r[c] != src["rows"][r["fp_id"]][c] for r in rows for c in C.ISSUED
           if r["fp_id"] in src["rows"]):
        errs.append("an issued column was altered")
    if any(r["auditor"].strip() != stem for r in judged):
        errs.append("a judged row's auditor is not the file name")
    if judged:
        ap = path.with_name(f"{stem}.attest.json")
        if not ap.is_file():
            return errs + ["a judged sheet has no attestation"]
        try:
            att = json.loads(ap.read_text())
        except json.JSONDecodeError:
            return errs + ["the attestation is not JSON"]
        if not isinstance(att, dict):
            return errs + ["the attestation is not an object"]
        errs += schema_errors(att, schema["$defs"]["attestation"], schema, "attestation")
        if att.get("auditor") != stem:
            errs.append("the attestation's auditor is not the file name")
        if att.get("sheet") != sheet or att.get("sheet_sha256") != src["sha256"]:
            errs.append("the attestation is not about the issued sheet")
    return errs


def _write_csv(path: Path, cols: list[str], rows: list[dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    path.write_text(buf.getvalue())


def _placeholder(root: Path, sheet: str, who: str = DRY_ID) -> tuple[Path, Path]:
    """The issued sheet filled with placeholder codes (a hash of a fixed string and the
    item id) and a filled attestation, in `root`."""
    C = _load("check_v22_fp_verdicts")
    p, att = C.write_template(who, sheet, root)
    cols, rows = C.read_csv(p)
    for r in rows:
        n = int(_sha(f"{PERM_SEED}|placeholder|{r['fp_id']}".encode())[:8], 16)
        r.update({"verdict": C.CODES[n % len(C.CODES)], "evidence_checked": LABEL,
                  "auditor": who, "date": DRY_DATE, "notes": LABEL})
    _write_csv(p, cols, rows)
    a = json.loads(att.read_text())
    a.update({"judged_by_a_person": True,      # the form needs it; model_assistance says what this is
              "opened_key_or_truth_before_finishing": False, "model_assistance": LABEL,
              "read_a_claim_outside_the_blind_view": False, "signed_on": DRY_DATE})
    att.write_text(json.dumps(a, indent=1) + "\n")
    return p, att


def _sheet_defects() -> list[tuple[str, str, object]]:
    """(id, what, edit). An edit takes (csv path, attestation path) and may return the path
    of the file to check when it renames it."""
    C = _load("check_v22_fp_verdicts")

    def rows_edit(fn, cols_fn=None):
        def edit(p: Path, _att: Path):
            cols, rows = C.read_csv(p)
            rows = fn(rows) or rows
            _write_csv(p, cols_fn(cols) if cols_fn else cols, rows)
        return edit

    def cell(col, value):
        def fn(rows):
            rows[0][col] = value(rows[0][col]) if callable(value) else value
        return rows_edit(fn)

    def att_edit(fn):
        def edit(_p: Path, att: Path):
            a = json.loads(att.read_text())
            fn(a)
            att.write_text(json.dumps(a))
        return edit

    def rename(new):
        def edit(p: Path, att: Path):
            cols, rows = C.read_csv(p)
            for r in rows:
                r["auditor"] = new
            q = p.with_name(f"{new}.csv")
            _write_csv(q, cols, rows)
            a = json.loads(att.read_text())
            a["auditor"] = new
            p.with_name(f"{new}.attest.json").write_text(json.dumps(a))
            p.unlink()
            att.unlink()
            return q
        return edit

    def with_extra(rows):
        for r in rows:
            r["origin"] = ""

    other = {"primary": "reliability", "reliability": "primary"}
    return [
        ("S01", "a column removed", rows_edit(lambda r: None, lambda c: c[:-1])),
        ("S02", "a column added", rows_edit(with_extra, lambda c: c + ["origin"])),
        ("S03", "two columns exchanged",
         rows_edit(lambda r: None, lambda c: c[:-2] + [c[-1], c[-2]])),
        ("S04", "a code outside the codebook", cell("verdict", "plausible")),
        ("S05", "a judged row without a date", cell("date", "")),
        ("S06", "a date that is not YYYY-MM-DD", cell("date", "01/01/2000")),
        ("S07", "a judged row that does not say what was opened", cell("evidence_checked", " ")),
        ("S08", "a judged row under another auditor's id", cell("auditor", "someone_else")),
        ("S09", "a row removed", rows_edit(lambda r: r[1:])),
        ("S10", "a row twice", rows_edit(lambda r: r + [r[0]])),
        ("S11", "two rows exchanged", rows_edit(lambda r: [r[1], r[0]] + r[2:])),
        ("S12", "one character added to an issued claim", cell("detail", lambda v: v + " ")),
        ("S13", "an issued citation altered", cell("citations", lambda v: v + "x")),
        ("S14", "an item id that is not on the sheet", cell("fp_id", "0" * 12)),
        ("S15", "no attestation beside a judged sheet", lambda p, att: att.unlink()),
        ("S16", "an attestation with an answer left null",
         att_edit(lambda a: a.update(model_assistance=None))),
        ("S17", "an attestation that does not say a person judged",
         att_edit(lambda a: a.update(judged_by_a_person=False))),
        ("S18", "an attestation about the other sheet", att_edit(lambda a: a.update(
            sheet=other[a["sheet"]], sheet_sha256=C.issued_sheets()[other[a["sheet"]]]["sha256"]))),
        ("S19", "an attestation signed on something that is not a date",
         att_edit(lambda a: a.update(signed_on="yesterday"))),
        ("S20", "an attestation that is not JSON", lambda p, att: att.write_text("{")),
        ("S21", "an attestation under another id",
         att_edit(lambda a: a.update(auditor="someone_else"))),
        ("S22", "a file named after a model", rename("gpt_rater")),
        ("S23", "the placeholder sheet taken to be in the repository's verdict directory",
         "as_repository"),
    ]


def schema_controls() -> dict:
    """A blank sheet and a placeholder sheet must pass the schema and the intake check;
    every defect must be refused by both. No code and no count of codes is kept."""
    C = _load("check_v22_fp_verdicts")
    schema = answer_sheet_schema()
    issued, evidence = C.issued_sheets(), C.load_evidence()
    out = {}
    for sheet in sorted(C.SHEETS):
        with tempfile.TemporaryDirectory(prefix="fp_sheet_") as td:
            t = Path(td)

            def both(p: Path) -> tuple[bool, bool]:
                return (not sheet_problems(p, schema),
                        not C.check_file(p, issued, evidence)["errors"])

            blank = C.write_template(DRY_ID, sheet, t / "blank")[0]
            filled = _placeholder(t / "filled", sheet)[0]
            accepted = [{"what": "the issued sheet, nothing filled", **dict(zip(
                            ("schema_accepts", "intake_check_accepts"), both(blank)))},
                        {"what": "every row filled with a placeholder code and the label",
                         **dict(zip(("schema_accepts", "intake_check_accepts"), both(filled)))}]
            refused = []
            for kid, what, edit in _sheet_defects():
                d = t / kid
                p, att = _placeholder(d, sheet)
                if edit == "as_repository":
                    keep = C.VERDICTS
                    C.VERDICTS = d
                    try:
                        s_ok, c_ok = both(p)
                    finally:
                        C.VERDICTS = keep
                else:
                    moved = edit(p, att)
                    s_ok, c_ok = both(moved if isinstance(moved, Path) else p)
                refused.append({"id": kid, "defect": what, "schema_refuses": not s_ok,
                                "intake_check_refuses": not c_ok})
            n_rows = len(issued[sheet]["order"])
        out[sheet] = {
            "n_rows": n_rows, "accepted": accepted, "defects": refused,
            "n_defects": len(refused),
            "n_defects_refused_by_both": sum(r["schema_refuses"] and r["intake_check_refuses"]
                                             for r in refused),
            "ok": all(a["schema_accepts"] and a["intake_check_accepts"] for a in accepted)
            and all(r["schema_refuses"] and r["intake_check_refuses"] for r in refused)}
    return {"placeholder_id": DRY_ID, "label_on_every_filled_row": LABEL,
            "written_in": "a temporary directory, deleted",
            "sheets": out, "ok": all(s["ok"] for s in out.values())}


# ---------------------------------------------------------------------------
# 2. the order of the items
# ---------------------------------------------------------------------------
def _ranks(values: list) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    r = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _between(pos: list[float], labels: list) -> float:
    """Sum over groups of n * (mean position - overall mean)^2."""
    mean = sum(pos) / len(pos)
    tot: dict = {}
    for p, g in zip(pos, labels):
        s = tot.setdefault(g, [0.0, 0])
        s[0] += p
        s[1] += 1
    return sum(n * (s / n - mean) ** 2 for s, n in tot.values())


def _covariance(pos: list[float], x: list[float]) -> float:
    mp, mx = sum(pos) / len(pos), sum(x) / len(x)
    return abs(sum((p - mp) * (v - mx) for p, v in zip(pos, x)))


def _perm(n: int, k: int) -> list[int]:
    """Permutation k of range(n): a hash rank, so it is the same on every machine."""
    return sorted(range(n), key=lambda i: hashlib.sha256(
        f"{PERM_SEED}|{k}|{i}".encode()).digest())


def association(positions: list[int], values: list[str], numeric: bool) -> dict:
    """Permutation p-value of the association between position and a column."""
    n = len(positions)
    pos = [float(p) for p in positions]
    if len(set(values)) < 2:
        return {"n_values": len(set(values)), "p": None, "note": "one value; nothing to test"}
    if numeric:
        x = _ranks([float(v) for v in values])
        stat = lambda q: _covariance(q, x)
    else:
        stat = lambda q: _between(q, values)
    obs = stat(pos)
    ge = sum(stat([pos[i] for i in _perm(n, k)]) >= obs - 1e-9 for k in range(N_PERM))
    return {"n_values": len(set(values)),
            "statistic": ("absolute rank covariance" if numeric
                          else "between-group sum of squares of position"),
            "p": round((1 + ge) / (1 + N_PERM), 4)}


def _sampling_seed() -> str:
    src = (REPO / "scripts" / "build_v22_fp_audit.py").read_text()
    return re.search(r'^SAMPLING_SEED = "([^"]+)"', src, re.MULTILINE).group(1)


def hash_order(ids: list[str], seed: str) -> list[str]:
    return sorted(ids, key=lambda i: hashlib.sha256(f"{seed}|order|{i}".encode()).hexdigest())


def randomization() -> dict:
    C = _load("check_v22_fp_verdicts")
    P = _load("fp_protocol")
    E = _load("build_v22_fp_evidence")
    _c, prim = C.read_csv(C.SHEETS["primary"])
    _c, rel = C.read_csv(C.SHEETS["reliability"])
    ids = [r["fp_id"] for r in prim]
    seed = _sampling_seed()
    by_id = {r["fp_id"]: r for r in prim}
    rel_ids = [r["fp_id"] for r in rel]
    structure = {
        "primary_positions_are_1_to_n_in_file_order":
            [r["audit_order"] for r in prim] == [str(k) for k in range(1, len(prim) + 1)],
        "primary_order_is_the_hash_rank_of_the_item_ids": hash_order(ids, seed) == ids,
        "no_item_twice": len(set(ids)) == len(ids),
        "reliability_rows_are_primary_rows_unchanged":
            all(i in by_id and r == by_id[i] for i, r in zip(rel_ids, rel)),
        "reliability_order_is_the_primary_order_with_rows_left_out":
            rel_ids == [i for i in ids if i in set(rel_ids)],
        "each_packet_lists_its_items_in_the_issued_order": all(
            [e["fp_id"] for e in sorted(P.role_evidence(role), key=E.sheet_name)]
            == C.issued_sheets()[sheet]["order"] for role, sheet in P.PACKET_ROLES.items()),
    }
    controls = [
        {"id": "O01", "what": "the hash rank under another seed string is another order",
         "detected": hash_order(ids, seed + "x") != ids},
        {"id": "O02", "what": "two neighbouring items exchanged: no longer the hash rank",
         "detected": hash_order(ids, seed) != [ids[1], ids[0]] + ids[2:]},
        {"id": "O03", "what": "the items sorted by id: not the hash rank",
         "detected": hash_order(ids, seed) != sorted(ids)},
    ]
    with KEY.open(newline="") as f:
        key = {r["fp_id"]: r for r in csv.DictReader(f)}
    for r in key.values():
        r["origin"] = "pre-pass" if r["category"] == "inherited_prepass" else "other"
    positions = list(range(1, len(ids) + 1))
    cols = [(c, "sheet", [by_id[i][c] for i in ids]) for c in ISSUED_COLS] \
        + [(c, "key", [key[i][c] for i in ids]) for c in KEY_COLS]
    assoc = []
    for name, src, vals in cols:
        numeric = name == "seed"
        a = association(positions, vals, numeric)
        row = {"column": name, "from": src, **a}
        if a["p"] is not None:
            keyf = ((lambda i, v=vals: float(v[i])) if numeric
                    else (lambda i, v=vals: v[i]))
            order = sorted(range(len(ids)), key=keyf)        # stable: ties keep the issued order
            srt = [0] * len(ids)
            for rank, i in enumerate(order, 1):
                srt[i] = rank
            row["control_p_when_sorted_by_this_column"] = association(srt, vals, numeric)["p"]
            row["control_detected"] = row["control_p_when_sorted_by_this_column"] < 0.01
        assoc.append(row)
    tested = [a for a in assoc if a["p"] is not None]
    return {
        "n_items": len(ids), "n_reliability_items": len(rel_ids),
        "order_rule": "rank of sha256(SAMPLING_SEED|order|item id), D064",
        "structure": structure, "structure_controls": controls,
        "association_of_position_with_a_column": assoc,
        "n_permutations": N_PERM,
        "permutations": "hash ranks of a fixed string, so every machine draws the same ones",
        "p_values_are": ("reported, not gated: the order was issued before this check "
                         "existed and is not redrawn on a small p; with "
                         f"{len(tested)} columns tested a p below 0.05 is expected by chance "
                         "in some runs of such a table"),
        "n_columns_tested": len(tested),
        "n_columns_with_p_below_0_05": sum(a["p"] < 0.05 for a in tested),
        "ok": all(structure.values()) and all(c["detected"] for c in controls)
        and all(a["control_detected"] for a in tested),
    }


# ---------------------------------------------------------------------------
# 3. the redaction, everywhere a reviewer reads
# ---------------------------------------------------------------------------
def redaction() -> dict:
    V = _load("fp_blind_view")
    P = _load("fp_protocol")
    sets, wrapper_prefix, plain = {}, None, None
    for name, src in V.SOURCES.items():
        rows = V.read_issued(src)
        view = V.read_issued(REPO / V.OUT_DIR / name)
        bad = {"not_a_tail_of_the_issued_text": 0, "changed_by_a_second_pass": 0,
               "wrapper_word_left": 0, "another_column_differs": 0, "committed_view_differs": 0}
        for r, v in zip(rows, view):
            d = V.blind_detail(r["detail"])
            bad["not_a_tail_of_the_issued_text"] += not r["detail"].endswith(d)
            bad["changed_by_a_second_pass"] += V.blind_detail(d) != d
            bad["wrapper_word_left"] += V.scan(d)
            bad["another_column_differs"] += any(v[c] != r[c] for c in V.ISSUED if c != "detail")
            bad["committed_view_differs"] += v["detail"] != d
            if d != r["detail"] and d.strip() and wrapper_prefix is None:
                wrapper_prefix = r["detail"][:len(r["detail"]) - len(d)]
            if d == r["detail"] and plain is None:
                plain = d
        sets[name] = {"n_rows": len(rows), "n_rows_in_the_committed_view": len(view), **bad,
                      "ok": len(rows) == len(view) and not any(bad.values())}
    prim = {r["fp_id"]: r for r in V.read_issued(REPO / V.OUT_DIR / "sheet_primary.csv")}
    rel = V.read_issued(REPO / V.OUT_DIR / "sheet_reliability.csv")
    both_sheets = {"n_items_on_both": len(rel),
                   "n_reading_differently": sum(prim.get(r["fp_id"]) != r for r in rel)}
    want = {role: P.expected_packet(role) for role in P.PACKET_ROLES}
    own = {"HANDOUT.md", "index.html"}
    shared = sorted((set(want["first"]) & set(want["second"])) - own)
    packets = {
        "n_files_expected_in_both_packets": len(shared),
        "n_with_different_expected_bytes": sum(want["first"][k] != want["second"][k]
                                               for k in shared),
        "n_files_of_the_second_packet_not_in_the_first":
            len(set(want["second"]) - set(want["first"]) - own),
        "files_each_packet_has_of_its_own": sorted(own)}
    hand = {role: {"wrapper_word": V.scan(P.handout(role)),
                   "arm_or_model_name": any(t.casefold() in P.handout(role).casefold()
                                            for t in _load("fp_review")._arm_tokens())}
            for role in P.PACKET_ROLES}
    if wrapper_prefix is None or plain is None:
        raise SystemExit("no row with a wrapper, or none without: the controls cannot be built")
    put_back = wrapper_prefix + plain
    controls = [
        {"id": "V01", "what": "a wrapper put in front of a claim that has none is seen",
         "detected": V.scan(put_back)},
        {"id": "V02", "what": "and removed again: the view of it is the claim as it was",
         "detected": V.blind_detail(put_back) == plain},
        {"id": "V03", "what": "the same wrapper in the middle of a page is seen",
         "detected": V.scan("text before\n" + put_back + "\ntext after")},
        {"id": "V04", "what": "a claim without a wrapper is not reported as having one",
         "detected": not V.scan(plain)},
    ]
    return {"view": V.VIEW, "sheets": sets, "an_item_on_both_sheets": both_sheets,
            "the_two_packets": packets, "handouts": hand, "controls": controls,
            "not_recorded": "which rows carried a wrapper, how many, or any claim text",
            "ok": all(s["ok"] for s in sets.values())
            and not both_sheets["n_reading_differently"]
            and not packets["n_with_different_expected_bytes"]
            and not packets["n_files_of_the_second_packet_not_in_the_first"]
            and not any(v for h in hand.values() for v in h.values())
            and all(c["detected"] for c in controls)}


# ---------------------------------------------------------------------------
# 4. a scan image's bytes, and what a packet's text may not hold
# ---------------------------------------------------------------------------
def png_report(data: bytes, tokens: list[str]) -> dict:
    """Chunk types and what is wrong with a PNG as a blind exhibit."""
    problems, types = [], []
    if data[:8] != PNG_SIG:
        return {"chunks": [], "problems": ["not a PNG"]}
    i = 8
    while i + 12 <= len(data):
        n = int.from_bytes(data[i:i + 4], "big")
        t = data[i + 4:i + 8]
        body, crc = data[i + 8:i + 8 + n], data[i + 8 + n:i + 12 + n]
        if len(crc) != 4 or zlib.crc32(t + body) != int.from_bytes(crc, "big"):
            problems.append("a chunk checksum is wrong")
            break
        types.append(t.decode("latin1"))
        i += 12 + n
        if t == b"IEND":
            break
    if not types or types[0] != "IHDR" or types[-1] != "IEND":
        problems.append("does not run from IHDR to IEND")
    if i != len(data) and "a chunk checksum is wrong" not in problems:
        problems.append("bytes after the end of the image")
    if set(types) & PNG_METADATA:
        problems.append("a text, time or EXIF chunk")
    if set(types) - PNG_ALLOWED - PNG_METADATA:
        problems.append("a chunk type outside the allowed list")
    if any(t.encode() in data for t in tokens):
        problems.append("an arm or model name in the bytes")
    if LOCAL_PATH.search(data.decode("latin1")):
        problems.append("a local path in the bytes")
    return {"chunks": types, "problems": problems}


def _png_chunk(kind: bytes, body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + kind + body + zlib.crc32(kind + body).to_bytes(4, "big")


def png_with_text(data: bytes, text: bytes) -> bytes:
    """The image with a tEXt chunk put before IEND, checksums right."""
    end = data.rindex(b"IEND") - 4
    return data[:end] + _png_chunk(b"tEXt", b"Comment\0" + text) + data[end:]


def key_values() -> list[str]:
    with KEY.open(newline="") as f:
        rows = list(csv.DictReader(f))
    return sorted({r[c] for r in rows for c in KEY_VALUE_COLS if len(r[c]) >= 4})


def text_report(text: str, values: list[str], extra_paths: list[str]) -> list[str]:
    V = _load("fp_blind_view")
    plain = html.unescape(text)
    out = []
    if V.scan(plain):
        out.append("a wrapper word")
    if any(v in plain for v in values):
        out.append("a value of the key")
    if LOCAL_PATH.search(plain) or any(p in plain for p in extra_paths):
        out.append("a local path")
    return out


def packet_content(role: str, packet: Path) -> dict:
    """Every file of a built packet beyond its hash."""
    P = _load("fp_protocol")
    V = _load("fp_blind_view")
    R = _load("fp_review")
    E = _load("build_v22_fp_evidence")
    toks, values = R._arm_tokens(), key_values()
    scans = sorted(packet.glob("scans/*/*.png"))
    chunk_types: dict[str, int] = {}
    png_bad: dict[str, int] = {}
    for p in scans:
        rep = png_report(p.read_bytes(), toks)
        for t in set(rep["chunks"]):
            chunk_types[t] = chunk_types.get(t, 0) + 1
        for x in rep["problems"]:
            png_bad[x] = png_bad.get(x, 0) + 1
    text_bad: dict[str, int] = {}
    texts = [p for p in sorted(packet.rglob("*")) if p.is_file() and p.suffix in TEXT_SUFFIXES]
    for p in texts:
        for x in text_report(p.read_text(), values, [str(REPO), str(packet.resolve())]):
            text_bad[x] = text_bad.get(x, 0) + 1
    shown = V.shown_sheets("sample")
    not_view = 0
    evs = P.role_evidence(role)
    for e in evs:
        name = E.sheet_name(e)
        page = packet / (name[:-3] + ".html")
        not_view += not page.is_file() or html.escape(shown[name]) not in page.read_text()
    other = sorted(str(p.relative_to(packet)) for p in packet.rglob("*") if p.is_file()
                   and p.suffix not in TEXT_SUFFIXES + (".png",))
    links = sum(p.is_symlink() for p in packet.rglob("*"))
    return {"n_scan_images": len(scans), "n_text_files": len(texts),
            "n_images_with_chunk_type": dict(sorted(chunk_types.items())),
            "n_images_with": dict(sorted(png_bad.items())),
            "n_text_files_with": dict(sorted(text_bad.items())),
            "n_key_values_searched_for": len(values),
            "n_pages": len(evs), "n_pages_not_the_blind_view": not_view,
            "n_files_of_another_kind": len(other), "n_links": links,
            "ok": not (png_bad or text_bad or not_view or other or links) and bool(scans)}


# ---------------------------------------------------------------------------
# 5. one file per packet
# ---------------------------------------------------------------------------
def write_archive(packet: Path, out: Path) -> dict:
    """A tar file whose bytes depend on the names and bytes of the packet's files only: no
    time, owner or mode of the directory it was read from, members in name order."""
    files = sorted(p for p in packet.rglob("*") if p.is_file() and not p.is_symlink())
    with out.open("wb") as fh, tarfile.open(fileobj=fh, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for p in files:
            ti = tarfile.TarInfo(f"packet/{p.relative_to(packet).as_posix()}")
            ti.size, ti.mtime, ti.mode = p.stat().st_size, 0, 0o644
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            with p.open("rb") as src:
                tf.addfile(ti, src)
    return {"n_members": len(files), "n_bytes": out.stat().st_size, "sha256": _sha_file(out)}


def unpack_archive(role: str, archive: Path, out: Path, sha256: str | None = None) -> dict:
    """Unpack into a new directory and verify the packet. Refuses a member that is not a
    plain file under `packet/`, and a packet the protocol's check refuses."""
    P = _load("fp_protocol")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; a packet is unpacked into a new directory")
    if sha256 is not None and _sha_file(archive) != sha256:
        return {"ok": False, "refused": "the archive is not the one with the stated hash"}
    try:
        with tarfile.open(archive, mode="r:") as tf:
            members = tf.getmembers()
            for m in members:
                parts = Path(m.name).parts
                if (not m.isfile() or m.name.startswith("/") or ".." in parts
                        or parts[:1] != ("packet",) or len(parts) < 2):
                    return {"ok": False, "refused": "a member is not a plain file of the packet"}
            out.mkdir(parents=True, exist_ok=True)
            for m in members:
                dst = out.joinpath(*Path(m.name).parts[1:])
                dst.parent.mkdir(parents=True, exist_ok=True)
                with tf.extractfile(m) as src, dst.open("wb") as fh:
                    shutil.copyfileobj(src, fh)
    except (tarfile.TarError, EOFError, OSError) as ex:
        return {"ok": False, "refused": f"not a readable tar file ({type(ex).__name__})"}
    r = P.packet_verify(role, out)
    return {"ok": r["ok"], "refused": None if r["ok"] else "the unpacked packet does not verify",
            "n_files": r["n_files_present"], "sha256_of_listing": r["sha256_of_listing"]}


def _tar_with(member_name: str, kind: bytes = tarfile.REGTYPE) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        ti = tarfile.TarInfo(member_name)
        ti.type = kind
        if kind == tarfile.SYMTYPE:
            ti.linkname = "/etc/hostname"
            tf.addfile(ti)
        else:
            ti.size = 1
            tf.addfile(ti, io.BytesIO(b"x"))
    return buf.getvalue()


def archive_controls(role: str, archive: Path, other_archive: Path, sha256: str, t: Path) -> list[dict]:
    """Archives that must be refused. `t` is a scratch directory."""
    out = []

    def case(kid, what, data: bytes | None, src: Path | None = None, stated: str | None = None):
        a = t / f"{kid}.tar"
        if data is not None:
            a.write_bytes(data)
        r = unpack_archive(role, src or a, t / f"{kid}_out", stated)
        out.append({"id": kid, "damage": what, "refused": not r["ok"]})
        shutil.rmtree(t / f"{kid}_out", ignore_errors=True)
        a.unlink(missing_ok=True)

    data = archive.read_bytes()
    mid = len(data) // 2
    flipped = data[:mid] + bytes([data[mid] ^ 1]) + data[mid + 1:]
    case("A01", "one bit of the archive changed, the stated hash given", flipped, stated=sha256)
    case("A02", "the same archive with no hash given: the packet check must refuse it", flipped)
    case("A03", "the archive cut in half", data[:mid])
    case("A04", "a member that leaves the directory", _tar_with("packet/../../escaped"))
    case("A05", "a member outside `packet/`", _tar_with("elsewhere/page.html"))
    case("A06", "a member that is a link", _tar_with("packet/link", tarfile.SYMTYPE))
    case("A07", "the other rater's archive", None, src=other_archive)
    with tempfile.TemporaryDirectory(dir=t) as td:
        extra = Path(td) / "p"
        ok = unpack_archive(role, archive, extra)
        (extra / "key.csv").write_text("fp_id,arm\n")
        write_archive(extra, t / "A08.tar")
        case("A08", "a well-formed archive of the packet with a key file added", None,
             src=t / "A08.tar")
        out.append({"id": "A00", "damage": "none: the archive as written (must be accepted)",
                    "refused": not ok["ok"]})
    return out


def content_controls(role: str, packet: Path) -> list[dict]:
    """Damage to a copy of a verified packet that the content check must report. `packet`
    is a scratch copy; it is restored after each case."""
    P = _load("fp_protocol")
    R = _load("fp_review")
    V = _load("fp_blind_view")
    E = _load("build_v22_fp_evidence")
    base = packet_content(role, packet)
    out = []
    img = min(packet.glob("scans/*/*.png"))
    pages = sorted(p for p in packet.glob("*.html") if p.name != "index.html")
    arm = max(R._arm_tokens(), key=len)

    def case(kid, what, p: Path, new: bytes, field: str, label: str):
        keep = p.read_bytes()
        p.write_bytes(new)
        try:
            r = packet_content(role, packet)
            v = P.packet_verify(role, packet)
        finally:
            p.write_bytes(keep)
        out.append({"id": kid, "damage": what,
                    "reported": bool(r[field].get(label, 0)) if isinstance(r[field], dict)
                    else r[field] != base[field],
                    "content_check_refuses": not r["ok"], "packet_check_refuses": not v["ok"]})

    raw = img.read_bytes()
    case("C01", "a text chunk naming an arm put into a scan image, checksums right", img,
         png_with_text(raw, arm.encode()), "n_images_with", "a text, time or EXIF chunk")
    case("C02", "a text chunk holding a local path", img,
         png_with_text(raw, b"/home/someone/pool/world"), "n_images_with",
         "a local path in the bytes")
    idat = raw.index(b"IDAT") + 8
    case("C03", "one bit of the image data changed", img,
         raw[:idat] + bytes([raw[idat] ^ 1]) + raw[idat + 1:], "n_images_with",
         "a chunk checksum is wrong")
    case("C04", "bytes appended after the image", img, raw + b"origin", "n_images_with",
         "bytes after the end of the image")
    page = pages[0]
    text = page.read_text()
    case("C05", "a local path written on a page", page,
         text.replace("</body>", "<p>/home/someone/pool</p></body>").encode(),
         "n_text_files_with", "a local path")
    case("C06", "a value of the key written on a page", page,
         text.replace("</body>", f"<p>{html.escape(key_values()[0])}</p></body>").encode(),
         "n_text_files_with", "a value of the key")
    case("C07", "a rule identifier written on a page", page,
         text.replace("</body>", "<p>MALHA-X1</p></body>").encode(),
         "n_text_files_with", "a wrapper word")
    # a page showing the committed evidence sheet instead of the blind view of it
    shown = V.shown_sheets("sample")
    for e in P.role_evidence(role):
        name = E.sheet_name(e)
        committed = (V.EVIDENCE_SHEETS["sample"] / name).read_text()
        if committed != shown[name]:
            p = packet / (name[:-3] + ".html")
            case("C08", "a page showing the claim as issued instead of the blind view", p,
                 p.read_text().replace(html.escape(shown[name]), html.escape(committed)).encode(),
                 "n_pages_not_the_blind_view", "")
            break
    else:
        out.append({"id": "C08", "damage": "no page of this packet differs from the issued "
                    "sheet; not run", "reported": False, "content_check_refuses": False,
                    "packet_check_refuses": False})
    after = packet_content(role, packet)
    out.append({"id": "C00", "damage": "none: the packet after every damage is undone "
                "(must be accepted)", "reported": after != base,
                "content_check_refuses": not after["ok"],
                "packet_check_refuses": not P.packet_verify(role, packet)["ok"]})
    return out


def live(packets: Path) -> dict:
    """The checks that need the two built packets (`fp_machine_dry_run.py packets --out`)."""
    P = _load("fp_protocol")
    man = json.loads((REPO / P.MANIFEST).read_text())
    roles, arch = {}, {}
    with tempfile.TemporaryDirectory(prefix="fp_live_", dir=str(packets.parent)) as td:
        t = Path(td)
        for role in P.PACKET_ROLES:
            d = packets / role
            v = P.packet_verify(role, d)
            want = man["packets"][role]
            a1 = write_archive(d, t / f"{role}.tar")
            # again from a copy with other times and another directory order
            cp = t / f"{role}_copy"
            for p in sorted((q for q in d.rglob("*") if q.is_file()), reverse=True):
                dst = cp / p.relative_to(d)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dst)
                os.utime(dst, (86400 * 365, 86400 * 365))
            a2 = write_archive(cp, t / f"{role}_again.tar")
            (t / f"{role}_again.tar").unlink()
            back = unpack_archive(role, t / f"{role}.tar", t / f"{role}_back", a1["sha256"])
            shutil.rmtree(t / f"{role}_back")
            arch[role] = a1
            roles[role] = {
                "sheet": P.PACKET_ROLES[role],
                "packet_check": {"ok": v["ok"], "n_files_present": v["n_files_present"],
                                 "sha256_of_listing": v["sha256_of_listing"],
                                 "sha256_of_listing_in_protocol_manifest":
                                     want["sha256_of_listing"]},
                "content": packet_content(role, d),
                "archive": {**a1, "format": "tar (USTAR), not compressed",
                            "same_bytes_from_a_copy_with_other_times_and_order":
                                a2["sha256"] == a1["sha256"],
                            "unpacked_again_it_verifies": back["ok"],
                            "unpacked_listing_equals_the_protocol_manifest":
                                back.get("sha256_of_listing") == want["sha256_of_listing"]},
                "_copy": cp}
        for role in P.PACKET_ROLES:
            other = "second" if role == "first" else "first"
            r = roles[role]
            cp = r.pop("_copy")
            r["content_controls"] = content_controls(role, cp)
            shutil.rmtree(cp)
            r["archive_controls"] = archive_controls(
                role, t / f"{role}.tar", t / f"{other}.tar", arch[role]["sha256"], t)
        first, second = packets / "first", packets / "second"
        shared = sorted(str(p.relative_to(second)) for p in second.rglob("*") if p.is_file()
                        and (first / p.relative_to(second)).is_file()
                        and p.name not in ("HANDOUT.md", "index.html", P.PACKET_FILE))
        cross = {"n_files_in_both_packets": len(shared),
                 "n_with_different_bytes": sum(
                     _sha_file(first / k) != _sha_file(second / k) for k in shared)}
    for r in roles.values():
        r["ok"] = role_ok(r)
    rec = {
        "schema": SCHEMA, "kind": "live_packet_checks", "status": "post_hoc",
        "decision": DECISION, "generated_by": f"{SCRIPT} live --packets <dir>",
        "evidential_status": (
            "a record that on one machine the two rater packets, built from regenerated worlds, "
            "passed the checks listed and that each listed damage was reported. It holds no "
            "verdict and no result about any arm; nobody read a packet"),
        "protocol_sha256": P.protocol_sha256(),
        "issued_pin_sha256": json.loads((REPO / P.PIN).read_text())["pin_sha256"],
        "observed_on": {"python": platform.python_version(), "system": platform.system(),
                        "machine": platform.machine()},
        "roles": roles, "a_file_in_both_packets": cross,
        "limits": (
            "one run on one machine. The archive hash is a function of the packet's files and "
            "of the tar header as Python's tarfile writes it; the scan images come from the "
            "regenerated worlds, so another machine gets the same archive only if its images "
            "are the ones the evidence recorded, which the packet check tests. The packets "
            "and archives are not committed; no per-page hash is recorded (D102). The search "
            "for names and paths in an image reads bytes, not pixels: what is printed on a "
            "scanned document is the evidence itself and is not searched"),
    }
    rec["ok"] = live_ok(rec)
    return rec


def role_ok(r: dict) -> bool:
    pc, a = r["packet_check"], r["archive"]
    cc, ac = r["content_controls"], r["archive_controls"]
    return bool(
        pc["ok"] and pc["sha256_of_listing"] == pc["sha256_of_listing_in_protocol_manifest"]
        and r["content"]["ok"]
        and a["same_bytes_from_a_copy_with_other_times_and_order"]
        and a["unpacked_again_it_verifies"] and a["unpacked_listing_equals_the_protocol_manifest"]
        and len(cc) >= 9 and len(ac) >= 9
        and all((c["reported"] and c["content_check_refuses"] and c["packet_check_refuses"])
                if c["id"] != "C00" else
                not (c["reported"] or c["content_check_refuses"] or c["packet_check_refuses"])
                for c in cc)
        and all(c["refused"] == (c["id"] != "A00") for c in ac))


def live_ok(rec: dict) -> bool:
    return bool(rec["roles"] and all(role_ok(r) and r["ok"] for r in rec["roles"].values())
                and rec["a_file_in_both_packets"]["n_files_in_both_packets"]
                and not rec["a_file_in_both_packets"]["n_with_different_bytes"])


def live_problems() -> list[str]:
    """Offline: the committed live record is about the protocol and pin as they are, its
    verdict is the verdict of what it lists, and its page is its rendering."""
    P = _load("fp_protocol")
    p = REPO / LIVE
    if not p.is_file():
        return []
    rec = json.loads(p.read_text())
    man = json.loads((REPO / P.MANIFEST).read_text())
    errs = []
    if rec.get("schema") != SCHEMA or rec.get("kind") != "live_packet_checks":
        return ["live record: unknown schema"]
    if rec.get("decision") != DECISION:
        errs.append(f"live record: recorded under {rec.get('decision')}; the script says {DECISION}")
    if rec.get("protocol_sha256") != P.protocol_sha256():
        errs.append("live record: recorded under another protocol hash; it is stale")
    if rec.get("issued_pin_sha256") != json.loads((REPO / P.PIN).read_text())["pin_sha256"]:
        errs.append("live record: recorded under another issued pin; it is stale")
    if sorted(rec.get("roles", {})) != sorted(P.PACKET_ROLES):
        errs.append("live record: does not cover both roles")
    else:
        for role, r in rec["roles"].items():
            want = man["packets"][role]
            if r["packet_check"]["sha256_of_listing"] != want["sha256_of_listing"] \
                    or r["packet_check"]["n_files_present"] != want["n_files"] \
                    or r["content"]["n_scan_images"] != want["n_scan_images"] \
                    or r["content"]["n_pages"] != want["n_pages"]:
                errs.append(f"live record: {role} is not the packet the manifest expects")
            if not re.fullmatch(r"[0-9a-f]{64}", str(r["archive"].get("sha256"))):
                errs.append(f"live record: {role} has no archive hash")
            if not role_ok(r) or not r.get("ok"):
                errs.append(f"live record: {role}: a check failed or a damage was not reported")
        if not live_ok(rec) or not rec.get("ok"):
            errs.append("live record: the recorded run did not pass")
    try:
        page = live_md(rec)
    except (KeyError, IndexError, TypeError):      # e.g. the roles list different controls
        page = None
        errs.append("live record: it cannot be rendered; an entry is missing")
    if page is not None and (not (REPO / LIVE_MD).is_file()
                             or (REPO / LIVE_MD).read_text() != page):
        errs.append(f"{LIVE_MD} is not the rendering of the record")
    return errs


# ---------------------------------------------------------------------------
# 6. the committed files
# ---------------------------------------------------------------------------
def offline() -> dict:
    P = _load("fp_protocol")
    rec = {
        "schema": SCHEMA, "kind": "offline_packet_checks", "status": "post_hoc",
        "decision": DECISION, "generated_by": SCRIPT,
        "evidential_status": (
            "checks of the form of the answer sheet, the order of the items and the "
            "redaction, computed from committed files. It holds no verdict, no guess and no "
            "result about any arm; nobody has judged anything"),
        "protocol_sha256": P.protocol_sha256(),
        "issued_pin_sha256": json.loads((REPO / P.PIN).read_text())["pin_sha256"],
        "answer_sheet": {"schema_file": SHEET_SCHEMA, "schema_id": SHEET_SCHEMA_ID,
                         "schema_sha256": _sha(_dump(answer_sheet_schema()).encode()),
                         **schema_controls()},
        "order": randomization(),
        "redaction": redaction(),
        "opens_the_key": "yes: order statistics only. No item id, code or label is written",
    }
    rec["ok"] = offline_ok(rec)
    return rec


def offline_ok(rec: dict) -> bool:
    a, o, r = rec["answer_sheet"], rec["order"], rec["redaction"]
    return bool(
        a["ok"] and all(s["ok"] and s["n_defects"] >= 20
                        and s["n_defects_refused_by_both"] == s["n_defects"]
                        for s in a["sheets"].values())
        and o["ok"] and all(o["structure"].values())
        and all(c["detected"] for c in o["structure_controls"])
        and all(x.get("control_detected", True)
                for x in o["association_of_position_with_a_column"])
        and r["ok"] and all(c["detected"] for c in r["controls"]))


def _yes(v, bad="NO") -> str:
    return "yes" if v else bad


def offline_md(rec: dict) -> str:
    a, o, r = rec["answer_sheet"], rec["order"], rec["redaction"]
    L = [f"# The blinded packet: answer sheet, order and redaction ({rec['decision']})", "",
         (f"Written by `{SCRIPT}`; do not edit. {rec['evidential_status'].capitalize()}."), "",
         f"- result: {'ok' if rec['ok'] else 'FAIL'}",
         f"- protocol hash: `{rec['protocol_sha256']}`", "",
         "## The answer sheet against its schema", "",
         (f"`{a['schema_file']}` is generated from the intake checker's constants. Placeholder "
          f"sheets are written under the id `{a['placeholder_id']}` in a temporary directory; "
          "the codes are a hash of a fixed string and the item id and none is kept."), "",
         ("| sheet | rows | blank sheet accepted by both | placeholder sheet accepted by both | "
         "defects tried | refused by the schema and by the intake check |"),
         "|---|---:|---|---|---:|---:|"]
    for name, s in a["sheets"].items():
        acc = [_yes(x["schema_accepts"] and x["intake_check_accepts"]) for x in s["accepted"]]
        L.append(f"| {name} | {s['n_rows']} | {acc[0]} | {acc[1]} | {s['n_defects']} | "
                 f"{s['n_defects_refused_by_both']} |")
    names = list(a["sheets"])
    L += ["", "| | defect | " + " | ".join(f"schema ({n})" for n in names) + " | "
          + " | ".join(f"intake check ({n})" for n in names) + " |",
          "|---|---|" + "---|" * (2 * len(names))]
    for n, d in enumerate(a["sheets"][names[0]]["defects"]):
        L.append(f"| {d['id']} | {d['defect']} | " + " | ".join(
            _yes(a["sheets"][s]["defects"][n]["schema_refuses"], "NOT REFUSED") for s in names)
            + " | " + " | ".join(
            _yes(a["sheets"][s]["defects"][n]["intake_check_refuses"], "NOT REFUSED")
            for s in names) + " |")
    L += ["", "\"yes\" in this table means refused.", "",
          "## The order of the items", "",
          (f"{o['n_items']} items on the primary sheet, {o['n_reliability_items']} on the "
          f"reliability sheet. Rule: {o['order_rule']}."), "",
          "| | holds |", "|---|---|"]
    L += [f"| {k.replace('_', ' ')} | {_yes(v)} |" for k, v in o["structure"].items()]
    L += ["", "| | control | detected |", "|---|---|---|"]
    L += [f"| {c['id']} | {c['what']} | {_yes(c['detected'])} |" for c in o["structure_controls"]]
    L += ["", (f"Association of an item's position with a column, by {o['n_permutations']} "
               f"permutations ({o['permutations']}). The p-values are {o['p_values_are']}."), "",
          ("| column | read from | values | p, issued order | p when sorted by the column "
          "(control) | control detected |"),
          "|---|---|---:|---:|---:|---|"]
    for x in o["association_of_position_with_a_column"]:
        if x["p"] is None:
            L.append(f"| `{x['column']}` | {x['from']} | {x['n_values']} | {x['note']} | | |")
        else:
            L.append(f"| `{x['column']}` | {x['from']} | {x['n_values']} | {x['p']:.4f} | "
                     f"{x['control_p_when_sorted_by_this_column']:.4f} | "
                     f"{_yes(x['control_detected'])} |")
    L += ["", (f"Columns tested: {o['n_columns_tested']}; with p below 0.05: "
          f"{o['n_columns_with_p_below_0_05']}."), "",
          "## The redaction", "",
          f"View `{r['view']}`. Not recorded: {r['not_recorded']}.", "",
          ("| sheet | rows | not a tail of the issued text | changed by a second pass | wrapper "
          "word left | another column differs | committed view differs |"),
          "|---|---:|---:|---:|---:|---:|---:|"]
    for name, s in r["sheets"].items():
        L.append(f"| `{name}` | {s['n_rows']} | {s['not_a_tail_of_the_issued_text']} | "
                 f"{s['changed_by_a_second_pass']} | {s['wrapper_word_left']} | "
                 f"{s['another_column_differs']} | {s['committed_view_differs']} |")
    b, k = r["an_item_on_both_sheets"], r["the_two_packets"]
    L += ["", (f"- items on both sheets: {b['n_items_on_both']}; reading differently on the "
          f"two: {b['n_reading_differently']}"),
          f"- files expected in both packets: {k['n_files_expected_in_both_packets']}; with "
          f"different expected bytes: {k['n_with_different_expected_bytes']}; files of the "
          f"second packet that the first lacks: "
          f"{k['n_files_of_the_second_packet_not_in_the_first']} (each packet has its own "
          + " and ".join(f"`{f}`" for f in k["files_each_packet_has_of_its_own"]) + ")",
          "- handouts with a wrapper word or an arm name: "
          + ", ".join(f"{role} {_yes(h['wrapper_word'] or h['arm_or_model_name'], 'no')}"
                      for role, h in r["handouts"].items()), "",
          "| | control | as expected |", "|---|---|---|"]
    L += [f"| {c['id']} | {c['what']} | {_yes(c['detected'])} |" for c in r["controls"]]
    return "\n".join(L) + "\n"


def live_md(rec: dict) -> str:
    o = rec["observed_on"]
    roles = list(rec["roles"])
    L = [f"# The two rater packets with real scan images: content and archive ({rec['decision']})",
         "", (f"Written by `{SCRIPT} live --packets <dir>`; do not edit. "
              f"{rec['evidential_status'].capitalize()}."), "",
         f"- result: {'ok' if rec['ok'] else 'FAIL'}",
         f"- observed with Python {o['python']}, {o['system']} {o['machine']}",
         f"- protocol hash: `{rec['protocol_sha256']}`",
         f"- {rec['limits']}", "",
         "## Content", "",
         ("| role | sheet | packet check | scan images | with a problem | text files | with a "
         "problem | pages | not the blind view | other files | links |"),
         "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for role, r in rec["roles"].items():
        c = r["content"]
        L.append(f"| {role} | {r['sheet']} | {_yes(r['packet_check']['ok'], 'FAIL')} | "
                 f"{c['n_scan_images']} | {sum(c['n_images_with'].values())} | "
                 f"{c['n_text_files']} | {sum(c['n_text_files_with'].values())} | "
                 f"{c['n_pages']} | {c['n_pages_not_the_blind_view']} | "
                 f"{c['n_files_of_another_kind']} | {c['n_links']} |")
    L += ["", "Chunk types in the scan images (number of images holding each): " + "; ".join(
        f"{role}: " + ", ".join(f"`{t}` {n}" for t, n in
                                rec["roles"][role]["content"]["n_images_with_chunk_type"].items())
        for role in roles) + ".",
        (f"Values of the key searched for in every text file: "
         f"{rec['roles'][roles[0]]['content']['n_key_values_searched_for']}."),
        (f"Files in both packets: {rec['a_file_in_both_packets']['n_files_in_both_packets']}; "
         f"with different bytes: {rec['a_file_in_both_packets']['n_with_different_bytes']}."),
        "", "## Damage the content check must report", "",
        "Applied to a copy of the verified packet, checked, undone.", "",
        "| | damage | " + " | ".join(f"reported ({r})" for r in roles) + " | "
        + " | ".join(f"packet check refuses too ({r})" for r in roles) + " |",
        "|---|---|" + "---|" * (2 * len(roles))]
    for n, k in enumerate(rec["roles"][roles[0]]["content_controls"]):
        ks = [rec["roles"][r]["content_controls"][n] for r in roles]
        if k["id"] == "C00":
            L.append(f"| C00 | {k['damage']} | " + " | ".join(
                _yes(not (x["reported"] or x["content_check_refuses"]), "REFUSED")
                .replace("yes", "accepted") for x in ks) + " | " + " | ".join(
                _yes(not x["packet_check_refuses"], "REFUSED").replace("yes", "accepted")
                for x in ks) + " |")
        else:
            L.append(f"| {k['id']} | {k['damage']} | " + " | ".join(
                _yes(x["reported"] and x["content_check_refuses"]) for x in ks) + " | "
                + " | ".join(_yes(x["packet_check_refuses"]) for x in ks) + " |")
    L += ["", "## One file per packet", "",
          ("| role | members | bytes | SHA-256 of the archive | same bytes from a copy with "
          "other times and order | unpacked, it verifies | unpacked listing equals the "
          "protocol manifest |"),
          "|---|---:|---:|---|---|---|---|"]
    for role, r in rec["roles"].items():
        a = r["archive"]
        L.append(f"| {role} | {a['n_members']} | {a['n_bytes']} | `{a['sha256']}` | "
                 f"{_yes(a['same_bytes_from_a_copy_with_other_times_and_order'])} | "
                 f"{_yes(a['unpacked_again_it_verifies'])} | "
                 f"{_yes(a['unpacked_listing_equals_the_protocol_manifest'])} |")
    L += ["", f"Format: {rec['roles'][roles[0]]['archive']['format']}.", "",
          "| | archive handed to `unpack` | " + " | ".join(f"refused ({r})" for r in roles) + " |",
          "|---|---|" + "---|" * len(roles)]
    for n, k in enumerate(rec["roles"][roles[0]]["archive_controls"]):
        ks = [rec["roles"][r]["archive_controls"][n] for r in roles]
        if k["id"] == "A00":
            L.append(f"| A00 | {k['damage']} | " + " | ".join(
                "accepted" if not x["refused"] else "REFUSED" for x in ks) + " |")
        else:
            L.append(f"| {k['id']} | {k['damage']} | " + " | ".join(
                _yes(x["refused"]) for x in ks) + " |")
    return "\n".join(L) + "\n"


def readme_md() -> str:
    return "\n".join([
        f"# The blinded packet, completed on the machine side ({DECISION})", "",
        (f"Generated by `{SCRIPT}`. Nobody has judged anything; this directory holds no "
         "verdict, no guess and no reviewer's file. Placeholder sheets were written in a "
         "temporary directory and deleted."), "",
        "| file | what |", "|---|---|",
        ("| `ANSWER_SHEET_SCHEMA.json` | JSON Schema of a filed sheet's row and of the "
         "attestation, generated from the intake checker's constants |"),
        ("| `OFFLINE_CHECKS.json`, `.md` | the schema against a blank sheet, a placeholder "
         "sheet and a list of defects, each also put to the intake check; the order of the "
         "items recomputed and tested against each column; the redaction for consistency. "
         "Recomputed from committed files by `--check` |"),
        ("| `LIVE_PACKET_CHECKS.json`, `.md` | written by `live --packets <dir>` from the two "
         "packets built with real scan images: every image's chunks and bytes, every text "
         "file, one tar archive per packet with its hash, and the damage each check must "
         "report. A record of one run; `verify` checks that it is about the protocol and "
         "pin as committed and that its verdict follows from what it lists |"),
        "", "## Commands", "",
        "| | |", "|---|---|",
        "| `make fp-packet-completion` | write the schema, the offline checks and this page |",
        ("| `make fp-packet-completion-check` | the same; fails unless the committed files are "
        "what it produces |"),
        "| `make fp-packet-completion-verify` | the above and the live record, offline |",
        ("| `make fp-packet-receipt POOL=<scratch> OUT=<new dir>` then `make "
         "fp-packet-completion-live PACKETS=<that dir>` | regenerate the worlds (needs the "
         "pinned Tesseract), build both packets, write both live records |"),
        ("| `uv run python scripts/fp_packet_completion.py archive --role first --packet <dir> "
         "--out first.tar` | one file to hand over; its hash must be the one in "
         "`LIVE_PACKET_CHECKS.md` |"),
        ("| `uv run python scripts/fp_packet_completion.py unpack --role first --archive "
         "first.tar --out <new dir> [--sha256 <hash>]` | the reviewer's side: unpack and "
         "verify |"),
        ("| `uv run python scripts/fp_packet_completion.py sheet <file.csv>` | one answer "
         "sheet against the schema (the intake check stays `check_v22_fp_verdicts.py`) |"),
        "", "## What this is not", "",
        "- A review, a rehearsal by a person, or evidence about any claim or arm.",
        ("- A change to the instrument: no issued file and no file of the protocol hash is "
         "edited. The schema and the archive are not steps of the protocol; no handout "
         "names them. Making them steps changes the protocol hash and needs its own entry."),
        ("- A statement that a reviewer cannot tell the origins apart; D092 and D102 measure "
        "that."), ""])


def offline_files() -> tuple[dict[str, str], dict]:
    rec = offline()
    return {SHEET_SCHEMA: _dump(answer_sheet_schema()), OFFLINE: _dump(rec),
            OFFLINE_MD: offline_md(rec), README: readme_md()}, rec


def leaks() -> list[str]:
    """No committed file of this directory may hold an item id or an evidence sheet name;
    none but the schema may hold a code."""
    C = _load("check_v22_fp_verdicts")
    ids = C.issued_sheets()["primary"]["order"]
    names = set(os.listdir(FP / "evidence" / "sheets"))
    errs = []
    d = REPO / OUT_DIR
    for q in sorted(d.iterdir()) if d.is_dir() else []:
        text = q.read_text()
        if q.name != Path(SHEET_SCHEMA).name and any(c in text for c in C.CODES):
            errs.append(f"{OUT_DIR}/{q.name} holds a code of the codebook")
        if any(i in text for i in ids):
            errs.append(f"{OUT_DIR}/{q.name} holds an item id")
        if any(n in text for n in names):
            errs.append(f"{OUT_DIR}/{q.name} names an evidence sheet")
    return errs


def verify() -> tuple[list[str], str]:
    files, rec = offline_files()
    errs = [f"stale: {rel}" for rel, text in files.items()
            if not (REPO / rel).is_file() or (REPO / rel).read_text() != text]
    if not rec["ok"]:
        errs.append("the offline checks do not pass")
    errs += live_problems() + leaks()
    return errs, "present" if (REPO / LIVE).is_file() else "absent"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="run",
                    choices=["run", "verify", "live", "sheet", "archive", "unpack"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--packets", type=Path, help="live: the directory holding first/ and second/")
    ap.add_argument("--role", choices=["first", "second"])
    ap.add_argument("--packet", type=Path)
    ap.add_argument("--archive", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--sha256")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(REPO / "src"))
    if a.cmd == "sheet":
        if not a.file:
            ap.error("sheet needs a file")
        errs = sheet_problems(Path(a.file))
        for e in errs:
            print(f"  {e}", file=sys.stderr)
        print("answer sheet against the schema: " + ("FAIL" if errs else "ok")
              + " (the intake check is scripts/check_v22_fp_verdicts.py)")
        return 1 if errs else 0
    if a.cmd == "archive":
        if not (a.role and a.packet and a.out):
            ap.error("archive needs --role, --packet and --out")
        v = _load("fp_protocol").packet_verify(a.role, a.packet)
        if not v["ok"]:
            print("the packet does not verify; no archive written", file=sys.stderr)
            return 1
        r = write_archive(a.packet, a.out)
        print(f"{a.out}: {r['n_members']} members, {r['n_bytes']} bytes, sha256 {r['sha256']}")
        return 0
    if a.cmd == "unpack":
        if not (a.role and a.archive and a.out):
            ap.error("unpack needs --role, --archive and --out")
        r = unpack_archive(a.role, a.archive, a.out, a.sha256)
        print("unpacked and verified: ok" if r["ok"] else f"refused: {r['refused']}")
        return 0 if r["ok"] else 1
    if a.cmd == "live":
        if not a.packets:
            ap.error("live needs --packets <dir>")
        rec = live(a.packets)
        (REPO / OUT_DIR).mkdir(parents=True, exist_ok=True)
        (REPO / LIVE).write_text(_dump(rec))
        (REPO / LIVE_MD).write_text(live_md(rec))
        print(f"wrote {LIVE} and {LIVE_MD}: " + ("ok" if rec["ok"] else "FAIL"))
        return 0 if rec["ok"] else 1
    if a.cmd == "verify":
        errs, status = verify()
        for e in errs:
            print(f"  {e}", file=sys.stderr)
        print(f"live record of the packets with real scan images: {status}")
        print("fp packet completion, offline: " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    files, rec = offline_files()
    stale = []
    for rel, text in files.items():
        p = REPO / rel
        if a.check:
            if not p.is_file() or p.read_text() != text:
                stale.append(rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    for rel in stale:
        print(f"  stale: {rel}", file=sys.stderr)
    sh = rec["answer_sheet"]["sheets"]
    print("answer sheet defects refused by both: "
          + ", ".join(f"{n} {s['n_defects_refused_by_both']}/{s['n_defects']}"
                      for n, s in sh.items())
          + f"; order {'ok' if rec['order']['ok'] else 'FAIL'}"
          + f"; redaction {'ok' if rec['redaction']['ok'] else 'FAIL'}")
    bad = bool(stale) or not rec["ok"]
    print("fp packet completion: " + ("FAIL" if bad else "ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
