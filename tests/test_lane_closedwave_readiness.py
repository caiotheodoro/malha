"""Closed-wave lane-check completion readiness machinery (D263)."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


cr = _load("scripts/lane_closedwave_readiness.py", "_test_lane_closedwave_readiness")
lt = _load("scripts/lane_check_tier.py", "_test_lane_closedwave_readiness_tier")

W16_RECEIPT = "0d78a2977afaf09c48485dce5662f7580710f746"
W16_CLOSED = "b881778410975b6e172cf2c6d17b8ab668ac1cb4"


def test_the_committed_readiness_record_is_what_the_script_writes_from_the_pin():
    rec = cr.build_report(ROOT)
    written = {rel: (ROOT / rel).read_text() for rel in cr.outputs(rec)}
    assert cr.problems_for(rec, written) == []


def test_the_make_targets_are_leaf_commands_and_the_scan_writes_nothing():
    targets = lt.SG.make_targets(ROOT)
    for target, want in {
        "lane-closedwave-readiness": [["scripts/lane_closedwave_readiness.py", "build"]],
        "lane-closedwave-readiness-check": [["scripts/lane_closedwave_readiness.py", "check"]],
        "lane-closedwave-readiness-scan": [["scripts/lane_closedwave_readiness.py", "scan", "--wave", "w17"]],
    }.items():
        cmds, why = lt.recipe(target, targets)
        assert why is None
        assert cmds == want


def test_the_pinned_record_separates_closedwave_debt_from_covered_strong_checks_without_promotion():
    rec = json.loads((ROOT / cr.OUT_JSON).read_text())
    census = rec["worker_check_census_at_pin"]
    assert census["awaiting_closed_experiment"] == [
        "slot-transition-check", "slot-handover-rehearsal-check", "run-attempts-check",
        "revenue-field-cascade-check"]
    assert census["covered_strong_check"] == [
        "seed521-blast-radius-build-check", "seed521-owner-readiness-build-check",
        "fp-adjudication-owner-cascade-check"]
    assert rec["state_at_pin"]["kind"] == "waiting_for_closed_wave_pair"
    assert rec["state_at_pin"]["promoted_targets_at_pin"] == []
    assert rec["completion_contract"]["automatic_promotion"] is False
    assert rec["completion_contract"]["completion_means_zero_worker_only_checks"] is False
    assert "make lane-closedwave-experiment" in rec["completion_contract"]["experiment_command_template"]
    assert "make lane-check-tier-experiment" not in rec["completion_contract"]["experiment_command_template"]
    assert "not a claim that the target existed" in rec["completion_contract"]["runner_temporal_scope"]
    for target in census["awaiting_closed_experiment"]:
        row = next(t for t in rec["targets_at_pin"] if t["target"] == target)
        assert row["conclusion"] == "no_current_byte_closed_wave_experiment_at_pin"
        assert row["applicable_holds_at_both_at_pin"] == []
    # The pin remains historical evidence of four awaiting rows. In this tree three are
    # lawfully suite-covered; only the hand-over rehearsal is still live closed-wave debt.
    assert cr.current_debt_targets(ROOT) == ["slot-handover-rehearsal-check"]
    tier_row = next(r for r in lt.TABLE if r["target"] == "slot-handover-rehearsal-check")
    assert tier_row["placement"] == lt.WORKER and tier_row["wanted"] == lt.CLOSED
    assert lt.WORKER_JUSTIFICATIONS["slot-handover-rehearsal-check"]["kind"] == lt.AWAITING_CLOSED_EXPERIMENT


def test_a_changed_or_false_readiness_record_is_refused():
    rec = cr.build_report(ROOT)
    written = {rel: (ROOT / rel).read_text() for rel in cr.outputs(rec)}
    missing = dict(written, **{cr.OUT_MD: None})
    assert any(cr.OUT_MD in b for b in cr.problems_for(rec, missing))
    false = json.loads(json.dumps(rec))
    false["state_at_pin"]["promoted_targets_at_pin"] = ["run-attempts-check"]
    assert any("false promotion" in b for b in cr.problems_for(false, written))
    false2 = json.loads(json.dumps(rec))
    false2["completion_contract"]["automatic_promotion"] = True
    assert any("automatic promotion" in b for b in cr.problems_for(false2, written))


def test_the_wave16_pair_is_a_valid_closedwave_pair_but_not_current_byte_evidence():
    pair = cr.validate_candidate_pair("w16", W16_RECEIPT, W16_CLOSED, ROOT)
    assert pair["valid"], pair["problems"]
    assert pair["facts"]["same_contents_outside_results_ci"] is True
    assert pair["facts"]["terminal_event"] == "receipts_closed"
    scan = cr.scan("w16", W16_RECEIPT, W16_CLOSED, ROOT)
    assert scan["candidate_pair"]["valid"] is True
    assert scan["experiment_command"] is None
    assert scan["states"] == {"blocked_candidate_pair_is_of_other_entry_bytes": 1}
    assert all(t["promotion_action_taken"] == "none" for t in scan["targets"])


def test_candidate_pair_validation_refuses_a_pair_that_is_not_a_closed_wave_pair():
    same = cr.validate_candidate_pair("w16", W16_RECEIPT, W16_RECEIPT, ROOT)
    assert not same["valid"]
    assert any("receipts_closed" in p or "release closure" in p or "does not name" in p
               for p in same["problems"])
    wrong_wave = cr.validate_candidate_pair("w17", W16_RECEIPT, W16_CLOSED, ROOT)
    assert not wrong_wave["valid"]
    assert any("w17" in p.lower() or "ledger" in p for p in wrong_wave["problems"])
    before_release_close = cr.validate_candidate_pair(
        "w16", W16_RECEIPT, "ebcfb0de0aaa4d13281e3ba6d0f9c211981733ee", ROOT)
    assert not before_release_close["valid"]
    assert any("release closure" in p for p in before_release_close["problems"])


def test_a_closed_tier_row_without_current_byte_evidence_is_named_false_promotion_not_accepted(monkeypatch):
    target = "run-attempts-check"
    moved = [dict(r, placement=lt.CLOSED) if r["target"] == target else r for r in cr.lt.TABLE]
    monkeypatch.setattr(cr.lt, "TABLE", moved)
    scan = cr.scan("w17", root=ROOT)
    row = next(t for t in scan["targets"] if t["target"] == target)
    assert row["state"] == "false_promotion_no_current_byte_hold"
    assert row["promotion_action_taken"] == "none"
    assert scan["false_promotions"] == [target]
    assert scan["experiment_command"] is None


def test_the_live_scan_of_the_open_wave17_state_waits_and_prints_no_experiment_command():
    scan = cr.scan("w17", root=ROOT)
    assert scan["scan_input_problems"] == []
    assert scan["candidate_pair"] is None
    assert scan["live_closure_state"]["terminal_event"] == "call_stopped"
    assert scan["states"] == {"waiting_for_validated_closed_wave_pair": 1}
    assert scan["experiment_command"] is None
    assert scan["false_promotions"] == []
    assert all(t["promotion_action_taken"] == "none" for t in scan["targets"])
