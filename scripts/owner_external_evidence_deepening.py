#!/usr/bin/env python3
"""Deepen the seven owner-item external-evidence packets without deciding them.

POST HOC (docs/DECISIONS.md D281). This script decides nothing. It writes no
owner decision file, fills no attestation, captures no external evidence, pushes
no tag, uploads nothing, submits nothing, adjudicates nothing, applies no patch
and runs none of the commands it organizes. It derives a machine-readable
consequence deepening and an owner-readable decision matrix from the already
generated operator evidence packet:

    uv run python scripts/owner_external_evidence_deepening.py            # write artifacts
    uv run python scripts/owner_external_evidence_deepening.py --check    # byte check + guards
    uv run python scripts/owner_external_evidence_deepening.py verify     # committed-record check

The deepening is evidence organization. Exact statements, rollback structures,
decision options and consequences are copied from the generated packet with
their source object intact. The added value is explicit structure: attestation
acceptance rules, option-level attestation triggers, phase-ordered evidence
slots, the false-positive decision axes, consequence/rollback classes and a
single owner-readable matrix. No row is a recommendation.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/owner_external_evidence_deepening.py"
SCHEMA = "malha-owner-external-evidence-deepening/1"
LANE = "owner-external-evidence-consequence-deepening"
DECISION = "D281"
OUT_DIR = ROOT / "results" / "owner_decision_execution_dossier"
REPORT = OUT_DIR / "EXTERNAL_EVIDENCE_DEEPENING.json"
DOC = ROOT / "docs" / "OWNER_EXTERNAL_EVIDENCE_DEEPENING.md"
REPORT_REL = "results/owner_decision_execution_dossier/EXTERNAL_EVIDENCE_DEEPENING.json"
DOC_REL = "docs/OWNER_EXTERNAL_EVIDENCE_DEEPENING.md"
INPUT_REL = "results/owner_decision_execution_dossier/OPERATOR_EVIDENCE_PACKET.json"


def _load_packet_module():
    name = "owner_operator_evidence_packet"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


op = _load_packet_module()
od = op.od


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# Evidence slots are ordered by when they can exist. This is procedural intake
# structure only: it does not say that any slot has been filled or should make
# an owner choose one option rather than another.
SLOT_PHASES = {
    "prereg_remote_before": "pre_execution",
    "prereg_decision_file_hash": "pre_execution",
    "prereg_push_output": "execution",
    "prereg_remote_after": "post_execution",
    "prereg_rollback_output": "rollback_only",
    "hf_remote_compare_before": "pre_execution",
    "hf_dry_run_plan_at_head": "pre_execution",
    "hf_publish_audit": "execution",
    "hf_postpublish_roundtrip": "post_execution",
    "arxiv_package_at_submission_head": "pre_execution",
    "arxiv_owner_preview_approval": "pre_execution",
    "arxiv_submission_confirmation": "post_execution",
    "fp_owner_decision_file_hash": "pre_execution",
    "fp_issued_sheet_manifest": "execution",
    "fp_returned_csv_and_validation": "execution",
    "fp_rater_attestation": "before_reliance",
    "revenue_owner_decision_and_entry": "pre_execution",
    "revenue_patch_and_cascade_receipts": "post_execution",
    "seed521_owner_decision_and_entry": "pre_execution",
    "seed521_readiness_at_execution_head": "pre_execution",
    "seed521_execution_or_refusal_receipt": "post_execution",
    "guarded_close_policy_file_hash": "pre_execution",
    "guarded_close_dry_run_and_audit": "pre_execution",
    "guarded_close_closure_record": "post_execution",
}

PHASE_ORDER = ["pre_execution", "execution", "post_execution", "before_reliance", "rollback_only"]

# Some slots cannot exist under every option. The default slot condition in D275 is
# "the corresponding owner option being executed"; rows below have a narrower
# committed conditional, so the matrix does not present them as evidence a
# no-action option could produce.
SLOT_OPTION_APPLICABILITY = {
    "prereg_push_output": {"push_with_waiver"},
    "prereg_remote_after": {"push_with_waiver"},
    "prereg_rollback_output": {"push_with_waiver"},
    "hf_publish_audit": {"publish_at_a_closed_release_head"},
    "hf_postpublish_roundtrip": {"publish_at_a_closed_release_head"},
    "arxiv_submission_confirmation": {"submit_after_repair_and_recheck"},
}


# The item/option classes below are neutral descriptions of what kind of effect
# an executed envelope would have. They are not a ranking. Text that is already
# exact in the source packet remains in `inherited_option`/`inherited_rollback`.
EXTERNAL_EFFECT_CLASS = {
    ("prereg_v3_push", "push_with_waiver"): "public_git_tag_ref_creation",
    ("prereg_v3_push", "decline_push"): "no_remote_effect_owner_question_closed_as_limitation",
    ("huggingface_upload", "publish_at_a_closed_release_head"): "public_dataset_write_and_tag_creation",
    ("huggingface_upload", "do_not_publish"): "no_publication_effect",
    ("arxiv_submission", "submit_after_repair_and_recheck"): "public_scholarly_submission_record",
    ("arxiv_submission", "do_not_submit"): "no_submission_effect",
    ("human_fp_adjudication", "two_raters"): "external_human_review_work_may_create_labels",
    ("human_fp_adjudication", "single_rater"): "external_human_review_work_may_create_labels",
    ("human_fp_adjudication", "unresolved_across_boundary_adjudicate"): "closure_policy_only_no_new_labels_by_itself",
    ("human_fp_adjudication", "unresolved_across_boundary_leave"): "closure_policy_only_no_new_labels_by_itself",
    ("revenue_field_choice", "K"): "no_patch_effect_discrepancy_remains_declared",
    ("revenue_field_choice", "B"): "repository_pricing_interface_changes_no_default_reprice",
    ("revenue_field_choice", "W"): "repository_pricing_defaults_change_to_pre_injection_field",
    ("revenue_field_choice", "C"): "repository_pricing_defaults_change_to_post_injection_field",
    ("seed521_choice", "G_adopt_gen3"): "generator_of_record_would_change_after_required_evidence",
    ("seed521_choice", "K_keep"): "no_tree_effect_negative_result_remains_visible",
    ("seed521_choice", "P_patch"): "correction_script_and_new_corrected_artifact_path",
    ("seed521_choice", "W_withdraw"): "design_status_withdrawn_as_owner_choice_history_remains",
    ("guarded_close_choice", "keep_guarded_close"): "no_wiring_change_guard_remains",
    ("guarded_close_choice", "return_to_unguarded_close"): "closure_wiring_reversal_if_owner_authorized",
}

FROZEN_OR_GUARDED_SURFACE_CLASS = {
    ("prereg_v3_push", "push_with_waiver"): "no_frozen_file_edit_in_execution_envelope",
    ("prereg_v3_push", "decline_push"): "no_frozen_file_edit_in_execution_envelope",
    ("huggingface_upload", "publish_at_a_closed_release_head"): "no_frozen_file_edit_in_execution_envelope",
    ("huggingface_upload", "do_not_publish"): "no_frozen_file_edit_in_execution_envelope",
    ("arxiv_submission", "submit_after_repair_and_recheck"): "no_frozen_file_edit_in_execution_envelope",
    ("arxiv_submission", "do_not_submit"): "no_frozen_file_edit_in_execution_envelope",
    ("human_fp_adjudication", "two_raters"): "no_frozen_file_edit_in_review_envelope",
    ("human_fp_adjudication", "single_rater"): "no_frozen_file_edit_in_review_envelope",
    ("human_fp_adjudication", "unresolved_across_boundary_adjudicate"): "closure_policy_record_not_closure_rewrite",
    ("human_fp_adjudication", "unresolved_across_boundary_leave"): "closure_policy_record_not_closure_rewrite",
    ("revenue_field_choice", "K"): "no_frozen_edit",
    ("revenue_field_choice", "B"): "explicit_frozen_edit_required",
    ("revenue_field_choice", "W"): "explicit_frozen_edit_required",
    ("revenue_field_choice", "C"): "explicit_frozen_edit_required",
    ("seed521_choice", "G_adopt_gen3"): "explicit_frozen_edit_required",
    ("seed521_choice", "K_keep"): "no_frozen_edit",
    ("seed521_choice", "P_patch"): "guarded_script_edit_requires_owner_entry",
    ("seed521_choice", "W_withdraw"): "no_frozen_edit_by_the_withdrawal_itself",
    ("guarded_close_choice", "keep_guarded_close"): "no_guarded_wiring_change",
    ("guarded_close_choice", "return_to_unguarded_close"): "guarded_wiring_reversal_requires_explicit_owner_authorization",
}

ROLLBACK_TRUTH_CLASS = {
    ("prereg_v3_push", "push_with_waiver"): "exact_remote_delete_exists_but_public_replication_and_history_residue_remain",
    ("prereg_v3_push", "decline_push"): "no_remote_effect_to_roll_back",
    ("huggingface_upload", "publish_at_a_closed_release_head"): "clean_stop_before_publish_only_no_committed_postpublish_rollback",
    ("huggingface_upload", "do_not_publish"): "no_publication_effect_to_roll_back",
    ("arxiv_submission", "submit_after_repair_and_recheck"): "clean_stop_before_submission_only_no_committed_postsubmission_rollback",
    ("arxiv_submission", "do_not_submit"): "no_submission_effect_to_roll_back",
    ("human_fp_adjudication", "two_raters"): "drilled_preclosure_reversal_only_closure_is_not_rewritten",
    ("human_fp_adjudication", "single_rater"): "drilled_preclosure_reversal_only_closure_is_not_rewritten",
    ("human_fp_adjudication", "unresolved_across_boundary_adjudicate"): "preclose_refusal_is_cheap_postclose_repair_is_audit_or_disclosure",
    ("human_fp_adjudication", "unresolved_across_boundary_leave"): "preclose_refusal_is_cheap_postclose_repair_is_audit_or_disclosure",
    ("revenue_field_choice", "K"): "nothing_to_reverse_in_tree",
    ("revenue_field_choice", "B"): "scratch_patch_reversal_exact_real_tree_repair_is_revert_commit_plus_cascade",
    ("revenue_field_choice", "W"): "scratch_patch_reversal_exact_real_tree_repair_is_revert_commit_plus_cascade",
    ("revenue_field_choice", "C"): "scratch_patch_reversal_exact_real_tree_repair_is_revert_commit_plus_cascade",
    ("seed521_choice", "G_adopt_gen3"): "work_tree_restored_in_walk_battery_not_fully_restored",
    ("seed521_choice", "K_keep"): "nothing_to_reverse_in_tree",
    ("seed521_choice", "P_patch"): "precommit_rollback_or_postcommit_revert_battery_not_fully_restored",
    ("seed521_choice", "W_withdraw"): "later_dated_entry_supersedes_status_history_remains",
    ("guarded_close_choice", "keep_guarded_close"): "no_wiring_reversal_needed_preclose_refusal_remains_cheap",
    ("guarded_close_choice", "return_to_unguarded_close"): "wiring_reversal_needs_owner_path_postclose_repair_is_audit_or_disclosure",
}


def rule(
    before_execution: list[str] | None = None,
    before_evidence_reliance: list[str] | None = None,
    not_triggered: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "required_before_execution": before_execution or [],
        "required_before_evidence_reliance": before_evidence_reliance or [],
        "not_triggered_by_this_option": not_triggered or {},
    }


COMMON_OWNER = ["owner_choice_authorship", "rollback_boundary_acknowledgment"]

# Exact option-level triggers. A row named `required_before_evidence_reliance`
# is not owed merely because a decision file exists; it is owed before the
# external human evidence is trusted. A row named not-triggered is not waived:
# it is outside the causal surface of that option on the committed evidence.
ATTESTATION_TRIGGERS = {
    "prereg_v3_push": {
        "push_with_waiver": rule(before_execution=list(COMMON_OWNER)),
        "decline_push": rule(before_execution=list(COMMON_OWNER)),
    },
    "huggingface_upload": {
        "publish_at_a_closed_release_head": rule(
            before_execution=["hf_account_and_token_scope", "hf_public_irreversibility_acknowledgment", "rollback_boundary_acknowledgment"],
        ),
        "do_not_publish": rule(
            before_execution=["rollback_boundary_acknowledgment"],
            not_triggered={
                "hf_account_and_token_scope": "no token-scoped publish command is in this option",
                "hf_public_irreversibility_acknowledgment": "no public upload is in this option",
            },
        ),
    },
    "arxiv_submission": {
        "submit_after_repair_and_recheck": rule(
            before_execution=[
                "arxiv_preview_and_metadata_approval",
                "arxiv_public_irreversibility_acknowledgment",
                "rollback_boundary_acknowledgment",
            ],
        ),
        "do_not_submit": rule(
            before_execution=["rollback_boundary_acknowledgment"],
            not_triggered={
                "arxiv_preview_and_metadata_approval": "there is no submission preview to approve in this option",
                "arxiv_public_irreversibility_acknowledgment": "no public submission is in this option",
            },
        ),
    },
    "human_fp_adjudication": {
        "two_raters": rule(
            before_execution=list(COMMON_OWNER),
            before_evidence_reliance=["fp_rater_independence_and_identity"],
        ),
        "single_rater": rule(
            before_execution=list(COMMON_OWNER),
            before_evidence_reliance=["fp_rater_independence_and_identity"],
        ),
        "unresolved_across_boundary_adjudicate": rule(
            before_execution=list(COMMON_OWNER),
            before_evidence_reliance=["fp_rater_independence_and_identity"],
        ),
        "unresolved_across_boundary_leave": rule(
            before_execution=list(COMMON_OWNER),
            before_evidence_reliance=["fp_rater_independence_and_identity"],
        ),
    },
    "revenue_field_choice": {
        "K": rule(
            before_execution=list(COMMON_OWNER),
            not_triggered={"frozen_edit_owner_authorization": "the committed option rows say K edits no frozen files"},
        ),
        "B": rule(before_execution=[*COMMON_OWNER, "frozen_edit_owner_authorization"]),
        "W": rule(before_execution=[*COMMON_OWNER, "frozen_edit_owner_authorization"]),
        "C": rule(before_execution=[*COMMON_OWNER, "frozen_edit_owner_authorization"]),
    },
    "seed521_choice": {
        "G_adopt_gen3": rule(
            before_execution=[*COMMON_OWNER, "frozen_edit_owner_authorization", "seed521_negative_result_preservation"],
        ),
        "K_keep": rule(
            before_execution=list(COMMON_OWNER),
            not_triggered={
                "frozen_edit_owner_authorization": "the keep option applies no patch and edits no frozen path",
                "seed521_negative_result_preservation": "the D275 attestation names P_patch, G_adopt_gen3 and W_withdraw, not K_keep",
            },
        ),
        "P_patch": rule(
            before_execution=[*COMMON_OWNER, "frozen_edit_owner_authorization", "seed521_negative_result_preservation"],
        ),
        "W_withdraw": rule(
            before_execution=[*COMMON_OWNER, "seed521_negative_result_preservation"],
            not_triggered={"frozen_edit_owner_authorization": "the withdrawal itself applies no source patch"},
        ),
    },
    "guarded_close_choice": {
        "keep_guarded_close": rule(
            before_execution=list(COMMON_OWNER),
            before_evidence_reliance=["fp_rater_independence_and_identity"],
            not_triggered={"frozen_edit_owner_authorization": "keeping the wiring unchanged reverses no guard"},
        ),
        "return_to_unguarded_close": rule(
            before_execution=[*COMMON_OWNER, "frozen_edit_owner_authorization"],
            before_evidence_reliance=["fp_rater_independence_and_identity"],
        ),
    },
}


def packet_input() -> dict[str, Any]:
    return op.build()


def attestation_exactness(row: dict[str, Any]) -> dict[str, Any]:
    exact = copy.deepcopy(row)
    statement = row["statement_to_be_attested"]
    exact["exact_acceptance_envelope"] = {
        "statement_encoding": "UTF-8 exact text in this packet",
        "statement_sha256": sha_text(statement),
        "minimum_future_evidence_fields": [
            "attestation_id",
            "signer_name_or_owner-approved_role",
            "signer_relationship_to_the_item",
            "statement_sha256",
            "date_time_utc",
            "owner_decision_file_sha256_or_explicitly_not_applicable",
            "evidence_hashes_required_by_the_attestation",
        ],
        "acceptance_rules": [
            "the signer is a person in the role named by the item, never repository automation",
            "the statement hash is the hash of this exact statement text, not a paraphrase",
            "every evidence object named by evidence_to_retain is either present and hashed or explicitly absent because the triggering action did not occur",
            "private contact material, credentials and unredacted messages are not committed",
            "a supplied attestation is later external evidence; this artifact neither supplies nor validates one now",
        ],
        "machine_status_now": "absent_not_supplied_not_validated",
    }
    return exact


def slot_applies_to_option(slot_id: str, option_id: str) -> bool:
    if slot_id not in SLOT_OPTION_APPLICABILITY:
        return True
    return option_id in SLOT_OPTION_APPLICABILITY[slot_id]


def slots_by_phase(item: dict[str, Any], option_id: str) -> dict[str, list[dict[str, Any]]]:
    out = {phase: [] for phase in PHASE_ORDER}
    for slot_row in item["external_evidence_slots"]:
        if not slot_applies_to_option(slot_row["id"], option_id):
            continue
        phase = SLOT_PHASES.get(slot_row["id"])
        if phase is None:
            phase = "unclassified"
            out.setdefault(phase, [])
        exact = copy.deepcopy(slot_row)
        exact["phase"] = phase
        out[phase].append(exact)
    return out


def flattened_slot_ids(phased: dict[str, list[dict[str, Any]]]) -> list[str]:
    ids = []
    for phase in PHASE_ORDER:
        ids.extend(row["id"] for row in phased.get(phase, []))
    ids.extend(row["id"] for row in phased.get("unclassified", []))
    return ids


def attestation_obligations(item_id: str, option_id: str, item: dict[str, Any]) -> list[dict[str, Any]]:
    trig = ATTESTATION_TRIGGERS[item_id][option_id]
    rows = []
    valid = {row["id"]: row for row in item["human_attestations_required"]}
    for requirement, ids in (
        ("required_before_execution", trig["required_before_execution"]),
        ("required_before_evidence_reliance", trig["required_before_evidence_reliance"]),
    ):
        for attestation_id in ids:
            rows.append({
                "id": attestation_id,
                "requirement": requirement,
                "exact_statement_sha256": sha_text(valid[attestation_id]["statement_to_be_attested"]),
                "exact_required_before": valid[attestation_id]["required_before"],
                "status_now": valid[attestation_id]["status"],
            })
    for attestation_id, reason in trig["not_triggered_by_this_option"].items():
        rows.append({
            "id": attestation_id,
            "requirement": "not_triggered_by_this_option",
            "why_not_triggered": reason,
            "exact_statement_sha256": sha_text(valid[attestation_id]["statement_to_be_attested"]),
            "exact_required_before": valid[attestation_id]["required_before"],
            "status_now": valid[attestation_id]["status"],
        })
    return rows


def option_meaning(value: dict[str, Any]) -> str:
    return value.get("effect") or value.get("what") or value.get("name") or "exact meaning is in the inherited option object"


def decision_axis(item_id: str, option_value: dict[str, Any]) -> str:
    if item_id == "human_fp_adjudication":
        return option_value.get("field", "unclassified_false_positive_decision_axis")
    return "single_owner_choice_axis"


def combinatorial_reading(item_id: str) -> str:
    if item_id == "human_fp_adjudication":
        return (
            "the false-positive owner file has separate design and unresolved-boundary fields with a template dependency: choose at most one design value and at most one "
            "unresolved-across-the-defensible-boundary policy; this matrix does not collapse them into four mutually exclusive alternatives"
        )
    return "the listed option values are alternative values of the owner question; choosing one does not choose another item"


def fp_axis_interaction(option_id: str) -> str:
    if option_id == "single_rater":
        return (
            "the owner template says second_rater_id, adjudicator_id and "
            "unresolved_across_the_defensible_boundary stay null with single_rater; no boundary-policy value is implied"
        )
    if option_id == "two_raters":
        return (
            "the design value is separate from the unresolved-boundary policy; with two raters the template admits "
            "adjudicate or leave, and adjudicate needs adjudicator_id"
        )
    if option_id == "unresolved_across_boundary_adjudicate":
        return "this is a value of the boundary-policy field, not a rater design; the template says adjudicate needs adjudicator_id"
    if option_id == "unresolved_across_boundary_leave":
        return "this is a value of the boundary-policy field, not a rater design; the template permits leave without an adjudicator"
    return "no axis interaction applies"


def build_matrix_row(item_id: str, option_id: str, item: dict[str, Any]) -> dict[str, Any]:
    inherited = copy.deepcopy(item["exact_decision_space"][option_id])
    phased = slots_by_phase(item, option_id)
    key = (item_id, option_id)
    missing = []
    for mapping, name in (
        (EXTERNAL_EFFECT_CLASS, "external effect"),
        (FROZEN_OR_GUARDED_SURFACE_CLASS, "frozen/guarded surface"),
        (ROLLBACK_TRUTH_CLASS, "rollback truth"),
    ):
        if key not in mapping:
            missing.append(name)
    row = {
        "owner_item": item_id,
        "owner_question": item["exact_owner_question"],
        "decision_file": copy.deepcopy(item["decision_file"]),
        "axis": decision_axis(item_id, inherited),
        "combinatorial_reading": combinatorial_reading(item_id),
        "axis_interaction_exact": fp_axis_interaction(option_id) if item_id == "human_fp_adjudication" else "no separate-axis interaction in this item",
        "option": option_id,
        "option_meaning_exact": option_meaning(inherited),
        "selected": False,
        "recommended": False,
        "external_effect_class": EXTERNAL_EFFECT_CLASS.get(key, "unclassified"),
        "frozen_or_guarded_surface_class": FROZEN_OR_GUARDED_SURFACE_CLASS.get(key, "unclassified"),
        "rollback_truth_class": ROLLBACK_TRUTH_CLASS.get(key, "unclassified"),
        "inherited_option": inherited,
        "consequence_exactness": {
            "source_object_copied_verbatim": copy.deepcopy(item["consequences_if_chosen"]),
            "source_keys": sorted(item["consequences_if_chosen"]),
            "requires_or_adoption_rows_inherited": copy.deepcopy(inherited.get("requires", inherited.get("adoption", []))),
            "what_decision_file_alone_does_not_create": copy.deepcopy(inherited.get("what_the_decision_file_alone_does_not_create", [])),
            "what_a_valid_decision_can_close": inherited.get("what_a_valid_decision_can_close"),
            "reading_boundary": "these rows describe consequences of the choice/envelope; none is evidence that the choice was made",
        },
        "human_attestation_obligations": attestation_obligations(item_id, option_id, item),
        "external_evidence_slots_by_phase": phased,
        "external_evidence_slot_sequence": flattened_slot_ids(phased),
        "rollback_exactness": {
            "source_object_copied_verbatim": copy.deepcopy(item["rollback"]),
            "truth_class": ROLLBACK_TRUTH_CLASS.get(key, "unclassified"),
            "not_a_byte_for_byte_public_undo": item_id in {"huggingface_upload", "arxiv_submission", "human_fp_adjudication", "guarded_close_choice"},
        },
        "stop_conditions_inherited_count": len(item["stop_conditions"]),
        "does_not_show_inherited": copy.deepcopy(item["does_not_show"]),
    }
    if missing:
        row["unclassified_deepening_fields"] = missing
    return row


def build() -> dict[str, Any]:
    packet = packet_input()
    packet_text = op.canon(packet)
    matrix = []
    items = {}
    for item_id in packet["owner_items_in_order"]:
        item = packet["items"][item_id]
        rows = []
        for option_id in item["exact_decision_space"]:
            row = build_matrix_row(item_id, option_id, item)
            matrix.append(row)
            rows.append(row)
        items[item_id] = {
            "owner_question": item["exact_owner_question"],
            "status": item["status"],
            "not_decided": item["not_decided"],
            "decision_file": copy.deepcopy(item["decision_file"]),
            "combinatorial_reading": combinatorial_reading(item_id),
            "option_order": list(item["exact_decision_space"]),
            "matrix_rows": [row["option"] for row in rows],
            "attestation_ids": [row["id"] for row in item["human_attestations_required"]],
            "external_evidence_slot_ids": [row["id"] for row in item["external_evidence_slots"]],
            "rollback_boundary_inherited": copy.deepcopy(item["rollback"]),
        }
    attestation_register = [attestation_exactness(row) for row in packet["human_attestation_register"]]
    report = {
        "_note": "Generated by scripts/owner_external_evidence_deepening.py. Post hoc. It deepens exact attestations, rollback, consequences and the owner-readable matrix; it decides nothing and captures no external evidence.",
        "_schema": SCHEMA,
        "decision": DECISION,
        "generated_by": SCRIPT,
        "lane": LANE,
        "status": "deepened_no_owner_decision_no_external_execution",
        "input_packet": {
            "path": INPUT_REL,
            "schema": packet["_schema"],
            "generated_by": packet["generated_by"],
            "canonical_sha256": sha_text(packet_text),
            "currency_rule": "the committed operator packet must byte-equal the packet rebuilt from the current dossier before this deepening is accepted",
        },
        "deepening_rules": [
            "No matrix row is selected or recommended; `selected` and `recommended` are false on every row.",
            "The false-positive item is represented as orthogonal owner-file fields when the inherited option rows name those fields.",
            "An attestation named before evidence reliance is not treated as already required merely because an owner file exists.",
            "A slot remains unfilled external evidence; phase ordering says when evidence can exist, not that it exists.",
            "Rollback classes preserve irreversible residue and never describe disclosure, replacement or deletion as a byte-for-byte undo.",
            "Stable artifact hashes stay in the input packet; this deepening does not re-pin volatile release/closure followers.",
        ],
        "exact_human_attestations": attestation_register,
        "owner_items_in_order": list(packet["owner_items_in_order"]),
        "items": items,
        "decision_matrix": matrix,
        "external_effect_class_set": sorted({row["external_effect_class"] for row in matrix}),
        "rollback_truth_class_set": sorted({row["rollback_truth_class"] for row in matrix}),
        "verdict": {
            "seven_owner_items_present": list(items) == packet["owner_items_in_order"],
            "every_input_option_covered_once": len(matrix) == sum(len(packet["items"][i]["exact_decision_space"]) for i in packet["owner_items_in_order"]),
            "all_rows_unselected_and_unrecommended": all(row["selected"] is False and row["recommended"] is False for row in matrix),
            "all_rows_have_exact_inherited_consequences_and_rollback": all(
                row["consequence_exactness"]["source_object_copied_verbatim"] and row["rollback_exactness"]["source_object_copied_verbatim"]
                for row in matrix
            ),
            "all_slots_classified_by_phase": all(not row["external_evidence_slots_by_phase"].get("unclassified") for row in matrix),
            "all_attestation_statements_hashed": all(
                row["exact_acceptance_envelope"]["statement_sha256"] == sha_text(row["statement_to_be_attested"])
                for row in attestation_register
            ),
            "no_attestation_supplied": all(row["status"] == "required_not_supplied" for row in attestation_register),
            "no_external_evidence_captured": all(
                slot["status"] == "unfilled_no_execution"
                for row in matrix
                for rows in row["external_evidence_slots_by_phase"].values()
                for slot in rows
            ),
            "no_owner_decision_made_by_this_lane": True,
            "no_external_action_executed_by_this_lane": True,
        },
        "verification": {
            "write_command": "uv run python scripts/owner_external_evidence_deepening.py",
            "check_command": "uv run python scripts/owner_external_evidence_deepening.py --check",
            "verify_command": "uv run python scripts/owner_external_evidence_deepening.py verify",
            "suite_gate": "tests/test_owner_external_evidence_deepening.py",
        },
    }
    return report


def validate_report(report: dict[str, Any], *, committed: bool = False) -> list[str]:
    bad = []
    if report.get("_schema") != SCHEMA:
        bad.append("schema is not the external evidence deepening schema")
    if report.get("lane") != LANE:
        bad.append("lane is not the owner external evidence consequence deepening lane")
    if report.get("decision") != DECISION:
        bad.append("decision is not D281")
    packet = packet_input()
    order = packet["owner_items_in_order"]
    if report.get("owner_items_in_order") != order:
        bad.append("owner item order is not the operator packet order")
    matrix = report.get("decision_matrix", [])
    expected_pairs = {
        (item_id, option_id)
        for item_id in order
        for option_id in packet["items"][item_id]["exact_decision_space"]
    }
    actual_pairs = {(row.get("owner_item"), row.get("option")) for row in matrix}
    if actual_pairs != expected_pairs:
        bad.append(f"decision matrix coverage differs from the input packet: missing={sorted(expected_pairs - actual_pairs)} extra={sorted(actual_pairs - expected_pairs)}")
    if len(actual_pairs) != len(matrix):
        bad.append("decision matrix contains a duplicate owner-item/option row")
    for row in matrix:
        item_id = row.get("owner_item")
        option_id = row.get("option")
        if (item_id, option_id) not in expected_pairs:
            continue
        source_item = packet["items"][item_id]
        source_option = source_item["exact_decision_space"][option_id]
        label = f"{item_id}/{option_id}"
        if row.get("selected") is not False or row.get("recommended") is not False:
            bad.append(f"{label}: matrix row is selected or recommended")
        if row.get("inherited_option") != source_option:
            bad.append(f"{label}: inherited option object is not exact")
        if row.get("consequence_exactness", {}).get("source_object_copied_verbatim") != source_item["consequences_if_chosen"]:
            bad.append(f"{label}: consequence object is not copied exactly")
        if row.get("rollback_exactness", {}).get("source_object_copied_verbatim") != source_item["rollback"]:
            bad.append(f"{label}: rollback object is not copied exactly")
        if row.get("external_effect_class", "").startswith("unclassified"):
            bad.append(f"{label}: external effect class is unclassified")
        if row.get("frozen_or_guarded_surface_class", "").startswith("unclassified"):
            bad.append(f"{label}: frozen/guarded surface class is unclassified")
        if row.get("rollback_truth_class", "").startswith("unclassified"):
            bad.append(f"{label}: rollback truth class is unclassified")
        expected_slot_ids = [
            slot["id"] for slot in source_item["external_evidence_slots"]
            if slot_applies_to_option(slot["id"], option_id)
        ]
        if row.get("external_evidence_slot_sequence") != expected_slot_ids:
            bad.append(f"{label}: evidence slot sequence is not exactly the applicable input packet sequence")
        phased = row.get("external_evidence_slots_by_phase", {})
        if phased.get("unclassified"):
            bad.append(f"{label}: an evidence slot has no phase classification")
        for phase, slots in phased.items():
            if phase != "unclassified" and phase not in PHASE_ORDER:
                bad.append(f"{label}: unknown evidence phase {phase}")
            for slot in slots:
                if slot.get("status") != "unfilled_no_execution":
                    bad.append(f"{label}: evidence slot {slot.get('id')} claims to be filled")
                if slot.get("captured_evidence", {}).get("state") != "absent_not_executed":
                    bad.append(f"{label}: evidence slot {slot.get('id')} claims captured evidence")
        valid_attestations = {att["id"] for att in source_item["human_attestations_required"]}
        obligations = row.get("human_attestation_obligations", [])
        if {att["id"] for att in obligations} != valid_attestations:
            bad.append(f"{label}: attestation obligations do not cover exactly the item's attestation register")
        for att in obligations:
            source_att = next((x for x in source_item["human_attestations_required"] if x["id"] == att["id"]), None)
            if source_att is None:
                continue
            if att.get("exact_statement_sha256") != sha_text(source_att["statement_to_be_attested"]):
                bad.append(f"{label}: attestation {att['id']} statement hash is not exact")
            if att.get("status_now") != "required_not_supplied":
                bad.append(f"{label}: attestation {att['id']} is no longer unsupplied")
    # The exact trigger mappings are part of the deepening's evidentiary contract.
    def req(item_id: str, option_id: str, attestation_id: str) -> str | None:
        row = next((r for r in matrix if r.get("owner_item") == item_id and r.get("option") == option_id), None)
        if row is None:
            return None
        att = next((a for a in row.get("human_attestation_obligations", []) if a["id"] == attestation_id), None)
        return att.get("requirement") if att else None

    expectations = [
        ("revenue_field_choice", "K", "frozen_edit_owner_authorization", "not_triggered_by_this_option"),
        ("revenue_field_choice", "B", "frozen_edit_owner_authorization", "required_before_execution"),
        ("seed521_choice", "K_keep", "seed521_negative_result_preservation", "not_triggered_by_this_option"),
        ("seed521_choice", "P_patch", "seed521_negative_result_preservation", "required_before_execution"),
        ("huggingface_upload", "do_not_publish", "hf_account_and_token_scope", "not_triggered_by_this_option"),
        ("huggingface_upload", "publish_at_a_closed_release_head", "hf_account_and_token_scope", "required_before_execution"),
        ("arxiv_submission", "do_not_submit", "arxiv_preview_and_metadata_approval", "not_triggered_by_this_option"),
        ("guarded_close_choice", "return_to_unguarded_close", "frozen_edit_owner_authorization", "required_before_execution"),
        ("human_fp_adjudication", "single_rater", "fp_rater_independence_and_identity", "required_before_evidence_reliance"),
    ]
    for item_id, option_id, attestation_id, expected in expectations:
        got = req(item_id, option_id, attestation_id)
        if got != expected:
            bad.append(f"{item_id}/{option_id}: attestation {attestation_id} requirement is {got}, not {expected}")
    for item_id in order:
        expected_all = {slot["id"] for slot in packet["items"][item_id]["external_evidence_slots"]}
        covered_all = {
            slot_id
            for row in matrix
            if row.get("owner_item") == item_id
            for slot_id in row.get("external_evidence_slot_sequence", [])
        }
        if covered_all != expected_all:
            bad.append(f"{item_id}: option-filtered rows do not cover exactly the item evidence slots")
        for row in matrix:
            if row.get("owner_item") != item_id:
                continue
            for slot_id in row.get("external_evidence_slot_sequence", []):
                if not slot_applies_to_option(slot_id, row["option"]):
                    bad.append(f"{item_id}/{row['option']}: slot {slot_id} is not applicable to this option")
    fp_rows = [row for row in matrix if row.get("owner_item") == "human_fp_adjudication"]
    if {row.get("axis") for row in fp_rows} != {"design", "unresolved_across_the_defensible_boundary"}:
        bad.append("human false-positive rows do not preserve the two separate owner-file axes")
    if any("template" not in row.get("axis_interaction_exact", "") for row in fp_rows):
        bad.append("human false-positive rows do not carry the exact template axis interaction")
    for row in report.get("exact_human_attestations", []):
        envelope = row.get("exact_acceptance_envelope", {})
        if envelope.get("statement_sha256") != sha_text(row.get("statement_to_be_attested", "")):
            bad.append(f"attestation {row.get('id')} exact statement hash does not match")
        if row.get("status") != "required_not_supplied":
            bad.append(f"attestation {row.get('id')} is supplied or missing")
        if row.get("captured_evidence", {}).get("state") != "absent_not_executed":
            bad.append(f"attestation {row.get('id')} claims captured evidence")
    for rel in od.OWNER_DECISION_FILES:
        if (ROOT / rel).exists():
            bad.append(f"owner decision file exists and this deepening cannot claim the open state: {rel}")
    verdict = report.get("verdict", {})
    for key in (
        "seven_owner_items_present",
        "every_input_option_covered_once",
        "all_rows_unselected_and_unrecommended",
        "all_rows_have_exact_inherited_consequences_and_rollback",
        "all_slots_classified_by_phase",
        "all_attestation_statements_hashed",
        "no_attestation_supplied",
        "no_external_evidence_captured",
        "no_owner_decision_made_by_this_lane",
        "no_external_action_executed_by_this_lane",
    ):
        if verdict.get(key) is not True:
            bad.append(f"verdict.{key} is not true")
    if committed:
        input_info = report.get("input_packet", {})
        if input_info.get("canonical_sha256") != sha_text(op.canon(packet)):
            bad.append("input packet hash in the committed deepening is not the hash of the packet rebuilt now")
    return sorted(set(bad))


def slot_phase_text(row: dict[str, Any]) -> str:
    parts = []
    for phase in PHASE_ORDER:
        ids = [slot["id"] for slot in row["external_evidence_slots_by_phase"].get(phase, [])]
        if ids:
            parts.append(f"{phase}: " + ", ".join(f"`{x}`" for x in ids))
    return "<br>".join(parts) if parts else "none"


def obligation_text(row: dict[str, Any]) -> str:
    groups = {"required_before_execution": [], "required_before_evidence_reliance": [], "not_triggered_by_this_option": []}
    for att in row["human_attestation_obligations"]:
        groups.setdefault(att["requirement"], []).append(att["id"])
    labels = {
        "required_before_execution": "before execution",
        "required_before_evidence_reliance": "before relying on human evidence",
        "not_triggered_by_this_option": "not triggered",
    }
    return "<br>".join(
        f"{labels[key]}: " + ", ".join(f"`{x}`" for x in groups[key])
        for key in labels
        if groups.get(key)
    )


def render(report: dict[str, Any]) -> str:
    lines = [
        "# Owner external evidence consequence deepening (D281, post hoc)",
        "",
        f"Generated by `{SCRIPT}` from `{REPORT_REL}`. Do not edit by hand; `tests/test_owner_external_evidence_deepening.py` regenerates and compares it.",
        "",
        "This document deepens the D275 operator evidence packet into exact attestation envelopes, option-level triggers, phase-ordered external evidence slots, consequence/rollback classes and one owner-readable decision matrix. **It decides nothing and captures none of the external evidence.** No row below is selected or recommended.",
        "",
        "## Exact human attestations",
        "",
        "An attestation is valid only if a person later supplies it. The hash below is of the exact UTF-8 statement text in the JSON, so a paraphrase is not the attestation. The evidence fields are acceptance requirements for later intake, not evidence that exists now.",
        "",
    ]
    for row in report["exact_human_attestations"]:
        env = row["exact_acceptance_envelope"]
        lines.extend([
            f"### `{row['id']}`",
            "",
            f"- Items: {', '.join(f'`{x}`' for x in row['applies_to'])}.",
            f"- Required before: {row['required_before']}.",
            f"- Exact statement: {row['statement_to_be_attested']}",
            f"- Statement SHA-256: `{env['statement_sha256']}`.",
            f"- Evidence to retain: {'; '.join(row['evidence_to_retain'])}.",
            f"- Forbidden substitutes: {'; '.join(row['forbidden_substitutes'])}.",
            f"- Status now: `{row['status']}`; captured evidence: `{row['captured_evidence']['state']}`.",
            "",
        ])
    lines.extend([
        "## Owner-readable decision matrix",
        "",
        "The matrix is a coverage device, not a recommendation. `before reliance` attestations are owed only before returned human evidence is trusted. Evidence slots are phase-ordered intake requirements and every one remains unfilled.",
        "",
        "| item | axis | option | external effect class | frozen/guarded surface | rollback truth | attestations | evidence slots by phase |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for row in report["decision_matrix"]:
        lines.append(
            "| `{item}` | `{axis}` | `{option}` | {external} | {frozen} | {rollback} | {atts} | {slots} |".format(
                item=row["owner_item"],
                axis=row["axis"],
                option=row["option"],
                external=row["external_effect_class"],
                frozen=row["frozen_or_guarded_surface_class"],
                rollback=row["rollback_truth_class"],
                atts=obligation_text(row),
                slots=slot_phase_text(row),
            )
        )
    lines.extend([
        "",
        "## Item consequence packets",
        "",
    ])
    for item_id in report["owner_items_in_order"]:
        item = report["items"][item_id]
        rows = [row for row in report["decision_matrix"] if row["owner_item"] == item_id]
        lines.extend([
            f"### `{item_id}` — {item['owner_question']}",
            "",
            f"- Status: **{item['status']}**; not decided: **{'yes' if item['not_decided'] else 'no'}**.",
            f"- Decision record: `{item['decision_file'].get('path') or 'no dedicated owner decision file'}`.",
            f"- Matrix reading: {item['combinatorial_reading']}.",
            ("- False-positive template interaction: the owner template says `second_rater_id`, `adjudicator_id` and `unresolved_across_the_defensible_boundary` stay null with `single_rater`; `adjudicate` needs `adjudicator_id`." if item_id == "human_fp_adjudication" else "- Separate-axis interaction: none in this item."),
            "",
        ])
        for row in rows:
            consequence = row["consequence_exactness"]
            requires = consequence["requires_or_adoption_rows_inherited"]
            not_created = consequence["what_decision_file_alone_does_not_create"]
            lines.extend([
                f"#### `{row['option']}`",
                "",
                f"- Exact option meaning: {row['option_meaning_exact']}",
                f"- External effect class: `{row['external_effect_class']}`; frozen/guarded surface: `{row['frozen_or_guarded_surface_class']}`.",
                f"- Rollback truth: `{row['rollback_truth_class']}`.",
                f"- Exact inherited consequence keys: {', '.join(f'`{x}`' for x in consequence['source_keys'])}.",
            ])
            if requires:
                lines.append(f"- Requires/adoption rows inherited exactly in the JSON: {len(requires)} rows.")
            if consequence.get("what_a_valid_decision_can_close"):
                lines.append(f"- What a valid decision can close: {consequence['what_a_valid_decision_can_close']}")
            if not_created:
                lines.append(f"- What the decision file alone does not create: {'; '.join(not_created)}.")
            lines.extend([
                f"- Attestation obligations: {obligation_text(row)}",
                f"- Evidence slots: {slot_phase_text(row)}",
                f"- Stop conditions inherited: **{row['stop_conditions_inherited_count']}**; a stop means stop, not reinterpretation.",
                "",
            ])
    lines.extend([
        "## What this deepening does not show",
        "",
        "- That the owner chose, should choose or has chosen anything.",
        "- That any attestation, returned human sheet, upload receipt, remote observation, closure record or frozen-edit authorization exists. None is supplied here.",
        "- That public git tags, dataset uploads, arXiv submissions or written closures are byte-for-byte reversible.",
        "- That a decision file alone performs a patch, upload, submission, rater review, measurement or cascade rebuild.",
        "- That any registered result, scientific claim, frozen file or sealed input moved. None is touched by this lane.",
        "",
        "## Check",
        "",
        "`uv run python scripts/owner_external_evidence_deepening.py --check` runs the operator packet check, rebuilds this deepening in memory, byte-compares the committed outputs, requires exact option/consequence/rollback coverage, preserves the false-positive decision axes, validates option-level attestation triggers and evidence-slot phases, verifies that every attestation and evidence slot remains unfilled, and fails if a known owner decision file exists. `verify` is the read-only committed-record check. The suite gate is `tests/test_owner_external_evidence_deepening.py`.",
        "",
    ])
    return "\n".join(lines)


def input_currency_errors() -> list[str]:
    bad = []
    if not op.PACKET.is_file():
        return [f"{INPUT_REL} is absent"]
    rebuilt = op.canon(packet_input())
    if op.PACKET.read_text() != rebuilt:
        bad.append(f"{INPUT_REL} is stale: rebuild the owner operator evidence packet before trusting this deepening")
    for error in op.check():
        bad.append(f"input operator packet check: {error}")
    return bad


def check() -> list[str]:
    bad = input_currency_errors()
    report = build()
    bad.extend(validate_report(report, committed=True))
    if not REPORT.is_file():
        bad.append(f"{REPORT_REL} is absent: run uv run python scripts/owner_external_evidence_deepening.py")
    elif REPORT.read_text() != canon(report):
        bad.append(f"{REPORT_REL} is not what the script writes now: run uv run python scripts/owner_external_evidence_deepening.py")
    if not DOC.is_file():
        bad.append(f"{DOC_REL} is absent: run uv run python scripts/owner_external_evidence_deepening.py")
    elif DOC.read_text() != render(report):
        bad.append(f"{DOC_REL} is not what the script writes now: run uv run python scripts/owner_external_evidence_deepening.py")
    return sorted(set(bad))


def verify() -> list[str]:
    if not REPORT.is_file():
        return [f"{REPORT_REL} is absent"]
    try:
        report = json.loads(REPORT.read_text())
    except json.JSONDecodeError as exc:
        return [f"{REPORT_REL} is not JSON: {exc}"]
    return sorted(set(input_currency_errors() + validate_report(report, committed=True)))


def write() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = build()
    REPORT.write_text(canon(report))
    DOC.write_text(render(report))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="byte-check committed artifacts and run guards")
    parser.add_argument("command", nargs="?", choices=("verify",), help="verify the committed report without byte regeneration")
    args = parser.parse_args(argv)
    if args.check:
        errors = check()
    elif args.command == "verify":
        errors = verify()
    else:
        write()
        return 0
    for error in errors:
        print(f"owner-external-evidence-deepening: error: {error}", file=sys.stderr)
    if errors:
        return 1
    print("owner-external-evidence-deepening: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
