"""D240: owner/artifact dependency cascades for the false-positive adjudication.
Offline; dry-run placeholder files in temporary directories only."""
from __future__ import annotations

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


X = _load("fp_adjudication_owner_cascade")
E = _load("fp_adjudication_execution_automation")
H = _load("fp_adjudication_human_package")
P = _load("fp_protocol")


@pytest.fixture(scope="module")
def built():
    return X.files()


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["drills"]["ok"] and rec["controls"]["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert X.leaks(files) == []


def test_verify_offline_and_current_owner_state():
    assert X.verify_offline() == []
    dep = json.loads((REPO / X.CASCADE).read_text())
    agenda = json.loads((REPO / X.AGENDA).read_text())
    assert dep == X.dependency_cascade()
    assert agenda == X.operator_agenda()
    assert dep["scan"]["owner_decision_valid"] is False
    assert dep["scan"]["owner_decision_problems"] == [
        "results/v22/fp_audit/execution/OWNER_DECISION.json is absent"]
    assert dep["d228_artifacts_current"] is True
    assert agenda["active_stage"] == "O01" and agenda["waits_on"] == "owner"
    assert agenda["exit_code"] == 2


def test_dependency_graph_covers_owner_rater_adjudicator_and_rollback_artifacts():
    keys = {r["key"] for r in X.TRIGGERS}
    assert {"owner_decision_present", "first_rater_fileset", "second_rater_fileset",
            "adjudication_issue_set", "adjudication_returned_csv_supplied",
            "adjudication_filled_in_place", "withdrawal_record",
            "ordinary_revert_record", "late_takeback_record"} <= keys
    assert sorted(keys) == sorted(X.BOOLEAN_KEYS)
    for row in X.TRIGGERS:
        assert row["operator_controls"]
        assert row["appearance_requires_refresh"] is True
    assert X.REFRESH_COMMAND.endswith("fp_adjudication_owner_cascade.py refresh")


def test_transition_reads_appearances_and_hash_movement_without_content():
    before = {"triggers": {k: False for k in X.BOOLEAN_KEYS}, "sha256": {"worksheet": "a"}}
    after = {"triggers": {k: False for k in X.BOOLEAN_KEYS}, "sha256": {"worksheet": "b", "filled": "c"}}
    after["triggers"]["adjudication_filled_in_place"] = True
    assert X.transition(before, after) == {
        "appeared": ["adjudication_filled_in_place"], "disappeared": [],
        "hash_changed": ["worksheet"], "hash_appeared": ["filled"]}


def test_single_rater_closure_and_anchor_are_still_scanned(tmp_path):
    verdicts, guesses, recon = tmp_path / "verdicts", tmp_path / "blinding", tmp_path / "reconciliation"
    for d in (verdicts, guesses, recon):
        d.mkdir()
    (recon / "alice.closure.json").write_text("{}\n")
    (recon / "alice.trail_anchor.json").write_text("{}\n")
    scan = X.scan_review(verdicts, guesses, recon, "alice", None, None)
    assert scan["triggers"]["closure_record"] is True
    assert scan["triggers"]["review_trail_anchor"] is True
    assert scan["triggers"]["adjudication_issue_set"] is False


def test_estimate_status_is_a_scan_trigger_without_copying_the_estimate(tmp_path):
    verdicts, guesses, recon = tmp_path / "verdicts", tmp_path / "blinding", tmp_path / "reconciliation"
    for d in (verdicts, guesses, recon):
        d.mkdir()
    audit = tmp_path / "fp_audit.json"
    audit.write_text('{"hand_audit":{"status":"partial"}}\n')
    scan = X.scan_review(verdicts, guesses, recon, "alice", None, None, audit_json=audit)
    assert scan["triggers"]["hand_audit_estimate_recorded"] is True
    assert scan["hand_audit_status"] == "partial"
    assert scan["sha256"]["hand_audit_estimate"]
    audit.write_text('{"hand_audit":{"status":"not_done"}}\n')
    scan = X.scan_review(verdicts, guesses, recon, "alice", None, None, audit_json=audit)
    assert scan["triggers"]["hand_audit_estimate_recorded"] is False


def test_drill_record_covers_cascade_negative_space_and_both_rollback_routes(built):
    _files, rec = built
    rows = {r["id"]: r for r in rec["drills"]["rows"]}
    assert len(rows) == 16 and all(r["ok"] for r in rows.values())
    assert rows["C01"]["transition"]["appeared"] == ["owner_decision_present"]
    assert rows["C06"]["controls"]["key_names_current_lock_sheet_and_issued_hashes"] is True
    for i in ("C08", "C10", "C13", "C15"):
        assert rows[i]["transition"] == {"appeared": [], "disappeared": [],
                                         "hash_changed": [], "hash_appeared": []}
    assert rows["C11"]["transition"]["appeared"] == ["ordinary_revert_record"]
    assert rows["C11"]["controls"]["worksheet_is_as_issued_after_rollback"] is True
    assert rows["C16"]["transition"]["appeared"] == ["late_takeback_record"]
    assert rows["C16"]["controls"]["worksheet_is_as_issued_after_rollback"] is True
    assert rec["drills"]["owner_fixture_was_valid"] is False
    assert rec["drills"]["holds_a_code_or_an_item"] is False


def test_cross_artifact_controls_hold_and_check_real_consistency_not_prose(built):
    _files, rec = built
    controls = rec["controls"]
    assert controls["ok"] and len(controls["rows"]) == 14
    assert all(r["ok"] for r in controls["rows"])
    assert controls["rows"][0]["id"] == "X01"
    assert E.verify_offline() == []
    pre = E.owner_preconditions()
    audit = H.current_audit()
    assert pre["decision_present"] == audit["owner_decision"]["present"]
    assert pre["review_state"] == audit["review_state"]


def test_operator_agenda_is_exact_ordered_and_guarded(built):
    _files, rec = built
    agenda = rec["agenda"]
    assert [s["id"] for s in agenda["steps"]] == [f"A{k:02d}" for k in range(13)]
    assert "artifact appearance -> audit-current and refresh" in agenda["ordering_invariant"]
    for step in agenda["steps"]:
        assert step["commands"]
    a06 = next(s for s in agenda["steps"] if s["id"] == "A06")["commands"]
    assert any("validate-csv" in c for c in a06)
    assert any(c.endswith("--dry-run") for c in a06)
    assert a06.index(next(c for c in a06 if c.endswith("--dry-run"))) < a06.index(
        next(c for c in a06 if "guard.py apply" in c and not c.endswith("--dry-run")))
    joined = "\n".join(c for s in agenda["steps"] for c in s["commands"])
    assert "fp_adjudication_guard.py close" in joined
    assert "fp_protocol.py close" not in joined
    assert "adj-apply" not in joined
    assert "fp_adjudication_owner_cascade.py refresh" in joined


def test_refresh_dry_run_writes_nothing_and_is_current():
    watched = [REPO / X.OUT_DIR, REPO / H.OUT_DIR, REPO / E.OUT_DIR]
    before = {str(p): p.read_bytes() for d in watched for p in sorted(d.iterdir())}
    out = X.refresh(write=False)
    assert out["dry_run"] is True
    assert not any(r["would_change"] for r in out["files"])
    assert not any(r["would_change"] for r in out["d228_refresh_files"])
    after = {str(p): p.read_bytes() for d in watched for p in sorted(d.iterdir())}
    assert after == before


def test_repository_still_holds_no_human_or_model_verdict():
    verdicts = REPO / "results/v22/fp_audit/verdicts"
    assert sorted(p.name for p in verdicts.iterdir()) == ["README.md"]
    assert P.verify()["state"] == "not_started"
    assert X.leaks() == []
