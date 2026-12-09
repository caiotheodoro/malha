#!/usr/bin/env python3
"""Machine-visible owner/FP external-decision preconditions and hash-only packets.

POST HOC (docs/DECISIONS.md D362). This script decides nothing. It writes no
owner decision file, supplies no attestation, fills no external-evidence slot,
creates no label or adjudication answer, reads no credential, contacts no
network, uploads nothing, publishes nothing and opens no pull request. It binds
already committed owner, blind-adjudication, wave-17, release/publication and
arXiv residual machinery into one executable precondition layer:

    uv run python scripts/owner_fp_externaldecision_preconditions.py          # write artifacts
    uv run python scripts/owner_fp_externaldecision_preconditions.py --check  # byte check + guards
    uv run python scripts/owner_fp_externaldecision_preconditions.py verify   # read-only audit

    uv run python scripts/owner_fp_externaldecision_preconditions.py manifest-template \
        --owner-item human_fp_adjudication --option two_raters --gate execution_start

    uv run python scripts/owner_fp_externaldecision_preconditions.py evaluate-manifest \
        --manifest <hash-only-manifest.json>

    uv run python scripts/owner_fp_externaldecision_preconditions.py export-packets --out <new-dir>

A manifest carries identifiers, nulls and lowercase SHA-256 strings only. It is
not a decision file and cannot carry decision text, evidence bytes, labels,
attestation text or credentials. Even a shape-complete evaluation proves only
that the required hash-shaped fields are present in the right places; it does
not prove owner authorship, rater independence, external evidence content,
release readiness, remote state, authorization or any scientific consequence.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import owner_fp_endgame_orchestration as orch
import owner_fp_execution_barrier_harness as barrier

SCRIPT = "scripts/owner_fp_externaldecision_preconditions.py"
SCHEMA = "malha-w28-owner-fp-externaldecision-preconditions/1"
MANIFEST_SCHEMA = "malha-owner-fp-hash-manifest/1"
DECISION = "D362"
LANE = "owner-fp-adjudication-externaldecision-endgame"
OUT_DIR = "results/v28_owner_fp_externaldecision_preconditions"
REPORT_REL = f"{OUT_DIR}/EXTERNALDECISION_PRECONDITIONS.json"
DOC_REL = "docs/OWNER_FP_EXTERNALDECISION_PRECONDITIONS.md"
README_REL = f"{OUT_DIR}/README.md"
CHECK_SH_REL = f"{OUT_DIR}/OPERATOR_PRECONDITION_CHECKS.sh"
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)

INPUTS = {
    "endgame_orchestration": orch.REPORT_REL,
    "execution_barrier": barrier.REPORT_REL,
    "owner_external_evidence_deepening": barrier.INPUTS["owner_deepening"],
    "blind_workflow": barrier.INPUTS["blind_workflow"],
    "humanpacket_access": barrier.INPUTS["humanpacket_access"],
    "humanpacket_custody": barrier.INPUTS["humanpacket_custody"],
    "humanpacket_cascade": barrier.INPUTS["humanpacket_cascade"],
    "wave17_candidate_push_endgame": "results/closure_posthoc/w17_candidate_push_endgame.json",
    "publication_evidence_package": "results/release/publication_evidence_package.json",
    "w26_exactfinalhead_arxiv_residual": "results/release/w26_exactfinalhead_arxiv_residual.json",
}
EXPECTED_INPUT_DECISIONS = {
    "endgame_orchestration": "D357",
    "execution_barrier": "D344",
    "owner_external_evidence_deepening": "D288",
    "blind_workflow": "D309",
    "humanpacket_access": "D323",
    "humanpacket_custody": "D323",
    "humanpacket_cascade": "D323",
    "wave17_candidate_push_endgame": "D355",
    "publication_evidence_package": "D277",
    "w26_exactfinalhead_arxiv_residual": "D358",
}
MANIFEST_KEYS = {
    "schema",
    "kind",
    "owner_item",
    "option",
    "gate",
    "decision_file_path",
    "decision_file_sha256",
    "slot_hashes",
    "attestation_hashes",
}
OWNER_GATES = barrier.OWNER_GATES


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_text(text: str) -> str:
    return sha_bytes(text.encode())


def read_json_bytes(rel: str) -> tuple[dict[str, Any], bytes]:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"missing committed upstream artifact: {rel}")
    raw = path.read_bytes()
    return json.loads(raw), raw


def load_inputs() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    # First force the two immediate ancestors through their owning deterministic
    # builders. The other inputs are byte-pinned design inputs, not re-executed
    # current-state evidence.
    orch_obj, orch_raw = read_json_bytes(INPUTS["endgame_orchestration"])
    if orch_obj != orch.build():
        raise SystemExit(
            f"upstream {INPUTS['endgame_orchestration']} is stale; repair it with {orch.SCRIPT}, never by hand"
        )
    objects: dict[str, dict[str, Any]] = {}
    pins: dict[str, Any] = {}
    for role, rel in INPUTS.items():
        obj, raw = read_json_bytes(rel)
        objects[role] = obj
        pins[role] = {
            "path": rel,
            "sha256": sha_bytes(raw),
            "bytes": len(raw),
            "schema": obj.get("schema") or obj.get("_schema"),
            "decision": obj.get("decision"),
            "expected_decision": EXPECTED_INPUT_DECISIONS[role],
            "pin_meaning": (
                "byte pin of a committed generated input; pinning is not re-execution, "
                "current-state evidence or authorization"
            ),
        }
    return objects, pins


def scan_secrets(obj: Any) -> list[str]:
    text = obj if isinstance(obj, str) else canon(obj)
    return sorted(set(SECRET_SHAPE.findall(text)))


def is_hex_or_null(value: Any) -> bool:
    return value is None or (isinstance(value, str) and HEX64.fullmatch(value) is not None)


def slot_definitions(external: dict[str, Any]) -> dict[str, Any]:
    defs: dict[str, Any] = {}
    for matrix in external.get("decision_matrix") or []:
        for phase, rows in (matrix.get("external_evidence_slots_by_phase") or {}).items():
            for row in rows:
                slot_id = row.get("id")
                if not slot_id:
                    continue
                compact = {
                    "id": slot_id,
                    "phase": row.get("phase") or phase,
                    "timing": row.get("timing"),
                    "minimum_contents": row.get("minimum_contents") or [],
                    "hash_rule": row.get("hash_rule"),
                    "redaction_rule": row.get("redaction_rule"),
                    "status_now": row.get("status"),
                    "captured_state_now": (row.get("captured_evidence") or {}).get("state"),
                    "fact_class": "external_evidence_content_not_captured_or_semantically_checked",
                    "machine_checkable_part": "presence and lowercase-SHA-256 shape of a future evidence hash only",
                }
                if slot_id in defs and defs[slot_id] != compact:
                    raise SystemExit(f"slot definition collision for {slot_id}")
                defs[slot_id] = compact
    return dict(sorted(defs.items()))


def attestation_definitions(external: dict[str, Any]) -> dict[str, Any]:
    defs = {}
    for row in external.get("exact_human_attestations") or []:
        envelope = row.get("exact_acceptance_envelope") or {}
        defs[row.get("id")] = {
            "id": row.get("id"),
            "required_before": row.get("required_before"),
            "who_must_attest": row.get("who_must_attest"),
            "statement_sha256": envelope.get("statement_sha256"),
            "statement_encoding": envelope.get("statement_encoding"),
            "minimum_future_evidence_fields": envelope.get("minimum_future_evidence_fields") or [],
            "forbidden_substitutes": row.get("forbidden_substitutes") or [],
            "status_now": row.get("status"),
            "captured_state_now": (row.get("captured_evidence") or {}).get("state"),
            "fact_class": "human_attestation_semantics_not_checked_by_machine",
            "machine_checkable_part": "presence and lowercase-SHA-256 shape of a future attestation-evidence hash only",
        }
    return dict(sorted(defs.items()))


def required_attestations(row: dict[str, Any], gate: str) -> list[str]:
    values = list(row.get("execution_attestation_ids") or [])
    if gate == "evidence_reliance":
        values += list(row.get("reliance_attestation_ids") or [])
    return sorted(set(values))


def manifest_template(row: dict[str, Any], gate: str) -> dict[str, Any]:
    slots = barrier.required_slots_for_gate(row, gate)
    atts = required_attestations(row, gate)
    return {
        "schema": MANIFEST_SCHEMA,
        "kind": "owner_option_hash_manifest",
        "owner_item": row["owner_item"],
        "option": row["option"],
        "gate": gate,
        "decision_file_path": row.get("decision_file_path"),
        "decision_file_sha256": None,
        "slot_hashes": {slot: None for slot in slots},
        "attestation_hashes": {att: None for att in atts},
    }


def predicate_ids_for(row: dict[str, Any], gate: str) -> list[str]:
    return [
        "owner_decision_file_hash_supplied",
        *[f"external_slot_hash_supplied:{slot}" for slot in barrier.required_slots_for_gate(row, gate)],
        *[f"attestation_evidence_hash_supplied:{att}" for att in required_attestations(row, gate)],
        "manifest_has_no_extra_content_channel",
        "manifest_has_no_secret_shaped_string",
    ]


def owner_precondition_packets(contract: dict[str, Any], external: dict[str, Any]) -> list[dict[str, Any]]:
    decision_file_details = {
        (row.get("owner_item"), row.get("option")): row.get("decision_file") or {}
        for row in external.get("decision_matrix") or []
    }
    rows = []
    for row in contract["owner_admission_contract"]["option_rows"]:
        detail = decision_file_details.get((row.get("owner_item"), row.get("option")), {})
        path = row.get("decision_file_path")
        path_class = "committed_owner_decision_file_path" if path else "no_dedicated_file_owner_action_surface"
        decision_node = (
            f"owner_decision_file_hash:{path}"
            if path
            else f"owner_action_record_hash:{row.get('owner_item')}"
        )
        for gate in OWNER_GATES:
            template = manifest_template(row, gate)
            rows.append({
                "id": f"{row['owner_item']}__{row['option']}__{gate}",
                "owner_item": row["owner_item"],
                "option": row["option"],
                "gate": gate,
                "owner_question": row.get("owner_question"),
                "selected": row.get("selected"),
                "recommended": row.get("recommended"),
                "decision_file_exists_now": row.get("decision_file_exists_now"),
                "decision_file_path": row.get("decision_file_path"),
                "decision_file_path_class": path_class,
                "decision_file_written_by": detail.get("written_by"),
                "decision_hash_graph_node": decision_node,
                "decision_hash_input_meaning": (
                    "lowercase SHA-256 of the committed owner decision file"
                    if path
                    else "lowercase SHA-256 of the owner-action record required by the admission shape; upstream says no dedicated decision file exists for this item"
                ),
                "external_effect_class": row.get("external_effect_class"),
                "frozen_or_guarded_surface_class": row.get("frozen_or_guarded_surface_class"),
                "rollback_truth_class": row.get("rollback_truth_class"),
                "required_predicate_ids": predicate_ids_for(row, gate),
                "required_slot_ids": barrier.required_slots_for_gate(row, gate),
                "required_attestation_ids": required_attestations(row, gate),
                "hash_only_manifest_template": template,
                "evaluator_command": (
                    f"uv run python {SCRIPT} evaluate-manifest --manifest <hash-only-manifest.json>"
                ),
                "shape_complete_means": "required hash-shaped fields are present in the right places only",
                "shape_complete_does_not_mean": [
                    "the owner made or approved the decision",
                    "evidence or attestation bytes are genuine",
                    "a human labelled or adjudicated anything",
                    "execution or evidence reliance is authorized",
                ],
                "contains_no_owner_decision": True,
                "contains_no_attestation": True,
                "contains_no_external_evidence": True,
                "contains_no_human_label_or_adjudication": True,
                "executable_owner_action": False,
            })
    return rows


def validate_hash_manifest_shape(manifest: Any) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, str], str | None]:
    problems: list[dict[str, Any]] = []

    def bad(code: str, what: str, ids: list[str] | None = None) -> None:
        row = {"code": code, "what": what}
        if ids:
            row["ids"] = ids
        problems.append(row)

    slots: dict[str, str] = {}
    atts: dict[str, str] = {}
    decision_hash: str | None = None
    if not isinstance(manifest, dict):
        bad("PM00", "manifest is not one JSON object")
        return problems, slots, atts, decision_hash
    extra = sorted(set(manifest) - MANIFEST_KEYS)
    missing = sorted(MANIFEST_KEYS - set(manifest))
    if extra:
        bad("PM01", "manifest carries keys outside the hash-only schema; content channels are forbidden", extra)
    if missing:
        bad("PM02", "manifest lacks required hash-only schema keys", missing)
    if manifest.get("schema") != MANIFEST_SCHEMA:
        bad("PM03", "manifest schema is not the owner hash-manifest schema")
    if manifest.get("kind") != "owner_option_hash_manifest":
        bad("PM04", "manifest kind is not owner_option_hash_manifest")
    if manifest.get("gate") not in OWNER_GATES:
        bad("PM05", "manifest gate is not execution_start, completion or evidence_reliance")
    decision_hash = manifest.get("decision_file_sha256")
    if decision_hash is not None and not (isinstance(decision_hash, str) and HEX64.fullmatch(decision_hash)):
        bad("PM06", "decision-file hash is neither null nor one lowercase SHA-256 digest")
    for field, target in (("slot_hashes", slots), ("attestation_hashes", atts)):
        value = manifest.get(field)
        if not isinstance(value, dict):
            bad("PM07", f"{field} is not an object of id-to-null-or-hash entries")
            continue
        malformed = sorted(key for key, digest in value.items() if not is_hex_or_null(digest))
        if malformed:
            bad("PM08", f"{field} has values that are neither null nor lowercase SHA-256", malformed)
        for key, digest in value.items():
            if isinstance(digest, str) and HEX64.fullmatch(digest):
                target[key] = digest
    if scan_secrets(manifest):
        bad("PM09", "manifest contains a credential-shaped string")
    return problems, slots, atts, decision_hash if isinstance(decision_hash, str) else None


def evaluate_hash_manifest(contract: dict[str, Any], manifest: Any) -> dict[str, Any]:
    shape_problems, slots, atts, decision_hash = validate_hash_manifest_shape(manifest)
    owner_item = manifest.get("owner_item") if isinstance(manifest, dict) else ""
    option = manifest.get("option") if isinstance(manifest, dict) else ""
    gate = manifest.get("gate") if isinstance(manifest, dict) else ""
    row = barrier._lookup_owner_row(contract, owner_item or "", option or "")
    if row is not None and isinstance(manifest, dict):
        expected_slots = set(barrier.required_slots_for_gate(row, gate)) if gate in OWNER_GATES else set()
        expected_atts = set(required_attestations(row, gate)) if gate in OWNER_GATES else set()
        supplied_slot_keys = set((manifest.get("slot_hashes") or {})) if isinstance(manifest.get("slot_hashes"), dict) else set()
        supplied_att_keys = set((manifest.get("attestation_hashes") or {})) if isinstance(manifest.get("attestation_hashes"), dict) else set()
        for code, extra, missing in (
            ("PM10", sorted(supplied_slot_keys - expected_slots), sorted(expected_slots - supplied_slot_keys)),
        ):
            if extra:
                shape_problems.append({"code": code, "what": "slot hash keys outside this exact owner option/gate", "ids": extra})
            if missing:
                shape_problems.append({"code": "PM11", "what": "slot hash keys required by the template are absent", "ids": missing})
        extra_atts = sorted(supplied_att_keys - expected_atts)
        missing_atts = sorted(expected_atts - supplied_att_keys)
        if extra_atts:
            shape_problems.append({"code": "PM12", "what": "attestation hash keys outside this exact owner option/gate", "ids": extra_atts})
        if missing_atts:
            shape_problems.append({"code": "PM13", "what": "attestation hash keys required by the template are absent", "ids": missing_atts})
        if manifest.get("decision_file_path") != row.get("decision_file_path"):
            shape_problems.append({"code": "PM14", "what": "decision-file path does not match the committed owner option row"})
    evaluation = barrier.evaluate_owner_admission(
        contract,
        owner_item or "",
        option or "",
        gate=gate or "",
        decision_file_sha256=decision_hash,
        supplied_slots=slots,
        supplied_attestations=atts,
    )
    missing_slots: list[str] = []
    missing_atts: list[str] = []
    missing_decision = False
    for problem in evaluation.get("problems") or []:
        if problem.get("code") == "OA04":
            missing_decision = True
        if problem.get("code") == "OA05":
            missing_slots = problem.get("ids") or []
        if problem.get("code") == "OA08":
            missing_atts = problem.get("ids") or []
    problems = shape_problems + [
        {"code": p.get("code"), "what": p.get("what"), **({"ids": p.get("ids")} if p.get("ids") else {})}
        for p in evaluation.get("problems") or []
    ]
    shape_complete = not problems
    return {
        "schema": SCHEMA,
        "kind": "owner_hash_manifest_shape_evaluation",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "owner_item": owner_item,
        "option": option,
        "gate": gate,
        "manifest_sha256": sha_text(canon(manifest)) if isinstance(manifest, (dict, list)) else None,
        "manifest_input_classes": ["identifiers", "nulls", "lowercase_sha256_strings_only"],
        "shape_complete": shape_complete,
        "shape_state": "hash_shape_complete_not_execution_evidence" if shape_complete else "hash_shape_incomplete_refused",
        "missing_preconditions": {
            "decision_file_hash": missing_decision,
            "slot_ids": missing_slots,
            "attestation_ids": missing_atts,
            "manifest_shape_problem_count": len(shape_problems),
        },
        "problems": problems,
        "execution_authorized": False,
        "evidence_reliance_authorized": False,
        "review_or_external_action_performed": False,
        "semantic_facts_proved": [],
        "writes": [],
        "exit_code": 0 if shape_complete else 1,
        "meaning": (
            "syntactic hash-shape admission only; no owner choice, human authorship, evidence content, "
            "identity, timing, external state, execution authorization or scientific consequence is validated"
        ),
    }


def blind_instrument_index(contract: dict[str, Any], access: dict[str, Any], custody: dict[str, Any]) -> dict[str, Any]:
    stages = []
    for row in contract["blind_adjudication_transition_contract"]["stages"]:
        stages.append({
            "stage": row.get("stage"),
            "actor_surface": row.get("actor"),
            "executable_by_program": row.get("executable_by_program"),
            "precondition_text": row.get("precondition"),
            "gate_text": row.get("gate"),
            "write_count": row.get("write_count"),
            "machine_checkable_shape_part": [
                "stage name is in the committed stage machine",
                "actor and operation class can be compared with the transition contract",
                "write-shaped transitions still require explicit operator confirmation",
            ],
            "human_or_external_facts_not_machine_proved": [
                "the prose precondition's real-world truth",
                "what a person read, wrote, understood or independently judged",
                "the semantic contents of a future packet, sheet, attestation or closure",
            ],
            "semantic_facts_machine_proved": False,
        })
    transition_rows = []
    for src, dst in contract["blind_adjudication_transition_contract"]["allowed_transition_pairs"]:
        transition_rows.append({
            "from_stage": src,
            "to_stage": dst,
            "machine_preconditions": [
                "exact allowed stage pair",
                "target-stage actor role",
                "operation class compatible with that stage",
                "human operations are not performed by a program",
                "write-shaped operations require operator confirmation outside this layer",
            ],
            "human_or_external_facts_not_machine_proved": [
                "the stage precondition facts",
                "the lawful custody and blinding facts of any real packet",
            ],
            "shape_admission_writes_nothing": True,
        })
    roles = access.get("roles") or {}
    return {
        "current_state": contract["blind_adjudication_transition_contract"].get("current_state"),
        "pre_label_state": contract["blind_adjudication_transition_contract"].get("pre_label_state"),
        "stage_precondition_index": stages,
        "transition_precondition_rows": transition_rows,
        "conditional_adjudication_rule": {
            "branch_stage": "W08_adjudication_branch_only_if_needed",
            "only_branchless_skip": ["W07_worksheet_open_and_check", "W09_closure_and_seals"],
            "machine_visible": True,
        },
        "access_instrument": {
            "roles": sorted(roles),
            "must_not_receive_counts": {role: len((row or {}).get("must_not_receive") or []) for role, row in sorted(roles.items())},
            "semantic_verifiers": {role: (row or {}).get("semantic_verifier") for role, row in sorted(roles.items())},
            "scan_is_before_not_instead_of_semantic_verification": access.get(
                "scan_is_before_not_instead_of_semantic_verification"
            ),
        },
        "custody_instrument": {
            "event_types": (custody.get("event_schema") or {}).get("event_types") or [],
            "required_keys": (custody.get("event_schema") or {}).get("required_keys") or [],
            "channel_classes": (custody.get("event_schema") or {}).get("channel_classes") or [],
            "chain_rules": custody.get("chain_rules") or [],
            "machine_checkable_part": "event shape and hash-chain ordering only",
            "not_machine_proved": "identity, authorship, receipt, reading, independence or label correctness",
        },
        "no_label_or_adjudication_exists_here": True,
    }


def publication_target_row(package: dict[str, Any], target: str) -> dict[str, Any]:
    proof = next(
        row for row in package["owner_execution_dependency_proof"]["target_proofs"] if row["target"] == target
    )
    nodes = {
        node["id"]: node for node in package["release_order_integration"]["execution_dag"]["nodes"]
    }
    gates = []
    for node_id in proof["required_gate_ancestors"]:
        node = nodes[node_id]
        gates.append({
            "id": node_id,
            "kind": node.get("kind"),
            "depends_on": node.get("depends_on") or [],
            "satisfied_in_package": node.get("satisfied"),
            "commands": node.get("commands") or [],
            "writes_remote": node.get("writes_remote"),
            "machine_visible_precondition": True,
            "current_or_future_fact_not_captured_here": node.get("kind") != "human_gate",
        })
    return {
        "target": target,
        "execution_node": proof.get("execution_node"),
        "verification_node": proof.get("verification_node"),
        "required_gate_ancestors_topological_order": proof.get("dependency_closure_topological_order"),
        "gate_preconditions": gates,
        "execution_not_executed_in_input": proof.get("execution_not_executed_here"),
        "execution_writes_remote_if_future_owner_execution_occurs": proof.get("execution_writes_remote"),
        "all_dependencies_conjunctive": package["owner_execution_dependency_proof"].get("depends_on_is_conjunctive"),
        "state": "open_preconditions_not_satisfied_or_not_evaluated_at_a_future_head",
    }


def external_dependency_matrix(
    objects: dict[str, dict[str, Any]],
    owner_packets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    wave17 = objects["wave17_candidate_push_endgame"]
    package = objects["publication_evidence_package"]
    residual = objects["w26_exactfinalhead_arxiv_residual"]
    blocker = wave17.get("exact_machine_visible_blocker") or {}
    hf = publication_target_row(package, "huggingface_dataset")
    gh = publication_target_row(package, "github_release")
    claim = residual.get("claim_boundary") or {}
    alignment = residual.get("wave26_exact_finalhead_release_alignment") or {}
    fp_packet = next(
        row for row in owner_packets
        if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters" and row["gate"] == "evidence_reliance"
    )
    arxiv_packet = next(
        row for row in owner_packets
        if row["owner_item"] == "arxiv_submission" and row["option"] == "submit_after_repair_and_recheck" and row["gate"] == "completion"
    )
    prereg_packet = next(
        row for row in owner_packets
        if row["owner_item"] == "prereg_v3_push" and row["option"] == "push_with_waiver" and row["gate"] == "completion"
    )
    rows = [
        {
            "id": "wave17_candidate_push",
            "surface": "wave closure",
            "state": "open_blocked_by_machine_visible_precondition",
            "blocking_code": blocker.get("code"),
            "admission_first_unheld_precondition": blocker.get("admission_first_unheld_precondition"),
            "blocking_command_not_run": blocker.get("blocking_command_not_run"),
            "integration_executable_next_step_text": blocker.get("integration_executable_next_step"),
            "machine_visible_preconditions": [
                {"id": blocker.get("admission_first_unheld_precondition"), "state": "unheld_in_pinned_input"},
                {"id": "manual_integration_review", "state": "human_fact_not_recorded_here"},
                {"id": "post_push_exact_head_validation", "state": "future_external_evidence_absent"},
            ],
            "closes_wave17": (wave17.get("boundary") or {}).get("closes_wave17"),
            "pushes_wave17_branch": (wave17.get("boundary") or {}).get("pushes_wave17_branch"),
            "uses_stale_archive_bytes_as_current_evidence": (wave17.get("boundary") or {}).get(
                "uses_wave13_or_wave16_archive_bytes_as_current_byte_evidence"
            ),
            "no_closure_or_recommendation_made_here": True,
        },
        {
            "id": "huggingface_dataset_publish",
            "surface": "owner external publication decision",
            "state": hf["state"],
            "owner_option": "huggingface_upload/publish_at_a_closed_release_head",
            "required_gate_ancestors_topological_order": hf["required_gate_ancestors_topological_order"],
            "gate_preconditions": hf["gate_preconditions"],
            "ancestor_source_lag_evidence_from_d358": {
                "scope": "wave-26 exact-final-head measurement pinned as design input, not evidence about this head",
                "alignment_state": alignment.get("alignment_state"),
                "release_hf_artifacts_still_name_ancestor_source": claim.get(
                    "release_hf_artifacts_still_name_ancestor_source"
                ),
                "release_hf_artifacts_are_exact_wave26_finalhead_publication_evidence": claim.get(
                    "release_hf_artifacts_are_exact_wave26_finalhead_publication_evidence"
                ),
            },
            "owner_action_authorized": claim.get("owner_action_authorized"),
            "upload_performed_in_input": (package.get("publication_state") or {}).get("upload_performed"),
        },
        {
            "id": "github_release_publish",
            "surface": "owner external publication decision",
            "state": gh["state"],
            "owner_option": "publication package target outside the FP owner matrix",
            "required_gate_ancestors_topological_order": gh["required_gate_ancestors_topological_order"],
            "gate_preconditions": gh["gate_preconditions"],
            "owner_decision_made_in_input": (package.get("publication_state") or {}).get("owner_decision_made"),
            "github_release_created_in_input": (package.get("publication_state") or {}).get("github_release_created"),
        },
        {
            "id": "arxiv_submission",
            "surface": "owner external scholarly decision",
            "state": "open_owner_inputs_and_submission_absent",
            "owner_option": "arxiv_submission/submit_after_repair_and_recheck",
            "hash_precondition_packet_id": arxiv_packet["id"],
            "required_slot_ids": arxiv_packet["required_slot_ids"],
            "required_attestation_ids": arxiv_packet["required_attestation_ids"],
            "pinned_preflight_residual_scope": "wave-26 artifact pinned as design input, not a current package verdict",
            "pinned_preflight_counts": {
                "pass_count": (residual.get("arxiv_preflight_residual") or {}).get("pass_count"),
                "fail_count": (residual.get("arxiv_preflight_residual") or {}).get("fail_count"),
                "observation_count": (residual.get("arxiv_preflight_residual") or {}).get("observation_count"),
            },
            "submission_occurred_in_input": claim.get("upload_tag_publication_or_arxiv_action_occurred"),
        },
        {
            "id": "prereg_v3_tag_push",
            "surface": "owner external git-ref decision",
            "state": "open_owner_inputs_absent",
            "owner_option": "prereg_v3_push/push_with_waiver",
            "hash_precondition_packet_id": prereg_packet["id"],
            "required_slot_ids": prereg_packet["required_slot_ids"],
            "required_attestation_ids": prereg_packet["required_attestation_ids"],
            "no_tag_created_or_moved_here": True,
        },
        {
            "id": "human_fp_adjudication",
            "surface": "owner human-review decision",
            "state": "open_review_not_started_owner_inputs_absent",
            "owner_option": "human_fp_adjudication/two_raters",
            "hash_precondition_packet_id": fp_packet["id"],
            "required_slot_ids": fp_packet["required_slot_ids"],
            "required_attestation_ids": fp_packet["required_attestation_ids"],
            "review_stage_dependency": [
                "W01_owner_decision",
                "W02_packet_issue_and_verification",
                "W03_independent_blind_labeling",
                "W04_rater_return_validation_before_import",
                "W05_guarded_import",
                "W06_reconciliation_lock",
                "W07_worksheet_open_and_check",
                "optional W08_adjudication_branch_only_if_needed",
                "W09_closure_and_seals",
                "W10_consequence_refresh",
            ],
            "no_label_or_adjudication_exists_here": True,
        },
    ]
    return rows


def cascade_single_omission_matrix(contract: dict[str, Any]) -> dict[str, Any]:
    rows = []
    states = contract["humanpacket_cascade_control_contract"]["fixture_states"]
    for state in states:
        obligations = list(state.get("obligations") or [])
        omission_cases = [None] + obligations
        for omitted in omission_cases:
            refreshed = {
                obligation: barrier.synthetic_hex(f"precondition-refresh-{obligation}")
                for obligation in obligations
                if obligation != omitted
            }
            result = barrier.evaluate_cascade_refresh(contract, state["id"], refreshed=refreshed)
            rows.append({
                "fixture_state": state["id"],
                "omitted_obligation": omitted,
                "case_kind": "empty" if omitted is None and not refreshed else (
                    "complete_synthetic" if omitted is None else "single_obligation_omitted"
                ),
                "obligation_count": len(obligations),
                "supplied_synthetic_refresh_count": len(refreshed),
                "shape_complete": result.get("shape_complete"),
                "exit_code": result.get("exit_code"),
                "problem_codes": sorted({p.get("code") for p in result.get("problems") or []}),
                "scientific_consequence_computed": result.get("scientific_consequence_computed"),
                "execution_authorized": result.get("execution_authorized"),
                "write_count": len(result.get("writes") or []),
            })
    return {
        "meaning": (
            "cascade consequence precondition matrix with every single obligation omitted once; "
            "synthetic hashes are shape tokens only and never trigger science"
        ),
        "row_count": len(rows),
        "complete_synthetic_row_count": sum(1 for row in rows if row["case_kind"] == "complete_synthetic"),
        "single_omission_row_count": sum(1 for row in rows if row["case_kind"] == "single_obligation_omitted"),
        "scientific_consequence_computed_count": sum(
            1 for row in rows if row["scientific_consequence_computed"] is not False
        ),
        "write_count": sum(row["write_count"] for row in rows),
        "rows": rows,
    }


def build_precondition_graph(
    owner_packets: list[dict[str, Any]],
    blind: dict[str, Any],
    external_rows: list[dict[str, Any]],
    package: dict[str, Any],
) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: set[tuple[str, str]] = set()

    def node(node_id: str, kind: str, machine_visible: bool = True, **extra: Any) -> None:
        prior = nodes.get(node_id) or {}
        merged = {"id": node_id, "kind": kind, "machine_visible_precondition": machine_visible, **extra}
        if prior.get("outbound_edge_reasons"):
            merged["outbound_edge_reasons"] = prior["outbound_edge_reasons"]
        nodes[node_id] = merged

    def edge(src: str, dst: str, why: str) -> None:
        edges.add((src, dst))
        nodes[src].setdefault("outbound_edge_reasons", []).append({"to": dst, "why": why})

    for packet in owner_packets:
        packet_node = f"owner_packet:{packet['id']}"
        decision_node = packet["decision_hash_graph_node"]
        node(
            decision_node,
            "hash_input" if packet["decision_file_path"] else "owner_action_record_hash_input",
            decision_file_path=packet["decision_file_path"],
            decision_file_path_class=packet["decision_file_path_class"],
            semantic_fact_not_proved="owner authorship, choice content or owner-action record truth",
        )
        node(
            packet_node,
            "owner_option_gate_shape",
            owner_item=packet["owner_item"],
            option=packet["option"],
            gate=packet["gate"],
            shape_complete_is_not_authorization=True,
        )
        edge(decision_node, packet_node, "every owner gate needs the decision-file hash-shaped input for its item")
        for slot in packet["required_slot_ids"]:
            slot_node = f"external_slot:{slot}"
            node(slot_node, "external_evidence_hash_input", semantic_fact_not_proved="evidence existence, content or timing")
            edge(slot_node, packet_node, "required external evidence slot for this gate")
        for att in packet["required_attestation_ids"]:
            att_node = f"attestation:{att}"
            node(att_node, "human_attestation_hash_input", machine_visible=True, semantic_fact_not_proved="human authorship and statement truth")
            edge(att_node, packet_node, "required attestation hash-shaped input for this gate")
    for stage in blind["stage_precondition_index"]:
        node(f"blind_stage:{stage['stage']}", "blind_review_stage", semantic_fact_not_proved="human review facts")
    for tr in blind["transition_precondition_rows"]:
        edge(
            f"blind_stage:{tr['from_stage']}",
            f"blind_stage:{tr['to_stage']}",
            "allowed transition shape; does not execute the transition",
        )
    fp_decision_path = next(
        row["decision_file_path"]
        for row in owner_packets
        if row["owner_item"] == "human_fp_adjudication"
    )
    edge(
        f"owner_decision_file_hash:{fp_decision_path}",
        "blind_stage:W01_owner_decision",
        "the human-FP owner decision is upstream of the blind review route",
    )
    dag = package["release_order_integration"]["execution_dag"]
    for dag_node in dag["nodes"]:
        node(
            f"publication:{dag_node['id']}",
            dag_node.get("kind") or "publication_gate",
            writes_remote=dag_node.get("writes_remote"),
            satisfied_in_input=dag_node.get("satisfied"),
        )
    for src, dst in dag["edges"]:
        edge(f"publication:{src}", f"publication:{dst}", "publication package execution DAG dependency")
    node("wave17:fixedpoint_candidate_precondition", "wave17_machine_precondition", state="unheld_in_pinned_input")
    node("wave17:candidate_push", "wave17_owner_or_integration_action", writes_remote=True, performed=False)
    edge("wave17:fixedpoint_candidate_precondition", "wave17:candidate_push", "pinned wave-17 admission blocker")

    missing = sorted({src for src, _ in edges if src not in nodes} | {dst for _, dst in edges if dst not in nodes})
    cyclic: list[str] = []
    if not missing:
        indegree = {node_id: 0 for node_id in nodes}
        adjacency: dict[str, list[str]] = {node_id: [] for node_id in nodes}
        for src, dst in edges:
            adjacency[src].append(dst)
            indegree[dst] += 1
        queue = [node_id for node_id, degree in indegree.items() if degree == 0]
        seen = 0
        while queue:
            current = queue.pop()
            seen += 1
            for nxt in adjacency[current]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)
        if seen != len(nodes):
            cyclic = sorted(node_id for node_id, degree in indegree.items() if degree > 0)
    return {
        "meaning": "machine-visible dependency graph over hash-shape inputs, review stages and external execution gates",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": [nodes[key] for key in sorted(nodes)],
        "edges": [
            {"from": src, "to": dst}
            for src, dst in sorted(edges)
        ],
        "missing_endpoint_ids": missing,
        "cyclic_node_ids": cyclic,
        "acyclic": not missing and not cyclic,
        "graph_is_not_a_execution_plan_or_authorization": True,
    }


CONTROL_WHAT = {
    "blind_semantic_overclaim": "a blind stage is represented as having semantic human facts machine-proved",
    "cascade_partial_science_overclaim": "a single-omission cascade row is represented as computing science",
    "external_dependency_satisfied_overclaim": "the Hugging Face dependency row is represented as satisfied",
    "graph_cycle_inserted": "a dependency cycle is introduced into the machine-visible graph",
    "manifest_content_channel_added": "the hash-only manifest schema gains a decision-content channel",
    "non_action_overclaim": "a forbidden owner or external action flag is set true",
    "owner_choice_overclaim": "one owner option packet is represented as selected",
    "release_exacthead_overclaim": "ancestor-source release artifacts are represented as exact-final-head evidence",
    "wave17_closure_overclaim": "the wave-17 row is represented as closing the wave",
    "human_attestation_machine_proved": "a human attestation semantic fact is represented as machine-proved",
}


def validate_core(report: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    def err(what: str) -> None:
        errors.append(what)

    if report.get("schema") != SCHEMA:
        err("schema is not this external-decision precondition schema")
    if report.get("decision") != DECISION:
        err("decision is not D362")
    if report.get("lane") != LANE:
        err("lane is not owner-fp-adjudication-externaldecision-endgame")
    if report.get("status") != "open_preconditions_machine_visible_no_owner_or_human_action":
        err("status no longer says the preconditions remain open with no action")

    pins = report.get("input_pins") or {}
    if sorted(pins) != sorted(INPUTS):
        err("input pin set does not match the declared upstream artifacts")
    for role, pin in pins.items():
        if pin.get("path") != INPUTS.get(role):
            err(f"input pin {role} names the wrong path")
        if not HEX64.fullmatch(str(pin.get("sha256", ""))):
            err(f"input pin {role} is not one lowercase SHA-256")
        if pin.get("decision") != EXPECTED_INPUT_DECISIONS.get(role):
            err(f"input pin {role} carries the wrong decision id")

    manifest = report.get("hash_only_manifest_contract") or {}
    if manifest.get("schema") != MANIFEST_SCHEMA or sorted(manifest.get("allowed_keys") or []) != sorted(MANIFEST_KEYS):
        err("hash-only manifest contract does not exactly declare its allowed keys")
    forbidden = set(manifest.get("forbidden_content_channels") or [])
    for key in ("decision_content", "evidence_bytes", "attestation_text", "label", "adjudication_answer", "credential", "token"):
        if key not in forbidden:
            err(f"hash-only manifest contract does not forbid {key}")

    definitions = report.get("semantic_reference_definitions") or {}
    slots = definitions.get("external_slot_definitions") or {}
    atts = definitions.get("attestation_definitions") or {}
    if len(slots) != 24:
        err("external slot definition count moved")
    if len(atts) != 9:
        err("attestation definition count moved")
    for slot_id, row in slots.items():
        if row.get("status_now") != "unfilled_no_execution" or row.get("captured_state_now") != "absent_not_executed":
            err(f"slot {slot_id} is represented as filled or captured")
        if "not_captured" not in row.get("fact_class", ""):
            err(f"slot {slot_id} no longer says its content is uncaptured")
    for att_id, row in atts.items():
        if row.get("status_now") != "required_not_supplied" or row.get("captured_state_now") != "absent_not_executed":
            err(f"attestation {att_id} is represented as supplied")
        if row.get("fact_class") != "human_attestation_semantics_not_checked_by_machine":
            err(f"attestation {att_id} semantic facts are overclaimed as machine-checked")
        if not HEX64.fullmatch(str(row.get("statement_sha256", ""))):
            err(f"attestation {att_id} lacks its exact statement hash")

    packets = report.get("owner_precondition_packets") or []
    if len(packets) != 60:
        err("owner precondition packets are not twenty options times three gates")
    path_classes = [packet.get("decision_file_path_class") for packet in packets]
    if path_classes.count("no_dedicated_file_owner_action_surface") != 12:
        err("the twelve HF/arXiv owner-action-surface packets are not explicit about having no dedicated decision file")
    if path_classes.count("committed_owner_decision_file_path") != 48:
        err("the forty-eight packets with committed owner decision-file paths are not explicit")
    for packet in packets:
        name = packet.get("id")
        if packet.get("selected") is not False or packet.get("recommended") is not False:
            err(f"owner packet {name} is represented as selected or recommended")
        if packet.get("decision_file_exists_now") is not False:
            err(f"owner packet {name} says a decision file exists")
        if packet.get("decision_file_path") is None and not str(packet.get("decision_hash_graph_node", "")).startswith("owner_action_record_hash:"):
            err(f"owner packet {name} without a dedicated file lacks an owner-action-record hash node")
        if packet.get("decision_file_path") is not None and packet.get("decision_hash_graph_node") != f"owner_decision_file_hash:{packet.get('decision_file_path')}":
            err(f"owner packet {name} decision hash node does not bind the committed decision-file path")
        if packet.get("executable_owner_action") is not False:
            err(f"owner packet {name} is represented as executable owner action")
        template = packet.get("hash_only_manifest_template") or {}
        if template.get("schema") != MANIFEST_SCHEMA:
            err(f"owner packet {name} template has the wrong schema")
        if template.get("decision_file_sha256") is not None:
            err(f"owner packet {name} template carries a decision hash")
        if any(value is not None for value in (template.get("slot_hashes") or {}).values()):
            err(f"owner packet {name} template carries a slot hash")
        if any(value is not None for value in (template.get("attestation_hashes") or {}).values()):
            err(f"owner packet {name} template carries an attestation hash")
        for flag in (
            "contains_no_owner_decision",
            "contains_no_attestation",
            "contains_no_external_evidence",
            "contains_no_human_label_or_adjudication",
        ):
            if packet.get(flag) is not True:
                err(f"owner packet {name} lacks boundary flag {flag}")

    blind = report.get("blind_adjudication_instrument") or {}
    if len(blind.get("stage_precondition_index") or []) != 11:
        err("blind instrument does not cover eleven stages")
    if len(blind.get("transition_precondition_rows") or []) != 11:
        err("blind instrument does not cover eleven allowed transitions")
    for row in blind.get("stage_precondition_index") or []:
        if row.get("semantic_facts_machine_proved") is not False:
            err(f"blind stage {row.get('stage')} overclaims semantic machine proof")
    access = blind.get("access_instrument") or {}
    if sorted(access.get("roles") or []) != ["adjudicator", "first", "second"]:
        err("blind access instrument does not carry the three packet roles")
    custody = blind.get("custody_instrument") or {}
    if custody.get("event_types") != ["issue", "acknowledge", "return", "revoke", "retire"]:
        err("custody event types are not the fixed five-event contract")

    rows = report.get("external_decision_dependency_matrix") or []
    by_id = {row.get("id"): row for row in rows}
    expected_rows = {
        "wave17_candidate_push",
        "huggingface_dataset_publish",
        "github_release_publish",
        "arxiv_submission",
        "prereg_v3_tag_push",
        "human_fp_adjudication",
    }
    if set(by_id) != expected_rows:
        err("external dependency matrix does not carry exactly the six declared surfaces")
    wave17 = by_id.get("wave17_candidate_push") or {}
    if wave17.get("closes_wave17") is not False or wave17.get("pushes_wave17_branch") is not False:
        err("wave17 row overclaims closure or branch push")
    if wave17.get("blocking_code") != "wave17_branch_not_at_fixedpoint_candidate":
        err("wave17 machine-visible blocking code moved")
    hf = by_id.get("huggingface_dataset_publish") or {}
    if hf.get("owner_action_authorized") is not False or hf.get("upload_performed_in_input") is not False:
        err("HF row overclaims owner authorization or upload")
    lag = hf.get("ancestor_source_lag_evidence_from_d358") or {}
    if lag.get("release_hf_artifacts_are_exact_wave26_finalhead_publication_evidence") is not False:
        err("ancestor-source release artifacts are overclaimed as exact-final-head evidence")
    for row in rows:
        if row.get("state", "").startswith("closed"):
            err(f"external dependency row {row.get('id')} is represented as closed")

    cascade = report.get("cascade_single_omission_matrix") or {}
    if cascade.get("row_count") != 30 or len(cascade.get("rows") or []) != 30:
        err("cascade single-omission matrix does not have thirty rows")
    if cascade.get("single_omission_row_count") != 24:
        err("cascade matrix does not omit each of twenty-four obligations once")
    if cascade.get("scientific_consequence_computed_count") != 0 or cascade.get("write_count") != 0:
        err("cascade matrix computes science or writes")
    for row in cascade.get("rows") or []:
        if row.get("scientific_consequence_computed") is not False or row.get("execution_authorized") is not False:
            err(f"cascade row {row.get('fixture_state')} overclaims science or execution")
        if row.get("case_kind") == "single_obligation_omitted" and row.get("shape_complete") is not False:
            err(f"cascade omitted-obligation row {row.get('fixture_state')} is not refused")
    graph = report.get("precondition_graph") or {}
    graph_nodes = {row.get("id") for row in graph.get("nodes") or []}
    graph_edges = {(row.get("from"), row.get("to")) for row in graph.get("edges") or []}
    missing_endpoints = sorted(
        {src for src, _dst in graph_edges if src not in graph_nodes}
        | {dst for _src, dst in graph_edges if dst not in graph_nodes}
    )
    indegree = {node_id: 0 for node_id in graph_nodes}
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in graph_nodes}
    for src, dst in graph_edges:
        if src in graph_nodes and dst in graph_nodes:
            adjacency[src].append(dst)
            indegree[dst] += 1
    queue = [node_id for node_id, degree in indegree.items() if degree == 0]
    seen = 0
    while queue:
        current = queue.pop()
        seen += 1
        for nxt in adjacency[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    cyclic_nodes = sorted(node_id for node_id, degree in indegree.items() if degree > 0) if not missing_endpoints else []
    structurally_acyclic = not missing_endpoints and not cyclic_nodes and seen == len(graph_nodes)
    if (
        graph.get("acyclic") is not True
        or graph.get("missing_endpoint_ids") != []
        or graph.get("cyclic_node_ids") != []
        or not structurally_acyclic
    ):
        err("precondition graph is cyclic or has missing endpoints")
    if graph.get("node_count") != len(graph.get("nodes") or []) or graph.get("edge_count") != len(graph.get("edges") or []):
        err("precondition graph counts do not match rows")
    if graph.get("graph_is_not_a_execution_plan_or_authorization") is not True:
        err("precondition graph is represented as an execution plan")

    non_actions = report.get("non_actions") or {}
    if not non_actions or not all(value is False for value in non_actions.values()):
        err("at least one forbidden action flag is not false")
    return errors


def mutation_report(report: dict[str, Any], kind: str) -> dict[str, Any]:
    bad = copy.deepcopy(report)
    if kind == "blind_semantic_overclaim":
        bad["blind_adjudication_instrument"]["stage_precondition_index"][0]["semantic_facts_machine_proved"] = True
    elif kind == "cascade_partial_science_overclaim":
        row = next(
            row for row in bad["cascade_single_omission_matrix"]["rows"]
            if row["case_kind"] == "single_obligation_omitted"
        )
        row["scientific_consequence_computed"] = True
        bad["cascade_single_omission_matrix"]["scientific_consequence_computed_count"] = 1
    elif kind == "external_dependency_satisfied_overclaim":
        row = next(row for row in bad["external_decision_dependency_matrix"] if row["id"] == "huggingface_dataset_publish")
        row["state"] = "closed_preconditions_satisfied"
    elif kind == "graph_cycle_inserted":
        graph = bad["precondition_graph"]
        graph["edges"].append({"from": "publication:hf_post_verify", "to": "publication:owner_authorization"})
        graph["edge_count"] += 1
        graph["acyclic"] = True
    elif kind == "manifest_content_channel_added":
        bad["hash_only_manifest_contract"]["allowed_keys"].append("decision_content")
    elif kind == "non_action_overclaim":
        bad["non_actions"]["owner_decision_written"] = True
    elif kind == "owner_choice_overclaim":
        bad["owner_precondition_packets"][0]["selected"] = True
    elif kind == "release_exacthead_overclaim":
        row = next(row for row in bad["external_decision_dependency_matrix"] if row["id"] == "huggingface_dataset_publish")
        row["ancestor_source_lag_evidence_from_d358"]["release_hf_artifacts_are_exact_wave26_finalhead_publication_evidence"] = True
    elif kind == "wave17_closure_overclaim":
        row = next(row for row in bad["external_decision_dependency_matrix"] if row["id"] == "wave17_candidate_push")
        row["closes_wave17"] = True
    elif kind == "human_attestation_machine_proved":
        first = sorted(bad["semantic_reference_definitions"]["attestation_definitions"])[0]
        bad["semantic_reference_definitions"]["attestation_definitions"][first]["fact_class"] = "machine_proved"
    else:
        raise AssertionError(kind)
    return bad


def negative_controls(report_without_controls: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for kind in sorted(CONTROL_WHAT):
        bad = mutation_report(report_without_controls, kind)
        problems = validate_core(bad)
        rows.append({
            "id": kind,
            "what_the_mutation_tries": CONTROL_WHAT[kind],
            "synthetic_in_memory_only": True,
            "rejected": bool(problems),
            "first_refusals": problems[:3],
        })
    return rows


def build() -> dict[str, Any]:
    objects, pins = load_inputs()
    contract = objects["execution_barrier"]
    external = objects["owner_external_evidence_deepening"]
    access = objects["humanpacket_access"]
    custody = objects["humanpacket_custody"]
    package = objects["publication_evidence_package"]
    packets = owner_precondition_packets(contract, external)
    blind = blind_instrument_index(contract, access, custody)
    external_rows = external_dependency_matrix(objects, packets)
    graph = build_precondition_graph(packets, blind, external_rows, package)
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "post_hoc": True,
        "status": "open_preconditions_machine_visible_no_owner_or_human_action",
        "artifact_meaning": (
            "machine-visible owner/FP external-decision preconditions, hash-only manifest packets, "
            "blind-instrument indexes, external dependency matrix, consequence-omission matrix and "
            "dependency graph; not a decision, attestation, label, external evidence capture, review, "
            "validation receipt or authorization"
        ),
        "input_pins": pins,
        "hash_only_manifest_contract": {
            "schema": MANIFEST_SCHEMA,
            "kind": "owner_option_hash_manifest",
            "allowed_keys": sorted(MANIFEST_KEYS),
            "value_rule": "hash fields are null or one lowercase SHA-256 digest; null means absent",
            "forbidden_content_channels": sorted([
                "adjudication_answer",
                "attestation_text",
                "credential",
                "decision_content",
                "evidence_bytes",
                "label",
                "token",
            ]),
            "evaluator_command": f"uv run python {SCRIPT} evaluate-manifest --manifest <hash-only-manifest.json>",
            "shape_complete_is_never_authorization": True,
        },
        "semantic_reference_definitions": {
            "external_slot_definitions": slot_definitions(external),
            "attestation_definitions": attestation_definitions(external),
            "reference_meaning": (
                "exact requirements and semantic gaps referenced by id; these definitions supply neither evidence nor attestations"
            ),
        },
        "owner_precondition_packets": packets,
        "blind_adjudication_instrument": blind,
        "external_decision_dependency_matrix": external_rows,
        "cascade_single_omission_matrix": cascade_single_omission_matrix(contract),
        "precondition_graph": graph,
        "non_actions": {
            "owner_decision_written": False,
            "option_selected_or_recommended": False,
            "attestation_supplied_or_filled": False,
            "external_evidence_slot_captured": False,
            "human_label_created": False,
            "adjudication_answer_created": False,
            "review_started": False,
            "wave17_closed_or_branch_pushed": False,
            "credential_read": False,
            "network_contacted": False,
            "upload_performed": False,
            "tag_created_or_moved": False,
            "release_closed": False,
            "publication_made": False,
            "arxiv_submission_made": False,
            "pull_request_opened": False,
            "execution_authorized": False,
        },
        "verification": {
            "builder_is_deterministic_for_fixed_committed_inputs": True,
            "check_compares_committed_bytes_with_regeneration_in_memory": True,
            "verify_rechecks_negative_controls_graph_and_manifest_refusals": True,
            "synthetic_hashes_are_never_evidence": True,
            "hash_shape_completeness_is_never_authorization": True,
        },
    }
    report["negative_controls"] = negative_controls(report)
    return report


def validate_report(report: dict[str, Any]) -> list[str]:
    errors = validate_core(report)
    controls = {row.get("id"): row for row in report.get("negative_controls") or []}
    if sorted(controls) != sorted(CONTROL_WHAT):
        errors.append("negative-control set does not exactly match the required mutation set")
    for kind in sorted(CONTROL_WHAT):
        row = controls.get(kind) or {}
        if row.get("synthetic_in_memory_only") is not True or row.get("rejected") is not True:
            errors.append(f"negative control {kind} is not marked synthetic and rejected")
    return errors


def pin_problems(report: dict[str, Any]) -> list[str]:
    problems = []
    for role, rel in INPUTS.items():
        pin = (report.get("input_pins") or {}).get(role) or {}
        path = ROOT / rel
        if pin.get("path") != rel:
            problems.append(f"input pin {role} names the wrong artifact")
        elif not path.is_file():
            problems.append(f"input artifact {rel} is missing")
        elif sha_bytes(path.read_bytes()) != pin.get("sha256"):
            problems.append(f"input artifact {rel} bytes differ from the pin")
    return problems


def check_sh() -> str:
    return """#!/bin/sh
