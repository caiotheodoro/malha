#!/usr/bin/env python3
"""Execution automation for the human false-positive adjudication package.

POST HOC (docs/DECISIONS.md D228). Nobody has judged anything and this script judges
nothing. It edits no file of D116, D163, D172, D181, D196, D208 or D219 and no frozen or
sealed input. It automates the operator-facing parts that D219 left as manual assembly:

* refresh the D219 missing-data audit and the state-dependent operator artifacts in one
  command, without rerunning the synthetic rehearsal;
* print the owner-decision preconditions as machine-readable go/no-go evidence;
* validate a returned adjudication CSV and state the operator disposition without copying
  an answered value;
* rerun the rollback drill matrix on placeholder codes in a temporary directory;
* print the exact next operator step, with the adjudication commands routed through the
  guarded D208 tools rather than the older unguarded examples of D172.

    uv run python scripts/fp_adjudication_execution_automation.py            # write artifacts
    uv run python scripts/fp_adjudication_execution_automation.py --check    # byte check
    uv run python scripts/fp_adjudication_execution_automation.py verify     # read-only
    uv run python scripts/fp_adjudication_execution_automation.py refresh-audit [--dry-run]
    uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions
    uv run python scripts/fp_adjudication_execution_automation.py operator-next
    uv run python scripts/fp_adjudication_execution_automation.py validate-csv --sheet S --filled F
    uv run python scripts/fp_adjudication_execution_automation.py drills

`refresh-audit` is the only command here that writes in the repository. It writes only
generated audit/operator artifacts, never a review file. The other state commands read and
write nothing. No command opens a verdict, a guess, an adjudication key or an item id.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_execution_automation.py"
SCHEMA = "malha-v22-fp-adjudication-execution-automation-1"
DECISION = "D228"
OUT_DIR = "results/v22_fp_adjudication_execution_automation"
OPERATOR_NEXT = f"{OUT_DIR}/OPERATOR_NEXT.json"
OPERATOR_NEXT_MD = f"{OUT_DIR}/OPERATOR_NEXT.md"
PRECONDITIONS = f"{OUT_DIR}/OWNER_PRECONDITIONS.json"
PRECONDITIONS_MD = f"{OUT_DIR}/OWNER_PRECONDITIONS.md"
CSV_DRILLS = f"{OUT_DIR}/RETURNED_CSV_DRILLS.json"
CSV_DRILLS_MD = f"{OUT_DIR}/RETURNED_CSV_DRILLS.md"
ROLLBACK = f"{OUT_DIR}/ROLLBACK_DRILLS.json"
ROLLBACK_MD = f"{OUT_DIR}/ROLLBACK_DRILLS.md"
REFRESH = f"{OUT_DIR}/AUDIT_REGENERATION.json"
REFRESH_MD = f"{OUT_DIR}/AUDIT_REGENERATION.md"
README = f"{OUT_DIR}/README.md"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _X():
    return _load("fp_adjudication_human_package")


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str | None:
    return _sha(p.read_bytes()) if p.is_file() else None


def _read_json(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


# ---------------------------------------------------------------------------
# 1. owner-decision preconditions and the corrected exact next step
def owner_preconditions() -> dict:
    """The owner-decision gate, decomposed for the operator. Reads only."""
    E, P = _load("fp_execution"), _load("fp_protocol")
    pre = E.preflight()
    dp = REPO / E.OWNER_DECISION
    decision, problems = None, []
    if not dp.is_file():
        problems = [f"{E.OWNER_DECISION} is absent"]
    else:
        try:
            decision = json.loads(dp.read_text())
            problems = E.decision_problems(decision)
        except json.JSONDecodeError:
            problems = ["the decision file is not JSON"]
    machine = pre["rows"][:-1]
    decision_row = pre["rows"][-1]
    return {"schema": SCHEMA, "kind": "owner_decision_preconditions", "generated_by": SCRIPT,
            "decision": DECISION, "status": "post_hoc",
            "evidential_status": "read-only readiness evidence; no verdict and no review data",
            "decision_path": E.OWNER_DECISION, "decision_present": dp.is_file(),
            "decision_valid": dp.is_file() and not problems, "decision_problems": problems,
            "machine_rows_ok": all(r["ok"] for r in machine),
            "machine_rows": machine, "decision_row": decision_row,
            "review_state": P.verify()["state"], "preflight_verdict": pre["verdict"],
            "preflight_reason": pre["reason"], "exit_code": pre["exit_code"],
            "operator_reading": (
                "go: the machine records and the owner decision satisfy the preconditions"
                if pre["verdict"] == "go" else
                "a machine record is wrong; stop and repair the record first"
                if pre["reason"] == "a_record_is_wrong" else
                "no-go: the owner decision is absent or incomplete")}


def _decision_ids() -> dict[str, str]:
    E = _load("fp_execution")
    dp = REPO / E.OWNER_DECISION
    d = {}
    if dp.is_file():
        try:
            d = json.loads(dp.read_text())
        except json.JSONDecodeError:
            d = {}
    return {"A": d.get("first_rater_id") or "<first-rater-id>",
            "B": d.get("second_rater_id") or "<second-rater-id>",
            "ADJ": d.get("adjudicator_id") or "<adjudicator-id>"}


def shell_setup() -> list[str]:
    ids = _decision_ids()
    return ["cd <repository-root>",
            f"A='{ids['A']}'",
            f"B='{ids['B']}'",
            f"ADJ='{ids['ADJ']}'",
            "FILLED='<path-to-returned-adjudication-csv>'",
            "REASON=adjudicator_did_not_return   # or adjudicator_declined, adjudicator_unavailable",
            'SHEET="results/v22/fp_audit/reconciliation/${A}__${B}.adjudication.${ADJ}.sheet.csv"']


def _phase_commands(*phases: str) -> list[str]:
    return [s["command"] for s in _X().operator_steps() if s["phase"] in phases]


def corrected_commands(stage: str, base_commands: list[str]) -> list[str]:
    """The next-step commands with adjudication execution routed through D208/D219.

    D172's owner-next output predates the guarded closure/import. This function does not
    edit that record; it uses D219's packet as the operational correction. Non-adjudication
    stages keep their D172 commands."""
    if stage == "O01":
        return [_phase_commands("0_owner_decision")[0],
                "# the owner, not a program, replaces every null in the decision file",
                "uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions",
                "uv run python scripts/fp_adjudication_execution_automation.py refresh-audit"]
    if stage == "O02":
        return ["uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions"]
    if stage in ("O05", "O06"):
        cmds = _phase_commands("1_lock")
        return cmds if stage == "O05" else [cmds[-1]]
    if stage == "O07":
        return _phase_commands("2_issue")
    if stage == "O08":
        return _phase_commands("3_returned_file")
    if stage == "O09":
        return [_phase_commands("6_before_closure")[0]]
    if stage == "O10":
        return _phase_commands("6_before_closure", "7_closure", "8_seal")
    if stage == "O12":
        return _phase_commands("10_estimate")
    return list(base_commands)


def operator_next_here() -> dict:
    """The current next operator step, corrected for the guarded adjudication tools."""
    D = _load("fp_adjudication_design")
    base = D.owner_next_here()
    out = dict(base)
    out["kind"] = "execution_automation_operator_next"
    out["generated_by"] = SCRIPT
    out["decision"] = DECISION
    out["shell_setup"] = shell_setup()
    out["commands"] = corrected_commands(base["stage"], base.get("commands", []))
    out["supersedes"] = (
        "the command list of D172 owner-next only where that list predates the guarded "
        "D208 closure/import; the stage reading itself is unchanged")
    out["audit_refresh_command"] = (
        "uv run python scripts/fp_adjudication_execution_automation.py refresh-audit")
    if base["stage"] == "O08":
        out["branches"] = {
            "returned_file": _phase_commands("3_returned_file"),
            "no_return": _phase_commands("4_no_return"),
            "ordinary_rollback_before_closure": _phase_commands("5_rollback_ordinary"),
            "late_file_rollback_before_closure": _phase_commands("5_rollback_late")}
    out["says"] = ("the exact next step and its branches; it takes none, judges nothing and "
                   "prints no verdict, code or item id")
    return out


# ---------------------------------------------------------------------------
# 2. returned-CSV validation
def _shape_errors(path: Path) -> list[str]:
    """Field-count errors by CSV line, with no cell content. csv.DictReader otherwise
    hides a short row as None and an long row under the None key."""
    try:
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
    except (OSError, UnicodeDecodeError, csv.Error):
        return []
    if not rows:
        return ["the CSV has no header"]
    want = len(rows[0])
    bad = [n for n, row in enumerate(rows[1:], 2) if len(row) != want]
    return [f"a CSV row has another field count than the header at lines {bad}"] if bad else []


def validate_returned_csv(sheet: Path, filled: Path) -> dict:
    """D219's missing-data audit plus an operator disposition and field-count check."""
    X = _X()
    rep = X.audit_filled_file(sheet, filled)
    extra = _shape_errors(filled) if filled.is_file() else []
    if extra:
        rep["structural_errors"] = list(rep.get("structural_errors", [])) + extra
        rep["malformed"] = True
        rep["complete"] = False
        rep["reading"] = "malformed: repair the file; do not edit issued cells"
    counts = rep.get("counts", {})
    if not rep.get("ok") or rep.get("malformed"):
        disposition = "malformed_return_to_adjudicator_for_correction_do_not_import"
    elif counts.get("answered") == 0 and rep.get("n_rows"):
        disposition = "all_empty_do_not_import_ask_for_a_corrected_file_or_withdraw"
    elif counts.get("missing_verdict"):
        disposition = "incomplete_partial_abstention_confirm_it_is_intentional_then_guarded_dry_run"
    else:
        disposition = "complete_ready_for_guarded_dry_run"
    exit_code = (1 if rep.get("malformed") else
                 2 if counts.get("missing_verdict") or not rep.get("ok") else 0)
    rep.update(schema=SCHEMA, kind="returned_adjudication_csv_validation",
               generated_by=SCRIPT, decision=DECISION, disposition=disposition,
               importable_shape=not rep.get("malformed"), exit_code=exit_code,
               exit_reading={
                   0: "complete: ready for the guarded dry run",
                   1: "malformed: do not import",
                   2: "incomplete: a person must confirm partial abstention or correct the file"}[exit_code],
               operator_action={
                   "malformed_return_to_adjudicator_for_correction_do_not_import":
                       "stop; the adjudicator corrects the CSV, never the issued cells",
                   "all_empty_do_not_import_ask_for_a_corrected_file_or_withdraw":
                       "stop; an all-empty file is not an importable abstention",
                   "incomplete_partial_abstention_confirm_it_is_intentional_then_guarded_dry_run":
                       "confirm the empty rows are intentional abstention before the guarded dry run",
                   "complete_ready_for_guarded_dry_run":
                       "run the guarded dry run, then the guarded import only if it accepts"}[disposition],
               says="validation and disposition only; no answered value is copied")
    return rep


