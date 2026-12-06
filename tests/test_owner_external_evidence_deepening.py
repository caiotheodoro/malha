"""Owner external-evidence deepening: exact, undecided and consequence-honest."""
from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "owner_external_evidence_deepening"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


deep = _load()
op = deep.op
od = deep.od


def matrix_row(report, item_id, option_id):
    return next(row for row in report["decision_matrix"] if row["owner_item"] == item_id and row["option"] == option_id)


def requirement(row, attestation_id):
    return next(att["requirement"] for att in row["human_attestation_obligations"] if att["id"] == attestation_id)


def test_read_only_check_and_verify_pass_on_committed_files():
    assert op.check() == []
    assert deep.check() == []
    assert deep.verify() == []


def test_committed_report_and_markdown_are_exactly_what_the_script_writes():
    report = deep.build()
    assert deep.REPORT.read_text() == deep.canon(report)
    assert deep.DOC.read_text() == deep.render(report)
    assert report["_schema"] == deep.SCHEMA
    assert report["lane"] == "owner-external-evidence-consequence-deepening"
    assert report["decision"] == "D288"
    assert report["input_packet"]["canonical_sha256"] == deep.sha_text(op.canon(op.build()))


def test_matrix_covers_every_input_option_once_and_never_selects_or_recommends():
    report = deep.build()
    packet = op.build()
    expected = {
        (item_id, option_id)
        for item_id in packet["owner_items_in_order"]
        for option_id in packet["items"][item_id]["exact_decision_space"]
    }
    actual = {(row["owner_item"], row["option"]) for row in report["decision_matrix"]}
    assert actual == expected
    assert len(report["decision_matrix"]) == len(expected)
    assert all(row["selected"] is False and row["recommended"] is False for row in report["decision_matrix"])
    assert report["verdict"]["no_owner_decision_made_by_this_lane"] is True
    assert report["verdict"]["no_external_action_executed_by_this_lane"] is True


def test_consequences_and_rollback_are_exact_copies_not_paraphrases():
    report = deep.build()
    packet = op.build()
    for row in report["decision_matrix"]:
        source_item = packet["items"][row["owner_item"]]
        assert row["inherited_option"] == source_item["exact_decision_space"][row["option"]]
        assert row["consequence_exactness"]["source_object_copied_verbatim"] == source_item["consequences_if_chosen"]
        assert row["rollback_exactness"]["source_object_copied_verbatim"] == source_item["rollback"]
        assert row["external_effect_class"] != "unclassified"
        assert row["frozen_or_guarded_surface_class"] != "unclassified"
        assert row["rollback_truth_class"] != "unclassified"


def test_exact_attestation_envelopes_hash_exact_statements_and_remain_unsupplied():
    report = deep.build()
    rows = report["exact_human_attestations"]
    assert len({row["id"] for row in rows}) == len(rows)
    for row in rows:
        envelope = row["exact_acceptance_envelope"]
        assert envelope["statement_sha256"] == deep.sha_text(row["statement_to_be_attested"])
        assert envelope["statement_encoding"] == "UTF-8 exact text in this packet"
        assert envelope["minimum_future_evidence_fields"]
        assert envelope["acceptance_rules"]
        assert row["status"] == "required_not_supplied"
        assert row["captured_evidence"] == {"state": "absent_not_executed"}
    hf = next(row for row in rows if row["id"] == "hf_account_and_token_scope")
    assert any("token value" in substitute for substitute in hf["forbidden_substitutes"])


def test_option_level_attestation_triggers_are_exact_on_named_control_cases():
    report = deep.build()
    assert requirement(matrix_row(report, "revenue_field_choice", "K"), "frozen_edit_owner_authorization") == "not_triggered_by_this_option"
    assert requirement(matrix_row(report, "revenue_field_choice", "B"), "frozen_edit_owner_authorization") == "required_before_execution"
    assert requirement(matrix_row(report, "seed521_choice", "K_keep"), "seed521_negative_result_preservation") == "not_triggered_by_this_option"
    assert requirement(matrix_row(report, "seed521_choice", "P_patch"), "seed521_negative_result_preservation") == "required_before_execution"
    assert requirement(matrix_row(report, "huggingface_upload", "do_not_publish"), "hf_account_and_token_scope") == "not_triggered_by_this_option"
    assert requirement(matrix_row(report, "huggingface_upload", "publish_at_a_closed_release_head"), "hf_account_and_token_scope") == "required_before_execution"
    assert requirement(matrix_row(report, "arxiv_submission", "do_not_submit"), "arxiv_preview_and_metadata_approval") == "not_triggered_by_this_option"
    assert requirement(matrix_row(report, "guarded_close_choice", "return_to_unguarded_close"), "frozen_edit_owner_authorization") == "required_before_execution"
    assert requirement(matrix_row(report, "human_fp_adjudication", "single_rater"), "fp_rater_independence_and_identity") == "required_before_evidence_reliance"


