"""D327: owner/FP/HF external-decision evidence endgame binder.

The tests read committed generated evidence and mutate it only in memory. They make
no owner decision, create no label or attestation, capture no external evidence,
contact no network, read no credential and upload or publish nothing.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import owner_fp_hf_endgame as endgame

REPORT = json.loads((ROOT / endgame.REPORT_REL).read_text())
DOC = (ROOT / endgame.DOC_REL).read_text()
README = (ROOT / endgame.README_REL).read_text()
W23_HEAD = "811a912bd6594648034bf5be738e4c2973ff6bb4"
FF474 = "ff47424db0b703f8fad47f864426ba9cdaf36010"


def test_committed_endgame_artifacts_are_current_and_machine_valid():
    assert endgame.files()[endgame.REPORT_REL] == (ROOT / endgame.REPORT_REL).read_text()
    assert endgame.files()[endgame.DOC_REL] == DOC
    assert endgame.files()[endgame.README_REL] == README
    assert endgame.validate_report(REPORT) == []
    assert endgame.pin_problems(REPORT) == []
    assert endgame.check() == []
    assert REPORT["schema"] == endgame.SCHEMA
    assert REPORT["decision"] == "D327"
    assert REPORT["lane"] == "owner-fp-hf-externaldecision-evidence-endgame"
    assert REPORT["generated_artifact"] is True
    assert REPORT["post_hoc"] is True


def test_all_seven_owner_items_remain_open_with_no_slot_attestation_choice_or_recommendation():
    summary = REPORT["owner_decision_vacuum_summary"]
    assert summary == {
        "owner_item_count": 7,
        "undecided_item_count": 7,
        "decision_file_present_count": 0,
        "external_evidence_slot_count": 24,
        "unfilled_external_evidence_slot_count": 24,
        "human_attestation_row_count": 22,
        "required_not_supplied_attestation_count": 22,
        "selected_option_count": 0,
        "recommended_option_count": 0,
        "slot_phase_counts": {
            "before_reliance": 1,
            "execution": 4,
            "post_execution": 6,
            "pre_execution": 12,
            "rollback_only": 1,
        },
        "state": "all_owner_items_open_all_external_slots_unfilled_all_attestations_unsupplied",
    }
    assert len(REPORT["owner_items"]) == 7
    for item in REPORT["owner_items"]:
        assert item["not_decided"] is True
        assert item["decision_file_exists"] is False
        assert item["no_option_selected"] is True
        assert item["no_option_recommended"] is True
        assert all(slot["status"] == "unfilled_no_execution" for slot in item["external_evidence_slots"])
        assert all(slot["captured_state"] == "absent_not_executed" for slot in item["external_evidence_slots"])
        assert all(att["status"] == "required_not_supplied" for att in item["human_attestations"])
        assert all(att["captured_state"] == "absent_not_executed" for att in item["human_attestations"])
    assert {item["owner_item"] for item in REPORT["owner_items"]} == {
        "prereg_v3_push",
        "huggingface_upload",
        "arxiv_submission",
        "human_fp_adjudication",
        "revenue_field_choice",
        "seed521_choice",
        "guarded_close_choice",
    }


def test_hf_boundary_binds_ff474_ancestor_alignment_without_publication_or_upload_evidence():
    hf = REPORT["hf_release_boundary"]
    assert hf["exact_final_head_commit"] == W23_HEAD
    assert hf["artifact_source_commit"] == FF474
    assert hf["github_and_hf_indexes_name_same_source"] is True
    assert hf["source_is_ancestor_of_exact_final_head"] is True
    assert hf["same_commit"] is False
    assert hf["same_tree"] is False
    assert hf["alignment_state"] == "d107_source_aligned_but_not_exact_final_head_bytes"
    assert hf["exact_final_head_publication_evidence"] is False
    assert hf["hypothetical_exact_head_rebuild_byte_equality"] is False
    assert hf["claim_statuses"] == {
        "release_artifacts_are_exact_final_head_publication_evidence": "contradicted",
        "alignment_evidence_closes_the_release_order": "contradicted",
        "owner_action_or_upload_is_authorized": "contradicted",
    }
    assert all(value is False for value in hf["publication_state"].values())
    assert hf["hf_builder_fixed_point"] is True
    assert hf["hf_builder_uploaded"] is False
    assert all(hf["cross_artifact_agreement"].values())


def test_fp_boundary_is_live_prelabel_and_humanpacket_nonactions_are_explicit():
    fp = REPORT["fp_human_review_boundary"]
    live = fp["live_file_name_boundary"]
    assert live["scan_reads_file_names_only"] is True
    assert all(count == 0 for count in live["counts"].values())
    assert all(names == [] for names in live["names"].values())
    assert live["any_owner_or_human_review_file_present"] is False
    assert live["pre_label_state"] is True
    assert live["state_label"] == "no_human_review_started"
    assert fp["humanpacket_current_state"] == "no_human_review_started"
    assert fp["cascade_current_state"] == "no_human_review_started"
    assert fp["humanpacket_runbook_ok"] is True
    assert fp["cascade_ok"] is True
    assert fp["custody_contract"] == {
        "event_types": ["issue", "acknowledge", "return", "revoke", "retire"],
        "packet_roles": ["first", "second", "adjudicator"],
        "required_key_count": 10,
        "optional_key_count": 2,
        "chain_rule_count": 6,
        "no_real_review_custody_event": True,
    }
    assert fp["access_matrix"]["roles"] == ["adjudicator", "first", "second"]
    assert fp["access_matrix"]["scan_is_before_not_instead_of_semantic_verification"] is True
    assert fp["access_matrix"]["per_role"] == {
        "adjudicator": {"may_receive_count": 3, "must_not_receive_count": 11},
        "first": {"may_receive_count": 3, "must_not_receive_count": 12},
        "second": {"may_receive_count": 3, "must_not_receive_count": 12},
    }
    assert len(fp["explicit_non_actions"]) == 5
    assert all(text.startswith("do not") for text in fp["explicit_non_actions"])
    assert "an independent label, origin guess, adjudication answer or owner decision" in (
        fp["scientific_consequences_never_automatic"]
    )


def test_every_negative_control_is_synthetic_in_memory_and_rejected():
    controls = {row["id"]: row for row in REPORT["negative_controls"]}
    assert sorted(controls) == sorted(endgame.CONTROL_WHAT)
    base = copy.deepcopy(REPORT)
    base.pop("negative_controls", None)
    for kind, row in controls.items():
        assert row["synthetic_in_memory_only"] is True
        assert row["rejected"] is True
        mutated = endgame.mutation_report(base, kind)
        assert endgame.validate_core(mutated), kind


def test_validator_refuses_decision_slot_attestation_publication_upload_and_label_overclaims():
    base = copy.deepcopy(REPORT)
    base.pop("negative_controls", None)
    expectations = {
        "owner_item_closed": "not explicitly undecided",
        "decision_file_present": "represented as present",
        "external_slot_filled": "not unfilled/absent",
        "attestation_supplied": "not required-not-supplied/absent",
        "publication_overclaim": "publication evidence is overclaimed",
        "upload_action_overclaim": "publication state upload_performed is not false",
        "human_file_present_but_prelabel_claimed": "contains an owner or human-review file",
        "recommendation_introduced": "represented as recommended",
        "release_closure_overclaim": "alignment_evidence_closes_the_release_order",
        "custody_event_overclaim": "real-review custody event is overclaimed",
    }
    for kind, fragment in expectations.items():
        problems = endgame.validate_core(endgame.mutation_report(base, kind))
        assert any(fragment in problem for problem in problems), (kind, problems)


def test_generated_text_has_no_secret_shape_and_action_boundary_is_all_false():
    assert all(value is False for value in REPORT["non_actions"].values())
    assert endgame.scan_secrets(REPORT) == []
    assert endgame.scan_secrets(DOC) == []
    assert endgame.scan_secrets(README) == []
    for text in (DOC, README):
        assert "no owner decision" in text
        assert "upload" in text
        assert "publication" in text


def test_check_and_verify_commands_are_read_only_and_current(capsys):
    assert endgame.main(["check"]) == 0
    out = capsys.readouterr().out
    assert "no decision" in out
    assert "upload" in out
    assert endgame.main(["verify"]) == 0
    out = capsys.readouterr().out
    assert "no decision" in out
    assert "external evidence" in out
