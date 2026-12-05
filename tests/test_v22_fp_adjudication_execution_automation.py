"""D223: execution automation around the human false-positive adjudication package.
Offline; placeholder codes in temporary directories only."""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


X = _load("fp_adjudication_execution_automation")
H = _load("fp_adjudication_human_package")
D = _load("fp_adjudication_design")
P = _load("fp_protocol")
C = _load("check_v22_fp_verdicts")


@pytest.fixture(scope="module")
def built():
    return X.files()


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["csv"]["ok"] and rec["rollback"]["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert X.leaks(files) == []


def test_verify_offline_and_the_stateful_artifacts_are_current():
    assert X.verify_offline() == []
    pre = json.loads((REPO / X.PRECONDITIONS).read_text())
    nxt = json.loads((REPO / X.OPERATOR_NEXT).read_text())
    assert pre == X.owner_preconditions()
    assert nxt == X.operator_next_here()
    assert pre["preflight_verdict"] == "no_go"
    assert pre["preflight_reason"] == "awaiting_owner_decision"
    assert pre["decision_problems"] == [
        "results/v22/fp_audit/execution/OWNER_DECISION.json is absent"]
    assert nxt["stage"] == "O01" and nxt["waits_on"] == "owner"
    assert "owner-preconditions" in "\n".join(nxt["commands"])
    assert "refresh-audit" in "\n".join(nxt["commands"])


def test_corrected_commands_route_adjudication_stages_through_d208_and_d219():
    assert X.corrected_commands("O07", []) == [
        s["command"] for s in H.operator_steps() if s["phase"] == "2_issue"]
    returned = X.corrected_commands("O08", ["old adj-apply command"])
    joined = "\n".join(returned)
    assert "fp_adjudication_human_package.py audit-data" in joined
    assert "fp_adjudication_guard.py apply" in joined
    assert "adj-apply" not in joined
    closed = "\n".join(X.corrected_commands("O10", ["uv run python scripts/fp_protocol.py close"]))
    assert "fp_adjudication_guard.py audit" in closed
    assert "fp_adjudication_guard.py close" in closed
    assert "fp_protocol.py close" not in closed
    assert X.corrected_commands("O04", ["unchanged"]) == ["unchanged"]


def _write_sheet(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=D.SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def _rows():
    base = {c: f"x{c}" for c in D.SHEET_COLUMNS}
    base.update(adj_order="1", resolved_verdict="", resolution_notes="")
    return [base, dict(base, adj_order="2")]


def test_returned_csv_validation_dispositions_and_shape_errors(tmp_path):
    rows = _rows()
    sheet, filled = tmp_path / "sheet.csv", tmp_path / "filled.csv"
    _write_sheet(sheet, rows)
    _write_sheet(filled, rows)
    rep = X.validate_returned_csv(sheet, filled)
    assert rep["disposition"] == "all_empty_do_not_import_ask_for_a_corrected_file_or_withdraw"
    assert not rep["malformed"] and rep["exit_code"] == 2

    code = C.CODES[0]
    full = [dict(r, resolved_verdict=code, resolution_notes="note") for r in rows]
    _write_sheet(filled, full)
    rep = X.validate_returned_csv(sheet, filled)
    assert rep["disposition"] == "complete_ready_for_guarded_dry_run"
    assert rep["complete"] and rep["exit_code"] == 0

    partial = [full[0], rows[1]]
    _write_sheet(filled, partial)
    rep = X.validate_returned_csv(sheet, filled)
    assert rep["disposition"].startswith("incomplete_partial_abstention")
    assert not rep["malformed"] and rep["exit_code"] == 2

    bad = [dict(rows[0], resolution_notes="note"), rows[1]]
    _write_sheet(filled, bad)
    rep = X.validate_returned_csv(sheet, filled)
    assert rep["disposition"].startswith("malformed_return_to_adjudicator")
    assert rep["malformed"] and rep["exit_code"] == 1
    assert not any("placeholder" in str(row) for row in rep["rows_with_issues"])

    with filled.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(D.SHEET_COLUMNS)
        w.writerow([rows[0][c] for c in D.SHEET_COLUMNS[:-1]])
    rep = X.validate_returned_csv(sheet, filled)
    assert rep["malformed"] and any("field count" in e for e in rep["structural_errors"])


def test_returned_csv_drill_record_covers_complete_incomplete_empty_and_malformed(built):
    _files, rec = built
    rows = {r["id"]: r for r in rec["csv"]["rows"]}
    assert len(rows) == 8 and all(r["ok"] for r in rows.values())
    assert rows["C01_complete"]["observed"]["complete"] is True
    assert rows["C02_partial"]["observed"]["malformed"] is False
    assert rows["C03_all_empty"]["observed"]["disposition"].startswith("all_empty")
    for key in ("C04_verdict_without_notes", "C05_notes_without_verdict",
                "C06_code_outside_codebook", "C07_changed_issued_cell", "C08_short_row"):
        assert rows[key]["observed"]["malformed"] is True
    assert rec["csv"]["holds_a_code_or_an_item"] is False


def test_rollback_drill_matrix_has_exact_guarded_commands_and_rehearsal_rows(built):
    _files, rec = built
    rb = rec["rollback"]
    assert rb["ok"] and [r["id"] for r in rb["rows"]] == ["P04", "P05", "P06"]
    assert all(r["ok"] for r in rb["rows"])
    commands = rb["commands"]
    assert all(len(v) == 2 and v[0].endswith("--dry-run") for v in commands.values())
    joined = "\n".join(c for cs in commands.values() for c in cs)
    assert "fp_adjudication_rehearsal.py revert" in joined
    assert "fp_adjudication_guard.py take-back" in joined
    assert "fp_adjudication_absence.py withdraw" in joined
    assert "fp_protocol.py close" not in joined and "adj-apply" not in joined


def test_refresh_audit_dry_run_writes_nothing_and_matches_committed_state(tmp_path):
    before = {str(p): p.read_bytes() for p in (REPO / X.OUT_DIR).iterdir()}
    before.update({str(p): p.read_bytes() for p in (REPO / H.OUT_DIR).iterdir()})
    out = X.refresh_audit(write=False)
    assert out["dry_run"] is True
    assert not any(row["would_change"] for row in out["files"])
    after = {str(p): p.read_bytes() for p in (REPO / X.OUT_DIR).iterdir()}
    after.update({str(p): p.read_bytes() for p in (REPO / H.OUT_DIR).iterdir()})
    assert after == before
    assert tmp_path.iterdir() is not None  # the command is repository-read-only here


def test_audit_regeneration_contract_names_exactly_the_state_dependent_writes():
    spec = X.audit_regeneration_spec()
    assert spec["writes"] == [
        H.MISSING, H.MISSING_MD, H.README,
        X.OPERATOR_NEXT, X.OPERATOR_NEXT_MD, X.PRECONDITIONS, X.PRECONDITIONS_MD, X.README]
    assert "a verdict" in spec["does_not_write"]
    assert "synthetic rehearsal is not rerun" in " ".join(spec["invariants"])


def test_repository_still_holds_no_human_or_model_verdict():
    verdicts = REPO / "results/v22/fp_audit/verdicts"
    assert sorted(p.name for p in verdicts.iterdir()) == ["README.md"]
    assert P.verify()["state"] == "not_started"
    assert X.leaks() == []
