"""Wave-24 hostile verifier/integration audit artifact controls (D327).

These tests read and rebuild the committed audit artifact. They run no model,
provider, network, container, episode or broad validation tier.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load():
    key = "_malha_test_w24_verifier_integration_audit"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "w24_verifier_integration_audit.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(M.RECORD.read_text())


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    return json.loads(M.outputs()[M.RECORD])


def test_committed_audit_is_current_and_every_guard_holds(committed, rebuilt):
    assert rebuilt == committed
    assert M.DOC.read_text() == M.outputs()[M.DOC]
    assert all(row["holds"] for row in committed["guards"])
    assert committed["schema"] == M.SCHEMA and committed["decision"] == "D327"


def test_red_exact_head_evidence_and_scope_are_not_hidden(committed):
    red = committed["red_exact_head_evidence"]
    assert red["hosted_run_id"] == 48014244814
    assert red["run_id_present_in_verifier"] is True
    assert red["all_five_exact_failures_present_in_verifier"] is True
    assert red["exact_receipts_corroborate_terminal_red_evidence"] is True
    assert len(red["expected_failures"]) == 5
    assert {r["tier"] for r in red["exact_receipt_copies"]} == {"extended", "full"}
    for receipt in red["exact_receipt_copies"]:
        assert receipt["hash_matches_verifier_report"] is True
        assert receipt["commit_is_audited_head"] is True
        assert receipt["content_tree_matches_verifier_report"] is True
        assert receipt["test_counts"]["collected"] == 3184
        assert receipt["test_counts"]["failed"] == 5
    scope = committed["scope"]
    assert scope["merge_base_is_exactly_wave23_head"] is True
    assert scope["range_commits"] == 29 and scope["range_merge_commits"] == 10
    assert scope["frozen_or_sealed_paths_changed_in_wave24_range"] == []
    assert scope["decision_log_append_only_in_range"] is True


def test_report_mapping_and_verifier_omission_are_machine_visible(committed):
    report = committed["integration_report_accuracy"]
    validation = report["d324_validator_against_wave24_integration_report"]
    assert validation["holds"] is False
    assert validation["unknown_finding_numbers"] == [11]
    assert validation["mapping_has_prior_finding_column"] is False
    assert "numbered_nonblocking_mapping_lacks_prior_finding_column" in validation["problems"]
    assert report["corrected_mapping_row_count"] == 10
    count = report["integration_report_append_only_output"]
    assert count["reported_commits_descending"] == 28
    assert count["recomputed_commits_descending"] == 29
    assert count["verifier_omission_visible"] is True


def test_accepted_checkpoint_overlap_is_recomputed_and_bounded(committed):
    overlap = committed["accepted_checkpoint_overlap"]
    assert overlap["accepted_checkpoint_row_count"] == 10
    assert overlap["all_accepted_commits_present"] is True
    assert overlap["all_accepted_commits_merge_at_wave23_head"] is True
    assert overlap["no_accepted_checkpoint_moved_scientific_source_or_sealed_results"] is True
    assert overlap["integration_report_explicitly_admits_overlap"] is True
    assert overlap["no_branch_was_rejected_is_disclosed"] is True
    assert "does not prove epistemic independence" in overlap["machine_assessment_boundary"]
    shared = {r["path"]: r["checkpoint_numbers"]
              for r in overlap["shared_evidence_control_paths_excluding_decision_log"]}
    assert shared["scripts/lane_check_tier.py"] == [1, 6, 8]
    assert shared["results/provenance/frozen_bases.json"] == [3, 4, 5, 6, 7, 8, 10]
    assert shared["results/audit/w19_ready_verifier/AUDIT.json"] == [3, 6, 10]
    assert shared["results/ci/final_head_transport/CLOSURE_SCOPE.md"] == [1, 10]
    assert shared["results/ci/final_head_tests/w23/final_push/github_actions_receipt.json"] == [3, 10]
    assert shared["results/v23_h5_measurement_depth/measurement_depth.json"] == [9, 10]
    assert all(not r["scientific_source_or_sealed_result_paths_changed"]
               for r in overlap["accepted_checkpoint_rows"])


def test_smallest_repairs_are_recorded_without_overclaiming(committed):
    repairs = committed["smallest_repair_state"]
    assert repairs["thirdparty_execution_proof"]["artifact_problems"] == []
    assert repairs["thirdparty_execution_proof"]["hash_binding_current"] is True
    rehearsal = repairs["final_head_export_rehearsal"]
    assert rehearsal["all_as_expected"] is True
    assert rehearsal["bundle_list_matches_store"] is True
    assert rehearsal["red_wave23_bundle_all_as_expected"] is True
    assert rehearsal["hosted_red_negative_control"]["refused_as_expected"] is True
    assert all(repairs["missing_cells_clock_isolation"].values())
    lane_tier = repairs["lane_tier_consequence"]
    assert lane_tier["entry_program_blob_differs_from_audited_head"] is True
    assert lane_tier["final_head_local_check_placement"] == "suite"
    assert lane_tier["final_head_export_rehearsal_check_placement"] == "worker_only"
    assert lane_tier["final_head_export_rehearsal_check_worker_justification"] == {
        "kind": "covered_strong_check", "covered_by": "final-head-local-check"}
    assert lane_tier["local_check_probe_names_current_program_blob"] is True
    assert lane_tier["coverage_is_derived_from_the_same_table"] is True
    assert lane_tier["lane_doc_records_covered_strong_check"] is True
    boundaries = committed["claim_boundaries"]
    assert boundaries["hosted_container_artifact_problems"] == []
    assert boundaries["hosted_container_claims_remain_bounded"] is True
    assert boundaries["d326_explicitly_admits_checkpoint_overlap"] is True
    assert boundaries["owning_d327_entry_present"] is True
    assert committed["audit_boundary"]["network_contacted"] is False
    assert committed["audit_boundary"]["frozen_file_or_sealed_input_edited"] is False


def test_normalized_sources_have_no_privacy_shapes(committed):
    for row in committed["sources"].values():
        assert row["email_shape_count"] == 0
        assert row["machine_home_path_count"] == 0