def _write_sheet(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


def returned_csv_drills() -> dict:
    """Synthetic CSV cases. Their verdict strings are placeholders in temporary files and
    are not copied into the record; the record keeps counts, dispositions and line numbers."""
    D, C = _load("fp_adjudication_design"), _load("check_v22_fp_verdicts")
    rows_out = []
    with tempfile.TemporaryDirectory(prefix="fp_adj_csv_validation_") as td:
        t = Path(td)
        base = {c: f"placeholder-{k}" for k, c in enumerate(D.SHEET_COLUMNS)}
        base.update(adj_order="1", resolved_verdict="", resolution_notes="")
        second = dict(base, adj_order="2")
        sheet_rows = [base, second]
        sheet = t / "sheet.csv"
        filled = t / "filled.csv"
        _write_sheet(sheet, sheet_rows, D.SHEET_COLUMNS)
        code = C.CODES[0]

        def case(name: str, rows: list[dict], expect) -> None:
            _write_sheet(filled, rows, D.SHEET_COLUMNS)
            rep = validate_returned_csv(sheet, filled)
            got = {"disposition": rep["disposition"], "malformed": rep["malformed"],
                   "complete": rep["complete"], "exit_code": rep["exit_code"], "counts": rep["counts"],
                   "rows_with_issues": rep["rows_with_issues"],
                   "structural_error_count": len(rep["structural_errors"])}
            rows_out.append({"id": name, "ok": all(got.get(k) == v for k, v in expect.items()),
                             "expected": expect, "observed": got})

        full = [dict(r, resolved_verdict=code, resolution_notes="placeholder note")
                for r in sheet_rows]
        case("C01_complete", full, {"disposition": "complete_ready_for_guarded_dry_run",
                                    "malformed": False, "complete": True})
        part = [dict(sheet_rows[0], resolved_verdict=code, resolution_notes="placeholder note"),
                sheet_rows[1]]
        case("C02_partial", part,
             {"disposition": "incomplete_partial_abstention_confirm_it_is_intentional_then_guarded_dry_run",
              "malformed": False, "complete": False})
        case("C03_all_empty", sheet_rows,
             {"disposition": "all_empty_do_not_import_ask_for_a_corrected_file_or_withdraw",
              "malformed": False, "complete": False})
        case("C04_verdict_without_notes", [dict(sheet_rows[0], resolved_verdict=code), sheet_rows[1]],
             {"disposition": "malformed_return_to_adjudicator_for_correction_do_not_import",
              "malformed": True})
        case("C05_notes_without_verdict", [dict(sheet_rows[0], resolution_notes="placeholder note"),
                                           sheet_rows[1]],
             {"disposition": "malformed_return_to_adjudicator_for_correction_do_not_import",
              "malformed": True})
        case("C06_code_outside_codebook",
             [dict(sheet_rows[0], resolved_verdict="placeholder-not-a-code",
                   resolution_notes="placeholder note"), sheet_rows[1]],
             {"disposition": "malformed_return_to_adjudicator_for_correction_do_not_import",
              "malformed": True})
        changed = [dict(sheet_rows[0], fp_id="changed-placeholder"), sheet_rows[1]]
        case("C07_changed_issued_cell", changed,
             {"disposition": "malformed_return_to_adjudicator_for_correction_do_not_import",
              "malformed": True, "structural_error_count": 1})
        # A short row is a shape error even before the semantic audit.
        with filled.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(D.SHEET_COLUMNS)
            for r in sheet_rows:
                w.writerow([r[c] for c in D.SHEET_COLUMNS[:-1]])
        rep = validate_returned_csv(sheet, filled)
        rows_out.append({"id": "C08_short_row",
                         "ok": rep["malformed"] and any("field count" in x for x in rep["structural_errors"]),
                         "expected": {"malformed": True},
                         "observed": {"disposition": rep["disposition"], "malformed": rep["malformed"],
                                      "structural_error_count": len(rep["structural_errors"]),
                                      "rows_with_issues": []}})
    rec = {"schema": SCHEMA, "kind": "returned_csv_validation_drills", "generated_by": SCRIPT,
           "decision": DECISION, "status": "post_hoc",
           "evidential_status": "synthetic file-shape drills; no human or model judgment",
           "rows": rows_out, "holds_a_code_or_an_item": False,
           "ok": all(r["ok"] for r in rows_out)}
    return rec


# ---------------------------------------------------------------------------
# 3. rollback drills and audit regeneration
def rollback_drills() -> dict:
    """Run the D219 synthetic rehearsal and extract the rollback drill matrix with the
    exact operator commands. Everything filled remains a temporary placeholder."""
    X = _X()
    rec = X.rehearsal()
    wanted = ("P04", "P05", "P06")
    rows = [r for r in rec["rows"] if r["id"] in wanted]
    commands = {"ordinary_rollback_before_closure": _phase_commands("5_rollback_ordinary"),
                "late_file_after_withdrawal": _phase_commands("5_rollback_late"),
                "withdrawal_without_late_file": _phase_commands("4_no_return")}
    controls = {
        "ordinary_uses_revert": any("scripts/fp_adjudication_rehearsal.py revert" in c
                                    for c in commands["ordinary_rollback_before_closure"]),
        "late_uses_guarded_take_back": any(" take-back " in " " + c + " "
                                           for c in commands["late_file_after_withdrawal"]),
        "each_write_has_a_prior_dry_run": all(
            len(v) == 2 and v[0].endswith("--dry-run") and not v[1].endswith("--dry-run")
            for v in commands.values()),
        "no_unguarded_close_or_import": not any(
            "fp_protocol.py close" in c or "adj-apply" in c
            for cs in commands.values() for c in cs)}
    return {"schema": SCHEMA, "kind": "rollback_drill_matrix", "generated_by": SCRIPT,
            "decision": DECISION, "status": "post_hoc",
            "evidential_status": "synthetic rollback drills on placeholder codes; no verdict",
            "source_rehearsal": {"decision": X.DECISION,
                                 "protocol_sha256": rec["protocol_sha256"],
                                 "issued_pin_sha256": rec["issued_pin_sha256"]},
            "rows": rows, "commands": commands, "controls": controls,
            "rerun": "uv run python scripts/fp_adjudication_execution_automation.py drills",
            "holds_a_code_or_an_item": False,
            "ok": len(rows) == len(wanted) and all(r["ok"] for r in rows) and all(controls.values())}


def audit_regeneration_spec() -> dict:
    X = _X()
    writes = [X.MISSING, X.MISSING_MD, X.README,
              OPERATOR_NEXT, OPERATOR_NEXT_MD, PRECONDITIONS, PRECONDITIONS_MD, README]
    return {"schema": SCHEMA, "kind": "audit_regeneration_specification", "generated_by": SCRIPT,
            "decision": DECISION, "status": "post_hoc",
            "command": "uv run python scripts/fp_adjudication_execution_automation.py refresh-audit",
            "dry_run_command": "uv run python scripts/fp_adjudication_execution_automation.py refresh-audit --dry-run",
            "writes": writes,
            "does_not_write": ["a verdict", "a rater file", "an adjudication sheet", "a worksheet",
                               "a closure", "a seal", "a key", "a decision"],
            "invariants": [
                "the synthetic rehearsal is not rerun by refresh-audit",
                "the committed rehearsal record is read only to re-render dependent prose",
                "the missing-data audit hashes human files and never copies their contents",
                "the dry run prints the same path list and changes no byte"],
            "why": "D219's audit is a snapshot; once owner or human files exist it must be regenerated",
            "evidential_status": "operator automation specification; no review data"}


def current_dynamic_records(rollback: dict | None = None) -> tuple[dict, dict, dict]:
    pre = owner_preconditions()
    nxt = operator_next_here()
    audit = _X().current_audit()
    return pre, nxt, audit


def refresh_files() -> tuple[dict[str, str], dict]:
    """The state-dependent generated files, without rerunning any synthetic rehearsal."""
    X = _X()
    xrec = _read_json(X.REHEARSAL)
    rollback = _read_json(ROLLBACK) if (REPO / ROLLBACK).is_file() else None
    pre, nxt, audit = current_dynamic_records(rollback)
    fs = {X.MISSING: _dump(audit), X.MISSING_MD: X.missing_md(audit),
          X.README: X.readme_md(xrec, audit),
          OPERATOR_NEXT: _dump(nxt), OPERATOR_NEXT_MD: operator_next_md(nxt),
          PRECONDITIONS: _dump(pre), PRECONDITIONS_MD: preconditions_md(pre),
          README: readme_md(pre, nxt, audit, rollback)}
    return fs, {"audit": audit, "preconditions": pre, "operator_next": nxt}


def refresh_audit(write: bool = True) -> dict:
    fs, records = refresh_files()
    rows = []
    for rel, text in sorted(fs.items()):
        p = REPO / rel
        before = _sha_file(p)
        after = _sha(text.encode())
        changed = before != after
        if write and changed:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        rows.append({"path": rel, "would_change" if not write else "changed": changed,
                     "sha256_before": before, "sha256_after": after})
    return {"schema": SCHEMA, "kind": "audit_regeneration_receipt", "generated_by": SCRIPT,
            "decision": DECISION, "dry_run": not write, "files": rows,
            "review_state": records["audit"]["review_state"],
            "preflight_verdict": records["audit"]["preflight_verdict"],
            "holds_a_code_or_an_item": False,
            "says": "regenerated state-dependent audit/operator artifacts only"}


# ---------------------------------------------------------------------------
# 4. renderings
def preconditions_md(pre: dict) -> str:
    L = ["# Owner-decision preconditions (D228)", "",
         "Generated by `scripts/fp_adjudication_execution_automation.py`; do not edit. Read-only",
         "readiness evidence. No verdict, code or item id is copied here.", "",
         f"Preflight: `{pre['preflight_verdict']}` (`{pre['preflight_reason']}`).",
         f"Decision file present: {'yes' if pre['decision_present'] else 'no'}; valid:",
         f"{'yes' if pre['decision_valid'] else 'no'}.", "",
         "| row | what | ok | state |", "|---|---|---|---|"]
    for r in pre["machine_rows"] + [pre["decision_row"]]:
        L.append(f"| {r['id']} | {r['what']} | {'yes' if r['ok'] else 'no'} | {r.get('state') or ''} |")
    if pre["decision_problems"]:
        L += ["", "## Decision problems", ""]
        L += [f"- {p}" for p in pre["decision_problems"]]
    L += ["", "The live command is:", "", "```bash",
          "uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions",
          "```", ""]
    return "\n".join(L)


def operator_next_md(nxt: dict) -> str:
    L = ["# Exact operator next step (D228)", "",
         "Generated by `scripts/fp_adjudication_execution_automation.py`; do not edit. It names",
         "the next step and takes none. No verdict, code or item id is copied here.", "",
         f"Stage: `{nxt['stage']}`; waits on `{nxt['waits_on']}`: {nxt['what']}.", "",
         "## Shell setup", "", "```bash", *nxt["shell_setup"], "```", "",
         "## Commands", "", "```bash", *nxt["commands"], "```", ""]
    if nxt.get("branches"):
        L += ["## Branches while the adjudication sheet is out", ""]
        for name, cmds in sorted(nxt["branches"].items()):
            L += [f"### {name}", "", "```bash", *cmds, "```", ""]
    L += ["The command list supersedes the older D172 examples only where those examples",
          "predate the guarded D208 closure/import. The stage reading is still the review's.", ""]
    return "\n".join(L)


def csv_md(rec: dict) -> str:
    L = ["# Returned-CSV validation drills (D228)", "",
         "Generated by `scripts/fp_adjudication_execution_automation.py`; do not edit. Every filled",
         "cell was a temporary placeholder. The record copies no answered value.", "",
         "| id | disposition observed | malformed | complete | holds |", "|---|---|---|---|---|"]
    for r in rec["rows"]:
        o = r["observed"]
        L.append(f"| {r['id']} | {o.get('disposition', '')} | {'yes' if o.get('malformed') else 'no'} | {'yes' if o.get('complete') else 'no'} | {'yes' if r['ok'] else 'no'} |")
    L += ["", "Live validation command:", "", "```bash",
          "uv run python scripts/fp_adjudication_execution_automation.py validate-csv --sheet \"$SHEET\" --filled \"$FILLED\"",
          "```", ""]
    return "\n".join(L)


def rollback_md(rec: dict) -> str:
    L = ["# Rollback drill matrix (D228)", "",
         "Generated by `scripts/fp_adjudication_execution_automation.py`; do not edit. The drills",
         "are the rollback rows of the D219 synthetic rehearsal, rerun on temporary placeholder",
         "codes. No row is a human or model judgment.", "",
         "| drill | rehearsal row | holds |", "|---|---|---|"]
    names = {"P04": "ordinary rollback before closure",
             "P05": "late file after withdrawal, taken back",
             "P06": "withdrawal without a late file"}
    for r in rec["rows"]:
        L.append(f"| {names.get(r['id'], r['id'])} | {r['id']} | {'yes' if r['ok'] else 'no'} |")
    L += ["", "## Exact rollback commands", ""]
    for name, cmds in sorted(rec["commands"].items()):
        L += [f"### {name}", "", "```bash", *cmds, "```", ""]
    L += ["Every writing rollback command is preceded by its dry run. The direct unguarded",
          "import that creates the late-file state is a negative control of D208/D219, not an",
          "operator instruction.", ""]
    return "\n".join(L)


def refresh_md(spec: dict) -> str:
    return "\n".join([
        "# Missing-data audit regeneration (D228)", "",
        "Generated by `scripts/fp_adjudication_execution_automation.py`; do not edit.", "",
        "D219's missing-data audit is a snapshot. After an owner decision or human file appears,",
        "regenerate the state-dependent artifacts with:", "", "```bash", spec["command"], "```", "",
        "Dry run:", "", "```bash", spec["dry_run_command"], "```", "",
        "## Files the refresh writes", "", *[f"- `{p}`" for p in spec["writes"]], "",
        "It writes no verdict, rater file, adjudication sheet, worksheet, closure, seal, key or",
        "owner decision. The refresh does not rerun the synthetic rehearsal; `--check` is the",
        "byte-for-byte rebuild that does.", ""])


def readme_md(pre: dict, nxt: dict, audit: dict, rollback: dict | None) -> str:
    rb = "not generated" if rollback is None else ("ok" if rollback.get("ok") else "NOT OK")
    return "\n".join([
        "# False-positive adjudication execution automation (D228)", "",
        "Generated by `scripts/fp_adjudication_execution_automation.py`. Nobody has judged anything;",
        "this directory holds no verdict, no guess, no reviewer file, no code and no item id.", "",
        "| file | what |", "|---|---|",
        "| `OPERATOR_NEXT.md`, `.json` | the current exact next operator step, corrected to the guarded adjudication tools |",
        "| `OWNER_PRECONDITIONS.md`, `.json` | machine-readable owner-decision and machine-record preconditions |",
        "| `RETURNED_CSV_DRILLS.md`, `.json` | synthetic validation cases and operator dispositions for a returned adjudication CSV |",
        "| `ROLLBACK_DRILLS.md`, `.json` | rollback rehearsal rows and exact guarded rollback commands |",
        "| `AUDIT_REGENERATION.md`, `.json` | the one-command regeneration contract for state-dependent artifacts |", "",
        f"Current stage when generated: `{nxt['stage']}` waiting on `{nxt['waits_on']}`.",
        f"Preflight: `{pre['preflight_verdict']}`; review state: `{audit['review_state']}`.",
        f"Rollback drills: {rb}.", "",
        "This automation does not start a review, import a file, withdraw a sheet, roll anything",
        "back or close anything. Those acts remain explicit operator commands of the earlier entries.", ""])


# ---------------------------------------------------------------------------
# 5. files, verification, commands
def files() -> tuple[dict[str, str], dict]:
    csvrec = returned_csv_drills()
    rb = rollback_drills()
    spec = audit_regeneration_spec()
    refresh_fs, records = refresh_files()
    # refresh_files reads committed static artifacts when present. During the first build the
    # rollback artifact is not there yet, so render the README from the fresh record instead.
    pre, nxt, audit = records["preconditions"], records["operator_next"], records["audit"]
    fs = {OPERATOR_NEXT: _dump(nxt), OPERATOR_NEXT_MD: operator_next_md(nxt),
          PRECONDITIONS: _dump(pre), PRECONDITIONS_MD: preconditions_md(pre),
          CSV_DRILLS: _dump(csvrec), CSV_DRILLS_MD: csv_md(csvrec),
          ROLLBACK: _dump(rb), ROLLBACK_MD: rollback_md(rb),
          REFRESH: _dump(spec), REFRESH_MD: refresh_md(spec),
          README: readme_md(pre, nxt, audit, rb)}
    fs.update({k: v for k, v in refresh_fs.items() if k != README})
    return fs, {"csv": csvrec, "rollback": rb, **records}


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    d = REPO / OUT_DIR
    if texts is None:
        texts = {f"{OUT_DIR}/{q.name}": q.read_text() for q in sorted(d.iterdir())} \
            if d.is_dir() else {}
    own = {rel: text for rel, text in texts.items() if rel.startswith(OUT_DIR)}
    return _X().leaks(own)


def verify_offline() -> list[str]:
    X = _X()
    errs = X.verify_offline()
    try:
        pre = _read_json(PRECONDITIONS)
        nxt = _read_json(OPERATOR_NEXT)
        csvrec = _read_json(CSV_DRILLS)
        rb = _read_json(ROLLBACK)
        spec = _read_json(REFRESH)
    except (OSError, json.JSONDecodeError):
        return errs + ["a committed execution-automation artifact is absent or not JSON"]
    live_pre, live_next, audit = current_dynamic_records(rb)
    if pre != live_pre:
        errs.append("OWNER_PRECONDITIONS.json is not the current read-only precondition record")
    if nxt != live_next:
        errs.append("OPERATOR_NEXT.json is not the current corrected next-step record")
    xrec = _read_json(X.REHEARSAL)
    for rel, text in ((X.MISSING, _dump(audit)), (X.MISSING_MD, X.missing_md(audit)),
                      (X.README, X.readme_md(xrec, audit)),
                      (OPERATOR_NEXT_MD, operator_next_md(nxt)),
                      (PRECONDITIONS_MD, preconditions_md(pre)),
                      (CSV_DRILLS_MD, csv_md(csvrec)), (ROLLBACK_MD, rollback_md(rb)),
                      (REFRESH_MD, refresh_md(spec)),
                      (README, readme_md(pre, nxt, audit, rb))):
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the current records")
    if not csvrec.get("ok") or {r["id"] for r in csvrec.get("rows", [])} != {
            "C01_complete", "C02_partial", "C03_all_empty", "C04_verdict_without_notes",
            "C05_notes_without_verdict", "C06_code_outside_codebook", "C07_changed_issued_cell",
            "C08_short_row"}:
        errs.append("a returned-CSV drill is absent or does not hold")
    if not rb.get("ok") or {r["id"] for r in rb.get("rows", [])} != {"P04", "P05", "P06"}:
        errs.append("a rollback drill is absent or does not hold")
    if rb.get("source_rehearsal", {}).get("protocol_sha256") != xrec.get("protocol_sha256"):
        errs.append("the rollback drills are of another protocol hash")
    joined = json.dumps(rb.get("commands", {})) + json.dumps(nxt.get("commands", []))
    if "fp_protocol.py close" in joined or "adj-apply" in joined:
        errs.append("an operator command uses the unguarded closure or import")
    if spec.get("writes") != audit_regeneration_spec()["writes"]:
        errs.append("the audit-regeneration write list is not the script's")
    errs += leaks()
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("verify")
    sub.add_parser("owner-preconditions")
    sub.add_parser("operator-next")
    sub.add_parser("drills")
    r = sub.add_parser("refresh-audit")
    r.add_argument("--dry-run", action="store_true")
    v = sub.add_parser("validate-csv")
    v.add_argument("--sheet", type=Path, required=True)
    v.add_argument("--filled", type=Path, required=True)
    a = ap.parse_args(argv)

    if a.cmd == "verify":
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication execution automation verify: ok")
        return 1 if errs else 0
    if a.cmd == "owner-preconditions":
        out = owner_preconditions()
        print(_dump(out), end="")
        return out["exit_code"]
    if a.cmd == "operator-next":
        out = operator_next_here()
        print(_dump(out), end="")
        print(f"fp adjudication operator-next: {out['stage']} (waits on {out['waits_on']})")
        return out["exit_code"]
    if a.cmd == "drills":
        out = rollback_drills()
        print(_dump(out), end="")
        return 0 if out["ok"] else 1
    if a.cmd == "refresh-audit":
        out = refresh_audit(write=not a.dry_run)
        print(_dump(out), end="")
        return 0
    if a.cmd == "validate-csv":
        out = validate_returned_csv(a.sheet, a.filled)
        print(_dump(out), end="")
        return out["exit_code"]

    fs, rec = files()
    leaked = leaks(fs)
    if leaked:
        print("\n".join(leaked))
        return 1
    bad = [rel for rel, text in fs.items()
           if not (REPO / rel).is_file() or (REPO / rel).read_text() != text]
    if a.check:
        for rel in bad:
            print(f"{rel}: not what {SCRIPT} produces")
    else:
        for rel, text in fs.items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
        bad = []
    ok = rec["csv"]["ok"] and rec["rollback"]["ok"]
    print(f"fp adjudication execution automation: {'ok' if ok and not bad else 'NOT OK'}")
    return 0 if ok and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