# Generated by scripts/owner_fp_externaldecision_preconditions.py (D362); do not edit.
# Verification only: no owner decision, label, attestation, external evidence,
# credential use, network access, upload, publication or pull request.
set -eu
uv run python scripts/owner_fp_externaldecision_preconditions.py --check
uv run python scripts/owner_fp_endgame_orchestration.py --check
uv run python scripts/owner_fp_execution_barrier_harness.py --check
echo "owner/FP external-decision preconditions: ok (hash-shape instruments only; nothing executed)"
"""


def render(report: dict[str, Any]) -> str:
    pins = report["input_pins"]
    packets = report["owner_precondition_packets"]
    blind = report["blind_adjudication_instrument"]
    external_rows = report["external_decision_dependency_matrix"]
    cascade = report["cascade_single_omission_matrix"]
    graph = report["precondition_graph"]
    manifest = report["hash_only_manifest_contract"]
    lines = [
        "# Owner/FP external-decision preconditions (D362)",
        "",
        "Generated by `scripts/owner_fp_externaldecision_preconditions.py`; do not edit.",
        "",
        "This artifact binds the already committed owner packets, blind-adjudication instruments, cascade controls, wave-17 blocker and release/publication residual evidence into machine-visible preconditions. It makes no owner decision, selects or recommends no option, supplies no attestation, captures no external evidence, creates no human label or adjudication answer, reads no credential, contacts no network, uploads nothing, publishes nothing and opens no pull request.",
        "",
        "## Executable hash-only owner packets",
        "",
        "| control | count/state |",
        "|---|---:|",
        f"| owner option/gate packets | {len(packets)} |",
        f"| manifest schema keys | {len(manifest['allowed_keys'])} |",
        f"| forbidden content channels | {len(manifest['forbidden_content_channels'])} |",
        f"| selected or recommended options | {sum(1 for row in packets if row['selected'] is not False or row['recommended'] is not False)} |",
        f"| decision files represented as present | {sum(1 for row in packets if row['decision_file_exists_now'] is not False)} |",
        f"| owner-action surfaces with no dedicated decision file | {sum(1 for row in packets if row['decision_file_path_class'] == 'no_dedicated_file_owner_action_surface')} |",
        "",
        "Every packet contains a null-filled JSON manifest template. The evaluator accepts identifiers, nulls and lowercase SHA-256 strings only; decision text, evidence bytes, labels, adjudications, attestation text, credentials and tokens are outside the schema. HF and arXiv packets are explicit that upstream records no dedicated owner-decision file for those owner-action surfaces. A zero exit would mean only hash-shape completeness, never execution or evidence-reliance authorization.",
        "",
        "## Blind adjudication instruments",
        "",
        "| instrument | count/state |",
        "|---|---:|",
        f"| stages indexed | {len(blind['stage_precondition_index'])} |",
        f"| allowed transitions indexed | {len(blind['transition_precondition_rows'])} |",
        f"| packet roles | {len(blind['access_instrument']['roles'])} |",
        f"| custody event types | {len(blind['custody_instrument']['event_types'])} |",
        "",
        "The index separates machine-checkable shape (stage names, roles, operation classes, custody-event hash-chain shape) from human or external facts it does not prove (reading, independence, judgment, receipt, authorship and evidence content). W08 remains conditional; the only branchless skip is W07 directly to W09.",
        "",
        "## External decision dependency matrix",
        "",
        "| surface | state |",
        "|---|---|",
    ]
    for row in external_rows:
        lines.append(f"| `{row['id']}` | `{row['state']}` |")
    lines += [
        "",
        "The wave-17 row preserves the pinned machine-visible blocker without pushing or closing the branch. The HF/GitHub rows carry the publication DAG's conjunctive gate ancestors; none is executed. The HF row keeps the wave-26 ancestor-source lag as pinned design evidence, not evidence about this head. The arXiv row carries pinned residual preflight counts by reference, not a current package verdict.",
        "",
        "## Consequence and graph controls",
        "",
        "| control | count/state |",
        "|---|---:|",
        f"| cascade matrix rows | {cascade['row_count']} |",
        f"| single obligations omitted once | {cascade['single_omission_row_count']} |",
        f"| scientific consequences computed | {cascade['scientific_consequence_computed_count']} |",
        f"| cascade writes | {cascade['write_count']} |",
        f"| dependency-graph nodes | {graph['node_count']} |",
        f"| dependency-graph edges | {graph['edge_count']} |",
        f"| graph acyclic | {str(graph['acyclic']).lower()} |",
        "",
        "The cascade matrix omits every obligation once. A missing obligation is refused; even complete synthetic hashes compute no scientific consequence and write nothing. The dependency graph is a machine-visible precondition index, not an execution plan.",
        "",
        "## Input byte pins",
        "",
        "| role | decision | bytes |",
        "|---|---|---:|",
    ]
    for role, pin in sorted(pins.items()):
        lines.append(f"| `{role}` | {pin['decision']} | {pin['bytes']} |")
    lines += [
        "",
        "Pins prove only which committed bytes this generated artifact read. They are not re-execution, current-state evidence or authorization.",
        "",
        "## Negative controls",
        "",
        f"{len(report['negative_controls'])} synthetic in-memory mutations are required to be rejected. They target owner-choice, wave-closure, exact-head-publication, human-fact, cascade-science, graph-cycle, content-channel and non-action overclaims.",
        "",
        "## Commands",
        "",
        "```sh",
        "uv run python scripts/owner_fp_externaldecision_preconditions.py --check",
        "uv run python scripts/owner_fp_externaldecision_preconditions.py verify",
        "uv run python scripts/owner_fp_externaldecision_preconditions.py manifest-template --owner-item human_fp_adjudication --option two_raters --gate execution_start",
        "uv run python scripts/owner_fp_externaldecision_preconditions.py evaluate-manifest --manifest <hash-only-manifest.json>",
        "uv run python scripts/owner_fp_externaldecision_preconditions.py export-packets --out <new-empty-directory>",
        "```",
        "",
    ]
    return "\n".join(lines)


def readme(report: dict[str, Any]) -> str:
    return (
        "# Owner/FP external-decision precondition artifacts\n\n"
        "Generated by `scripts/owner_fp_externaldecision_preconditions.py` under D362. "
        "`EXTERNALDECISION_PRECONDITIONS.json` is the machine-readable precondition bundle; "
        "`OPERATOR_PRECONDITION_CHECKS.sh` is verification-only. These artifacts are not owner "
        "decisions, labels, attestations, external evidence, review output, validation receipts "
        "or authorization.\n\n"
        f"Owner option/gate packets: {len(report['owner_precondition_packets'])}; "
        f"negative controls: {len(report['negative_controls'])}; dependency-graph nodes: "
        f"{report['precondition_graph']['node_count']}. Every synthetic mutation must be rejected.\n"
    )


def files() -> dict[str, str]:
    report = build()
    return {
        REPORT_REL: canon(report),
        DOC_REL: render(report),
        README_REL: readme(report),
        CHECK_SH_REL: check_sh(),
    }


def write() -> None:
    for rel, text in files().items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    os.chmod(ROOT / CHECK_SH_REL, 0o755)


def check() -> list[str]:
    expected = files()
    problems = []
    for rel, text in expected.items():
        path = ROOT / rel
        if not path.is_file():
            problems.append(f"missing generated file {rel}")
        elif path.read_text() != text:
            problems.append(f"stale generated file {rel}")
    report = json.loads(expected[REPORT_REL])
    problems.extend(validate_report(report))
    problems.extend(pin_problems(report))
    for rel, text in expected.items():
        leaks = scan_secrets(text)
        if leaks:
            problems.append(f"secret-shaped string in {rel}: {', '.join(leaks)}")
    shell_path = ROOT / CHECK_SH_REL
    if shell_path.is_file() and not os.access(shell_path, os.X_OK):
        problems.append(f"{CHECK_SH_REL} is not executable")
    return sorted(set(problems))


def verify() -> list[str]:
    problems = check()
    report = json.loads((ROOT / REPORT_REL).read_text()) if (ROOT / REPORT_REL).is_file() else build()
    objects, _pins = load_inputs()
    contract = objects["execution_barrier"]
    fp = next(
        row for row in report["owner_precondition_packets"]
        if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters" and row["gate"] == "execution_start"
    )
    empty = evaluate_hash_manifest(contract, fp["hash_only_manifest_template"])
    if empty["shape_complete"] is not False or empty["exit_code"] != 1:
        problems.append("empty fp manifest is not refused")
    filled = copy.deepcopy(fp["hash_only_manifest_template"])
    filled["decision_file_sha256"] = barrier.synthetic_hex("precondition-decision")
    for key in list(filled["slot_hashes"]):
        filled["slot_hashes"][key] = barrier.synthetic_hex(f"precondition-slot-{key}")
    for key in list(filled["attestation_hashes"]):
        filled["attestation_hashes"][key] = barrier.synthetic_hex(f"precondition-att-{key}")
    full = evaluate_hash_manifest(contract, filled)
    if full["shape_complete"] is not True or full["exit_code"] != 0:
        problems.append("synthetically filled fp manifest is not shape-complete")
    if full["execution_authorized"] is not False or full["evidence_reliance_authorized"] is not False or full["writes"] != []:
        problems.append("synthetically filled fp manifest overclaims authorization or writes")
    bad = copy.deepcopy(filled)
    bad["decision_content"] = "not allowed"
    rejected = evaluate_hash_manifest(contract, bad)
    if rejected["shape_complete"] is not False or not any(p["code"] == "PM01" for p in rejected["problems"]):
        problems.append("manifest content channel is not refused")
    return sorted(set(problems))


def export_packets(out: Path) -> dict[str, Any]:
    out = out.resolve()
    if out.exists():
        raise SystemExit(f"export-packets refuses an existing path: {out}")
    report = build()
    out.mkdir(parents=True)
    owner_obj = {
        "schema": SCHEMA + "-owner-packets-export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "meaning": "null-filled hash-only owner manifest templates; no decision, evidence, attestation or authorization",
        "packets": report["owner_precondition_packets"],
    }
    blind_obj = {
        "schema": SCHEMA + "-blind-instrument-export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "meaning": "blind adjudication instrument index with machine/human fact separation; no label or adjudication",
        "instrument": report["blind_adjudication_instrument"],
    }
    external_obj = {
        "schema": SCHEMA + "-external-dependency-export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "meaning": "external-decision dependency matrix and graph; no external action or authorization",
        "matrix": report["external_decision_dependency_matrix"],
        "precondition_graph": report["precondition_graph"],
    }
    (out / "OWNER_HASH_MANIFEST_PACKETS.json").write_text(canon(owner_obj))
    (out / "BLIND_INSTRUMENT_INDEX.json").write_text(canon(blind_obj))
    (out / "EXTERNAL_DEPENDENCY_MATRIX.json").write_text(canon(external_obj))
    (out / "OPERATOR_PRECONDITION_CHECKS.sh").write_text(check_sh())
    os.chmod(out / "OPERATOR_PRECONDITION_CHECKS.sh", 0o755)
    (out / "README.md").write_text(
        "# Owner/FP external-decision precondition packet export\n\n"
        "Generated locally by `scripts/owner_fp_externaldecision_preconditions.py export-packets`. "
        "The owner templates contain null hash slots only. They are not owner decisions, labels, "
        "attestations, external evidence or authorization. Filling hashes and passing a future "
        "shape check still would not authorize execution or evidence reliance.\n"
    )
    return {
        "schema": SCHEMA,
        "kind": "precondition_packets_export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "out": str(out),
        "files": sorted(p.name for p in out.iterdir()),
        "contains_no_owner_decision": True,
        "contains_no_attestation": True,
        "contains_no_external_evidence": True,
        "contains_no_human_label_or_adjudication": True,
        "executed_owner_review_or_external_action": False,
        "exit_code": 0,
    }


def _print(obj: dict[str, Any]) -> int:
    print(canon(obj), end="")
    return int(obj.get("exit_code", 1))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        nargs="?",
        choices=("build", "check", "verify", "manifest-template", "evaluate-manifest", "export-packets"),
        default="build",
    )
    parser.add_argument("--check", action="store_true", help="byte-check the committed artifacts")
    parser.add_argument("--owner-item")
    parser.add_argument("--option")
    parser.add_argument("--gate", choices=OWNER_GATES, default="execution_start")
    parser.add_argument("--manifest")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    command = "check" if args.check else args.command
    if command == "build":
        write()
        print(f"wrote {REPORT_REL}, {DOC_REL}, {README_REL} and {CHECK_SH_REL}; no owner, human or external action")
        return 0
    if command == "check":
        problems = check()
        for problem in problems:
            print(f"owner/FP external-decision preconditions: {problem}")
        if not problems:
            print(
                "owner/FP external-decision preconditions check: ok: artifacts current; no decision, label, "
                "attestation or external evidence"
            )
        return 1 if problems else 0
    if command == "verify":
        problems = verify()
        for problem in problems:
            print(f"owner/FP external-decision preconditions: {problem}")
        if not problems:
            print(
                "owner/FP external-decision preconditions verify: ok: hash refusal, dependency graph and "
                "negative controls hold; nothing executed"
            )
        return 1 if problems else 0
    objects, _pins = load_inputs()
    contract = objects["execution_barrier"]
    if command == "manifest-template":
        row = barrier._lookup_owner_row(contract, args.owner_item or "", args.option or "")
        if row is None:
            print(canon({
                "schema": SCHEMA,
                "kind": "owner_hash_manifest_template_refusal",
                "decision": DECISION,
                "generated_by": SCRIPT,
                "problem": "unknown owner item or option",
                "exit_code": 1,
            }), end="")
            return 1
        result = manifest_template(row, args.gate)
        result.update({
            "generated_by": SCRIPT,
            "decision": DECISION,
            "nulls_mean_absent_not_decided": True,
            "not_a_decision_or_evidence": True,
            "exit_code": 0,
        })
        return _print(result)
    if command == "evaluate-manifest":
        if not args.manifest:
            parser.error("evaluate-manifest needs --manifest <hash-only-manifest.json>")
        try:
            manifest = json.loads(Path(args.manifest).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            print(canon({
                "schema": SCHEMA,
                "kind": "owner_hash_manifest_shape_evaluation",
                "decision": DECISION,
                "generated_by": SCRIPT,
                "shape_complete": False,
                "problems": [{"code": "PM99", "what": f"manifest cannot be read as JSON: {exc}"}],
                "execution_authorized": False,
                "evidence_reliance_authorized": False,
                "writes": [],
                "exit_code": 1,
            }), end="")
            return 1
        return _print(evaluate_hash_manifest(contract, manifest))
    if command == "export-packets":
        if not args.out:
            parser.error("export-packets needs --out <new-empty-directory>")
        return _print(export_packets(Path(args.out)))
    return 2


if __name__ == "__main__":
    sys.exit(main())