def test_false_positive_owner_file_axes_are_not_collapsed_into_one_choice():
    report = deep.build()
    rows = [row for row in report["decision_matrix"] if row["owner_item"] == "human_fp_adjudication"]
    assert {row["axis"] for row in rows} == {"design", "unresolved_across_the_defensible_boundary"}
    assert {row["option"] for row in rows if row["axis"] == "design"} == {"two_raters", "single_rater"}
    assert {row["option"] for row in rows if row["axis"] == "unresolved_across_the_defensible_boundary"} == {
        "unresolved_across_boundary_adjudicate",
        "unresolved_across_boundary_leave",
    }
    assert all("separate design and unresolved-boundary fields" in row["combinatorial_reading"] for row in rows)


def test_option_conditional_evidence_slots_are_filtered_and_all_slots_remain_covered():
    report = deep.build()
    decline = matrix_row(report, "prereg_v3_push", "decline_push")
    assert "prereg_push_output" not in decline["external_evidence_slot_sequence"]
    assert "prereg_remote_before" in decline["external_evidence_slot_sequence"]
    no_publish = matrix_row(report, "huggingface_upload", "do_not_publish")
    assert "hf_publish_audit" not in no_publish["external_evidence_slot_sequence"]
    assert "hf_postpublish_roundtrip" not in no_publish["external_evidence_slot_sequence"]
    no_submit = matrix_row(report, "arxiv_submission", "do_not_submit")
    assert "arxiv_submission_confirmation" not in no_submit["external_evidence_slot_sequence"]
    packet = op.build()
    for item_id in packet["owner_items_in_order"]:
        expected = {slot["id"] for slot in packet["items"][item_id]["external_evidence_slots"]}
        covered = {
            slot_id
            for row in report["decision_matrix"]
            if row["owner_item"] == item_id
            for slot_id in row["external_evidence_slot_sequence"]
        }
        assert covered == expected


def test_rollback_classes_preserve_public_and_closure_asymmetry():
    report = deep.build()
    hf = matrix_row(report, "huggingface_upload", "publish_at_a_closed_release_head")
    arxiv = matrix_row(report, "arxiv_submission", "submit_after_repair_and_recheck")
    guarded = matrix_row(report, "guarded_close_choice", "return_to_unguarded_close")
    assert hf["rollback_truth_class"] == "clean_stop_before_publish_only_no_committed_postpublish_rollback"
    assert arxiv["rollback_truth_class"] == "clean_stop_before_submission_only_no_committed_postsubmission_rollback"
    assert "postclose_repair_is_audit_or_disclosure" in guarded["rollback_truth_class"]
    assert hf["rollback_exactness"]["not_a_byte_for_byte_public_undo"] is True
    assert arxiv["rollback_exactness"]["not_a_byte_for_byte_public_undo"] is True


def test_validate_refuses_selection_filled_evidence_or_exactness_tampering():
    report = deep.build()
    bad = copy.deepcopy(report)
    bad["decision_matrix"][0]["selected"] = True
    assert any("selected or recommended" in e for e in deep.validate_report(bad))

    bad = copy.deepcopy(report)
    bad["exact_human_attestations"][0]["status"] = "supplied"
    assert any("supplied or missing" in e for e in deep.validate_report(bad))

    bad = copy.deepcopy(report)
    row = bad["decision_matrix"][0]
    row["external_evidence_slots_by_phase"]["pre_execution"][0]["captured_evidence"] = {"state": "captured"}
    assert any("claims captured evidence" in e for e in deep.validate_report(bad))

    bad = copy.deepcopy(report)
    bad["decision_matrix"][0]["rollback_exactness"]["source_object_copied_verbatim"] = {}
    assert any("rollback object is not copied exactly" in e for e in deep.validate_report(bad))

    bad = copy.deepcopy(report)
    bad["decision_matrix"] = bad["decision_matrix"][1:]
    assert any("coverage differs" in e for e in deep.validate_report(bad))


def test_script_has_no_execution_or_secret_capture_path():
    text = (ROOT / deep.SCRIPT).read_text()
    for forbidden in (
        "subprocess.run",
        "subprocess.Popen",
        "requests.",
        "urllib.request",
        "OWNER_DECISION.json\", \"w\"",
        "hf upload caiotheodoro",
    ):
        assert forbidden not in text
    assert "writes no\nowner decision file" in text
    assert "captures no external evidence" in text
    assert "It decides nothing" in deep.DOC.read_text()
