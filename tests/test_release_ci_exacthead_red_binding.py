"""Offline controls for the terminal red exact-head validation binding (D351)."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "release_ci_exacthead_red_binding",
    ROOT / "scripts" / "release_ci_exacthead_red_binding.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

BINDING = json.loads(R.BINDING.read_text())


def test_the_stored_terminal_red_binding_is_current_and_exactly_scoped():
    assert R.artifact_problems() == []
    assert BINDING["verdict"] == "red"
    assert BINDING["tests_verdict"] == "red"
    assert BINDING["run"]["id"] == 48109241008
    assert BINDING["run"]["commit"] == "537ea1fefc3de9433682fb43659dba851e30799f"
    assert BINDING["run"]["branch"] == R.BRANCH
    assert set(BINDING["jobs_not_succeeded"]) == {"fresh-clone", "fresh-clone-tex"}
    assert len(BINDING["failing_tests"]) == 8
    assert BINDING["steps_not_passed"] == ["test"]
    counts = BINDING["counts_as"]
    assert counts["completed_hosted_validation_run_evidence_at_subject_commit"] is True
    assert counts["red_validation_evidence_at_subject_commit"] is True
    assert counts["full_tier_receipt_evidence"] is True
    for key in ("green_validation_evidence_at_subject_commit",
                "extended_tier_project_validation_evidence", "active_slot_receipt",
                "slot_transfer", "release_order_closure", "wave_closure",
                "wave17_tail_evidence", "validation_of_any_descendant_or_other_commit",
                "third_party_or_independent_reproduction"):
        assert counts[key] is False


def test_the_full_receipt_bytes_are_exact_red_evidence_and_the_extended_receipt_is_absent():
    files = R.receipt_files()
    assert set(files) == {"github_actions_full_receipt.json"}
    full = next(row for row in BINDING["tiers"] if row["tier"] == "full")
    extended = next(row for row in BINDING["tiers"] if row["tier"] == "extended")
    data = files[full["file"]]
    assert R.sha256(data) == full["sha256"] == full["stored_receipt_sha256"]
    assert full["artifact_zip_digest"].startswith("sha256:")
    assert full["artifact_name"].endswith(BINDING["run"]["commit"])
    receipt = json.loads(data)
    assert receipt["commit"] == BINDING["run"]["commit"]
    assert receipt["content_tree_sha256"] == BINDING["content_tree_sha256_at_subject_commit"]
    assert receipt["all_steps_passed"] is False
    assert receipt["tree_clean_before"] is True
    assert receipt["tree_clean_after"] is True
    assert len(full["tests"]["failed"]) + len(full["tests"]["errors"]) == len(BINDING["failing_tests"])
    assert extended["receipt_stored"] is False
    assert extended["artifact_absent_or_unusable"] is True
    completeness = BINDING["receipt_tier_completeness"]
    assert completeness["full_receipt_stored"] is True
    assert completeness["extended_receipt_stored"] is False
    assert completeness["absent_extended_receipt_is_not_a_pass_and_not_a_project_validation_result"] is True


def test_the_openlayer_diagnosis_keeps_red_and_green_exact_evidence_outside_slot_credit_and_closure():
    diag = BINDING["receipt_openlayer_diagnosis"]
    assert diag["terminal_red_exact_head_evidence_present_for_subject_commit"] is True
    assert diag["green_exact_head_evidence_present_for_subject_commit"] is False
    assert diag["green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave"] is True
    for key in ("active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence"):
        assert diag[key] is False
    assert len(diag["slot_receipt_credit_still_requires_all"]) == 5
    assert "writes none of those files" in diag["why_exact_head_evidence_does_not_repair_the_open_layer"]


def test_the_semantic_gate_rejects_greening_slot_transfer_closure_or_descendant_promotion():
    rec = copy.deepcopy(BINDING)
    rec["verdict"] = "green"
    assert R.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["green_validation_evidence_at_subject_commit"] = True
    assert R.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["active_slot_receipt"] = True
    assert R.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["release_order_closure"] = True
    assert R.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["validation_of_any_descendant_or_other_commit"] = True
    assert R.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["receipt_openlayer_diagnosis"]["active_receipt_slots_credited_by_this_evidence"] = True
    assert R.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["receipt_openlayer_diagnosis"][
        "green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave"] = False
    assert R.semantic_problems(rec)


def test_the_offline_check_command_passes_without_network_or_slot_mutation():
    before = {p: (ROOT / p).read_bytes() for p in R.CI.RECEIPTS}
    p = subprocess.run([sys.executable, "scripts/release_ci_exacthead_red_binding.py", "check"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "no slot transfer" in p.stdout
    assert "extended receipt absent" in p.stdout
    assert {p: (ROOT / p).read_bytes() for p in R.CI.RECEIPTS} == before
