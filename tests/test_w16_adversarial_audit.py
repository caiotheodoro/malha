"""D236 (post hoc): the audit of the wave-16 integrated head. No network, no pool, no test tier."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


au = _load("scripts/w16_adversarial_audit.py", "_test_w16_adversarial_audit")
pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["git", "cat-file", "-e", f"{au.AUDITED_HEAD}^{{commit}}"], cwd=ROOT,
                                 capture_output=True).returncode != 0,
    reason="the audited head is not in this clone")
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_the_detailed_final_hosted_observation_is_exact_head_green_evidence():
    h = au.hosted_section(json.loads((ROOT / au.obs_path(au.AUDITED_HEAD)).read_text()))
    assert h["run_as_listed"] == {"status": "completed", "conclusion": "success", "run_attempt": 1}
    assert h["attempt_count_stored"] == 1
    assert h["steps_listed_unfinished_in_a_job_that_concluded"] == []
    assert h["artifact_tiers"] == ["extended", "full"]
    assert h["every_unexpired_artifact_digest_matches_the_downloaded_zip"] is True
    assert h["every_receipt_is_of_the_audited_head"] is True
    assert h["every_receipt_is_green"] is True
    full = h["full_artifact_junit"]
    assert full["cases"] == full["passed"] == 2691
    assert full["failed"] == full["errors"] == full["skipped"] == 0
    extended = h["extended_artifact_junit"]
    assert extended["cases"] == 2691 and extended["passed"] == 2689 and extended["skipped"] == 2
    remote = h["remote_read_in_the_same_observation"]
    assert remote["prereg_v3_tag_visible"] is False and remote["open_pull_requests"] == 0


def test_the_fresh_clone_receipt_is_content_identity_not_a_final_head_run():
    fc = au.fresh_clone_identity_section()
    assert fc["receipt_commit"] == au.RECEIPT_COMMIT != au.AUDITED_HEAD
    assert fc["receipt_is_of_the_audited_head"] is False
    assert fc["diff_receipt_commit_to_audited_head_excluding_results_ci"] == []
    assert fc["results_ci_paths_changed_after_the_receipt"]
    assert fc["audited_head_has_same_content_tree_hash"] is True
    assert "tests in this repository can read results/ci/" in fc["identity_boundary"]


def test_wave16_local_rows_are_not_tracked_or_transported_at_the_audited_head():
    rows = au.final_head_row_continuity_section(
        json.loads((ROOT / au.obs_path(au.AUDITED_HEAD)).read_text()))
    assert rows["tracked_bundles_of_the_audited_head_at_the_audited_head"] == []
    assert rows["transport_refs_of_the_audited_head_in_that_reading"] == []
    assert "not independently re-readable" in rows["reading"]
    assert "not_a_claim" in rows


def test_fixed_point_rows_are_typed_but_transport_is_outside_the_fixed_point():
    c = au.closure_section()
    assert c["last_event"] == "receipts_closed"
    assert len(c["step_failed_rows"]) == 2
    assert c["every_step_failed_row_has_typed_completion_evidence"] is True
    assert {r["completion_evidence"] for r in c["step_failed_rows"]} == {
        "not_a_receipt_step", "red_receipt_evidence"}
    assert c["outcome_distinguishes_completed_red_from_stopped"] is True
    assert c["fixedpoint_program_mentions_final_head_exports_or_transport"] is False
    assert c["scope_file_states_transport_is_outside_the_fixed_point"] is True


def test_transport_pins_show_no_movement_in_the_committed_later_reading():
    obs = json.loads((ROOT / au.obs_path(au.AUDITED_HEAD)).read_text())
    tr = au.transport_immutability_section(obs)
    assert tr["pinned_ref_rows"] == 3
    assert tr["no_movement_detected"] is True
    assert tr["refs_moved_between_the_pin_and_that_reading"] == []
    assert tr["refs_no_longer_advertised_in_that_reading"] == []
    assert tr["audited_head_has_no_transport_ref_in_that_reading"] is True
    assert "never moved a ref and later restored" in tr["one_sided_limit"]


def test_the_committed_receipt_observation_predates_the_final_run():
    runs = au.run_accounting_section()
    assert runs["final_run_is_in_this_committed_observation"] is False
    assert len(runs["red_runs"]) == 1
    assert runs["red_runs"][0]["conclusion"] == "failure"
    assert len(runs["cancelled_runs"]) == 9
    assert any(r["head_sha"] == au.RECEIPT_COMMIT and r["conclusion"] == "success" for r in runs["runs"])


def test_lane_check_coverage_is_the_audited_heads_not_the_repair_branchs():
    lane = au.lane_coverage_section()
    assert lane["targets"] == 89
    assert lane["placements"] == {
        "closed_head_tier": 4,
        "existing_gate": 1,
        "receipt_tier": 19,
        "suite": 5,
        "worker_only": 60,
    }
    assert len(lane["worker_only_checks"]) == 12
    assert "w15-adversarial-audit-check" in lane["worker_only_targets"]
    assert "w16-adversarial-audit-check" not in lane["worker_only_targets"]


def test_container_evidence_is_sample_local_earlier_commit_not_final_head_or_full_pool():
    c = au.container_section()
    assert c["outcome"] == "reproduced_sample"
    assert c["commit"] != au.AUDITED_HEAD and c["in_the_history_of_the_audited_head"] is True
    assert c["pool_scope"] == "sample"
    assert c["claim"]["full_pool_reproduction"] is False
    assert c["claim"]["hosted_run"] is False
    assert c["claim"]["extends_to_later_commits"] is False
    assert c["programs_or_generator_inputs_changed_up_to_the_audited_head"] == []


def test_metadata_wording_was_bad_at_the_audited_head_and_is_corrected_in_this_tree():
    w = au.wording_section()
    assert w["decision"] == "not_resolved" and w["interval_includes_zero"] is True
    assert w["paper_and_blog_hold_the_phrase_at_the_audited_head"] is False
    assert w["metadata_or_submission_field_holds_the_phrase_at_the_audited_head"] is True
    assert w["files_holding_a_directional_phrase_at_the_audited_head"] == [
        ".zenodo.json", "CITATION.cff", "paper/arxiv/ABSTRACT_FIELD.txt"]
    assert w["metadata_or_submission_field_holds_the_phrase_in_this_tree"] is False
    citation = au.flat((ROOT / "CITATION.cff").read_text())
    assert "not resolved in either direction" in citation
    assert "not cheaper" not in (ROOT / "paper/arxiv/ABSTRACT_FIELD.txt").read_text()


@pytest.mark.parametrize("direction", au.DIRECTIONAL_UNRESOLVED)
def test_citation_wording_regression_control_refuses_a_directional_return(direction):
    """The whitespace-insensitive reading is not vacuous: either directional wording is counted."""
    citation = au.flat((ROOT / "CITATION.cff").read_text())
    assert "not resolved in either direction" in citation
    mutated = citation.replace("not resolved in either direction", direction, 1)
    assert mutated != citation
    folded_mutation = mutated.replace(direction, direction.replace(" ", "\n  ", 1), 1)
    assert direction not in folded_mutation

    def read_text(rel: str) -> str:
        return folded_mutation if rel == "CITATION.cff" else (ROOT / rel).read_text()

    files = au.scan_wording(read_text)
    assert files["CITATION.cff"][direction] == 1


def test_owner_packages_prepare_but_do_not_make_the_owner_decisions():
    owner = au.owner_section()
    assert owner["prereg_verdict"] == "no_push"
    assert owner["owner_decision_input_present"] is False
    assert owner["hf_uploaded"] is False
    assert owner["arxiv_manifest_says_nothing_submitted"] is True
    assert owner["revenue_decided"] is False and owner["revenue_applied_to_this_tree"] is False
    assert owner["fp_preflight_verdict"] == "no_go"
    assert owner["fp_owner_decision_present"] is False
    assert owner["seed521_no_adoption_decision"] is True
    assert owner["seed521_negative_result_preserved"] is True


def test_the_record_is_wholly_compared_not_rendering_only():
    rec = json.loads((ROOT / au.RECORD).read_text())
    now = au.build()
    assert au.check()[0] == []
    rec["accepted_checkpoint_loopholes"][0]["state"] = "closed everywhere"
    assert rec != now
