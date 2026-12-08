"""D351: endgame orchestration over owner/FP admission, blind routes and cascades.

The tests read committed generated evidence and use synthetic in-memory hashes only.
They make no owner decision, create no label or attestation, capture no external
evidence, contact no network, read no credential and upload or publish nothing.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import owner_fp_endgame_orchestration as orch

REPORT = json.loads((ROOT / orch.REPORT_REL).read_text())
DOC = (ROOT / orch.DOC_REL).read_text()
README = (ROOT / orch.README_REL).read_text()
CHECK_SH = (ROOT / orch.CHECK_SH_REL).read_text()


def test_committed_orchestration_artifacts_are_current_and_machine_valid():
    generated = orch.files()
    assert generated[orch.REPORT_REL] == (ROOT / orch.REPORT_REL).read_text()
    assert generated[orch.DOC_REL] == DOC
    assert generated[orch.README_REL] == README
    assert generated[orch.CHECK_SH_REL] == CHECK_SH
    assert orch.validate_report(REPORT) == []
    assert orch.pin_problems(REPORT) == []
    assert orch.check() == []
    assert REPORT["schema"] == orch.SCHEMA
    assert REPORT["decision"] == "D351"
    assert REPORT["lane"] == "owner-fp-externaldecision-evidence-endgame"
    assert REPORT["generated_artifact"] is True
    assert REPORT["post_hoc"] is True
    assert REPORT["status"] == "blocked_owner_inputs_absent_shape_orchestration_current"
    assert os.access(ROOT / orch.CHECK_SH_REL, os.X_OK)
    artifact_text = (ROOT / orch.REPORT_REL).read_text()
    hexes = sorted(set(re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", artifact_text)))
    assert hexes == [REPORT["upstream_execution_barrier_pin"]["sha256"]]
    assert "synthetic-only-" not in artifact_text


def test_owner_decision_space_is_exhaustive_shape_only_and_still_empty_in_fact():
    space = REPORT["owner_decision_space"]
    assert len(space["option_rows"]) == 20
    assert space["summary"]["selected_option_count"] == 0
    assert space["summary"]["recommended_option_count"] == 0
    assert space["summary"]["decision_file_present_count"] == 0
    for row in space["option_rows"]:
        assert row["selected"] is False
        assert row["recommended"] is False
        assert row["decision_file_exists_now"] is False
        assert row["all_slots_unfilled"] is True
        assert row["all_captures_absent"] is True

    matrix = space["exhaustive_synthetic_shape_matrix"]
    assert matrix["row_count"] == 60
    assert matrix["shape_complete_count"] == 60
    assert matrix["execution_authorized_count"] == 0
    assert matrix["evidence_reliance_authorized_count"] == 0
    assert matrix["write_count"] == 0
    assert {(row["owner_item"], row["option"], row["gate"]) for row in matrix["rows"]} == {
        (row["owner_item"], row["option"], gate)
        for row in space["option_rows"]
        for gate in orch.OWNER_GATES
    }

    empty = space["current_insufficiency_matrix"]
    assert empty["row_count"] == 20
    assert empty["refused_count"] == 20
    fp = next(
        row for row in empty["rows"]
        if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters"
    )
    assert fp["problem_codes"] == ["OA04", "OA05", "OA08"]
    assert fp["missing_slot_ids"] == ["fp_owner_decision_file_hash"]
    assert fp["missing_attestation_ids"] == [
        "owner_choice_authorship",
        "rollback_boundary_acknowledgment",
    ]


def test_slot_phase_monotonicity_is_explicit_and_fp_reliance_is_strictly_deeper():
    mono = REPORT["owner_decision_space"]["slot_phase_monotonicity"]
    assert mono["checked_option_count"] == 20
    assert mono["violations"] == []
    assert all(row["monotone"] is True for row in mono["rows"])
    fp = next(
        row for row in mono["rows"]
        if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters"
    )
    assert fp["execution_start_slot_count"] == 1
    assert fp["completion_slot_count"] == 3
    assert fp["evidence_reliance_slot_count"] == 4
    assert fp["rollback_only_slot_count"] == 0


def test_both_blind_routes_are_shape_complete_and_the_adjudication_branch_is_conditional():
    blind = REPORT["blind_adjudication_orchestration"]
    assert blind["current_state"] == "no_human_review_started"
    assert blind["pre_label_state"] is True
    assert blind["conditional_branch_contract"] == {
        "adjudication_is_conditional": True,
        "only_branchless_skip": ["W07_worksheet_open_and_check", "W09_closure_and_seals"],
        "branch_stage": "W08_adjudication_branch_only_if_needed",
        "branch_rule": "W08 is entered only when the locked reconciliation worksheet requires adjudication",
    }
    plain = blind["routes"]["no_adjudication_needed"]
    branch = blind["routes"]["adjudication_required"]
    assert plain["step_count"] == 9
    assert branch["step_count"] == 10
    assert plain["all_steps_shape_complete"] is True
    assert branch["all_steps_shape_complete"] is True
    assert plain["write_count"] == branch["write_count"] == 0
    assert plain["execution_authorized_count"] == branch["execution_authorized_count"] == 0
    plain_pairs = [(s["from_stage"], s["to_stage"]) for s in plain["steps"]]
    branch_pairs = [(s["from_stage"], s["to_stage"]) for s in branch["steps"]]
    assert ("W07_worksheet_open_and_check", "W09_closure_and_seals") in plain_pairs
    assert ("W07_worksheet_open_and_check", "W09_closure_and_seals") not in branch_pairs
    assert ("W07_worksheet_open_and_check", "W08_adjudication_branch_only_if_needed") in branch_pairs
    assert len(REPORT["blind_adjudication_orchestration"]["negative_transition_drills"]) == 5
    assert all(d["ok"] is True for d in blind["negative_transition_drills"])


def test_cascade_orchestration_covers_every_fixture_state_without_automatic_science():
    cascade = REPORT["cascade_orchestration"]
    assert cascade["fixture_state_count"] == 6
    assert cascade["monotonicity_violations"] == []
    assert cascade["scientific_consequence_computed_count"] == 0
    rows = {row["fixture_state"]: row for row in cascade["rows"]}
    assert rows["C00_no_review_file"]["empty_evaluation"]["shape_complete"] is True
    for name, row in rows.items():
        assert row["synthetic_complete_evaluation"]["shape_complete"] is True
        assert row["synthetic_complete_evaluation"]["scientific_consequence_computed"] is False
        assert row["synthetic_complete_evaluation"]["execution_authorized"] is False
        if name != "C00_no_review_file":
            assert row["empty_evaluation"]["shape_complete"] is False
            assert "CC02" in row["empty_evaluation"]["problem_codes"]
    assert set(rows["C01_owner_file_only"]["obligation_ids"]) <= set(rows["C05_closure_and_seals"]["obligation_ids"])
    assert "post_closure_seal_and_reveal_readiness" in rows["C05_closure_and_seals"]["obligation_ids"]


def test_operator_cards_are_placeholder_only_and_export_is_nonpromoting(tmp_path):
    packet = REPORT["operator_packet_contract"]
    assert packet["owner_option_card_count"] == 20
    assert packet["export_writes_real_evidence"] is False
    assert packet["export_executes_owner_or_review_action"] is False
    assert sorted(packet["blind_route_cards"]) == ["adjudication_required", "no_adjudication_needed"]
    for card in packet["owner_option_cards"]:
        assert card["contains_no_owner_decision"] is True
        assert card["contains_no_attestation"] is True
        assert card["contains_no_external_evidence"] is True
        assert card["contains_no_human_label_or_adjudication"] is True
        assert card["executable_owner_action"] is False
        assert set(card["shape_check_command_templates"]) == set(orch.OWNER_GATES)
        assert "<lowercase-sha256-of-owner-decision-file>" in card["shape_check_command_templates"]["execution_start"]

    out = tmp_path / "cards"
    exported = orch.export_cards(out)
    assert exported["exit_code"] == 0
    assert exported["executed_owner_or_review_action"] is False
    assert sorted(p.name for p in out.iterdir()) == [
        "BLIND_ROUTE_CARDS.json",
        "OPERATOR_PACKET_CHECKS.sh",
        "OWNER_OPTION_CARDS.json",
        "README.md",
    ]
    owner_cards = json.loads((out / "OWNER_OPTION_CARDS.json").read_text())
    assert len(owner_cards["cards"]) == 20
    assert os.access(out / "OPERATOR_PACKET_CHECKS.sh", os.X_OK)
    try:
        orch.export_cards(out)
    except SystemExit as exc:
        assert "refuses an existing path" in str(exc)
    else:
        raise AssertionError("export over an existing path was not refused")


def test_every_negative_control_is_a_rejected_in_memory_mutation():
    controls = {row["id"]: row for row in REPORT["negative_controls"]}
    assert sorted(controls) == sorted(orch.CONTROL_WHAT)
    base = copy.deepcopy(REPORT)
    base.pop("negative_controls", None)
    for kind, row in controls.items():
        assert row["synthetic_in_memory_only"] is True
        assert row["rejected"] is True
        mutated = orch.mutation_report(base, kind)
        problems = orch.validate_core(mutated)
        if kind == "upstream_pin_broken":
            problems.extend(orch.pin_problems(mutated))
        assert problems, kind


def test_generated_text_has_no_secret_shape_and_cli_simulations_never_authorize(capsys):
    assert all(value is False for value in REPORT["non_actions"].values())
    assert orch.scan_secrets(REPORT) == []
    assert orch.scan_secrets(DOC) == []
    assert orch.scan_secrets(README) == []
    assert orch.scan_secrets(CHECK_SH) == []
    for text in (DOC, README, CHECK_SH):
        assert "attestation" in text
        assert "external evidence" in text

    contract, _pin = orch.load_barrier()
    sim = orch.simulate_owner(contract, "human_fp_adjudication", "two_raters", "execution_start")
    assert sim["exit_code"] == 0
    assert sim["shape_complete"] is True
    assert sim["execution_authorized"] is False
    assert sim["evidence_reliance_authorized"] is False
    assert sim["writes"] == []
    assert sim["synthetic_not_evidence"] is True

    route = orch.simulate_blind_route(contract, True)
    assert route["all_steps_shape_complete"] is True
    assert route["write_count"] == 0

    assert orch.main(["check"]) == 0
    out = capsys.readouterr().out
    assert "no decision" in out
    assert "external evidence" in out
    assert orch.main(["verify"]) == 0
    out = capsys.readouterr().out
    assert "review remains unstarted" in out
