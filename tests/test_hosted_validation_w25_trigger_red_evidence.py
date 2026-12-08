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
    assert "other_runs_of_the_commit_not_green" not in BINDING
    others = BINDING["other_runs_of_the_commit"]
    assert others["observed_not_green"] == []
    assert others["success_with_job_detail_not_stored"] == [48030398149]
    assert others["not_proven_green_at_job_detail_standard"] == [48030398149]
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


def test_the_successful_container_row_is_not_misnamed_as_not_green():
    assert BINDING["schema"] == "malha-hosted-validation-w25-trigger-red/2"
    assert H.LEGACY_OTHER_RUNS_FIELD not in BINDING
    others = BINDING["other_runs_of_the_commit"]
    assert others["replaces_legacy_field"] == H.LEGACY_OTHER_RUNS_FIELD
    assert others["observed_not_green"] == []
    assert others["success_with_job_detail_not_stored"] == [48030398149]
    assert others["not_proven_green_at_job_detail_standard"] == [48030398149]
    row = others["rows"][0]
    assert row["id"] == 48030398149
    assert row["workflow_file"] == ".github/workflows/repro-pool-container-w25-exactw24-full.yml"
    assert row["conclusion"] == "success" and row["job_rows_stored"] == 0
    assert row["classification"] == "success_with_job_detail_not_stored"
    assert BINDING["verdict"] == "red"                 # the repair changes no verdict


def test_the_other_run_classifier_distinguishes_missing_detail_from_failure():
    def run(rid, conclusion, jobs):
        return {"id": rid, "head_sha": H.TRIGGER_COMMIT, "status": "completed",
                "conclusion": conclusion, "jobs": jobs}

    obs = {"runs": [
        run(1, "success", []),
        run(2, "failure", []),
        run(3, "success", [{"conclusion": "success"}]),
        run(4, "success", [{"conclusion": "failure"}]),
    ]}
    got = H.other_run_semantics(obs)
    assert got["success_with_job_detail_not_stored"] == [1]
    assert got["observed_not_green"] == [2, 4]
    assert got["not_proven_green_at_job_detail_standard"] == [1, 2, 4]
    assert 3 not in got["not_proven_green_at_job_detail_standard"]


def test_the_semantic_gate_rejects_renaming_a_successful_undetailed_row_as_not_green():
    rec = copy.deepcopy(BINDING)
    rec["other_runs_of_the_commit"]["observed_not_green"] = [48030398149]
    problems = H.semantic_problems(rec)
    assert any("other-runs block" in p or "observed-not-green" in p for p in problems)
    rec = copy.deepcopy(BINDING)
    rec["other_runs_of_the_commit_not_green"] = [48030398149]
    assert any("legacy other-runs-not-green" in p for p in H.semantic_problems(rec))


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
