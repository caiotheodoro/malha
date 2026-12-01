"""Consistency checks on completed false-positive audit sheets. No verdict is produced here.

    uv run python scripts/check_v22_fp_verdicts.py                      # results/v22/fp_audit/verdicts
    uv run python scripts/check_v22_fp_verdicts.py --strict             # warnings fail too
    uv run python scripts/check_v22_fp_verdicts.py --disagreements out.csv
    uv run python scripts/check_v22_fp_verdicts.py --template <auditor> [--sheet reliability]

Why this exists (docs/DECISIONS.md D071). The estimator of D064
(`build_v22_fp_audit.read_verdicts`) refuses unknown ids, unknown codes,
verdicts without an auditor and duplicates. It cannot tell whether a filed
sheet is the issued sheet, whether a person filled it, or whether a verdict
sits oddly beside what a program can see in the cited records. This script
checks those things. It never changes a verdict, never proposes one, and its
warnings are questions for the auditor, not corrections: the auditor's reading
of the artifacts outranks a string match.

Errors (exit 1): a filed sheet that is not the issued sheet (columns, rows,
claim text), a code outside the codebook, a judged row without auditor, ISO
date or `evidence_checked`, an auditor name that differs from the file name or
names a model, a missing or false attestation, a dry-run or fixture id in the
repository's verdict directory (D110).
Warnings (exit 0 unless --strict): see WARNINGS below.

`--template` copies the issued sheet to `verdicts/<auditor>.csv` and writes an
unsigned `<auditor>.attest.json` beside it; every answer in it is null until a
person fills it, and a null answer is an error.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FP = REPO / "results" / "v22" / "fp_audit"
VERDICTS = FP / "verdicts"
SHEETS = {"primary": FP / "sheets" / "sheet_primary.csv",
          "reliability": FP / "sheets" / "sheet_reliability.csv"}
EVIDENCE = FP / "evidence" / "evidence.jsonl"

# copied from the D064 script at import time, so the two cannot drift
_src = (REPO / "scripts" / "build_v22_fp_audit.py").read_text()
SHEET_COLUMNS = json.loads(re.search(r"SHEET_COLUMNS = (\[.*?\])", _src, re.DOTALL).group(1))
CODES = re.findall(r'^    "([a-z_]+)": \(', re.search(
    r"VERDICTS_CODEBOOK = \{(.*?)\n\}", _src, re.DOTALL).group(1), re.MULTILINE)
ISSUED = ["audit_order", "fp_id", "pool", "seed", "world_id", "noise", "claimed_class",
          "citations", "detail"]
FILLED = ["verdict", "evidence_checked", "auditor", "date", "notes"]
ATTEST_KEYS = ["auditor", "sheet", "sheet_sha256", "judged_by_a_person",
               "opened_key_or_truth_before_finishing", "model_assistance",
               "read_a_claim_outside_the_blind_view", "signed_on"]
MODEL_WORDS = {"llm", "model", "agent", "bot", "ai", "assistant", "devin", "copilot", "auto",
               "automatic", "script"}
MODEL_SUBSTR = ("gpt", "claude", "gemini", "glm", "deepseek", "qwen", "llama", "mistral",
                "openai", "anthropic")
# D110: ids the dry run of the protocol and the test fixtures use. A sheet under one of them
# is a program's placeholder and is refused in the repository's verdict directory; elsewhere
# (a temporary directory) it is checked like any other, which is what the dry run needs.
REHEARSAL_PREFIXES = ("dryrun_", "fixture_")
FACT_CODES = {"true_fact_not_a_defect", "true_fact_defensible_flag"}
NEEDS_NOTE = {"undecidable": "say what is missing from the world's artifacts",
              "real_defect_mislabelled": "name the irregularity and the record that shows it",
              "true_fact_defensible_flag": "say why a competent reviewer would raise it"}
WARNINGS = {
    "W01": "evidence_checked names none of the files or document numbers the claim cites",
    "W02": "a scan is cited and evidence_checked does not say the image was opened",
    "W03": ("`false_claim`, yet every citation resolves and every checkable token of the claim "
            "is found in a cited record; say in notes which stated fact is absent"),
    "W04": ("the verdict says the facts are right, yet a citation does not resolve or a token "
            "of the claim is found nowhere in the world; say in notes how it was confirmed"),
    "W05": "this code needs a note",
    "W06": "the same claim on the same world got different verdicts from this auditor",
    "W07": "rows were judged out of audit_order (unjudged rows precede judged ones)",
    "W08": "the row has text but no verdict",
    "W09": "the attestation discloses model assistance or an opened key; report it with the audit",
    "W10": ("the attestation says a claim was read outside the blind view (D102): the reviewer "
            "may have seen the pipeline's wrapper on a claim; report it with the audit"),
}


def looks_like_a_model(name: str) -> bool:
    low = name.casefold()
    return bool(set(re.split(r"[^a-z0-9]+", low)) & MODEL_WORDS) or any(
        s in low for s in MODEL_SUBSTR)


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    rd = csv.DictReader(io.StringIO(path.read_text(), newline=""))
    rows = list(rd)
    return list(rd.fieldnames or []), rows


def issued_sheets() -> dict[str, dict]:
    out = {}
    for name, p in SHEETS.items():
        _cols, rows = read_csv(p)
        out[name] = {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                     "rows": {r["fp_id"]: r for r in rows}, "order": [r["fp_id"] for r in rows]}
    return out


def load_evidence(path: Path = EVIDENCE) -> dict[str, dict]:
    if not path.is_file():
        return {}
    return {e["fp_id"]: e for e in map(json.loads, path.read_text().splitlines())}


def _mentions(text: str, cits: str) -> bool:
    low = text.casefold()
    names = set()
    for part in cits.split(";"):
        f, _, rest = part.strip().partition("#")
        names.add(f.casefold())
        names.add(f.rsplit("/", 1)[-1].rsplit(".", 1)[0].casefold())
        key = rest.partition(":")[2].strip()
        if key:
            names.add(key.casefold())
            names.add(key.lstrip("0") or "0")
    return any(n and n in low for n in names)


def check_file(path: Path, issued: dict[str, dict], evidence: dict[str, dict]) -> dict:
    errs: list[str] = []
    warns: list[tuple[str, str]] = []
    stem = path.stem
    cols, rows = read_csv(path)
    res = {"file": path.name, "auditor": stem, "sheet": None, "n_rows": len(rows),
           "n_judged": 0, "errors": errs, "warnings": warns, "verdicts": {}}
    if cols != SHEET_COLUMNS:
        errs.append(f"columns differ from the issued sheet: {cols}")
        return res
    if looks_like_a_model(stem):
        errs.append(f"auditor {stem!r} names a model or a program; a model's output is not a "
                    "hand audit (AGENTS.md rule 7)")
    if stem.startswith(REHEARSAL_PREFIXES) and path.parent.resolve() == VERDICTS.resolve():
        errs.append(f"auditor {stem!r} is a dry run or a test fixture of the protocol "
                    "(scripts/fp_protocol.py, D110); its codes are placeholders and must not "
                    "be filed here")
    ids = [r["fp_id"] for r in rows]
    if len(set(ids)) != len(ids):
        errs.append("an fp_id appears twice")
    sheet = next((n for n, s in issued.items() if set(ids) == set(s["rows"])), None)
    if sheet is None:
        errs.append("the rows are not exactly the rows of sheet_primary.csv or "
                    "sheet_reliability.csv (a row was added or removed)")
        return res
    res["sheet"] = sheet
    src = issued[sheet]
    if ids != src["order"]:
        errs.append("rows are not in the issued order")
    judged_flags = []
    by_sig: dict[str, set[str]] = defaultdict(set)
    for n, r in enumerate(rows, 2):
        where = f"line {n} ({r['fp_id']})"
        changed = [c for c in ISSUED if r[c] != src["rows"][r["fp_id"]][c]]
        if changed:
            errs.append(f"{where}: issued column(s) altered: {', '.join(changed)}")
        v = r["verdict"].strip()
        judged_flags.append(bool(v))
        if not v:
            if any(r[c].strip() for c in FILLED if c != "verdict"):
                warns.append(("W08", where))
            continue
        res["n_judged"] += 1
        if v not in CODES:
            errs.append(f"{where}: verdict {v!r} is not in the codebook")
            continue
        res["verdicts"][r["fp_id"]] = v
        who = r["auditor"].strip()
        if who != stem:
            errs.append(f"{where}: auditor {who!r} is not the file name {stem!r}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"].strip()):
            errs.append(f"{where}: date must be YYYY-MM-DD")
        ev_text = r["evidence_checked"].strip()
        if not ev_text:
            errs.append(f"{where}: a verdict needs evidence_checked")
            continue
        if not _mentions(ev_text, r["citations"]):
            warns.append(("W01", where))
        if "docs/scans/" in r["citations"] and not re.search(
                r"png|imag|scan|digitaliza|papel|page", ev_text, re.IGNORECASE):
            warns.append(("W02", where))
        if v in NEEDS_NOTE and not r["notes"].strip():
            warns.append(("W05", f"{where}: `{v}` — {NEEDS_NOTE[v]}"))
        e = evidence.get(r["fp_id"])
        if e:
            c = e["checks"]
            all_res = c["n_citations_resolved"] == c["n_citations"]
            tw = c["tokens_by_where"]
            if (v == "false_claim" and all_res and c["n_tokens"]
                    and tw["cited"] == c["n_tokens"] and not r["notes"].strip()):
                warns.append(("W03", where))
            if v in FACT_CODES and (not all_res or tw["not_in_world"]) and not r["notes"].strip():
                warns.append(("W04", where))
            by_sig[e["claim_signature"]].add(v)
            res.setdefault("_sig", {})[r["fp_id"]] = e["claim_signature"]
    for sig, vs in sorted(by_sig.items()):
        if len(vs) > 1:
            same = sorted(i for i, s in res.get("_sig", {}).items() if s == sig)
            warns.append(("W06", f"{', '.join(same)}: {', '.join(sorted(vs))}"))
    res.pop("_sig", None)
    if True in judged_flags and False in judged_flags[:len(judged_flags)
                                                      - judged_flags[::-1].index(True)]:
        warns.append(("W07", f"{judged_flags.index(False) + 2} is the first unjudged line"))
    # attestation
    ap = path.with_name(f"{stem}.attest.json")
    if res["n_judged"]:
        if not ap.is_file():
            errs.append(f"{ap.name} is missing: a judged sheet needs its attestation")
        else:
            try:
                a = json.loads(ap.read_text())
            except json.JSONDecodeError as ex:
                errs.append(f"{ap.name}: not JSON ({ex.msg})")
                return res
            missing = [k for k in ATTEST_KEYS if a.get(k) is None]
            if missing:
                errs.append(f"{ap.name}: unanswered: {', '.join(missing)}")
            else:
                if a["auditor"] != stem:
                    errs.append(f"{ap.name}: auditor is not {stem!r}")
                if a["sheet"] != sheet or a["sheet_sha256"] != src["sha256"]:
                    errs.append(f"{ap.name}: sheet or sheet_sha256 is not the issued {sheet} sheet")
                if a["judged_by_a_person"] is not True:
                    errs.append(f"{ap.name}: judged_by_a_person must be true; anything else is "
                                "not a hand audit and must not be filed here")
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(a["signed_on"])):
                    errs.append(f"{ap.name}: signed_on must be YYYY-MM-DD")
                if a["opened_key_or_truth_before_finishing"] is not False:
                    warns.append(("W09", f"{ap.name}: key or truth opened before finishing"))
                if str(a["model_assistance"]).strip().casefold() != "none":
                    warns.append(("W09", (f"{ap.name}: model_assistance = "
                                         f"{str(a['model_assistance'])[:120]!r}")))
                if a["read_a_claim_outside_the_blind_view"] is not False:
                    warns.append(("W10", ap.name))
    return res


def check_dir(root: Path = VERDICTS, evidence: dict[str, dict] | None = None) -> dict:
    issued = issued_sheets()
    evidence = load_evidence() if evidence is None else evidence
    files = [check_file(p, issued, evidence) for p in sorted(root.glob("*.csv"))] \
        if root.is_dir() else []
    stray = sorted(p.name for p in root.glob("*.attest.json")
                   if not p.with_name(p.name.replace(".attest.json", ".csv")).is_file()) \
        if root.is_dir() else []
    pairs = []
    for i, a in enumerate(files):
        for b in files[i + 1:]:
            shared = sorted(set(a["verdicts"]) & set(b["verdicts"]))
            diff = [x for x in shared if a["verdicts"][x] != b["verdicts"][x]]
            pairs.append({"a": a["auditor"], "b": b["auditor"], "n_shared": len(shared),
                          "n_disagree": len(diff), "disagree": diff})
    return {"n_files": len(files), "files": files, "stray_attestations": stray, "pairs": pairs,
            "evidence_available": bool(evidence),
            "n_errors": sum(len(f["errors"]) for f in files) + len(stray),
            "n_warnings": sum(len(f["warnings"]) for f in files)}


def disagreements_csv(rep: dict, root: Path) -> str:
    """Items two auditors judged differently, for a discussion between the two people. The
    resolution columns are blank; a resolution is recorded by them, in a new sheet."""
    issued = issued_sheets()["primary"]["rows"]
    filed = {f["auditor"]: {r["fp_id"]: r for r in read_csv(root / f["file"])[1]}
             for f in rep["files"]}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["fp_id", "audit_order", "world_id", "noise", "claimed_class", "citations",
                "auditor_a", "verdict_a", "notes_a", "auditor_b", "verdict_b", "notes_b",
                "resolved_verdict", "resolved_by", "resolved_on", "resolution_notes"])
    for p in rep["pairs"]:
        for i in p["disagree"]:
            r, ra, rb = issued[i], filed[p["a"]][i], filed[p["b"]][i]
            w.writerow([i, r["audit_order"], r["world_id"], r["noise"], r["claimed_class"],
                        r["citations"], p["a"], ra["verdict"], ra["notes"], p["b"],
                        rb["verdict"], rb["notes"], "", "", "", ""])
    return buf.getvalue()


def write_template(auditor: str, sheet: str, root: Path = VERDICTS) -> list[Path]:
    if looks_like_a_model(auditor):
        raise SystemExit(f"{auditor!r} names a model or a program; the sheet is for a person")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", auditor):
        raise SystemExit("auditor id: letters, digits, dot, dash, underscore")
    csv_path, att = root / f"{auditor}.csv", root / f"{auditor}.attest.json"
    if csv_path.exists() or att.exists():
        raise SystemExit(f"{csv_path.name} or {att.name} exists; not overwritten")
    root.mkdir(parents=True, exist_ok=True)
    csv_path.write_bytes(SHEETS[sheet].read_bytes())
    att.write_text(json.dumps({
        "auditor": auditor, "sheet": sheet,
        "sheet_sha256": hashlib.sha256(SHEETS[sheet].read_bytes()).hexdigest(),
        "judged_by_a_person": None, "opened_key_or_truth_before_finishing": None,
        "model_assistance": None, "read_a_claim_outside_the_blind_view": None,
        "signed_on": None,
        "how_to_fill": ("judged_by_a_person: true only if you read the records and chose every "
                        "code yourself. opened_key_or_truth_before_finishing: true if you opened "
                        "sheets/key.csv, fp_population.jsonl, a world's defects.json or truth/ "
                        "before your last verdict. model_assistance: \"none\", or one sentence "
                        "on what a model was used for. read_a_claim_outside_the_blind_view: "
                        "true if you read any claim other than as scripts/fp_review.py or the "
                        "blind packet showed it (this CSV, sheets/sheet_*.csv, the committed "
                        "evidence sheets, the D071 packet). signed_on: YYYY-MM-DD.")}, indent=1) + "\n")
    return [csv_path, att]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--verdicts", default=str(VERDICTS))
    ap.add_argument("--strict", action="store_true", help="warnings fail too")
    ap.add_argument("--disagreements", help="write the two-rater disagreement worksheet here")
    ap.add_argument("--json", help="write the full report here")
    ap.add_argument("--template", metavar="AUDITOR", help="start a sheet for this person")
    ap.add_argument("--sheet", choices=sorted(SHEETS), default="primary")
    a = ap.parse_args(argv)
    root = Path(a.verdicts)
    if a.template:
        for p in write_template(a.template, a.sheet, root):
            print(f"wrote {p}")
        return 0
    rep = check_dir(root)
    if not rep["n_files"]:
        print(f"no completed sheet under {root}: the hand audit is not done; nothing to check")
    for f in rep["files"]:
        print(f"{f['file']}: sheet {f['sheet']}, {f['n_judged']} of {f['n_rows']} rows judged, "
              f"{len(f['errors'])} errors, {len(f['warnings'])} warnings")
        for e in f["errors"]:
            print(f"  ERROR {e}")
        for code, where in f["warnings"]:
            print(f"  {code} {where}: {WARNINGS[code]}" if code not in ("W05", "W06", "W09")
                  else f"  {code} {WARNINGS[code]}: {where}")
    for s in rep["stray_attestations"]:
        print(f"ERROR {s}: attestation without a sheet")
    for p in rep["pairs"]:
        print(f"{p['a']} / {p['b']}: {p['n_shared']} shared items, {p['n_disagree']} judged "
              "differently")
    if not rep["evidence_available"] and rep["n_files"]:
        print("note: evidence/evidence.jsonl not found; W03, W04 and W06 were not evaluated")
    if a.disagreements:
        Path(a.disagreements).write_text(disagreements_csv(rep, root))
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
    bad = rep["n_errors"] or (a.strict and rep["n_warnings"])
    print("fp verdict check: " + ("FAIL" if bad else "ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
