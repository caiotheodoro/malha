"""D223 (post hoc): the audit of the wave-15 integrated head. No network, no pool, no test tier."""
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


au = _load("scripts/w15_adversarial_audit.py", "_test_w15_adversarial_audit")
pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["git", "cat-file", "-e", f"{au.AUDITED_HEAD}^{{commit}}"], cwd=ROOT,
                                 capture_output=True).returncode != 0,
    reason="the audited head is not in this clone")
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_the_export_blob_is_committed_self_certifying_and_verifies_green():
    rows = au.export_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row["commit"] == au.AUDITED_HEAD
    assert row["present"] and row["git_blob_id_matches_ref_object"]
    assert row["sha256_prefix_matches_file"]
    assert row["verify_state"] == "consistent"
    assert row["verify_verdict"] == "green"
    assert row["verify_problems"] == 0
    assert row["sources_in_rows"] == ["local"]
    data = (ROOT / row["file"]).read_bytes()
    assert au.git_blob_id(data) == row["object"]
    assert au.git_blob_id(data + b" ") != row["object"]


def test_the_fresh_clone_receipt_is_content_identity_not_a_final_head_run():
    fc = au.fresh_clone_identity_section(au.export_rows()[0])
    assert fc["receipt_commit"] == au.RECEIPT_COMMIT != au.AUDITED_HEAD
    assert fc["receipt_is_of_the_audited_head"] is False
    assert fc["diff_receipt_commit_to_audited_head_excluding_results_ci"] == []
    assert fc["results_ci_paths_changed_after_the_receipt"]
    assert fc["audited_head_has_same_content_tree_hash"] is True
    assert "tests in this repository can read results/ci/" in fc["identity_boundary"]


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
    assert full["cases"] == full["passed"] and full["failed"] == full["errors"] == full["skipped"] == 0
    remote = h["remote_read_in_the_same_observation"]
    assert remote["prereg_v3_tag_visible"] is False and remote["open_pull_requests"] == 0


def test_the_committed_receipt_observation_predates_the_final_run():
    runs = au.run_accounting_section()
    assert runs["final_run_is_in_this_committed_observation"] is False
    assert runs["red_runs"] == []
    assert len(runs["cancelled_runs"]) == 6
    assert any(r["head_sha"] == au.RECEIPT_COMMIT and r["conclusion"] == "success" for r in runs["runs"])


def test_fixed_point_rows_do_not_carry_stopped_early_nuance_or_export_continuity():
    c = au.closure_section()
    assert c["last_event"] == "receipts_closed"
    assert len(c["step_failed_rows"]) == 2
    assert all(not r["row_says_stopped_early"] for r in c["step_failed_rows"])
    assert c["outcome_failed_step_lines_carry_stopped_early_nuance"] is False
    assert c["fixedpoint_program_mentions_final_head_exports"] is False


def test_lane_check_coverage_is_the_audited_heads_not_the_repair_branchs():
    lane = au.lane_coverage_section()
    assert lane["targets"] == 68
    assert lane["placements"] == {
        "closed_head_tier": 4,
        "existing_gate": 1,
        "receipt_tier": 13,
        "suite": 4,
        "worker_only": 46,
    }
    assert "w14-adversarial-audit-check" in lane["worker_only_targets"]
    assert "w15-adversarial-audit-check" not in lane["worker_only_targets"]
    assert lane["worker_only_checks_with_a_suite_test_named_in_the_row"] == [
        "w13-adversarial-audit-check", "w14-adversarial-audit-check"]


def test_container_evidence_is_sample_local_earlier_commit_and_stale_for_inputs():
    c = au.container_section()
    assert c["outcome"] == "reproduced_sample"
    assert c["commit"] != au.AUDITED_HEAD and c["in_the_history_of_the_audited_head"] is True
    assert c["pool_scope"] == "sample"
    assert c["claim"]["full_pool_reproduction"] is False
    assert c["claim"]["hosted_run"] is False
    assert c["claim"]["extends_to_later_commits"] is False
    assert "scripts/repro_pool_env.py" in c["programs_or_generator_inputs_changed_up_to_the_audited_head"]
    assert "tools/repro-pool.Dockerfile" in c["programs_or_generator_inputs_changed_up_to_the_audited_head"]


def test_metadata_still_holds_directional_wording_the_paper_and_blog_do_not():
    w = au.wording_section()
    assert w["decision"] == "not_resolved" and w["interval_includes_zero"] is True
    assert w["paper_and_blog_hold_the_phrase"] is False
    assert w["metadata_or_submission_field_holds_the_phrase"] is True
    assert w["files_holding_a_directional_phrase"] == [
        ".zenodo.json", "CITATION.cff", "paper/arxiv/ABSTRACT_FIELD.txt"]
    assert w["gate_boundary_at_the_audited_head"]["outside_the_refusal"] == [
        "CITATION.cff", ".zenodo.json", "paper/arxiv/ABSTRACT_FIELD.txt"]


def test_owner_packages_prepare_but_do_not_make_the_owner_decisions():
    owner = au.owner_section()
    assert owner["prereg_verdict"] == "no_push"
    assert owner["owner_decision_input_present"] is False
    assert owner["remote_states_recorded"] == ["not_pushed"]
    assert owner["revenue_decided"] is False and owner["revenue_applied_to_this_tree"] is False
    assert owner["fp_preflight_verdict"] == "no_go"


def test_the_record_is_wholely_compared_not_rendering_only():
    rec = json.loads((ROOT / au.RECORD).read_text())
    now = au.build()
    assert au.check()[0] == []
    rec["accepted_checkpoint_loopholes"][0]["state"] = "closed everywhere"
    assert rec != now
