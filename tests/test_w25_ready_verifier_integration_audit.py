"""Wave-25 ready verifier/integration hostile-audit artifact controls (D346).

These tests read and rebuild the committed audit artifact. They run no model,
provider, network, container, episode or broad validation tier.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load():
    key = "_malha_test_w25_ready_verifier_integration_audit"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "w25_ready_verifier_integration_audit.py")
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


def _clone_lacks_history(value) -> bool:
    """Whether a rebuilt artifact says the pinned history is absent from this clone."""
    if isinstance(value, dict):
        return any(_clone_lacks_history(v) for v in value.values())
    if isinstance(value, list):
        return any(_clone_lacks_history(v) for v in value)
    return isinstance(value, str) and (
        "is not in this clone" in value or value == "unverifiable_in_this_clone")


def _remote_branch_missing(ref: str) -> bool:
    return subprocess.run(
        ["git", "rev-parse", "--verify", ref], cwd=REPO,
        capture_output=True, check=False).returncode != 0


def test_committed_audit_is_current_and_every_guard_holds(committed, rebuilt):
    if rebuilt != committed and (
            _clone_lacks_history(rebuilt) or _remote_branch_missing(f"origin/{M.BRANCH}")):
        pytest.skip("the committed artifact cannot be rebuilt in a partial clone without the pinned history or branch ref")
    assert rebuilt == committed
    assert M.DOC.read_text() == M.outputs()[M.DOC]
    assert all(row["holds"] for row in committed["guards"])
    assert committed["schema"] == M.SCHEMA and committed["decision"] == "D346"


def test_terminal_green_evidence_is_exact_and_narrow(committed):
    term = committed["terminal_green_evidence"]
    assert term["run"]["id"] == 48049938119
    assert term["run"]["head_sha"] == M.AUDITED_HEAD
    assert term["run"]["status"] == "completed" and term["run"]["conclusion"] == "success"
    assert term["both_expected_jobs_completed_success"] is True
    assert term["no_other_run_listed_at_exact_head"] is True
    assert term["remote_branch_head_was_audited_head_at_harvest"] is True
    assert term["exact_terminal_green_corroborated"] is True
    receipts = {r["tier"]: r for r in term["receipts"]}
    assert set(receipts) == {"extended", "full"}
    assert receipts["extended"]["test_counts"] == {
        "collected": 3228, "passed": 3226, "failed": 0, "errors": 0, "skipped": 2}
    assert receipts["full"]["test_counts"] == {
        "collected": 3228, "passed": 3228, "failed": 0, "errors": 0, "skipped": 0}
    for row in receipts.values():
        assert row["commit_is_audited_head"] is True
        assert row["content_tree_matches_recomputed_audited_head"] is True
        assert row["ci_receipt_problems_against_audited_content"] == []
        assert row["artifact_api_digest_matches_harvested_zip_bytes"] is True
        assert row["test_step_command_is_unfiltered_pytest"] is True
    assert all(term["boundary"].values())


def test_cutoff_stale_report_is_superseded_by_terminal_evidence(committed):
    cutoff = committed["cutoff_stale_report_handling"]
    assert cutoff["integration_report_cutoff_utc"] == "2026-12-08T11:46:07Z"
    assert cutoff["integration_report_was_cutoff_pending"] is True
    assert cutoff["terminal_success_postdates_cutoff"] is True
    assert cutoff["terminal_state_is_now_success_not_pending"] is True
    assert cutoff["integration_top_level_terminal_wording_was_overforward"] is True
    assert cutoff["verifier_identifies_cutoff_stale_not_misreporting"] is True
    assert cutoff["this_successor_uses_terminal_green_run"] is True


def test_repairs_and_red_evidence_are_challenged_without_erasure(committed):
    repairs = committed["five_repaired_defects_challenge"]
    assert repairs["all_exact_regression_node_functions_present"] is True
    red = repairs["wave24_red_evidence"]
    assert red["archived_red_evidence_current"] is True
    assert red["failing_tests_are_the_wave24_five"] is True
    assert len(red["failing_tests_as_pytest_cli_nodes"]) == 5
    assert repairs["thirdparty_execution_proof"]["artifact_problems"] == []
    assert repairs["thirdparty_execution_proof"]["hash_binding_current"] is True
    assert repairs["final_head_export_rehearsal"]["all_as_expected"] is True
    assert repairs["final_head_export_rehearsal"]["hosted_red_control_present"] is True
    assert all(repairs["missing_cells_clock_isolation"].values())
    assert repairs["hosted_terminal_receipts_show_no_failure_in_unfiltered_suite"] is True


def test_overlap_is_recomputed_and_verifier_count_discrepancy_is_visible(committed):
    overlap = committed["accepted_lane_overlap"]
    assert overlap["accepted_checkpoint_row_count"] == 10
    assert overlap["all_accepted_commits_present"] is True
    assert overlap["all_accepted_commits_are_ancestors_of_audited_head"] is True
    assert overlap["no_accepted_checkpoint_moved_scientific_source_or_sealed_results"] is True
    assert overlap["shared_evidence_control_path_count"] == 13
    assert overlap["verifier_reported_shared_path_count"] == 14
    assert overlap["verifier_count_differs_from_this_net_diff_recomputation"] is True
    shared = {r["path"]: r["checkpoint_numbers"]
              for r in overlap["shared_evidence_control_paths_excluding_decision_log"]}
    assert shared["results/ci/final_head_export.py"] == [1, 2, 3]
    assert shared["scripts/v22_missing_cells.py"] == [1, 2, 4]
    assert shared["results/provenance/frozen_bases.json"] == [1, 7, 8, 9, 10]
    assert shared["scripts/lane_check_tier.py"] == [2, 9, 10]


def test_release_container_owner_and_job_aware_boundaries_hold(committed):
    bounds = committed["release_container_owner_boundaries"]
    assert bounds["container"]["artifact_problems"] == []
    assert bounds["container"]["worlds_regenerated"] == 270
    assert bounds["container"]["worlds_matching"] == 270
    assert bounds["container"]["narrow_boundaries_held"] is True
    assert bounds["owner_fp_hf"]["check_problems"] == []
    assert bounds["owner_fp_hf"]["open_state_preserved"] is True
    assert bounds["owner_fp_hf"]["no_action_flags_all_false"] is True
    assert all(bounds["release_wave17_publication"].values())
    release_facts = bounds["release_ordering_facts"]
    assert release_facts["release_closure_source_commit"] == "4ac7c7f6ad411feb8a75ffd1c44ea2afe3c548b8"
    assert release_facts["release_closure_verdict_at_its_historical_source"] == "closed"
    assert len(release_facts["active_ci_receipts"]) == 3
    assert {r["commit"] for r in release_facts["active_ci_receipts"]} == {
        "0d78a2977afaf09c48485dce5662f7580710f746"}
    assert all(not r["names_audited_head"] and not r["content_matches_audited_head"]
               for r in release_facts["active_ci_receipts"])
    jobaware = committed["job_aware_misclassification_correction"]
    assert jobaware["trigger_binding_artifact_problems"] == []
    assert jobaware["binding_other_runs_not_green"] == []
    assert jobaware["binding_other_runs_jobs_unobserved"] == [48030398149]
    assert jobaware["trigger_binding_schema"] == "malha-hosted-validation-w25-trigger-red/2"
    assert jobaware["trigger_binding_legacy_field_replaced"] is True
    assert jobaware["ordinary_validation_red_verdict_preserved"] is True
    assert jobaware["fresh_intake_reads_other_run_jobs"] is True


def test_scope_privacy_and_sources_are_clean(committed):
    scope = committed["scope"]
    assert scope["merge_base_is_exactly_wave24_head"] is True
    assert scope["range_commits"] == 24 and scope["range_merge_commits"] == 9
    assert scope["frozen_or_sealed_paths_changed_in_wave25_range"] == []
    assert scope["decision_log_append_only_in_range"] is True
    assert scope["git_diff_check_clean"] is True
    assert scope["privacy_scan_of_added_range_lines_clean"] is True
    for row in committed["sources"].values():
        assert row["email_shape_count"] == 0
        assert row["machine_home_path_count"] == 0
    omissions = committed["verifier_omissions_and_dispositions"]
    assert omissions["shared_path_count_discrepancy_visible"] is True
    assert omissions["job_aware_correction_now_implemented"] is True
    assert omissions["cutoff_correction_now_implemented_in_successor_artifact"] is True
    assert omissions["owning_d338_entry_present"] is True
