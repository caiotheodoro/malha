"""Offline controls for the green ordinary-validation evidence of the wave-27 exact final head."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "hosted_validation_w27_exactfinalhead_green_evidence",
    ROOT / "scripts" / "hosted_validation_w27_exactfinalhead_green_evidence.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

BINDING = json.loads(H.BINDING.read_text())


def test_the_stored_green_validation_binding_is_current_and_exactly_scoped():
    assert H.artifact_problems() == []
    assert BINDING["verdict"] == "green"
    assert BINDING["tests_verdict"] == "green"
    assert BINDING["run"]["id"] == 48192175921
    assert BINDING["run"]["commit"] == "758b382ee96fedc8392300fed3824c673b568267"
    assert BINDING["run"]["branch"] == "hillclimb/w27-integrated-malha"
    assert BINDING["jobs_not_succeeded"] == []
    assert BINDING["failing_tests"] == []
    assert BINDING["steps_not_passed"] == []
    assert len(BINDING["tiers"]) == 2
    assert all(t["receipt_stored"] is True for t in BINDING["tiers"])
    assert all(t["commit"] == BINDING["run"]["commit"] for t in BINDING["tiers"])
    assert all(t["green"] is True and t["tests_green"] is True for t in BINDING["tiers"])
    counts = BINDING["counts_as"]
    assert counts["completed_hosted_validation_run_evidence_at_exact_final_head"] is True
    assert counts["green_validation_evidence"] is True
    assert counts["red_validation_evidence"] is False
    assert counts["container_reproduction_evidence"] is False
    assert counts["exact_final_head_publication_evidence_for_release_artifacts"] is False
    assert counts["evidence_for_any_other_commit"] is False
    assert counts["independent_or_third_party_execution"] is False
    assert counts["release_order_closure"] is False
    assert counts["upload_tag_publication_or_owner_decision"] is False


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
        assert receipt["content_tree_sha256"] == BINDING["content_tree_sha256_at_exact_final_head"]


def test_the_semantic_gate_rejects_red_container_publication_or_owner_promotion():
    rec = copy.deepcopy(BINDING)
    rec["verdict"] = "red"
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["exact_final_head_publication_evidence_for_release_artifacts"] = True
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["container_reproduction_evidence"] = True
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["release_order_closure"] = True
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["upload_tag_publication_or_owner_decision"] = True
    assert H.semantic_problems(rec)
    rec = copy.deepcopy(BINDING)
    rec["counts_as"]["independent_or_third_party_execution"] = True
    assert H.semantic_problems(rec)
