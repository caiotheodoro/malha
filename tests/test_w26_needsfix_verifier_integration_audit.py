"""Wave-26 needs-fix verifier/integration hostile-audit artifact controls (D359).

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
    key = "_malha_test_w26_needsfix_verifier_integration_audit"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "w26_needsfix_verifier_integration_audit.py")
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
    assert committed["schema"] == M.SCHEMA and committed["decision"] == "D359"


def test_terminal_red_is_exact_and_tier_decomposed(committed):
    term = committed["terminal_red_evidence"]
    assert term["run"]["id"] == 48109241008
    assert term["run"]["head_sha"] == M.AUDITED_HEAD
    assert term["run"]["status"] == "completed" and term["run"]["conclusion"] == "failure"
    assert term["both_expected_jobs_completed_failure"] is True
    assert term["no_other_run_listed_at_exact_head"] is True
    assert term["content_hash_matches_verifier"] is True
    full = term["full_tier"]
    assert full["classification"] == "validation_red_unfiltered_suite_ran_and_failed"
    assert full["artifact_api_digest_matches_zip_hash"] is True
    assert full["receipt_hash_matches_observation_and_verifier"] is True
    assert full["commit_is_audited_head"] is True
    assert full["content_tree_matches_recomputed_audited_head"] is True
    assert full["red_classification_is_exact_test_failure"] is True
    assert full["test_step_command_is_unfiltered_pytest"] is True
    assert full["test_counts"] == {
        "collected": 3290, "passed": 3282, "failed": 8, "errors": 0, "skipped": 0}
    extended = term["extended_tier"]
    assert extended["classification"] == "infrastructure_red_before_project_validation"
    assert extended["raw_hash_matches_verifier_disclosure"] is True
    assert extended["mentions_micromamba_2_10_fetch"] is True
    assert extended["mentions_http_500"] is True
    assert extended["no_extended_receipt_artifact_uploaded"] is True
    assert all(term["classification_challenge"].values())
    assert all(term["boundary"].values())


def test_eight_failures_and_smallest_repair_are_machine_visible(committed):
    repairs = committed["eight_generated_audit_failures_and_repair"]
    assert repairs["receipt_failing_tests_are_exactly_the_verifier_eight"] is True
    assert len(repairs["receipt_failing_tests_as_pytest_cli_nodes"]) == 8
    assert repairs["verifier_local_log_starts_with_eight_failures"] is True
    assert repairs["verifier_local_log_names_all_eight_failures"] is True
    assert repairs["failure_count_is_tests_not_audit_artifacts"]["failed_test_count"] == 8
    assert repairs["failure_count_is_tests_not_audit_artifacts"]["owning_audit_script_count"] == 5
    assert all(repairs["root_causes_named_by_verifier"].values())
    repair = repairs["smallest_repair"]
    assert repair["manifest_schema_problems"] == []
    assert len(repair["manifest_sha256"]) == 64
    assert repair["manifest_observed_exit_zero"] is True
    assert repair["manifest_selectors_are_exactly_the_eight_failed_nodes"] is True
    assert repair["manifest_is_machine_generated"] is True
    manifest = json.loads(M.REPAIR_MANIFEST.read_text())
    assert manifest["commands"][0]["observed_exit"] == 0
    assert len(manifest["commands"][0]["test_selectors"]) == 8


def test_command_manifest_defect_is_exact_and_not_retroactively_hidden(committed):
    command = committed["focused_command_manifest_failure"]
    validation = command["wave26_integration_report_validation_against_wave25_verifier"]
    assert command["numbered_finding_mapping_is_exact"] is True
    assert validation["expected_finding_numbers"] == list(range(1, 12))
    assert validation["mapped_finding_numbers"] == list(range(1, 12))
    assert command["sole_problem_is_focused_command_selection"] is True
    assert validation["problems"] == ["focused_pytest_evidence_lacks_exact_commands_or_manifest"]
    assert command["only_extracted_pytest_command_is_broad_nonterminal_no_selection"] is True
    assert validation["exact_pytest_commands_without_test_selection"] == [".venv/bin/python -m pytest -q -x"]
    correction = command["smallest_correction_in_this_lane"]
    assert correction["not_a_retroactive_fix_of_original_report"] is True
    assert correction["manifest_problems"] == []
    assert "exact selectors or cite a schema-conformant manifest" in correction["successor_reporting_rule"]


def test_overlap_container_owner_release_and_hf_boundaries_hold(committed):
    overlap = committed["accepted_lane_overlap"]
    assert overlap["accepted_checkpoint_row_count"] == 10
    assert overlap["all_accepted_commits_present"] is True
    assert overlap["all_accepted_commits_are_ancestors_of_audited_head"] is True
    assert overlap["no_accepted_checkpoint_moved_scientific_source_or_sealed_results"] is True
    assert overlap["shared_evidence_control_path_count"] == 16
    assert overlap["shared_path_count_matches_verifier"] is True
    assert overlap["integration_report_explicitly_admits_overlap"] is True
    shared = {r["path"]: r["checkpoint_numbers"]
              for r in overlap["shared_evidence_control_paths_excluding_decision_log"]}
    assert shared["Makefile"] == [4, 5, 6, 7]
    assert shared["results/provenance/frozen_bases.json"] == [2, 4, 5, 10]
    assert shared["scripts/hosted_validation_w25_trigger_red_evidence.py"] == [8, 9]

    bounds = committed["container_owner_release_hf_boundaries"]
    assert bounds["container"]["artifact_problems"] == []
    assert bounds["container"]["worlds_regenerated"] == 270
    assert bounds["container"]["worlds_matching"] == 270
    assert bounds["container"]["narrow_boundaries_held"] is True
    assert bounds["owner_fp_hf"]["check_problems"] == []
    assert bounds["owner_fp_hf"]["open_state_preserved"] is True
    assert bounds["owner_fp_hf"]["no_action_flags_all_false"] is True
    remote = bounds["release_hf_remote_boundary_at_harvest"]
    assert remote["no_open_pull_requests"] is True
    assert remote["only_expected_tags"] is True
    assert remote["no_prereg_v3_remote_tag"] is True
    assert remote["only_release_is_preexisting_v21_draft"] is True
    assert remote["hf_dataset_unchanged_public_ancestor_revision"] is True
    assert remote["wave17_remote_head_unchanged"] is True
    assert remote["upload_receipt_absent"] is True
    release = bounds["release_ordering_facts"]
    assert release["active_ci_receipts_are_historical_not_audited_head"] is True
    assert release["release_closure_record_is_historical_not_audited_head"] is True
    assert release["openlayer_model_asserts_no_release_closed_claim"] is True


def test_scope_privacy_sources_and_verifier_omissions_are_bounded(committed):
    scope = committed["scope"]
    assert scope["merge_base_is_exactly_wave25_head"] is True
    assert scope["range_commits"] == 44 and scope["range_merge_commits"] == 10
    assert scope["frozen_or_sealed_paths_changed_in_wave26_range"] == []
    assert scope["frozen_or_sealed_paths_changed_in_this_lane_worktree"] == []
    assert scope["decision_log_append_only_in_range"] is True
    assert scope["git_diff_check_clean"] is True
    assert scope["privacy_scan_of_added_range_lines_clean"] is True
    privacy = committed["frozen_privacy_compliance"]
    assert privacy["all_source_rows_privacy_shape_clean"] is True
    assert privacy["all_sources_token_shape_clean"] is True
    assert privacy["docs_private_tracked_paths_empty"] is True
    for row in committed["sources"].values():
        assert row["email_shape_count"] == 0
        assert row["machine_home_path_count"] == 0
    omissions = committed["verifier_omissions_and_dispositions"]
    assert omissions["verifier_correctly_marks_needs_fix_not_reject"] is True
    assert omissions["verifier_correctly_requires_terminal_red_successor_wording"] is True
    assert omissions["verifier_correctly_identifies_generated_cascade_staleness"] is True
    assert omissions["omissions_are_evidence_hygiene_not_verifier_falsehoods"] is True
    assert all(omissions["smallest_corrections_now_machine_visible"].values())
    assert omissions["owning_d351_entry_present"] is True
