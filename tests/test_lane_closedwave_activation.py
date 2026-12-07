"""Machine-visible activation assessment for the closed-wave experiment runner (D301)."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


ac = _load("scripts/lane_closedwave_activation.py", "_test_lane_closedwave_activation")


@pytest.fixture(scope="module")
def assessment():
    return ac.build_assessment(root=ROOT)


def test_the_committed_activation_assessment_is_what_the_script_writes_now(assessment):
    rec = assessment
    written = {rel: (ROOT / rel).read_text() for rel in ac.outputs(rec)}
    assert ac.problems_for(rec, written) == []


def test_the_open_wave17_blocker_is_machine_visible_and_the_runner_only_refuses(assessment):
    rec = assessment
    assert rec["state"] == "blocked_no_lawful_current_byte_pair_visible"
    assert rec["closure_observation"]["terminal_event"] == "call_stopped"
    assert rec["closure_observation"]["receipts_closed_events"] == 0
    assert rec["closure_observation"]["closed_wave_pair_visible_in_worktree"] is False
    assert rec["candidate_pair_observation"] is None
    scope = rec["pair_search_scope"]
    assert scope["is_census_of_every_possible_closed_wave"] is False
    assert scope["is_census_of_release_close_commits_reachable_from_head"] is True
    assert "experiment_*.json" in scope["candidate_pairs_source"]
    assert "release-close" in scope["candidate_pairs_source"]
    assert scope["census"] == {
        "release_close_candidates_seen": 9,
        "release_close_candidate_pairs_seen": 9,
        "experiment_record_pairs_seen": 2,
        "unique_candidate_pairs_seen": 9,
        "validated_closed_pairs": 8,
        "invalid_candidate_pairs": 1,
        "current_byte_runnable_pairs": 0,
        "validated_waves": ["w16", "w15", "w14", "w13", "w11", "w10", "w9"],
    }
    assert rec["activation_summary"] == {
        "status": "blocked",
        "reason_code": "no_lawful_current_byte_pair_visible",
        "lawful_pair_count": 0,
        "candidate_pairs_examined": 9,
        "valid_closed_pair_count": 8,
        "current_byte_runnable_pair_count": 0,
        "experiment_execution": "not_executed",
        "experiment_record_write": "not_written",
        "promotion": "none",
    }
    assert rec["lawful_pair_observations"] == []
    blocker = rec["blocker"]
    assert blocker["primary_blocker"] == "no_lawful_current_byte_pair_visible"
    assert blocker["blocking_codes"] == [
        "closed_wave_pair_not_visible",
        "historical_closed_pairs_not_current_byte_runnable",
        "historical_closed_pairs_are_of_other_entry_bytes",
    ]
    assert blocker["candidate_pair_visible"] is False
    assert blocker["historical_closed_pairs_seen"] == 9
    assert blocker["historical_closed_pairs_valid"] == 8
    assert blocker["historical_closed_pairs_invalid"] == 1
    assert blocker["historical_closed_pairs_runnable"] == 0
    assert blocker["lawful_exact_pair_visible_for_current_bytes"] is False
    assert blocker["lawful_execution_permitted"] is False
    assert blocker["experiment_must_not_start"] is True
    assert "receipts_closed" in blocker["exact_pair_rule"]
    assert rec["activation"]["experiment_executed_by_this_assessment"] is False
    assert rec["activation"]["experiment_record_written_by_this_assessment"] is False
    assert rec["activation"]["lane_table_edited_by_this_assessment"] is False
    assert rec["activation"]["promotion_action_taken"] == "none"
    runner = rec["runner_observation"]
    assert runner["invoked"] is True
    assert runner["invocation_shape"] == "nonwriting_refusal_rehearsal_only"
    assert runner["exit_code"] == ac.ce.REFUSED
    assert runner["refused"] is True
    assert runner["ran"] is False
    assert runner["promotion_action_taken"] == "none"
    assert {r["state"] for r in rec["debt_targets"]} == {"waiting_for_validated_closed_wave_pair"}
    assert all(r["promotion_action_taken"] == "none" for r in rec["debt_targets"])
    historical = rec["historical_pair_observations"]
    assert [h["evaluation_wave"] for h in historical] == [
        "w16", "w15", "w14", "w14", "w13", "w11", "w10", "w9", None]
    assert [h["candidate_pair_valid"] for h in historical] == [
        True, True, True, True, True, True, True, True, False]
    assert all(h["runnable"] is False for h in historical)
    assert all(set(h["target_states"]) == {"blocked_candidate_pair_is_of_other_entry_bytes"}
               for h in historical if h["candidate_pair_valid"])
    assert {len(h["discovery"]) for h in historical} == {1, 2}
    assert [bool(h["supporting_experiment_records"]) for h in historical] == [
        True, False, False, False, True, False, False, False, False]
    invalid = historical[-1]
    assert invalid["wave_label_from_candidate_generator"] == "w8"
    assert invalid["validation_problems"]
    assert all(d["kind"] == "release_close_commit_reachable_from_head"
               for d in invalid["discovery"])
    assert rec["runnable_exact_commands"] == []


def test_the_refusal_rehearsal_cannot_start_the_d202_experiment(monkeypatch):
    def forbidden(**kwargs):
        raise AssertionError("the activation assessor started an experiment")

    monkeypatch.setattr(ac.ce.lt, "experiment", forbidden)
    rec = ac.build_assessment(root=ROOT)
    assert rec["runner_observation"]["ran"] is False
    assert rec["runner_observation"]["refused"] is True


def test_blocker_codes_distinguish_missing_invalid_unready_and_ready_pairs():
    base_scan = {"scan_input_problems": [], "false_promotions": [], "candidate_pair": None}
    missing = ac.blocker_for_plan({"scan": base_scan, "runnable": False, "premise_failures": ["x"]})
    assert missing["primary_blocker"] == "no_lawful_current_byte_pair_visible"
    assert missing["blocking_codes"] == ["closed_wave_pair_not_visible"]

    invalid_scan = dict(base_scan, candidate_pair={"valid": False, "problems": ["bad"]})
    invalid = ac.blocker_for_plan({"scan": invalid_scan, "runnable": False, "premise_failures": ["x"]})
    assert invalid["primary_blocker"] == "no_lawful_current_byte_pair_visible"
    assert invalid["blocking_codes"] == ["candidate_pair_invalid"]

    valid_scan = dict(base_scan, candidate_pair={"valid": True, "problems": []})
    unready = ac.blocker_for_plan({
        "scan": valid_scan,
        "runnable": False,
        "scan_ready_targets_before_pair_internal_byte_check": ["a-check"],
        "ready_targets": [],
        "premise_failures": ["x"],
    })
    assert unready["primary_blocker"] == "no_lawful_current_byte_pair_visible"
    assert unready["blocking_codes"] == [
        "pair_internal_entry_program_bytes_differ", "no_current_byte_ready_target"]

    historical = [{
        "candidate_pair_valid": True,
        "runnable": False,
        "target_states": {"blocked_candidate_pair_is_of_other_entry_bytes": ["a-check"]},
    }]
    with_history = ac.blocker_for_plan(
        {"scan": base_scan, "runnable": False, "premise_failures": ["x"]}, historical)
    assert with_history["primary_blocker"] == "no_lawful_current_byte_pair_visible"
    assert with_history["blocking_codes"] == [
        "closed_wave_pair_not_visible",
        "historical_closed_pairs_not_current_byte_runnable",
        "historical_closed_pairs_are_of_other_entry_bytes",
    ]
    assert with_history["lawful_execution_permitted"] is False

    runnable_history = [dict(historical[0], runnable=True)]
    activated = ac.blocker_for_plan(
        {"scan": base_scan, "runnable": False, "premise_failures": ["x"]}, runnable_history)
    assert activated["primary_blocker"] == "none"
    assert activated["blocking_codes"] == []
    assert activated["lawful_exact_pair_visible_for_current_bytes"] is True
    assert activated["lawful_execution_permitted"] is True

    ready = ac.blocker_for_plan({
        "scan": valid_scan,
        "runnable": True,
        "scan_ready_targets_before_pair_internal_byte_check": ["a-check"],
        "ready_targets": ["a-check"],
        "premise_failures": [],
    })
    assert ready["primary_blocker"] == "none"
    assert ready["blocking_codes"] == []
    assert ready["lawful_execution_permitted"] is True
    assert ready["experiment_must_not_start"] is False


def test_a_changed_or_false_activation_assessment_is_refused(assessment):
    rec = assessment
    written = {rel: (ROOT / rel).read_text() for rel in ac.outputs(rec)}
    missing = dict(written, **{ac.OUT_JSON: None})
    assert any(ac.OUT_JSON in b for b in ac.problems_for(rec, missing))

    false = json.loads(json.dumps(rec))
    false["activation"]["experiment_executed_by_this_assessment"] = True
    assert any("executed an experiment" in b for b in ac.problems_for(false, written))

    false = json.loads(json.dumps(rec))
    false["activation"]["promotion_action_taken"] = "promoted"
    assert any("promotion" in b for b in ac.problems_for(false, written))

    false = json.loads(json.dumps(rec))
    false["closure_observation"]["receipts_closed_events"] = 1
    assert any("appears closed" in b for b in ac.problems_for(false, written))

    false = json.loads(json.dumps(rec))
    false["pair_search_scope"]["is_census_of_release_close_commits_reachable_from_head"] = False
    assert any("census bit" in b for b in ac.problems_for(false, written))

    false = json.loads(json.dumps(rec))
    false["activation_summary"]["experiment_execution"] = "executed"
    assert any("summary claims experiment execution" in b for b in ac.problems_for(false, written))

    false = json.loads(json.dumps(rec))
    false["lawful_pair_observations"] = [{"receipt_commit": "x", "closed_head": "y"}]
    assert any("lawful pair rows" in b for b in ac.problems_for(false, written))
