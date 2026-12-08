"""D279 (post hoc): the audit of the ready wave-19 integrated head. No network, no pool, no test tier."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


au = _load("scripts/w19_ready_verifier_audit.py", "_test_w19_ready_verifier_audit")
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_green_final_head_evidence_is_exact_head_tiered_and_portable():
    h = REC["hosted_green_final_head_evidence"]
    assert h["expected_commit"] == au.AUDITED_HEAD
    assert h["run_id"] == 47668661655
    assert h["run_as_listed"]["status"] == "completed"
    assert h["run_as_listed"]["conclusion"] == "success"
    assert h["run_as_listed"]["updated_at"] == "2026-12-06T16:38:10Z"
    assert h["artifact_tiers"] == ["extended", "full"]
    assert h["every_unexpired_artifact_digest_matches_the_downloaded_zip"] is True
    assert h["every_observed_receipt_is_stored_byte_for_byte"] is True
    assert h["every_receipt_is_of_the_expected_commit"] is True
    assert h["every_receipt_content_hash_is_the_expected_content_hash"] is True
    rows = {r["tier"]: r for r in h["receipt_files"]}
    assert rows["full"]["stored_sha256"] == "9a29c44bf21e916d602ca1a5e1f82b8439076ec130866db46f4eac10ce9847fa"
    assert rows["extended"]["stored_sha256"] == "a889ec5f88071221b7f12a047464a08098c2e11a9b60d6c5d469fcbbacfb6112"
    assert rows["full"]["stored_receipt_tests"] == {
        "collected": 2888, "passed": 2888, "failed": 0, "errors": 0, "skipped": 0,
        "failed_names": [], "error_names": []}
    ext = rows["extended"]["stored_receipt_tests"]
    assert (ext["collected"], ext["passed"], ext["failed"], ext["errors"], ext["skipped"]) == (2888, 2886, 0, 0, 2)
    jobs = {j["name"]: j for j in h["jobs"]}
    assert jobs["fresh-clone"]["conclusion"] == "success"
    assert jobs["fresh-clone-tex"]["conclusion"] == "success"
    assert h["steps_listed_unfinished_in_a_job_that_concluded"] == []


def test_red_intermediate_evidence_is_portable_red_logical_test_evidence_not_validation():
    h = REC["hosted_red_intermediate_evidence"]
    assert h["expected_commit"] == au.RED_INTERMEDIATE_HEAD
    assert h["run_id"] == 47660898323
    assert h["run_as_listed"]["status"] == "completed"
    assert h["run_as_listed"]["conclusion"] == "failure"
    assert h["every_observed_receipt_is_stored_byte_for_byte"] is True
    assert h["every_receipt_is_of_the_expected_commit"] is True
    assert h["failing_test_set_is_identical_across_stored_tiers"] is True
    assert h["failure_messages_with_enospc_or_no_space_left"] == 0
    rows = {r["tier"]: r for r in h["receipt_files"]}
    assert rows["full"]["stored_receipt_tests"]["failed"] == 68
    assert rows["extended"]["stored_receipt_tests"]["failed"] == 68
    assert rows["full"]["stored_receipt_tests"]["errors"] == 0
    assert rows["full"]["stored_all_steps_passed"] is False
    assert sum(h["failure_family_by_module"].values()) == 68
    assert h["failure_family_by_module"]["tests.test_closure_fixedpoint"] == 27
    findings = {x["id"]: x for x in REC["findings"]}
    assert findings["red_intermediate_wave19_attempt_not_previously_portable"]["closed_here"] is True


def test_ready_scope_fixedpoints_and_release_source_ancestor_are_explicit():
    scope = REC["readiness_scope"]
    assert scope["audited_tree_is_the_verifier_tree"] is True
    assert scope["wave18_head_is_the_exact_merge_base"] is True
    assert scope["range_commits"] == 79
    fp = REC["generated_evidence_fixedpoints"]
    assert fp["arxiv_byte_fixed_point_holds"] is True
    assert fp["arxiv_mutation_rows_all_pass"] is True
    assert fp["preflight_status_counts"] == {"note": 11, "pass": 55}
    assert fp["hf_cascade_fixed_point"] is True
    assert fp["hf_manual_hash_edits"] == 0
    assert fp["hf_offline_attack_rows_holding"] == fp["hf_offline_attack_rows"] == 32
    assert fp["release_source_commit"] == au.RELEASE_SOURCE
    assert fp["release_source_is_the_audited_head"] is False
    assert fp["release_source_is_an_ancestor_of_the_audited_head"] is True
    assert fp["non_layer_paths_changed_from_release_source_to_audited_head"] == []
    assert fp["paper_paths_other_than_the_preflight_changed"] == []
    corr = REC["corrections_in_this_lane"]
    assert corr["workflow_job_tier_mapping_at_the_audited_head"] == {
        "fresh-clone": "extended", "fresh-clone-tex": "full"}


def test_closure_container_lane_owner_and_scientific_debt_are_not_overclaimed():
    c = REC["closure_debt"]
    assert c["slot_receipts_are_stale_moved_wave16_receipts"] is True
    assert c["ci_layer_open_at_the_audited_head"] is True
    assert c["release_closure_verdict"] == "closed"
    assert c["release_closure_is_about_the_audited_head_or_release_source"] is False
    assert c["release_closure_generic_name_can_be_misread"] is True
    assert c["wave17_closing_record_present"] is False
    assert c["wave17_closing_outcome_present"] is False
    cont = REC["container_and_lane_tier_limits"]
    assert cont["packet_execution_state"] == "prepared_not_executed"
    assert cont["packet_reference_is_wave19_head"] is False
    assert cont["lane_targets"] == 122
    assert cont["worker_only_total"] == 72
    assert cont["worker_only_checks"] == 7
    assert cont["closedwave_state"] == "waiting_for_closed_wave_pair"
    owner = REC["owner_evidence"]
    assert owner["owner_items_not_decided"] == owner["owner_item_count"] == 7
    assert owner["owner_decision_files_present_at_audited_head"] == []
    assert owner["hf_uploaded"] is False
    assert owner["hf_upload_receipt_present"] is False
    frozen = REC["scientific_and_frozen_boundary"]
    assert frozen["frozen_compliant_in_wave19_range"] is True
    assert frozen["sealed_inputs_clean_in_wave19_range"] is True
    assert frozen["frozen_compliant_in_this_lane"] is True
    assert frozen["no_registered_result_moved_in_wave19"] is True
    assert frozen["decision_log_deleted_lines_in_wave19_range"] == 0
    findings = {x["id"]: x for x in REC["findings"]}
    assert findings["container_reproduction_debt_open"]["state"].startswith("at the audited wave-19 head")
    for key in ("wave17_closure_open", "release_ordering_ci_layer_open", "container_reproduction_debt_open",
                "lane_aggregation_incomplete", "owner_decisions_open",
                "generated_fixedpoints_are_not_third_party_reproduction"):
        assert findings[key]["closed_here"] is False


def test_the_record_is_wholly_compared_not_rendering_only():
    rec = json.loads((ROOT / au.RECORD).read_text())
    now = au.build()
    assert au.check()[0] == []
    rec["findings"][0]["state"] = "closed everywhere"
    assert rec != now
