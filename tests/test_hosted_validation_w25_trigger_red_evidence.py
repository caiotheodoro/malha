"""Offline controls for the red ordinary-validation evidence of the wave-25 trigger commit."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "hosted_validation_w25_trigger_red_evidence",
    ROOT / "scripts" / "hosted_validation_w25_trigger_red_evidence.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

BINDING = json.loads(H.BINDING.read_text())


def test_the_stored_red_validation_binding_is_current_and_exactly_scoped():
    assert H.artifact_problems() == []
    assert BINDING["verdict"] == "red"
    assert BINDING["tests_verdict"] == "red"
    assert BINDING["run"]["id"] == 48030397970
    assert BINDING["run"]["commit"] == "8f7e23f1f43065fb82fa0e6718d68e03e39b50bb"
    assert BINDING["run"]["branch"] == H.BRANCH
    assert set(BINDING["jobs_not_succeeded"]) == {"fresh-clone", "fresh-clone-tex"}
    assert BINDING["other_runs_of_the_commit_not_green"] == []
    assert BINDING["other_runs_of_the_commit_jobs_unobserved"] == [48030398149]
    assert BINDING["other_runs_of_the_commit_not_shown_green"] == [48030398149]
    assert BINDING["other_runs_of_the_commit_green"] == []
    assert len(BINDING["tiers"]) == 2
    assert all(t["receipt_stored"] is True for t in BINDING["tiers"])
    assert all(t["commit"] == BINDING["run"]["commit"] for t in BINDING["tiers"])
    assert all(t["green"] is False for t in BINDING["tiers"])
    assert "tests.test_frozen_base::test_committed_record_against_this_clone" in BINDING["failing_tests"]
    counts = BINDING["counts_as"]
    assert counts["completed_hosted_validation_run_evidence_at_trigger_commit"] is True
    assert counts["red_validation_evidence"] is True
    assert counts["green_validation_evidence"] is False
    assert counts["container_reproduction_evidence"] is False
    assert counts["evidence_for_wave24_reproduction_commit"] is False
    assert counts["evidence_for_later_evidence_preservation_commits"] is False
    assert counts["independent_or_third_party_execution"] is False


def test_the_receipt_bytes_and_zip_digests_are_the_intake_evidence():
    files = H.receipt_files()
    assert set(files) == {"github_actions_receipt.json", "github_actions_full_receipt.json"}
    for row in BINDING["tiers"]:
        data = files[row["file"]]
        assert H.sha256(data) == row["sha256"] == row["stored_receipt_sha256"]
        assert row["artifact_zip_digest"].startswith("sha256:")
        assert row["artifact_name"].endswith(BINDING["run"]["commit"])
        receipt = json.loads(data)
        assert receipt["commit"] == BINDING["run"]["commit"]
        assert receipt["content_tree_sha256"] == BINDING["content_tree_sha256_at_trigger_commit"]


def test_the_semantic_gate_rejects_green_container_or_later_commit_promotion():
    rec = copy.deepcopy(BINDING)
    rec["verdict"] = "green"
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["green_validation_evidence"] = True
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["container_reproduction_evidence"] = True
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["evidence_for_later_evidence_preservation_commits"] = True
    assert H.semantic_problems(rec)
