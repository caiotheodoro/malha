"""D254 (post hoc): the audit of the wave-17 integrated head. No network, no pool, no test tier."""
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


au = _load("scripts/w17_adversarial_audit.py", "_test_w17_adversarial_audit")
pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["git", "cat-file", "-e", f"{au.AUDITED_HEAD}^{{commit}}"], cwd=ROOT,
                                 capture_output=True).returncode != 0,
    reason="the audited head is not in this clone")
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_hosted_red_is_exact_head_logical_evidence_not_enospc_evidence():
    h = REC["hosted_red_causality"]
    assert h["verdict"] == "final_head_run_red_stored"
    assert h["final_head"] == au.AUDITED_HEAD
    assert h["run_conclusion"] == "failure"
    assert sorted(h["jobs_not_succeeded"]) == ["fresh-clone", "fresh-clone-tex"]
    assert h["failing_test_set_is_identical_across_stored_tiers"] is True
    assert h["failure_messages_with_enospc_or_no_space_left"] == 0
    assert set(h["failure_families"]) == {
        "owner_decision_dossier_stale",
        "skip_reconciliation_integration",
        "seed521_decision_consequence_stale",
        "wave16_audit_whitespace_assertion",
    }
    assert sum(h["failure_families"].values()) == len(h["failing_tests"])


def test_generated_artifacts_were_stale_against_their_own_inputs_at_the_audited_head():
    s = REC["stale_generated_evidence_at_the_audited_head"]
    owner_paths = [r["path"] for r in s["owner_dossier"]["mismatches_at_audited_head"]]
    assert len(owner_paths) == s["owner_dossier"]["mismatch_count"]
    assert s["owner_dossier"]["every_mismatch_is_a_closure_volatile_input"] is True
    assert "release/hf-v2.2/UPLOAD_PLAN.json" in owner_paths
    assert s["seed521_decision_consequence"]["stale_input_is_owner_readiness_report"] is True
    assert [r["path"] for r in s["seed521_decision_consequence"]["mismatches_at_audited_head"]] == [
        "results/v3x_seed521/owner_readiness/REPORT.json"]


def test_skip_and_whitespace_defects_are_historical_and_the_small_repairs_hold():
    w = REC["skip_and_whitespace_defects"]
    assert w["at_audited_head"]["w16_audit_has_history_skipif"] is True
    assert w["at_audited_head"]["w16_audit_skip_site_declared"] is False
    assert w["at_audited_head"]["citation_has_contiguous_neutral_phrase"] is False
    assert w["at_audited_head"]["citation_has_whitespace_normalized_neutral_phrase"] is True
    assert all(w["in_this_tree"].values())
    assert 'au.flat((ROOT / "CITATION.cff").read_text())' in (ROOT / au.W16_AUDIT_TEST).read_text()


def test_wave17_closure_is_open_and_the_open_gates_are_not_completion_evidence():
    c = REC["closure_state_at_the_audited_head"]
    assert c["last_event"] == "pushed_head_entry"
    assert c["closing_record_present"] is False
    assert c["closing_outcome_present"] is False
    assert c["release_closure_is_about_audited_head"] is False
    h = REC["hosted_red_causality"]["slot_at_the_final_head"]
    assert h["receipts_green_and_about_the_final_head_contents_by_hash"] is False
    assert h["receipts_commit"] != au.AUDITED_HEAD


def test_lane_container_h5_and_owner_boundaries_remain_explicit():
    lane = REC["lane_check_coverage_at_the_audited_head"]
    assert lane["placements"]["worker_only"] > lane["placements"]["receipt_tier"]
    assert lane["revenue_field_cascade_placement"] == "worker_only"
    assert lane["slot_handover_rehearsal_placement"] == "worker_only"
    cont = REC["container_evidence_boundaries"]
    assert cont["evidence_class"] == "exact_reference_sample_local_container"
    assert cont["reference_is_audited_head"] is False
    assert "full_pool_reproduction" in cont["never_evidence_for"]
    assert "hosted_execution" in cont["never_evidence_for"]
    h5 = REC["h5_posthoc_framing"]
    assert h5["status"] == "post_hoc"
    assert h5["registered_margin_in_posthoc_family"] is False
    assert h5["guards_failing"] == []
    owner = REC["owner_evidence_at_the_audited_head"]
    assert owner["owner_decision_files_present_at_audited_head"] == []
    assert all(x["not_decided"] is True for x in owner["owner_item_statuses"].values())


def test_lane_repairs_are_narrow_and_the_frozen_boundary_holds():
    r = REC["repairs_in_this_lane"]
    assert r["red_final_head_evidence_stored"] is True
    assert r["seed521_consequence_input_pin_matches_current_readiness"] is True
    assert r["owner_dossier_not_blindly_regenerated"] is True
    f = REC["frozen_and_sealed_input_boundary"]
    assert f["frozen_and_sealed_inputs_unchanged"] is True
    findings = {x["id"]: x for x in REC["findings"]}
    assert findings["owner_dossier_stale_and_closure_fragile"]["closed_here"] is False
    assert findings["seed521_decision_consequence_stale"]["closed_here"] is True
    assert findings["skip_reconciliation_missing_w16_site"]["closed_here"] is True
    assert findings["w16_metadata_test_whitespace_brittle"]["closed_here"] is True
    assert findings["wave17_closure_open"]["closed_here"] is False


def test_the_record_is_wholly_compared_not_rendering_only():
    rec = json.loads((ROOT / au.RECORD).read_text())
    now = au.build()
    assert au.check()[0] == []
    rec["findings"][0]["state"] = "closed everywhere"
    assert rec != now
