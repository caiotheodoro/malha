"""Executable blinded-labeling workflow layer (D304).

These tests use fixture ids and placeholder values only in temporary directories. They create
no verdict, origin guess, adjudication answer or human label in the repository.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v23_fp_adjudication_blind_workflow"


def _load(name: str):
    key = f"_malha_test_blind_workflow_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("fp_adjudication_blind_workflow")
D = M._load("fp_adjudication_design")


def test_committed_artifacts_are_byte_current_and_verify_clean():
    fs, obj = M.files()
    assert obj["rehearsal"]["ok"]
    assert obj["cascade"]["current_state"] == "no_human_review_started"
    for rel, text in fs.items():
        assert (REPO / rel).read_text(encoding="utf-8") == text, f"stale: {rel}"
    assert M.verify_committed() == []


def test_workflow_extends_the_wave22_contract_as_machine_executable_steps():
    workflow = M.workflow_spec(M.boundary())
    stages = {s["stage"]: s for s in workflow["stage_machine"]}
    assert {
        "W00_no_review_started", "W01_owner_decision", "W02_packet_issue_and_verification",
        "W03_independent_blind_labeling", "W04_rater_return_validation_before_import",
        "W05_guarded_import", "W06_reconciliation_lock", "W07_worksheet_open_and_check",
        "W08_adjudication_branch_only_if_needed", "W09_closure_and_seals",
        "W10_consequence_refresh",
    } == set(stages)
    assert stages["W01_owner_decision"]["actor"] == "owner"
    assert stages["W01_owner_decision"]["executable_by_program"] is False
    assert "validate-rater-archive" in stages["W04_rater_return_validation_before_import"]["command"]
    assert "reconcile lock" in stages["W06_reconciliation_lock"]["command"]
    assert "reconcile open" in stages["W07_worksheet_open_and_check"]["command"]
    adj_steps = stages["W08_adjudication_branch_only_if_needed"]["command_steps"]
    adj_modes = [x["mode"] for x in adj_steps]
    assert "dry_run" in adj_modes
    apply_dry = next(n for n, x in enumerate(adj_steps)
                     if "guard.py apply" in x["command"] and x["mode"] == "dry_run")
    apply_write = next(n for n, x in enumerate(adj_steps)
                       if "guard.py apply" in x["command"] and x["mode"] == "write_after_gate")
    assert apply_dry < apply_write
    close_steps = stages["W09_closure_and_seals"]["command_steps"]
    close_dry = next(n for n, x in enumerate(close_steps)
                     if "guard.py close" in x["command"] and x["mode"] == "dry_run")
    close_write = next(n for n, x in enumerate(close_steps)
                       if "guard.py close" in x["command"] and x["mode"] == "write_after_gate")
    assert close_dry < close_write
    assert "never hand-edit generated artifacts" in stages["W10_consequence_refresh"]["gate"]
    assert any("independent labels remain primary" in x for x in workflow["hard_boundaries"])
    sources = {s["path"] for s in workflow["source_inputs"]}
    assert str(M.CONTRACT_DIR / "RECONCILIATION_SCHEMA.json") in sources
    assert str(M.CONTRACT_DIR / "CONSEQUENCE_PROPAGATION_PLAN.json") in sources


def test_rater_archive_validator_accepts_fixture_shape_and_refuses_manifest_mismatch():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        archive, _files = M._archive_fixture(root, M.FIXTURE_A, "first", "primary")
        valid = M.validate_rater_archive(archive, "first", M.FIXTURE_A,
                                         sha256=M._sha_file(archive))
        assert valid["ok"] and valid["exit_code"] == 0 and valid["writes"] == []
        assert valid["problems"] == []
        bad_archive, _bad = M._archive_fixture(root, M.FIXTURE_B, "second", "reliability",
                                               mutate_csv=True)
        invalid = M.validate_rater_archive(bad_archive, "second", M.FIXTURE_B)
        assert not invalid["ok"] and invalid["exit_code"] == 1
        assert any(p["code"] == "I04" for p in invalid["problems"])
        blob = json.dumps(valid) + json.dumps(invalid)
        assert "false_claim" not in blob and "true_fact" not in blob


def test_reconciliation_lock_rehearsal_proves_lock_derivation_and_immutability():
    with tempfile.TemporaryDirectory() as td:
        out = M.lock_rehearsal(Path(td))
    assert out["lock_written"] and out["worksheet_written"]
    C = M._load("check_v22_fp_verdicts")
    assert out["n_shared"] == len(C.issued_sheets()["reliability"]["order"])
    assert out["n_disagreement_rows"] == 1
    assert out["n_resolved_rows"] == 0
    assert out["check_errors_after_open"] == 0
    assert out["lock_freezes_file_count"] == 4
    assert out["lock_records_origin_guess_file_count"] == 2
    assert out["rewrite_refused"]
    assert out["mutation_detected_after_lock"] and out["mutation_error_count"] == 1
    assert out["clean_after_restore"]
    assert out["all_values_remained_in_temporary_scratch"]


def test_reconciliation_contract_and_cascade_are_pre_label_and_nonwriting():
    b = M.boundary()
    locks = M.locks_contract(b)
    assert locks["current_tree_boundary"]["pre_label_state"]
    assert locks["checker_entry_points_present"]
    assert locks["fill_fields_after_open"] == ["resolved_verdict", "resolved_by", "resolved_on",
                                               "resolution_notes"]
    assert "the lock happens before either rater sees the other's code" in locks["preconditions"]
    cascade = M.cascade_preview()
    assert cascade["ok"] and cascade["current_state"] == "no_human_review_started"
    assert cascade["n_present_triggers"] == 0 and cascade["writes"] == []
    assert cascade["refresh_command"] == "uv run python scripts/fp_adjudication_owner_cascade.py refresh"
    assert "registered H5 or any registered input" in cascade["scientific_consequences_never_automatic"]


def test_owner_packet_is_exact_but_makes_no_owner_action():
    obj = M.build_objects()
    owner = obj["owner"]
    assert owner["current_state"] == "no_human_review_started"
    assert owner["first_owner_action"].startswith("The owner alone")
    assert len(owner["stage_sequence"]) == 11
    assert "validate-rater-archive" in owner["validation_commands"]["rater_archive"]
    assert "validate-adjudication-csv" in owner["validation_commands"]["adjudication_csv"]
    text = (OUT / "OWNER_PACKET.md").read_text(encoding="utf-8")
    assert "do not paste a model output" in text
    assert "do not edit an independent CSV" in text
    assert "cp results/v22/fp_audit/execution/OWNER_DECISION.template.json" not in text


def test_generated_pack_has_no_item_ids_fixture_values_or_review_files():
    assert M.leaks() == []
    rehearsal = json.loads((OUT / "WORKFLOW_REHEARSAL.json").read_text())
    assert rehearsal["ok"]
    assert rehearsal["fixture_boundary"]["repository_review_files_written"] == 0
    assert rehearsal["fixture_boundary"]["placeholder_values_never_committed"] is True
    fp_root = REPO / "results/v22/fp_audit"
    assert not list((fp_root / "verdicts").glob("*.csv"))
    assert not list((fp_root / "reconciliation").glob("*.lock.json"))
    assert not list((fp_root / "reconciliation").glob("*.adjudication.*"))
    assert not (fp_root / "execution/OWNER_DECISION.json").exists()


def test_adjudication_csv_wrapper_preserves_nonwriting_disposition():
    # Minimal positional fixture: no real item, no real adjudication and no committed value.
    base = {c: f"fixture-{n}" for n, c in enumerate(D.SHEET_COLUMNS)}
    base.update(adj_order="1", resolved_verdict="", resolution_notes="")
    with tempfile.TemporaryDirectory() as td:
        sheet = Path(td) / "sheet.csv"
        filled = Path(td) / "filled.csv"
        for path in (sheet, filled):
            with path.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=D.SHEET_COLUMNS)
                w.writeheader()
                w.writerow(base)
        rep = M.validate_adjudication_csv(sheet, filled)
    assert rep["schema"] == M.SCHEMA
    assert rep["writes"] == []
    assert rep["disposition"] == "all_empty_do_not_import_ask_for_a_corrected_file_or_withdraw"
    assert "no answered value" in rep["evidential_status"]
