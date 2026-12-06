"""D258 (post hoc): the audit of the wave-18 integrated head. No network, no pool, no test tier."""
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


au = _load("scripts/w18_adversarial_audit.py", "_test_w18_adversarial_audit")
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_hosted_red_is_exact_head_logical_evidence_not_environmental_noise():
    h = REC["hosted_red_causality"]
    assert h["verdict"] == "final_head_run_red_stored"
    assert h["final_head"] == au.AUDITED_HEAD
    assert h["run_conclusion"] == "failure"
    assert sorted(h["jobs_not_succeeded"]) == ["fresh-clone", "fresh-clone-tex"]
    assert h["failing_tests_are_exactly_the_verifier_five"] is True
    assert len(h["failing_tests"]) == 5
    assert h["failing_test_set_is_identical_across_stored_tiers"] is True
    assert h["failure_messages_with_enospc_or_no_space_left"] == 0
    assert set(h["failure_families"]) == {
        "arxiv_manifest_stale", "hf_offline_proof_stale_builder", "paper_preflight_stale"}
    assert sum(h["failure_families"].values()) == 5
    assert h["attempts"]["verdict"] == "not_success"
    assert h["attempts"]["attempts_counted_as_validation_runs"] == []
    assert h["attempts"]["jobs_that_ran_to_the_time_limit"] == []


def test_arxiv_paper_and_hf_artifacts_were_stale_against_their_own_inputs():
    arxiv = REC["arxiv_manifest_at_the_audited_head"]
    assert arxiv["tracked_input_differs_from_pruning_input"] is True
    assert arxiv["manifest_carries_pruned_output_not_tracked_input"] is True
    assert arxiv["provenance_decision_last_at_audited_head"] == "D257"
    pf = REC["paper_preflight_at_the_audited_head"]
    assert pf["status_counts_in_committed_report"] == {"note": 11, "pass": 55}
    assert pf["failure_count_in_committed_report"] == 0
    assert pf["paper_decision_last_reported"] == pf["decisions_md_last_reported"] == "D243"
    assert pf["decision_range_is_stale_against_macro"] is True
    assert pf["release_row_omits_changed_provenance_macro"] is True
    assert pf["committed_report_claimed_manifest_current"] is True
    hf = REC["hf_offline_proof_at_the_audited_head"]
    assert hf["release_ordering_is_the_stale_builder"] is True
    assert hf["mismatch_count"] == 1
    assert hf["mismatches_at_audited_head"][0]["path"] == au.RELEASE_ORDERING


def test_integration_omissions_are_commit_path_evidence_not_result_tampering():
    om = REC["integration_ordering_omissions"]
    final = om["final_provenance_commit"]
    assert final["paths"] == ["paper/tables/provenance_macros.tex", "results/provenance/tag_statement.json"]
    assert final["touched_provenance_macros"] is True
    assert final["dependent_paths_touched_in_same_commit"] == []
    assert au.ARXIV_MANIFEST in final["dependent_paths_missing_in_same_commit"]
    assert au.PREFLIGHT in final["dependent_paths_missing_in_same_commit"]
    assert au.PAPER_PDF in final["dependent_paths_missing_in_same_commit"]
    assert om["offline_proof_not_rebuilt_after_builder_change"] is True
    assert om["offline_proof_changed_in_or_after_that_commit"] == []
    assert om["source_paths_changed_since_release_source_count"] > 0


def test_closure_owner_frozen_and_append_only_boundaries_remain_explicit():
    c = REC["closure_and_owner_boundaries_at_the_audited_head"]
    assert c["wave17_last_event"] == "pushed_head_entry"
    assert c["closing_record_present"] is False
    assert c["closing_outcome_present"] is False
    assert c["release_closure_is_about_audited_head"] is False
    assert c["wave18_branch_is_not_wave17_closure_branch"] is True
    assert c["owner_items_not_decided"] == c["owner_item_count"] > 0
    assert c["owner_decision_files_present_at_audited_head"] == []
    f = REC["frozen_and_append_only_boundary"]
    assert f["frozen_compliant_in_wave18_range"] is True
    assert f["frozen_compliant_in_this_lane"] is True
    assert f["frozen_changed_between_wave17_and_wave18_heads"] == []
    assert f["frozen_changed_from_audited_head_to_this_head"] == []
    assert f["decision_log_added_lines_in_wave18_range"] == 775
    assert f["decision_log_deleted_lines_in_wave18_range"] == 0
    assert f["decision_log_append_only_by_numstat"] is True


def test_lane_repairs_store_red_evidence_without_counting_it_as_validation():
    r = REC["repairs_in_this_lane"]
    assert r["w18_red_pin_in_final_head_tests"] is True
    assert r["w18_red_pin_in_run_attempts"] is True
    assert r["red_final_head_evidence_stored"] is True
    assert r["run_attempts_stored"] is True
    assert r["no_failed_artifact_counted_as_validation"] is True
    findings = {x["id"]: x for x in REC["findings"]}
    assert findings["wave18_exact_head_hosted_red"]["closed_here"] is True
    assert findings["wave17_closure_still_open"]["closed_here"] is False
    assert findings["owner_items_open"]["closed_here"] is False


def test_the_record_is_wholly_compared_not_rendering_only():
    rec = json.loads((ROOT / au.RECORD).read_text())
    now = au.build()
    assert au.check()[0] == []
    rec["findings"][0]["state"] = "closed everywhere"
    assert rec != now
