"""D344: executable shape-only owner/FP admission and cascade barrier harness.

The tests read committed generated evidence and exercise evaluators with synthetic
hashes only. They make no owner decision, create no label or attestation, capture no
external evidence, contact no network, read no credential and upload or publish nothing.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import owner_fp_execution_barrier_harness as harness

REPORT = json.loads((ROOT / harness.REPORT_REL).read_text())
DOC = (ROOT / harness.DOC_REL).read_text()
README = (ROOT / harness.README_REL).read_text()
F64 = "f" * 64


def test_committed_harness_artifacts_are_current_and_machine_valid():
    generated = harness.files()
    assert generated[harness.REPORT_REL] == (ROOT / harness.REPORT_REL).read_text()
    assert generated[harness.DOC_REL] == DOC
    assert generated[harness.README_REL] == README
    assert harness.validate_report(REPORT) == []
    assert harness.pin_problems(REPORT) == []
    assert harness.check() == []
    assert REPORT["schema"] == harness.SCHEMA
    assert REPORT["decision"] == "D344"
    assert REPORT["lane"] == "owner-fp-externaldecision-evidence-endgame"
    assert REPORT["generated_artifact"] is True
    assert REPORT["post_hoc"] is True


def test_owner_contract_is_phase_shaped_and_every_option_remains_open():
    summary = REPORT["owner_admission_summary"]
    assert summary == {
        "owner_item_count": 7,
        "option_row_count": 20,
        "external_slot_row_count": 60,
        "distinct_external_slot_count": 24,
        "attestation_obligation_row_count": 55,
        "distinct_attestation_count": 9,
        "selected_option_count": 0,
        "recommended_option_count": 0,
        "decision_file_present_count": 0,
        "slot_phase_row_counts": {
            "before_reliance": 4,
            "execution": 10,
            "post_execution": 13,
            "pre_execution": 32,
            "rollback_only": 1,
        },
        "state": "all_option_rows_unselected_unrecommended_all_decision_files_absent",
    }
    rows = REPORT["owner_admission_contract"]["option_rows"]
    assert len(rows) == 20
    for row in rows:
        assert row["selected"] is False
        assert row["recommended"] is False
        assert row["decision_file_exists_now"] is False
        assert set(row["slot_statuses_now"].values()) == {"unfilled_no_execution"}
        assert set(row["slot_captured_states_now"].values()) == {"absent_not_executed"}
        assert row["execution_attestation_ids"]


def test_phase_aware_owner_evaluator_refuses_missing_inputs_and_never_authorizes():
    result = harness.evaluate_owner_admission(
        REPORT,
        "human_fp_adjudication",
        "two_raters",
        gate="execution_start",
    )
    assert result["exit_code"] == 1
    assert result["shape_complete"] is False
    assert result["execution_authorized"] is False
    assert {row["code"] for row in result["problems"]} == {"OA04", "OA05", "OA08"}
    missing_slot_problem = next(row for row in result["problems"] if row["code"] == "OA05")
    assert missing_slot_problem["ids"] == ["fp_owner_decision_file_hash"]
    assert result["writes"] == []

    row = next(
        row for row in REPORT["owner_admission_contract"]["option_rows"]
        if row["owner_item"] == "prereg_v3_push" and row["option"] == "decline_push"
    )
    slots, attestations = harness.complete_owner_inputs(row, "execution_start")
    complete = harness.evaluate_owner_admission(
        REPORT,
        "prereg_v3_push",
        "decline_push",
        gate="execution_start",
        decision_file_sha256=F64,
        supplied_slots=slots,
        supplied_attestations=attestations,
    )
    assert complete["exit_code"] == 0
    assert complete["shape_state"] == "shape_complete_for_gate_not_execution_evidence"
    assert complete["execution_authorized"] is False
    assert complete["evidence_reliance_authorized"] is False
    assert complete["problems"] == []

    invalid_gate = harness.evaluate_owner_admission(
        REPORT,
        "prereg_v3_push",
        "decline_push",
        gate="not_a_gate",
        decision_file_sha256=F64,
    )
    assert invalid_gate["exit_code"] == 1
    assert any(problem["code"] == "OA00" for problem in invalid_gate["problems"])


def test_reliance_gate_is_stronger_than_execution_start():
    row = next(
        row for row in REPORT["owner_admission_contract"]["option_rows"]
        if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters"
    )
    slots = {
        slot: harness.synthetic_hex(f"test-slot-{slot}")
        for slot in harness.required_slots_for_gate(row, "evidence_reliance")
    }
    execution_only_atts = {
        att: harness.synthetic_hex(f"test-att-{att}") for att in row["execution_attestation_ids"]
    }
    result = harness.evaluate_owner_admission(
        REPORT,
        row["owner_item"],
        row["option"],
        gate="evidence_reliance",
        decision_file_sha256=F64,
        supplied_slots=slots,
        supplied_attestations=execution_only_atts,
    )
    assert result["exit_code"] == 1
    assert any(
        problem["code"] == "OA08" and problem["ids"] == ["fp_rater_independence_and_identity"]
        for problem in result["problems"]
    )
    assert harness.required_slots_for_gate(row, "execution_start") == ["fp_owner_decision_file_hash"]
    assert harness.required_slots_for_gate(row, "evidence_reliance") == [
        "fp_owner_decision_file_hash",
        "fp_issued_sheet_manifest",
        "fp_returned_csv_and_validation",
        "fp_rater_attestation",
    ]


def test_blind_transition_evaluator_preserves_gates_human_acts_and_conditional_branch():
    skipped = harness.evaluate_blind_transition(
        REPORT,
        "W00_no_review_started",
        "W03_independent_blind_labeling",
        actor="first_rater",
        operation="human_labeling",
    )
    assert skipped["exit_code"] == 1
    assert {row["code"] for row in skipped["problems"]} == {"BT03"}

    program = harness.evaluate_blind_transition(
        REPORT,
        "W02_packet_issue_and_verification",
        "W03_independent_blind_labeling",
        actor="program",
        operation="human_labeling",
    )
    assert program["exit_code"] == 1
    assert {"BT04", "BT05", "BT06"} <= {row["code"] for row in program["problems"]}

    branchless = harness.evaluate_blind_transition(
        REPORT,
        "W07_worksheet_open_and_check",
        "W09_closure_and_seals",
        actor="coordinator",
        operation="read_only_check",
    )
    assert branchless["exit_code"] == 0
    assert branchless["shape_state"] == "shape_complete_transition_not_review_evidence"
    assert branchless["execution_authorized"] is False
    assert branchless["writes"] == []

    unconfirmed = harness.evaluate_blind_transition(
        REPORT,
        "W09_closure_and_seals",
        "W10_consequence_refresh",
        actor="coordinator",
        operation="consequence_refresh",
    )
    assert unconfirmed["exit_code"] == 1
    assert any(row["code"] == "BT07" for row in unconfirmed["problems"])


def test_cascade_evaluator_requires_exact_hash_only_refresh_obligations():
    missing = harness.evaluate_cascade_refresh(REPORT, "C01_owner_file_only")
    assert missing["exit_code"] == 1
    assert {row["code"] for row in missing["problems"]} == {"CC02"}
    state = next(
        row for row in REPORT["humanpacket_cascade_control_contract"]["fixture_states"]
        if row["id"] == "C01_owner_file_only"
    )
    refreshed = {ob: harness.synthetic_hex(f"test-refresh-{ob}") for ob in state["obligations"]}
    complete = harness.evaluate_cascade_refresh(REPORT, "C01_owner_file_only", refreshed=refreshed)
    assert complete["exit_code"] == 0
    assert complete["shape_state"] == "shape_complete_refresh_not_scientific_evidence"
    assert complete["scientific_consequence_computed"] is False
    assert complete["execution_authorized"] is False

    extra = harness.evaluate_cascade_refresh(
        REPORT,
        "C01_owner_file_only",
        refreshed={**refreshed, "not_an_obligation": F64},
    )
    assert extra["exit_code"] == 1
    assert any(row["code"] == "CC03" for row in extra["problems"])


def test_every_synthetic_drill_and_negative_control_is_rejected_or_shape_only_as_expected():
    assert len(REPORT["synthetic_drills"]) == 9
    assert all(row["ok"] is True for row in REPORT["synthetic_drills"])
    assert all(row["execution_authorized"] is False for row in REPORT["synthetic_drills"])
    assert all(row["writes"] == [] for row in REPORT["synthetic_drills"])
    controls = {row["id"]: row for row in REPORT["negative_controls"]}
    assert sorted(controls) == sorted(harness.CONTROL_WHAT)
    base = copy.deepcopy(REPORT)
    base.pop("negative_controls", None)
    for kind, row in controls.items():
        assert row["synthetic_in_memory_only"] is True
        assert row["rejected"] is True
        mutated = harness.mutation_report(base, kind)
        problems = harness.validate_core(mutated)
        if kind == "upstream_pin_broken":
            problems.extend(harness.pin_problems(mutated))
        assert problems, kind


def test_generated_text_has_no_secret_shape_and_action_boundary_is_all_false(capsys):
    assert all(value is False for value in REPORT["non_actions"].values())
    assert harness.scan_secrets(REPORT) == []
    assert harness.scan_secrets(DOC) == []
    assert harness.scan_secrets(README) == []
    for text in (DOC, README):
        assert "no owner decision" in text or "not decisions" in text
        assert "attestation" in text
        assert "external" in text
    assert harness.main(["check"]) == 0
    out = capsys.readouterr().out
    assert "no decision" in out
    assert "external evidence" in out
    assert harness.main(["verify"]) == 0
    out = capsys.readouterr().out
    assert "review" in out
