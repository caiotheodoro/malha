#!/usr/bin/env python3
"""Operator-executable external-evidence packet for the seven open owner items.

POST HOC (docs/DECISIONS.md D275). This script decides nothing. It writes no
owner decision file, fills no attestation, captures no external evidence, pushes
no tag, uploads nothing, submits nothing and runs none of the commands it
organizes. It derives one machine-readable packet and one human rendering from
the already generated owner-decision execution dossier.

    uv run python scripts/owner_operator_evidence_packet.py            # write artifacts
    uv run python scripts/owner_operator_evidence_packet.py --check    # byte check + guards
    uv run python scripts/owner_operator_evidence_packet.py verify     # committed-record check

The packet is a preparation artifact for a human operator. Its command rows are
inherited from the dossier. Stable upstream artifact rows carry current byte
hashes; closure/release followers remain references and are deliberately not
byte-pinned here. External evidence slots and human attestations are empty by
design until the owner acts outside this repository.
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
SCRIPT = "scripts/owner_operator_evidence_packet.py"
SCHEMA = "malha-owner-operator-evidence-packet/1"
LANE = "owner-decision-external-evidence-dossier"
DECISION = "D275"
OUT_DIR = ROOT / "results" / "owner_decision_execution_dossier"
PACKET = OUT_DIR / "OPERATOR_EVIDENCE_PACKET.json"
DOC = ROOT / "docs" / "OWNER_OPERATOR_EVIDENCE_PACKET.md"
PACKET_REL = "results/owner_decision_execution_dossier/OPERATOR_EVIDENCE_PACKET.json"
DOC_REL = "docs/OWNER_OPERATOR_EVIDENCE_PACKET.md"
INPUT_REL = "results/owner_decision_execution_dossier/DOSSIER.json"


def _load_dossier_module():
    name = "owner_decision_execution_dossier"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


od = _load_dossier_module()


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def attestation(
    attestation_id: str,
    items: list[str],
    required_before: str,
    statement: str,
    evidence_to_retain: list[str],
    forbidden_substitutes: list[str],
) -> dict[str, Any]:
    return {
        "id": attestation_id,
        "applies_to": items,
        "required_before": required_before,
        "status": "required_not_supplied",
        "who_must_attest": "the owner or the named human role; never this repository's automation",
        "statement_to_be_attested": statement,
        "evidence_to_retain": evidence_to_retain,
        "forbidden_substitutes": forbidden_substitutes,
        "captured_evidence": {"state": "absent_not_executed"},
    }


HUMAN_ATTESTATIONS = [
    attestation(
        "owner_choice_authorship",
        ["prereg_v3_push", "human_fp_adjudication", "revenue_field_choice", "seed521_choice", "guarded_close_choice"],
        "execution",
        "The owner personally chose the recorded option, wrote or approved every answer in the owner decision file, and can name the dated entry or commit that carries the file.",
        ["SHA-256 of the owner decision file", "commit hash of the commit that records it", "dated DECISIONS entry heading when the schema or frozen gate requires one"],
        ["a template copied without a human answer", "an agent-written owner decision", "a hash quoted before the file was final"],
    ),
    attestation(
        "frozen_edit_owner_authorization",
        ["revenue_field_choice", "seed521_choice", "guarded_close_choice"],
        "any edit under a frozen path or any reversal of the guarded-close wiring",
        "The owner authored a dated entry that names the exact frozen files or wiring the chosen option may change, before the edit is made.",
        ["dated DECISIONS entry heading", "commit hash of the authorization", "list of frozen paths it authorizes"],
        ["a lane inference that an edit is obviously needed", "an undated approval in chat", "an edit made before the entry exists"],
    ),
    attestation(
        "hf_account_and_token_scope",
        ["huggingface_upload"],
        "the first upload step",
        "The token holder controls the account, the token can write only the target dataset repository, and the token value itself is never written to an artifact.",
        ["redacted evidence of token scope", "target dataset repository name", "post-action audit commit hash"],
        ["the token value", "a broad-write token treated as scoped", "a screenshot or log carrying a live credential"],
    ),
    attestation(
        "hf_public_irreversibility_acknowledgment",
        ["huggingface_upload"],
        "the first upload step",
        "The owner understands that public dataset replication, caches, mirrors and downstream downloads are not byte-reversible even if a later owner action deletes or replaces a remote object.",
        ["owner acknowledgment in the publication record", "post-publication remote observation hash"],
        ["calling deletion a rollback", "treating absence from one later listing as proof no copy exists"],
    ),
    attestation(
        "arxiv_preview_and_metadata_approval",
        ["arxiv_submission"],
        "final submission approval",
        "The owner inspected the arXiv preview, category, license, title, abstract, author list and comments, and personally approved the final submission.",
        ["submission identifier when one exists", "redacted confirmation artifact hash", "commit hash of the package used", "SHA-256 of the package manifest at the submission head"],
        ["an unchecked preview", "submission because local checks passed without owner approval", "unredacted account email or password-reset material"],
    ),
    attestation(
        "arxiv_public_irreversibility_acknowledgment",
        ["arxiv_submission"],
        "final submission approval",
        "The owner understands that an arXiv submission is a public scholarly record and that later withdrawal or replacement is not deletion of the original public fact.",
        ["owner acknowledgment in the submission record", "public landing-page observation hash when available"],
        ["calling withdrawal or replacement a byte rollback", "using a local package rebuild as evidence that the public submission did not happen"],
    ),
    attestation(
        "fp_rater_independence_and_identity",
        ["human_fp_adjudication", "guarded_close_choice"],
        "importing any returned sheet",
        "Each rater or adjudicator is the person named in the owner decision, received only the intended blinded sheet, filled it without judge output or copied machine answers, and returned or withdrew it under the protocol.",
        ["SHA-256 of each returned CSV", "validator receipt hash", "rater/adjudicator attestation hash", "withdrawal record hash when applicable"],
        ["a CSV whose provenance is unknown", "an answer copied from model or judge output", "automation filling a null because it appears obvious"],
    ),
    attestation(
        "seed521_negative_result_preservation",
        ["seed521_choice"],
        "choosing P_patch, G_adopt_gen3 or W_withdraw",
        "The owner acknowledges that the negative seed-521 result remains evidence of record; a correction, adoption or withdrawal explains or supersedes it openly rather than replacing it silently.",
        ["SHA-256 of the artifact of record before the choice", "hash of the new protocol or adoption evidence when the option requires one", "dated owner entry"],
        ["rewriting the artifact of record", "describing a draft-generator measurement as an agent measurement", "deleting the negative result because it is inconvenient"],
    ),
    attestation(
        "rollback_boundary_acknowledgment",
        ["prereg_v3_push", "huggingface_upload", "arxiv_submission", "human_fp_adjudication", "revenue_field_choice", "seed521_choice", "guarded_close_choice"],
        "execution",
        "The owner read the item's rollback boundary and accepts the asymmetric cost: pre-execution refusal may be cheap, while public or closed records are corrected by disclosure, replacement or a new commit rather than erased.",
        ["owner acknowledgment in the execution record", "hash of the packet revision read"],
        ["silent history editing", "calling an audit or disclosure a byte-for-byte undo"],
    ),
]


def slot(
    slot_id: str,
    item: str,
    timing: str,
    minimum_contents: list[str],
    hash_rule: str,
    redaction_rule: str = "no credential, account secret, private address or unredacted personal message may be committed",
    conditional_on: str = "the corresponding owner option being executed",
) -> dict[str, Any]:
    return {
        "id": slot_id,
        "owner_item": item,
        "timing": timing,
        "status": "unfilled_no_execution",
        "conditional_on": conditional_on,
        "minimum_contents": minimum_contents,
        "hash_rule": hash_rule,
        "redaction_rule": redaction_rule,
        "captured_evidence": {"state": "absent_not_executed"},
    }


EXTERNAL_EVIDENCE_SLOTS = [
    slot(
        "prereg_remote_before",
        "prereg_v3_push",
        "immediately before the push or decline decision is executed",
        ["raw ls-remote output for the exact tag refs", "UTC capture time", "operator identity"],
        "store or reference the SHA-256 of the raw output; do not type the refs into prose",
        conditional_on="push_with_waiver or decline_push being executed",
    ),
    slot(
        "prereg_decision_file_hash",
        "prereg_v3_push",
        "after the owner decision file is final and before execution",
        ["SHA-256 of the decision file", "chosen option", "commit hash that records it"],
        "hash the exact committed file bytes",
    ),
    slot(
        "prereg_push_output",
        "prereg_v3_push",
        "during the push",
        ["porcelain push output", "exit status", "the exact remote and ref used", "no unrelated ref"],
        "hash the captured output; retain the object and ref names as evidence fields",
        conditional_on="push_with_waiver",
    ),
    slot(
        "prereg_remote_after",
        "prereg_v3_push",
        "after the postflight",
        ["raw ls-remote output for the exact tag refs", "comparison with the recorded object", "postflight receipt hash"],
        "hash the raw output and compare object identity programmatically",
        conditional_on="push_with_waiver",
    ),
    slot(
        "prereg_rollback_output",
        "prereg_v3_push",
        "only if execution stops in a rollback state",
        ["rollback state name", "command output or refusal", "remaining remote state"],
        "hash the captured rollback evidence and name what it does not undo",
        conditional_on="a rollback state occurring",
    ),
    slot(
        "hf_remote_compare_before",
        "huggingface_upload",
        "at the release head before publication",
        ["hf-remote-compare output", "release-order status", "upload-gate status", "credential presence boolean without credential material"],
        "hash the raw command outputs or receipts generated at that head",
    ),
    slot(
        "hf_dry_run_plan_at_head",
        "huggingface_upload",
        "after the final dry run and before upload",
        ["planned step count from the current plan", "dry-run change summary", "current-plan artifact path", "evidence the plan is at the execution head"],
        "hash the current plan artifact; do not copy volatile command bytes into the packet",
    ),
    slot(
        "hf_publish_audit",
        "huggingface_upload",
        "during and immediately after publication",
        ["per-step outcome", "dataset revision or commit observed after each remote-changing step", "operator identity", "redacted credential-scope attestation"],
        "hash the publish audit artifact; the artifact must not contain a token",
        conditional_on="publish_at_a_closed_release_head",
    ),
    slot(
        "hf_postpublish_roundtrip",
        "huggingface_upload",
        "after publication",
        ["downloaded copy checksum comparison", "remote listing/API observation", "tag observations", "post-publication record commit hash"],
        "hash the round-trip receipt and remote observations",
        conditional_on="publish_at_a_closed_release_head",
    ),
    slot(
        "arxiv_package_at_submission_head",
        "arxiv_submission",
        "immediately before submission",
        ["paper/arxiv/MANIFEST.json hash at the submission head", "paper-preflight receipt hash", "evidence both checks passed at that head"],
        "hash the committed or regenerated artifacts at the exact head",
    ),
    slot(
        "arxiv_owner_preview_approval",
        "arxiv_submission",
        "before final approval",
        ["owner approval attestation", "category/license/metadata fields approved", "preview inspection date"],
        "hash the redacted approval evidence",
    ),
    slot(
        "arxiv_submission_confirmation",
        "arxiv_submission",
        "after submission",
        ["submission identifier", "submitted version metadata", "redacted confirmation hash", "public landing-page observation when available"],
        "hash redacted evidence; never commit account credentials or unredacted email",
        conditional_on="submit_after_repair_and_recheck",
    ),
    slot(
        "fp_owner_decision_file_hash",
        "human_fp_adjudication",
        "before any packet is handed over",
        ["SHA-256 of OWNER_DECISION.json", "design choice", "unresolved-boundary policy", "person names or roles exactly as the schema permits"],
        "hash the exact file bytes after every null is replaced by a person",
    ),
    slot(
        "fp_issued_sheet_manifest",
        "human_fp_adjudication",
        "when sheets are issued",
        ["sheet identifiers", "issued-file hashes", "recipient role", "issue date", "blinding boundary confirmation"],
        "hash the issued-file manifest",
    ),
    slot(
        "fp_returned_csv_and_validation",
        "human_fp_adjudication",
        "when a sheet returns",
        ["returned CSV SHA-256", "validator output hash", "disposition: import, correction or withdrawal", "no copied answers in the packet"],
        "hash the CSV and validator receipt; quote no rater answer in the packet",
    ),
    slot(
        "fp_rater_attestation",
        "human_fp_adjudication",
        "before relying on a returned verdict",
        ["rater/adjudicator independence attestation", "identity or role permitted by the owner file", "date", "statement that judge output was not used"],
        "hash the attestation, redacting private contact information",
    ),
    slot(
        "revenue_owner_decision_and_entry",
        "revenue_field_choice",
        "before applying any patch",
        ["SHA-256 of the owner decision file", "chosen option", "dated frozen-edit authorization entry", "commit hash"],
        "hash the owner file and use git/object evidence for the entry",
    ),
    slot(
        "revenue_patch_and_cascade_receipts",
        "revenue_field_choice",
        "after adoption or after confirming no-adoption",
        ["patch application commit hash", "frozen-gate outcome", "execution report hash", "cascade report hash", "no-adoption package state if retained"],
        "hash the generated receipts at the post-action head",
    ),
    slot(
        "seed521_owner_decision_and_entry",
        "seed521_choice",
        "before running the chosen option",
        ["SHA-256 of the owner decision file", "chosen option", "dated owner authorization when frozen or guarded files change", "commit hash"],
        "hash the exact owner file bytes",
    ),
    slot(
        "seed521_readiness_at_execution_head",
        "seed521_choice",
        "immediately before execution",
        ["readiness verdict", "precondition rows", "negative-result preservation rows", "current head"],
        "hash the readiness report generated at the execution head",
    ),
    slot(
        "seed521_execution_or_refusal_receipt",
        "seed521_choice",
        "after the chosen option or refusal",
        ["option transcript hash", "artifact-of-record hash before and after where applicable", "new protocol hash when required", "rollback transcript hash if used"],
        "hash every generated transcript without rewriting the negative result",
    ),
    slot(
        "guarded_close_policy_file_hash",
        "guarded_close_choice",
        "before a real close",
        ["SHA-256 of the FP owner decision file supplying policy", "unresolved-across-boundary policy", "rater design"],
        "hash the exact owner decision file bytes",
    ),
    slot(
        "guarded_close_dry_run_and_audit",
        "guarded_close_choice",
        "before a real close",
        ["dry-run output hash", "fp-close-audit output hash before close", "refusal rows if any"],
        "hash captured outputs; a refusal is evidence to stop, not to bypass",
    ),
    slot(
        "guarded_close_closure_record",
        "guarded_close_choice",
        "after a real close or refusal",
        ["closure record hash or refusal hash", "post-close audit hash", "evidence G05 was not bypassed"],
        "hash the closure or refusal evidence; do not rewrite a written closure",
    ),
]


def hash_manifest(item: dict[str, Any]) -> dict[str, Any]:
    stable = []
    volatile = []
    absent = []
    unclassified = []
    self_generated = []
    for row in item["exact_artifacts"]:
        pinning = row.get("pinning")
        if row.get("self_generated"):
            self_generated.append(copy.deepcopy(row))
        elif pinning == "byte_pinned_stable_input_or_upstream_artifact":
            stable.append(copy.deepcopy(row))
        elif row.get("expected", "").startswith("absent"):
            absent.append(copy.deepcopy(row))
        elif pinning == "unclassified_not_byte_pinned":
            unclassified.append(copy.deepcopy(row))
        else:
            volatile.append(copy.deepcopy(row))
    return {
        "stable_byte_pinned": stable,
        "volatile_not_byte_pinned": volatile,
        "required_absent_until_owner_decides": absent,
        "unclassified_not_byte_pinned": unclassified,
        "self_generated_not_byte_pinned": self_generated,
        "hash_interpretation": {
            "stable_byte_pinned": "current SHA-256 and byte count of a stable upstream input or package artifact",
            "volatile_not_byte_pinned": "semantic reference only; refresh the artifact at the execution head and run its own check",
            "required_absent_until_owner_decides": "absence is part of the open state; creation by a person is evidence, not an error",
            "self_generated_not_byte_pinned": "generated evidence whose own byte-check is the pin; it is not hashed inside the evidence it describes",
        },
    }


def attestations_for(item_id: str) -> list[dict[str, Any]]:
    return [copy.deepcopy(row) for row in HUMAN_ATTESTATIONS if item_id in row["applies_to"]]


def slots_for(item_id: str) -> list[dict[str, Any]]:
    return [copy.deepcopy(row) for row in EXTERNAL_EVIDENCE_SLOTS if row["owner_item"] == item_id]


def command_interpretation(rows: list[Any]) -> str:
    if rows and all(isinstance(row, dict) for row in rows):
        if any(row.get("kind") == "closure_phase_command_reference" for row in rows):
            return "dictionary rows; closure-phase entries are references to current generated artifacts, not copied commands"
        return "dictionary rows; stable shell commands are exact inherited rows, owner external actions remain human actions"
    if rows and all(isinstance(row, str) for row in rows):
        return "string keys into the item's consequence interfaces/transcripts; resolve those keys in the JSON rather than treating the strings as shell commands"
    return "mixed or empty execution envelope; inspect the inherited JSON rows and stop if a row is ambiguous"


def build() -> dict[str, Any]:
    dossier = od.build()
    dossier_text = od.canon(dossier)
    items: dict[str, Any] = {}
    for item_id in od.ITEM_ORDER:
        row = dossier["owner_items"][item_id]
        items[item_id] = {
            "exact_owner_question": row["owner_item"],
            "status": row["status"],
            "not_decided": row["not_decided"],
            "current_state": copy.deepcopy(row["current_state"]),
            "decision_file": copy.deepcopy(row["decision_file"]),
            "exact_decision_space": copy.deepcopy(row["decision_space"]),
            "consequences_if_chosen": copy.deepcopy(row["consequences"]),
            "evidence_hash_manifest": hash_manifest(row),
            "execution_envelope": {
                "pre_execution_commands": copy.deepcopy(row["pre_execution_commands"]),
                "execution_commands": copy.deepcopy(row["execution_commands"]),
                "verification_commands": copy.deepcopy(row["verification_commands"]),
                "row_interpretation": {
                    "pre_execution_commands": command_interpretation(row["pre_execution_commands"]),
                    "execution_commands": command_interpretation(row["execution_commands"]),
                    "verification_commands": command_interpretation(row["verification_commands"]),
                },
                "command_boundary": "the packet organizes rows but runs none; closure-phase command references must be resolved in the referenced artifact at the execution head",
            },
            "rollback": copy.deepcopy(row["rollback"]),
            "stop_conditions": copy.deepcopy(row["stop_conditions"]),
            "does_not_show": copy.deepcopy(row["does_not_show"]),
            "human_attestations_required": attestations_for(item_id),
            "external_evidence_slots": slots_for(item_id),
        }
    packet = {
        "_note": "Generated by scripts/owner_operator_evidence_packet.py. Post hoc. It organizes decisions, consequences, hashes, rollback and attestations; it decides nothing and captures no external evidence.",
        "_schema": SCHEMA,
        "decision": DECISION,
        "generated_by": SCRIPT,
        "lane": LANE,
        "status": "operator_packet_prepared_no_owner_decision_no_external_execution",
        "input_dossier": {
            "path": INPUT_REL,
            "schema": dossier["_schema"],
            "generated_by": dossier["generated_by"],
            "canonical_sha256": sha_text(dossier_text),
            "currency_rule": "the committed dossier must byte-equal the dossier rebuilt from current inputs before this packet is accepted",
        },
        "operator_rules": [
            "Do not execute from a stale checkout: rebuild and check the owner dossier and this packet at the execution head.",
            "Choose exactly one item at a time and exactly one option in that item's decision space; do not combine owner choices by implication.",
            "A program in this repository must not write an owner decision, answer a human sheet, supply an account action or invent an attestation.",
            "Stable byte-pinned rows are evidence of the input bytes at packet build time; volatile rows are refresh requirements, not byte evidence.",
            "If any stop condition occurs, use the item's rollback matrix and record the state honestly; do not edit history or call disclosure a byte rollback.",
            "Every external evidence slot remains unfilled here; filling one is a later owner action and must be hashed/redacted as the slot says.",
        ],
        "operator_sequence": [
            {
                "step": "refresh_and_verify",
                "actor": "operator",
                "action": "run make owner-decision-dossier-check at the intended execution head and stop unless it exits zero",
                "writes_to_remote": False,
            },
            {
                "step": "confirm_open_state",
                "actor": "operator",
                "action": "confirm the packet still reports every item not decided and every required decision file absent unless the owner has since written one deliberately",
                "writes_to_remote": False,
            },
            {
                "step": "owner_choice_and_attestation",
                "actor": "owner or named human role",
                "action": "choose one option, write the human decision/attestation evidence named by the item, and record required hashes",
                "writes_to_remote": False,
            },
            {
                "step": "execute_item_envelope",
                "actor": "operator or owner exactly as each row says",
                "action": "run only the item's inherited pre-execution, execution and verification rows in order; resolve closure references in current artifacts",
                "writes_to_remote": "only if the inherited row says so",
            },
            {
                "step": "capture_external_evidence",
                "actor": "operator",
                "action": "fill the item's evidence slots with hashed, redacted observations; never capture a credential or private message",
                "writes_to_remote": False,
            },
            {
                "step": "close_or_roll_forward_honestly",
                "actor": "owner",
                "action": "record the outcome, rollback state or refusal in a dated entry; public/closed effects are corrected openly, not erased",
                "writes_to_remote": False,
            },
        ],
        "human_attestation_register": copy.deepcopy(HUMAN_ATTESTATIONS),
        "external_evidence_slots": copy.deepcopy(EXTERNAL_EVIDENCE_SLOTS),
        "owner_items_in_order": list(od.ITEM_ORDER),
        "items": items,
        "verdict": {
            "seven_owner_items_present": list(items) == od.ITEM_ORDER,
            "all_items_not_decided": all(items[item_id]["not_decided"] is True for item_id in od.ITEM_ORDER),
            "all_items_have_exact_decision_consequences_hashes_rollback": all(
                items[item_id]["exact_decision_space"]
                and items[item_id]["consequences_if_chosen"]
                and items[item_id]["evidence_hash_manifest"]["stable_byte_pinned"]
                and items[item_id]["rollback"]
                for item_id in od.ITEM_ORDER
            ),
            "every_item_has_attestation_coverage": all(items[item_id]["human_attestations_required"] for item_id in od.ITEM_ORDER),
            "every_item_has_external_evidence_slot_coverage": all(items[item_id]["external_evidence_slots"] for item_id in od.ITEM_ORDER),
            "no_attestation_supplied": all(row["status"] == "required_not_supplied" for row in HUMAN_ATTESTATIONS),
            "no_external_evidence_captured": all(row["status"] == "unfilled_no_execution" for row in EXTERNAL_EVIDENCE_SLOTS),
            "no_owner_decision_made_by_this_lane": True,
            "no_external_action_executed_by_this_lane": True,
        },
        "verification": {
            "write_command": "uv run python scripts/owner_operator_evidence_packet.py",
            "check_command": "uv run python scripts/owner_operator_evidence_packet.py --check",
            "verify_command": "uv run python scripts/owner_operator_evidence_packet.py verify",
            "make_check_command": "make owner-decision-dossier-check",
        },
    }
    return packet


def _semantic_scalar_values(value: Any, strings: set[str], numbers: set[int | float]) -> None:
    if isinstance(value, dict):
        for child in value.values():
            _semantic_scalar_values(child, strings, numbers)
    elif isinstance(value, list):
        for child in value:
            _semantic_scalar_values(child, strings, numbers)
    elif isinstance(value, str):
        strings.add(value)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        numbers.add(value)


def volatile_transcription_leaks(packet: dict[str, Any]) -> list[str]:
    """Refuse hidden closure/regeneration provenance copied into packet semantics.

    Stable evidence rows intentionally carry hashes. Those rows are removed
    before scanning; the rest of the packet must not become a side channel for
    volatile closure-phase hashes, source commits, byte counts or commands.
    """
    semantic = copy.deepcopy(packet)
    for item in semantic.get("items", {}).values():
        if isinstance(item, dict):
            item.pop("evidence_hash_manifest", None)
    strings: set[str] = set()
    numbers: set[int | float] = set()
    _semantic_scalar_values(semantic, strings, numbers)
    leaks = []
    for rel, values in od.volatile_transcription_values().items():
        kinds = set()
        for kind, value in values:
            if kind == "command" and value in strings:
                kinds.add("command")
            elif kind == "string" and (value in strings or (len(value) >= 32 and any(value in s for s in strings))):
                kinds.add("hash/commit/observation")
            elif kind == "number" and value in numbers:
                kinds.add("byte/count provenance")
        if kinds:
            leaks.append(f"volatile transcription from {rel} appears in packet semantic fields: {sorted(kinds)}")
    return leaks


def validate_packet(packet: dict[str, Any], *, committed: bool = False) -> list[str]:
    bad = []
    if packet.get("_schema") != SCHEMA:
        bad.append("schema is not the operator evidence packet schema")
    if packet.get("lane") != LANE:
        bad.append("lane is not the external evidence dossier lane")
    if packet.get("decision") != DECISION:
        bad.append("decision is not D275")
    order = od.ITEM_ORDER
    if packet.get("owner_items_in_order") != order:
        bad.append("owner item order is not the dossier order")
    items = packet.get("items", {})
    if sorted(items) != sorted(order):
        bad.append("items do not hold exactly the seven owner items")
    for item_id in order:
        item = items.get(item_id)
        if not isinstance(item, dict):
            continue
        for key in (
            "exact_owner_question",
            "status",
            "not_decided",
            "current_state",
            "decision_file",
            "exact_decision_space",
            "consequences_if_chosen",
            "evidence_hash_manifest",
            "execution_envelope",
            "rollback",
            "stop_conditions",
            "does_not_show",
            "human_attestations_required",
            "external_evidence_slots",
        ):
            if key not in item:
                bad.append(f"{item_id}: missing {key}")
        if item.get("not_decided") is not True:
            bad.append(f"{item_id}: no longer marked not_decided")
        if not item.get("exact_decision_space"):
            bad.append(f"{item_id}: decision space is empty")
        if not item.get("rollback"):
            bad.append(f"{item_id}: rollback evidence is empty")
        if not item.get("human_attestations_required"):
            bad.append(f"{item_id}: no human attestation coverage")
        if not item.get("external_evidence_slots"):
            bad.append(f"{item_id}: no external evidence slot coverage")
        manifest = item.get("evidence_hash_manifest", {})
        stable = manifest.get("stable_byte_pinned", [])
        if not stable:
            bad.append(f"{item_id}: no stable byte-pinned evidence rows")
        for row in stable:
            rel = row.get("path", "")
            path = ROOT / rel
            if not path.is_file():
                bad.append(f"{item_id}: stable evidence {rel} is absent")
                continue
            digest = od.sha_path(path)
            if row.get("sha256") != digest:
                bad.append(f"{item_id}: stable evidence {rel} hash does not match the current tree")
        for row in manifest.get("volatile_not_byte_pinned", []):
            if row.get("pinning") != "not_byte_pinned":
                bad.append(f"{item_id}: volatile evidence {row.get('path')} is not marked as a volatile refresh row")
            if "sha256" in row or "bytes" in row:
                bad.append(f"{item_id}: volatile evidence {row.get('path')} carries a byte pin")
        for row in manifest.get("self_generated_not_byte_pinned", []):
            if "sha256" in row or "bytes" in row:
                bad.append(f"{item_id}: self-generated evidence {row.get('path')} carries a byte pin")
        for row in manifest.get("unclassified_not_byte_pinned", []):
            bad.append(f"{item_id}: unclassified evidence row {row.get('path')} reached the packet")
    for rel in od.OWNER_DECISION_FILES:
        if (ROOT / rel).exists():
            bad.append(f"owner decision file exists and this packet cannot claim the open state: {rel}")
    attestations = packet.get("human_attestation_register", [])
    slots = packet.get("external_evidence_slots", [])
    if not attestations:
        bad.append("human attestation register is empty")
    if not slots:
        bad.append("external evidence slot register is empty")
    covered_items = {item for row in attestations for item in row.get("applies_to", [])}
    if set(order) - covered_items:
        bad.append(f"attestation register misses items: {sorted(set(order) - covered_items)}")
    slot_items = {row.get("owner_item") for row in slots}
    if set(order) - slot_items:
        bad.append(f"external evidence slots miss items: {sorted(set(order) - slot_items)}")
    if len({row.get("id") for row in attestations}) != len(attestations):
        bad.append("duplicate attestation id")
    if len({row.get("id") for row in slots}) != len(slots):
        bad.append("duplicate evidence slot id")
    for row in attestations:
        if row.get("status") != "required_not_supplied":
            bad.append(f"attestation {row.get('id')} is no longer unsupplied")
        if row.get("captured_evidence", {}).get("state") != "absent_not_executed":
            bad.append(f"attestation {row.get('id')} claims captured evidence")
    for row in slots:
        if row.get("status") != "unfilled_no_execution":
            bad.append(f"evidence slot {row.get('id')} is no longer unfilled")
        if row.get("captured_evidence", {}).get("state") != "absent_not_executed":
            bad.append(f"evidence slot {row.get('id')} claims captured evidence")
    bad.extend(volatile_transcription_leaks(packet))
    verdict = packet.get("verdict", {})
    for key in (
        "seven_owner_items_present",
        "all_items_not_decided",
        "all_items_have_exact_decision_consequences_hashes_rollback",
        "every_item_has_attestation_coverage",
        "every_item_has_external_evidence_slot_coverage",
        "no_attestation_supplied",
        "no_external_evidence_captured",
        "no_owner_decision_made_by_this_lane",
        "no_external_action_executed_by_this_lane",
    ):
        if verdict.get(key) is not True:
            bad.append(f"verdict.{key} is not true")
    if committed:
        dossier_now = od.build()
        input_info = packet.get("input_dossier", {})
        if input_info.get("canonical_sha256") != sha_text(od.canon(dossier_now)):
            bad.append("input dossier hash in the committed packet is not the hash of the dossier rebuilt now")
    return bad


def rollback_summary(item: dict[str, Any]) -> str:
    rollback = item["rollback"]
    if isinstance(rollback.get("honest_boundary"), str):
        return rollback["honest_boundary"]
    if rollback.get("exact_remote_delete_command"):
        return "the JSON carries one exact remote-delete rollback command and an explicit list of effects it does not undo"
    if rollback.get("states"):
        return "the JSON carries a state-by-state rollback matrix; use the state reached, not a generic undo story"
    if rollback.get("rollback_transcripts_by_option"):
        return "the JSON carries rollback transcripts by option; the battery/work-tree asymmetry remains explicit"
    return "the exact rollback structure is in the JSON for this item"


def option_summary(space: dict[str, Any]) -> list[str]:
    lines = []
    for key, value in space.items():
        if isinstance(value, dict):
            text = value.get("effect") or value.get("what") or value.get("name") or "see the JSON for the exact option structure"
        else:
            text = "see the JSON for the exact option structure"
        lines.append(f"  - `{key}` — {text}")
    return lines


def render(packet: dict[str, Any]) -> str:
    lines = [
        "# Owner operator evidence packet (D275, post hoc)",
        "",
        f"Generated by `{SCRIPT}` from `{PACKET_REL}`. Do not edit by hand; `make owner-decision-dossier-check` regenerates and compares it.",
        "",
        "This packet turns the consolidated owner dossier into an operator-executable evidence checklist. **It makes none of the decisions and captures none of the external evidence.** No tag is pushed, nothing is uploaded or submitted, no human sheet is answered, no patch is adopted, no closure wiring is changed, and no attestation is supplied.",
        "",
        "## Operator sequence",
        "",
    ]
    for index, row in enumerate(packet["operator_sequence"], 1):
        lines.append(f"{index}. **{row['step']}** ({row['actor']}): {row['action']}.")
    lines.extend([
        "",
        "Stable rows carry build-time hashes in the JSON. Closure/release followers remain refresh references and are not byte-pinned. Commands are inherited in the JSON rows rather than transcribed into this prose; owner-only external actions have no shell substitute.",
        "",
        "## Human attestations required",
        "",
        "| attestation | items | required before | status |",
        "|---|---|---|---|",
    ])
    for row in packet["human_attestation_register"]:
        lines.append(f"| `{row['id']}` | {', '.join(f'`{x}`' for x in row['applies_to'])} | {row['required_before']} | `{row['status']}` |")
    lines.extend([
        "",
        "The exact statement, evidence to retain and forbidden substitutes for each attestation are in the JSON. An attestation is valid only when a person supplies it later; this packet neither writes nor recommends its content.",
        "",
        "## External evidence slots",
        "",
        "| slot | item | timing | status |",
        "|---|---|---|---|",
    ])
    for row in packet["external_evidence_slots"]:
        lines.append(f"| `{row['id']}` | `{row['owner_item']}` | {row['timing']} | `{row['status']}` |")
    lines.extend([
        "",
        "Every slot carries a hash rule and redaction rule in the JSON. Empty slots are evidence that nothing was executed here, not missing work to be filled by invention.",
        "",
        "## Item packets",
        "",
    ])
    for item_id in packet["owner_items_in_order"]:
        item = packet["items"][item_id]
        manifest = item["evidence_hash_manifest"]
        df = item["decision_file"]
        df_path = df.get("path") or "no dedicated owner decision file"
        lines.extend([
            f"### `{item_id}` — {item['exact_owner_question']}",
            "",
            f"- Status: **{item['status']}**; not decided: **{'yes' if item['not_decided'] else 'no'}**.",
            f"- Decision record: `{df_path}`; written by: {df.get('written_by', 'the owner only')}.",
            f"- Exact decision options ({len(item['exact_decision_space'])}):",
        ])
        lines.extend(option_summary(item["exact_decision_space"]))
        lines.extend([
            f"- Evidence hashes: **{len(manifest['stable_byte_pinned'])}** stable byte-pinned rows, **{len(manifest['volatile_not_byte_pinned'])}** volatile refresh rows, **{len(manifest['required_absent_until_owner_decides'])}** required-absent rows and **{len(manifest['self_generated_not_byte_pinned'])}** self-generated rows; exact paths, SHA-256 values and byte counts are in the JSON.",
            f"- Human attestations: {', '.join(f'`{row['id']}`' for row in item['human_attestations_required'])}.",
            f"- External evidence slots: {', '.join(f'`{row['id']}`' for row in item['external_evidence_slots'])}.",
            f"- Rollback boundary: {rollback_summary(item)}",
            f"- Stop conditions: **{len(item['stop_conditions'])}** rows are inherited exactly in the JSON; the first stop means stop, not reinterpret.",
            "",
        ])
    lines.extend([
        "## What this packet does not show",
        "",
        "- That the owner has chosen anything, or should.",
        "- That an external observation made for an earlier head is current now.",
        "- That upload, tag publication or arXiv submission can be undone byte-for-byte.",
        "- That any human false-positive verdict, owner attestation, external evidence capture or frozen-file authorization exists. None is supplied here.",
        "- That any scientific result, registered contrast or sealed input moved. None is touched by this lane.",
        "",
        "## Check",
        "",
        "`make owner-decision-dossier-check` first byte-checks the consolidated dossier and then this packet. The packet check rebuilds both artifacts in memory, verifies stable input hashes against the current tree, refuses byte pins on volatile followers, scans for volatile command/hash/provenance transcription, requires attestation and evidence-slot coverage for every item, verifies all attestations/slots remain unfilled, and fails if any known owner decision file exists. `uv run python scripts/owner_operator_evidence_packet.py verify` is the read-only committed-record check.",
        "",
    ])
    return "\n".join(lines)


def input_currency_errors() -> list[str]:
    rebuilt = od.canon(od.build())
    if not od.REPORT.is_file():
        return [f"{INPUT_REL} is absent"]
    if od.REPORT.read_text() != rebuilt:
        return [f"{INPUT_REL} is stale: run make owner-decision-dossier before trusting the operator packet"]
    return []


def check() -> list[str]:
    bad = input_currency_errors()
    packet = build()
    bad.extend(validate_packet(packet, committed=True))
    if not PACKET.is_file():
        bad.append(f"{PACKET_REL} is absent: run make owner-decision-dossier")
    elif PACKET.read_text() != canon(packet):
        bad.append(f"{PACKET_REL} is not what the script writes now: run make owner-decision-dossier")
    if not DOC.is_file():
        bad.append(f"{DOC_REL} is absent: run make owner-decision-dossier")
    elif DOC.read_text() != render(packet):
        bad.append(f"{DOC_REL} is not what the script writes now: run make owner-decision-dossier")
    return sorted(set(bad))


def verify() -> list[str]:
    if not PACKET.is_file():
        return [f"{PACKET_REL} is absent"]
    try:
        packet = json.loads(PACKET.read_text())
    except json.JSONDecodeError as exc:
        return [f"{PACKET_REL} is not JSON: {exc}"]
    return sorted(set(validate_packet(packet, committed=True)))


def write() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    packet = build()
    PACKET.write_text(canon(packet))
    DOC.write_text(render(packet))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="byte-check committed artifacts and run guards")
    parser.add_argument("command", nargs="?", choices=("verify",), help="verify the committed packet without byte regeneration")
    args = parser.parse_args(argv)
    if args.check:
        errors = check()
    elif args.command == "verify":
        errors = verify()
    else:
        write()
        return 0
    if errors:
        for error in errors:
            print(f"operator-evidence-packet: error: {error}", file=sys.stderr)
        return 1
    print("operator-evidence-packet: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
