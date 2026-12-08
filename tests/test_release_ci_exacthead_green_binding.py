"""Offline controls for the terminal green exact-head validation binding (D338)."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "release_ci_exacthead_green_binding",
    ROOT / "scripts" / "release_ci_exacthead_green_binding.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

BINDING = json.loads(G.BINDING.read_text())


def test_the_stored_terminal_green_binding_is_current_and_exactly_scoped():
    assert G.artifact_problems() == []
    assert BINDING["verdict"] == "green"
    assert BINDING["tests_verdict"] == "green"
    assert BINDING["run"]["id"] == 48049938119
    assert BINDING["run"]["commit"] == "888beb69f653aeb1b3b4a30112df14af17df563c"
    assert BINDING["run"]["branch"] == G.BRANCH
    assert BINDING["jobs_not_succeeded"] == []
    assert BINDING["other_runs_of_the_commit_not_green"] == []
    assert BINDING["failing_tests"] == []
    assert BINDING["steps_not_passed"] == []
    assert len(BINDING["tiers"]) == 2
    assert all(t["receipt_stored"] is True for t in BINDING["tiers"])
    assert all(t["green"] is True and t["tests_green"] is True for t in BINDING["tiers"])
    counts = BINDING["counts_as"]
    assert counts["completed_hosted_validation_run_evidence_at_subject_commit"] is True
    assert counts["green_validation_evidence_at_subject_commit"] is True
    for key in ("active_slot_receipt", "slot_transfer", "release_order_closure", "wave_closure",
                "wave17_tail_evidence", "validation_of_any_descendant_or_other_commit",
                "third_party_or_independent_reproduction"):
        assert counts[key] is False


def test_the_receipt_bytes_zip_digests_and_test_facts_are_intake_evidence():
    files = G.receipt_files()
    assert set(files) == {"github_actions_receipt.json", "github_actions_full_receipt.json"}
    for row in BINDING["tiers"]:
        data = files[row["file"]]
        assert G.sha256(data) == row["sha256"] == row["stored_receipt_sha256"]
        assert row["artifact_zip_digest"].startswith("sha256:")
        assert row["artifact_name"].endswith(BINDING["run"]["commit"])
        receipt = json.loads(data)
        assert receipt["commit"] == BINDING["run"]["commit"]
        assert receipt["content_tree_sha256"] == BINDING["content_tree_sha256_at_subject_commit"]
        assert receipt["all_steps_passed"] is True
        assert receipt["tree_clean_before"] is True
        assert receipt["tree_clean_after"] is True
        tests = row["tests"]
        assert tests["collected"] == tests["passed"] + tests["skipped"]
        assert tests["failed"] == tests["errors"] == []


def test_the_openlayer_diagnosis_keeps_exact_green_evidence_outside_slot_credit_and_closure():
    diag = BINDING["receipt_openlayer_diagnosis"]
    assert diag["terminal_green_exact_head_evidence_present_for_subject_commit"] is True
    for key in ("active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence"):
        assert diag[key] is False
    assert len(diag["slot_receipt_credit_still_requires_all"]) == 5
    assert "writes none of those files" in diag["why_green_exact_evidence_does_not_repair_the_open_layer"]


def test_the_semantic_gate_rejects_slot_transfer_closure_or_descendant_promotion():
    rec = copy.deepcopy(BINDING)
    rec["verdict"] = "red"
    assert G.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["active_slot_receipt"] = True
    assert G.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["release_order_closure"] = True
    assert G.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["validation_of_any_descendant_or_other_commit"] = True
    assert G.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["receipt_openlayer_diagnosis"]["active_receipt_slots_credited_by_this_evidence"] = True
    assert G.semantic_problems(rec)


def test_the_offline_check_command_passes_without_network_or_slot_mutation():
    before = {p: (ROOT / p).read_bytes() for p in G.CI.RECEIPTS}
    p = subprocess.run([sys.executable, "scripts/release_ci_exacthead_green_binding.py", "check"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "no slot transfer" in p.stdout
    assert {p: (ROOT / p).read_bytes() for p in G.CI.RECEIPTS} == before
