#!/usr/bin/env python3
"""Executable shape-only admission barriers for owner actions and blind FP review.

POST HOC (docs/DECISIONS.md D338). This script decides nothing. It writes no owner
decision file, supplies no attestation, fills no external-evidence slot, creates no
label or adjudication answer, reads no credential, contacts no network, uploads
nothing, publishes nothing and opens no pull request. It deepens the already
committed owner packets, blind-labeling workflow and human-packet cascade controls
into one executable, hash-only admission harness:

    uv run python scripts/owner_fp_execution_barrier_harness.py          # write artifacts
    uv run python scripts/owner_fp_execution_barrier_harness.py --check  # byte check + guards
    uv run python scripts/owner_fp_execution_barrier_harness.py verify   # read-only audit

    uv run python scripts/owner_fp_execution_barrier_harness.py evaluate-owner \
        --owner-item prereg_v3_push --option decline_push --gate execution_start \
        --actor owner --decision-file-sha256 <hex> \
        --slot <slot-id>=<evidence-sha256> --attestation <attestation-id>=<evidence-sha256>

    uv run python scripts/owner_fp_execution_barrier_harness.py evaluate-transition \
        --from-stage W00_no_review_started --to-stage W01_owner_decision \
        --actor owner --operation owner_decision

    uv run python scripts/owner_fp_execution_barrier_harness.py evaluate-cascade \
        --fixture-state C01_owner_file_only --refreshed <obligation-id>=<artifact-sha256>

The evaluators consume identifiers and SHA-256 strings only. A shape-complete answer
is not evidence, not authorization and never permission to execute: only the owner
and the named humans can create the underlying decision, attestations, labels or
external evidence. In this committed tree every one of those inputs remains absent.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/owner_fp_execution_barrier_harness.py"
SCHEMA = "malha-w26-owner-fp-execution-barrier-harness/1"
DECISION = "D338"
LANE = "owner-fp-externaldecision-evidence-endgame"
OUT_DIR = "results/v26_owner_fp_execution_barrier"
REPORT_REL = f"{OUT_DIR}/EXECUTION_BARRIER_HARNESS.json"
DOC_REL = "docs/OWNER_FP_EXECUTION_BARRIER_HARNESS.md"
README_REL = f"{OUT_DIR}/README.md"
REPORT = ROOT / REPORT_REL

INPUTS = {
    "endgame_binder": "results/v25_owner_fp_hf_endgame/ENDGAME_BINDER.json",
    "owner_packet": "results/owner_decision_execution_dossier/OPERATOR_EVIDENCE_PACKET.json",
    "owner_deepening": "results/owner_decision_execution_dossier/EXTERNAL_EVIDENCE_DEEPENING.json",
    "blind_workflow": "results/v23_fp_adjudication_blind_workflow/BLIND_WORKFLOW.json",
    "blind_cascade": "results/v23_fp_adjudication_blind_workflow/CONSEQUENCE_CASCADE.json",
    "humanpacket_cascade": "results/v24_fp_adjudication_humanpacket_ops/CASCADE_CONTROLS.json",
    "humanpacket_access": "results/v24_fp_adjudication_humanpacket_ops/PACKET_ACCESS_MATRIX.json",
    "humanpacket_custody": "results/v24_fp_adjudication_humanpacket_ops/PACKET_CUSTODY_CONTRACT.json",
}
EXPECTED_INPUT_DECISIONS = {
    "endgame_binder": "D335",
    "owner_packet": "D275",
    "owner_deepening": "D288",
    "blind_workflow": "D309",
    "blind_cascade": "D309",
    "humanpacket_cascade": "D323",
    "humanpacket_access": "D323",
    "humanpacket_custody": "D323",
}
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
OWNER_GATES = ("execution_start", "completion", "evidence_reliance")
SLOT_GATE_PHASES = {
    "execution_start": {"pre_execution"},
    "completion": {"pre_execution", "execution", "post_execution"},
    "evidence_reliance": {"pre_execution", "execution", "post_execution", "before_reliance"},
}
ALLOWED_TRANSITIONS = {
    ("W00_no_review_started", "W01_owner_decision"),
    ("W01_owner_decision", "W02_packet_issue_and_verification"),
    ("W02_packet_issue_and_verification", "W03_independent_blind_labeling"),
    ("W03_independent_blind_labeling", "W04_rater_return_validation_before_import"),
    ("W04_rater_return_validation_before_import", "W05_guarded_import"),
    ("W05_guarded_import", "W06_reconciliation_lock"),
    ("W06_reconciliation_lock", "W07_worksheet_open_and_check"),
    ("W07_worksheet_open_and_check", "W08_adjudication_branch_only_if_needed"),
    ("W07_worksheet_open_and_check", "W09_closure_and_seals"),
    ("W08_adjudication_branch_only_if_needed", "W09_closure_and_seals"),
    ("W09_closure_and_seals", "W10_consequence_refresh"),
}
STAGE_ACTORS = {
    "W00_no_review_started": {"program", "coordinator"},
    "W01_owner_decision": {"owner"},
    "W02_packet_issue_and_verification": {"coordinator", "first_rater", "second_rater"},
    "W03_independent_blind_labeling": {"first_rater", "second_rater"},
    "W04_rater_return_validation_before_import": {"coordinator", "program"},
    "W05_guarded_import": {"coordinator"},
    "W06_reconciliation_lock": {"coordinator"},
    "W07_worksheet_open_and_check": {"coordinator", "first_rater", "second_rater"},
    "W08_adjudication_branch_only_if_needed": {"adjudicator", "coordinator", "program"},
    "W09_closure_and_seals": {"coordinator", "program"},
    "W10_consequence_refresh": {"coordinator", "program"},
}
HUMAN_OPERATIONS = {"human_labeling", "human_reconciliation", "human_adjudication", "owner_decision"}
WRITE_OPERATIONS = {"packet_write", "guarded_import", "lock_write", "closure_write", "consequence_refresh"}


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def load_inputs() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    objects: dict[str, dict[str, Any]] = {}
    pins: dict[str, Any] = {}
    for role, rel in INPUTS.items():
        path = ROOT / rel
        if not path.is_file():
            raise SystemExit(f"missing committed upstream artifact: {rel}")
        raw = path.read_bytes()
        obj = json.loads(raw)
        objects[role] = obj
        pins[role] = {
            "path": rel,
            "sha256": sha_bytes(raw),
            "bytes": len(raw),
            "schema": obj.get("schema") or obj.get("_schema"),
            "decision": obj.get("decision"),
            "pin_meaning": "byte pin of a committed generated input; the input is not re-executed",
        }
    return objects, pins


def phased_slots(matrix_row: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return matrix_row.get("external_evidence_slots_by_phase") or {}


def slot_phase(matrix_row: dict[str, Any], slot_id: str) -> str:
    for phase, rows in phased_slots(matrix_row).items():
        if any(row.get("id") == slot_id for row in rows):
            return phase
    return "unclassified"


def owner_contracts(external: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for matrix in external.get("decision_matrix") or []:
        attestations = matrix.get("human_attestation_obligations") or []
        required_execution = [
            row["id"] for row in attestations if row.get("requirement") == "required_before_execution"
        ]
        required_reliance = [
            row["id"]
            for row in attestations
            if row.get("requirement") == "required_before_evidence_reliance"
        ]
        not_triggered = [
            row["id"] for row in attestations if row.get("requirement") == "not_triggered_by_this_option"
        ]
        slots_by_phase = {
            phase: [row.get("id") for row in rows]
            for phase, rows in sorted(phased_slots(matrix).items())
        }
        rows.append({
            "owner_item": matrix.get("owner_item"),
            "option": matrix.get("option"),
            "owner_question": matrix.get("owner_question"),
            "selected": matrix.get("selected"),
            "recommended": matrix.get("recommended"),
            "decision_file_path": (matrix.get("decision_file") or {}).get("path"),
            "decision_file_exists_now": (matrix.get("decision_file") or {}).get("exists"),
            "decision_template_command": (matrix.get("decision_file") or {}).get("template_command"),
            "external_effect_class": matrix.get("external_effect_class"),
            "frozen_or_guarded_surface_class": matrix.get("frozen_or_guarded_surface_class"),
            "rollback_truth_class": matrix.get("rollback_truth_class"),
            "slot_ids_in_sequence": matrix.get("external_evidence_slot_sequence") or [],
            "slot_ids_by_phase": slots_by_phase,
            "slot_statuses_now": {
                row.get("id"): row.get("status")
                for rows in phased_slots(matrix).values()
                for row in rows
            },
            "slot_captured_states_now": {
                row.get("id"): (row.get("captured_evidence") or {}).get("state")
                for rows in phased_slots(matrix).values()
                for row in rows
            },
            "execution_attestation_ids": required_execution,
            "reliance_attestation_ids": required_reliance,
            "not_triggered_attestation_ids": not_triggered,
            "attestation_statement_sha256": {
                row.get("id"): row.get("exact_statement_sha256") for row in attestations
            },
            "shape_rule": (
                "execution_start requires only pre_execution slots plus execution attestations; "
                "completion adds execution/post_execution slots; evidence_reliance adds before_reliance "
                "slots and reliance attestations; rollback_only slots are outside these gates"
            ),
        })
    return rows


def flatten_owner_slots(rows: list[dict[str, Any]]) -> list[str]:
    return [slot for row in rows for slot in row.get("slot_ids_in_sequence") or []]


def flatten_owner_atts(rows: list[dict[str, Any]]) -> list[str]:
    return [
        att
        for row in rows
        for att in row.get("execution_attestation_ids", []) + row.get("reliance_attestation_ids", [])
    ]


def owner_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    slots = flatten_owner_slots(rows)
    attestations = flatten_owner_atts(rows)
    phase_counts: dict[str, int] = {}
    for row in rows:
        for phase, ids in (row.get("slot_ids_by_phase") or {}).items():
            phase_counts[phase] = phase_counts.get(phase, 0) + len(ids)
    return {
        "owner_item_count": len({row.get("owner_item") for row in rows}),
        "option_row_count": len(rows),
        "external_slot_row_count": len(slots),
        "distinct_external_slot_count": len(set(slots)),
        "attestation_obligation_row_count": len(attestations),
        "distinct_attestation_count": len(set(attestations)),
        "selected_option_count": sum(1 for row in rows if row.get("selected") is not False),
        "recommended_option_count": sum(1 for row in rows if row.get("recommended") is not False),
        "decision_file_present_count": sum(1 for row in rows if row.get("decision_file_exists_now") is True),
        "slot_phase_row_counts": dict(sorted(phase_counts.items())),
        "state": "all_option_rows_unselected_unrecommended_all_decision_files_absent",
    }


def blind_contract(workflow: dict[str, Any]) -> dict[str, Any]:
    stages = workflow.get("stage_machine") or []
    return {
        "current_state": (workflow.get("current_tree_boundary") or {}).get("state_label"),
        "pre_label_state": (workflow.get("current_tree_boundary") or {}).get("pre_label_state"),
        "stage_count": len(stages),
        "stages": [
            {
                "stage": row.get("stage"),
                "actor": row.get("actor"),
                "executable_by_program": row.get("executable_by_program"),
                "gate": row.get("gate"),
                "precondition": row.get("precondition"),
                "write_count": len(row.get("writes") or []),
                "command_step_count": len(row.get("command_steps") or []),
            }
            for row in stages
        ],
        "allowed_transition_pairs": sorted([list(pair) for pair in ALLOWED_TRANSITIONS]),
        "transition_rules": [
            "a move must be one exact allowed pair; skipping gates and moving backward are refused",
            "W08 may be skipped only from W07 directly to W09 because adjudication is conditional",
            "a program may not perform a stage whose upstream row says the act is human",
            "human labeling, reconciliation, adjudication and owner-decision operations are never program operations",
            "write-shaped operations require explicit operator confirmation even after shape admission",
            "shape admission writes nothing and never authorizes execution",
        ],
    }


def cascade_contract(cascade: dict[str, Any]) -> dict[str, Any]:
    simulations = cascade.get("fixture_state_simulations") or []
    return {
        "current_state": cascade.get("current_state"),
        "cascade_ok": cascade.get("ok"),
        "fixture_states": [
            {
                "id": row.get("id"),
                "active_groups": row.get("active_groups") or [],
                "obligations": row.get("obligations") or [],
                "n_obligations": row.get("n_obligations"),
            }
            for row in simulations
        ],
        "refresh_command": cascade.get("refresh_command"),
        "never_automatic_scientific_consequences": cascade.get("scientific_consequences_never_automatic") or [],
        "rules": [
            "fixture-state obligations come from the committed D323 cascade controls",
            "a refreshed obligation is represented only as obligation-id equals artifact-sha256",
            "missing hashes or unknown obligation ids are refused",
            "even a shape-complete refresh set computes no label, owner decision or scientific consequence",
        ],
    }


def parse_hash_assignments(values: list[str] | None, what: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    out: dict[str, str] = {}
    problems: list[dict[str, Any]] = []
    for value in values or []:
        key, sep, digest = value.partition("=")
        if not sep or not key:
            problems.append({"code": "HA01", "what": f"{what} assignment is not id=sha256: {value!r}"})
            continue
        if key in out:
            problems.append({"code": "HA02", "what": f"{what} id is repeated: {key}"})
            continue
        if not HEX64.fullmatch(digest):
            problems.append({"code": "HA03", "what": f"{what} digest for {key} is not lowercase SHA-256 hex"})
            continue
        out[key] = digest
    return out, problems


def _lookup_owner_row(contract: dict[str, Any], owner_item: str, option: str) -> dict[str, Any] | None:
    for row in contract.get("owner_admission_contract", {}).get("option_rows") or []:
        if row.get("owner_item") == owner_item and row.get("option") == option:
            return row
    return None


def required_slots_for_gate(row: dict[str, Any], gate: str) -> list[str]:
    phases = SLOT_GATE_PHASES[gate]
    out: list[str] = []
    for phase in ("pre_execution", "execution", "post_execution", "before_reliance"):
        if phase in phases:
            out.extend((row.get("slot_ids_by_phase") or {}).get(phase) or [])
    return out


def evaluate_owner_admission(
    contract: dict[str, Any],
    owner_item: str,
    option: str,
    *,
    gate: str = "execution_start",
    actor: str = "owner",
    decision_file_sha256: str | None = None,
    supplied_slots: dict[str, str] | None = None,
    supplied_attestations: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Hash-only admission-shape evaluator; it writes nothing and authorizes nothing."""
    supplied_slots = supplied_slots or {}
    supplied_attestations = supplied_attestations or {}
    problems: list[dict[str, Any]] = []
    row = _lookup_owner_row(contract, owner_item, option)
    if row is None:
        known_items = sorted({
            r.get("owner_item") for r in contract.get("owner_admission_contract", {}).get("option_rows") or []
        })
        code = "OA01" if owner_item not in known_items else "OA02"
        problems.append({
            "code": code,
            "what": "unknown owner item" if code == "OA01" else "unknown option for the owner item",
        })
        required_slots: list[str] = []
        required_execution_atts: list[str] = []
        required_reliance_atts: list[str] = []
    else:
        required_execution_atts = row.get("execution_attestation_ids") or []
        if gate not in OWNER_GATES:
            required_slots = []
            required_reliance_atts = []
        else:
            required_slots = required_slots_for_gate(row, gate)
            if gate == "evidence_reliance":
                required_reliance_atts = row.get("reliance_attestation_ids") or []
            else:
                required_reliance_atts = []
    if gate not in OWNER_GATES:
        problems.append({"code": "OA00", "what": "unknown owner admission gate"})
    if actor != "owner":
        problems.append({"code": "OA03", "what": "the actor is not the owner"})
    if not decision_file_sha256 or not HEX64.fullmatch(decision_file_sha256):
        problems.append({"code": "OA04", "what": "decision-file SHA-256 is absent or malformed"})
    missing_slots = [slot for slot in required_slots if slot not in supplied_slots]
    valid_slot_ids = set(row.get("slot_ids_in_sequence") or []) if row else set()
    extra_slots = sorted(set(supplied_slots) - valid_slot_ids)
    malformed_slots = sorted(slot for slot, digest in supplied_slots.items() if not HEX64.fullmatch(digest))
    if missing_slots:
        problems.append({"code": "OA05", "what": "required external-slot hash ids are missing", "ids": missing_slots})
    if extra_slots:
        problems.append({"code": "OA06", "what": "supplied slot ids are outside this option", "ids": extra_slots})
    if malformed_slots:
        problems.append({"code": "OA07", "what": "supplied slot hashes are malformed", "ids": malformed_slots})
    required_atts = sorted(set(required_execution_atts) | set(required_reliance_atts))
    valid_atts = set((row or {}).get("execution_attestation_ids") or []) | set(
        (row or {}).get("reliance_attestation_ids") or []
    ) | set((row or {}).get("not_triggered_attestation_ids") or [])
    missing_atts = [att for att in required_atts if att not in supplied_attestations]
    extra_atts = sorted(set(supplied_attestations) - valid_atts)
    malformed_atts = sorted(att for att, digest in supplied_attestations.items() if not HEX64.fullmatch(digest))
    if missing_atts:
        problems.append({"code": "OA08", "what": "required attestation hash ids are missing", "ids": missing_atts})
    if extra_atts:
        problems.append({"code": "OA09", "what": "supplied attestation ids are outside this option", "ids": extra_atts})
    if malformed_atts:
        problems.append({"code": "OA10", "what": "supplied attestation hashes are malformed", "ids": malformed_atts})
    if row and row.get("decision_file_exists_now") is not False:
        problems.append({"code": "OA11", "what": "upstream row no longer says the decision file is absent"})
    shape_complete = not problems
    return {
        "schema": SCHEMA,
        "kind": "owner_action_admission_shape_evaluation",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "owner_item": owner_item,
        "option": option,
        "gate": gate,
        "actor": actor,
        "required_slot_ids": required_slots,
        "required_attestation_ids": required_atts,
        "supplied_slot_ids": sorted(supplied_slots),
        "supplied_attestation_ids": sorted(supplied_attestations),
        "shape_complete": shape_complete,
        "shape_state": "shape_complete_for_gate_not_execution_evidence" if shape_complete else "shape_incomplete_refused",
        "execution_authorized": False,
        "evidence_reliance_authorized": False,
        "problems": problems,
        "exit_code": 0 if shape_complete else 1,
        "writes": [],
        "meaning": (
            "a syntactic admission-shape check over ids and hashes only; it validates no decision, "
            "attestation, evidence content, human identity, timing or authorization"
        ),
    }


def evaluate_blind_transition(
    contract: dict[str, Any],
    from_stage: str,
    to_stage: str,
    *,
    actor: str,
    operation: str,
    operator_confirmed: bool = False,
) -> dict[str, Any]:
    stages = {
        row.get("stage"): row
        for row in contract.get("blind_adjudication_transition_contract", {}).get("stages") or []
    }
    problems: list[dict[str, Any]] = []
    if from_stage not in stages:
        problems.append({"code": "BT01", "what": "unknown from-stage"})
    if to_stage not in stages:
        problems.append({"code": "BT02", "what": "unknown to-stage"})
    if (from_stage, to_stage) not in ALLOWED_TRANSITIONS:
        problems.append({"code": "BT03", "what": "transition skips a gate, moves backward or is not an allowed pair"})
    allowed_actors = STAGE_ACTORS.get(to_stage, set())
    if actor not in allowed_actors:
        problems.append({"code": "BT04", "what": "actor is outside the role surface of the target stage"})
    target = stages.get(to_stage) or {}
    executable = target.get("executable_by_program")
    if actor == "program" and executable is False:
        problems.append({"code": "BT05", "what": "a program cannot perform the target human stage"})
    if operation in HUMAN_OPERATIONS and actor == "program":
        problems.append({"code": "BT06", "what": "a program cannot perform a human operation"})
    if operation in WRITE_OPERATIONS and not operator_confirmed:
        problems.append({"code": "BT07", "what": "write-shaped operation lacks explicit operator confirmation"})
    if operation not in HUMAN_OPERATIONS | WRITE_OPERATIONS | {"read_only_check", "dry_run", "archive_validation"}:
        problems.append({"code": "BT08", "what": "unknown operation class"})
    shape_complete = not problems
    return {
        "schema": SCHEMA,
        "kind": "blind_adjudication_transition_shape_evaluation",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "from_stage": from_stage,
        "to_stage": to_stage,
        "actor": actor,
        "operation": operation,
        "operator_confirmed": operator_confirmed,
        "shape_complete": shape_complete,
        "shape_state": "shape_complete_transition_not_review_evidence" if shape_complete else "shape_incomplete_refused",
        "execution_authorized": False,
        "problems": problems,
        "exit_code": 0 if shape_complete else 1,
        "writes": [],
        "meaning": "stage-shape checking only; no label, review file, adjudication or cascade write is created",
    }


def evaluate_cascade_refresh(
    contract: dict[str, Any],
    fixture_state: str,
    *,
    refreshed: dict[str, str] | None = None,
) -> dict[str, Any]:
    refreshed = refreshed or {}
    states = {
        row.get("id"): row
        for row in contract.get("humanpacket_cascade_control_contract", {}).get("fixture_states") or []
    }
    problems: list[dict[str, Any]] = []
    row = states.get(fixture_state)
    if row is None:
        problems.append({"code": "CC01", "what": "unknown fixture state"})
        required: list[str] = []
    else:
        required = row.get("obligations") or []
    missing = [ob for ob in required if ob not in refreshed]
    extra = sorted(set(refreshed) - set(required))
    malformed = sorted(ob for ob, digest in refreshed.items() if not HEX64.fullmatch(digest))
    if missing:
        problems.append({"code": "CC02", "what": "required refresh obligation hash ids are missing", "ids": missing})
    if extra:
        problems.append({"code": "CC03", "what": "refresh ids are outside the fixture-state obligations", "ids": extra})
    if malformed:
        problems.append({"code": "CC04", "what": "refresh artifact hashes are malformed", "ids": malformed})
    shape_complete = not problems
    return {
        "schema": SCHEMA,
        "kind": "humanpacket_cascade_refresh_shape_evaluation",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "fixture_state": fixture_state,
        "required_obligation_ids": required,
        "supplied_obligation_ids": sorted(refreshed),
        "shape_complete": shape_complete,
        "shape_state": "shape_complete_refresh_not_scientific_evidence" if shape_complete else "shape_incomplete_refused",
        "scientific_consequence_computed": False,
        "execution_authorized": False,
        "problems": problems,
        "exit_code": 0 if shape_complete else 1,
        "writes": [],
        "meaning": "cascade shape only; obligation hashes are not regenerated artifacts and science never becomes automatic",
    }


def synthetic_hex(seed: str) -> str:
    return hashlib.sha256(("synthetic-only-" + seed).encode()).hexdigest()


def complete_owner_inputs(row: dict[str, Any], gate: str) -> tuple[dict[str, str], dict[str, str]]:
    slots = {
        slot: synthetic_hex(f"slot-{row['owner_item']}-{row['option']}-{slot}")
        for slot in required_slots_for_gate(row, gate)
    }
    att_ids = list(row.get("execution_attestation_ids") or [])
    if gate == "evidence_reliance":
        att_ids += list(row.get("reliance_attestation_ids") or [])
    atts = {
        att: synthetic_hex(f"attestation-{row['owner_item']}-{row['option']}-{att}")
        for att in sorted(set(att_ids))
    }
    return slots, atts


def drills(contract: dict[str, Any]) -> list[dict[str, Any]]:
    rows = contract["owner_admission_contract"]["option_rows"]
    fp_row = next(row for row in rows if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters")
    prereg_row = next(row for row in rows if row["owner_item"] == "prereg_v3_push" and row["option"] == "decline_push")
    full_slots, full_atts = complete_owner_inputs(prereg_row, "execution_start")
    cascade_row = contract["humanpacket_cascade_control_contract"]["fixture_states"][1]
    full_refresh = {ob: synthetic_hex(f"refresh-{ob}") for ob in cascade_row["obligations"]}
    raw = [
        (
            "owner_execution_start_missing_everything_refused",
            evaluate_owner_admission(contract, "human_fp_adjudication", "two_raters", gate="execution_start"),
            ["OA04", "OA05", "OA08"],
        ),
        (
            "owner_execution_start_shape_complete_still_not_authorized",
            evaluate_owner_admission(
                contract,
                "prereg_v3_push",
                "decline_push",
                gate="execution_start",
                decision_file_sha256=synthetic_hex("decision-prereg-decline"),
                supplied_slots=full_slots,
                supplied_attestations=full_atts,
            ),
            [],
        ),
        (
            "owner_wrong_actor_refused",
            evaluate_owner_admission(
                contract,
                "prereg_v3_push",
                "decline_push",
                actor="program",
                decision_file_sha256=synthetic_hex("decision-prereg-decline"),
                supplied_slots=full_slots,
                supplied_attestations=full_atts,
            ),
            ["OA03"],
        ),
        (
            "owner_reliance_gate_requires_reliance_attestation",
            evaluate_owner_admission(
                contract,
                fp_row["owner_item"],
                fp_row["option"],
                gate="evidence_reliance",
                decision_file_sha256=synthetic_hex("decision-fp"),
                supplied_slots={slot: synthetic_hex(f"slot-{slot}") for slot in required_slots_for_gate(fp_row, "evidence_reliance")},
                supplied_attestations={
                    att: synthetic_hex(f"att-{att}") for att in fp_row["execution_attestation_ids"]
                },
            ),
            ["OA08"],
        ),
        (
            "blind_skip_to_labeling_refused",
            evaluate_blind_transition(
                contract,
                "W00_no_review_started",
                "W03_independent_blind_labeling",
                actor="first_rater",
                operation="human_labeling",
            ),
            ["BT03"],
        ),
        (
            "blind_program_labeling_refused",
            evaluate_blind_transition(
                contract,
                "W02_packet_issue_and_verification",
                "W03_independent_blind_labeling",
                actor="program",
                operation="human_labeling",
            ),
            ["BT04", "BT05", "BT06"],
        ),
        (
            "blind_conditional_adjudication_skip_shape_only",
            evaluate_blind_transition(
                contract,
                "W07_worksheet_open_and_check",
                "W09_closure_and_seals",
                actor="coordinator",
                operation="read_only_check",
            ),
            [],
        ),
        (
            "cascade_owner_file_without_refreshes_refused",
            evaluate_cascade_refresh(contract, "C01_owner_file_only"),
            ["CC02"],
        ),
        (
            "cascade_shape_complete_still_computes_no_science",
            evaluate_cascade_refresh(contract, cascade_row["id"], refreshed=full_refresh),
            [],
        ),
    ]
    out = []
    for ident, result, expected_codes in raw:
        observed = sorted({row.get("code") for row in result.get("problems") or []})
        out.append({
            "id": ident,
            "synthetic_in_memory_or_cli_shape_only": True,
            "expected_refusal_codes": expected_codes,
            "observed_refusal_codes": observed,
            "expected_zero_exit": not expected_codes,
            "observed_exit_code": result.get("exit_code"),
            "ok": observed == sorted(expected_codes) and result.get("exit_code") == (1 if expected_codes else 0),
            "execution_authorized": result.get("execution_authorized"),
            "scientific_consequence_computed": result.get("scientific_consequence_computed"),
            "writes": result.get("writes"),
        })
    return out


CONTROL_WHAT = {
    "execution_authorization_overclaim": "a drill is represented as authorizing execution",
    "owner_decision_overclaim": "an option row is represented as selected or its decision file present",
    "external_slot_filled_overclaim": "an upstream slot status is represented as filled",
    "attestation_supplied_overclaim": "an attestation obligation is erased from a required row",
    "label_or_review_overclaim": "the live blind-review boundary is represented as started",
    "science_automatic_overclaim": "a cascade drill is represented as computing a scientific consequence",
    "skip_gate_allowed": "a skipped blind-stage transition is added to the allowed pairs",
    "upstream_pin_broken": "an upstream pin digest no longer matches the committed artifact",
}


def mutation_report(report: dict[str, Any], kind: str) -> dict[str, Any]:
    bad = copy.deepcopy(report)
    if kind == "execution_authorization_overclaim":
        bad["synthetic_drills"][1]["execution_authorized"] = True
    elif kind == "owner_decision_overclaim":
        row = bad["owner_admission_contract"]["option_rows"][0]
        row["selected"] = True
        row["decision_file_exists_now"] = True
    elif kind == "external_slot_filled_overclaim":
        row = bad["owner_admission_contract"]["option_rows"][0]
        first = row["slot_ids_in_sequence"][0]
        row["slot_statuses_now"][first] = "filled_by_owner"
        row["slot_captured_states_now"][first] = "captured"
    elif kind == "attestation_supplied_overclaim":
        row = bad["owner_admission_contract"]["option_rows"][0]
        row["execution_attestation_ids"] = []
    elif kind == "label_or_review_overclaim":
        bad["blind_adjudication_transition_contract"]["pre_label_state"] = False
        bad["blind_adjudication_transition_contract"]["current_state"] = "human_review_started"
    elif kind == "science_automatic_overclaim":
        bad["synthetic_drills"][-1]["scientific_consequence_computed"] = True
    elif kind == "skip_gate_allowed":
        bad["blind_adjudication_transition_contract"]["allowed_transition_pairs"].append(
            ["W00_no_review_started", "W03_independent_blind_labeling"]
        )
    elif kind == "upstream_pin_broken":
        first = next(iter(bad["upstream_input_pins"].values()))
        first["sha256"] = "0" * 64
    else:
        raise AssertionError(kind)
    return bad


def validate_core(report: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    def err(what: str) -> None:
        errors.append(what)

    if report.get("schema") != SCHEMA:
        err("schema is not this harness schema")
    if report.get("decision") != DECISION:
        err("decision is not D338")
    if report.get("lane") != LANE:
        err("lane is not owner-fp-externaldecision-evidence-endgame")
    rows = (report.get("owner_admission_contract") or {}).get("option_rows") or []
    if len(rows) != 20:
        err("owner admission contract does not carry exactly twenty option rows")
    for row in rows:
        name = f"{row.get('owner_item')}/{row.get('option')}"
        if row.get("selected") is not False or row.get("recommended") is not False:
            err(f"{name}: an option is represented as selected or recommended")
        if row.get("decision_file_exists_now") is not False:
            err(f"{name}: a decision file is represented as present")
        if any(status != "unfilled_no_execution" for status in (row.get("slot_statuses_now") or {}).values()):
            err(f"{name}: an external evidence slot is represented as filled")
        if any(state != "absent_not_executed" for state in (row.get("slot_captured_states_now") or {}).values()):
            err(f"{name}: an external evidence capture is represented as present")
        if not row.get("execution_attestation_ids"):
            err(f"{name}: execution-attestation obligations are missing")
    summary = report.get("owner_admission_summary") or {}
    if summary.get("option_row_count") != len(rows):
        err("owner summary option count does not follow from rows")
    if summary.get("selected_option_count") != 0 or summary.get("recommended_option_count") != 0:
        err("owner summary no longer says zero selected/recommended options")
    if summary.get("decision_file_present_count") != 0:
        err("owner summary no longer says zero decision files")

    blind = report.get("blind_adjudication_transition_contract") or {}
    if blind.get("stage_count") != 11 or len(blind.get("stages") or []) != 11:
        err("blind transition contract does not carry all eleven stages")
    if blind.get("pre_label_state") is not True or blind.get("current_state") != "no_human_review_started":
        err("blind review is represented as started")
    pairs = {tuple(row) for row in blind.get("allowed_transition_pairs") or []}
    if pairs != ALLOWED_TRANSITIONS:
        err("allowed transition pairs do not exactly match the gate-preserving set")
    if ("W00_no_review_started", "W03_independent_blind_labeling") in pairs:
        err("a skip directly into blind labeling is allowed")

    cascade = report.get("humanpacket_cascade_control_contract") or {}
    if cascade.get("current_state") != "no_human_review_started" or cascade.get("cascade_ok") is not True:
        err("human-packet cascade is not bound as currently pre-label and green")
    if not cascade.get("never_automatic_scientific_consequences"):
        err("never-automatic scientific consequences are absent")

    for drill in report.get("synthetic_drills") or []:
        if drill.get("synthetic_in_memory_or_cli_shape_only") is not True:
            err(f"drill {drill.get('id')} is not marked synthetic/shape-only")
        if drill.get("execution_authorized") is not False:
            err(f"drill {drill.get('id')} overclaims execution authorization")
        if drill.get("scientific_consequence_computed") not in (None, False):
            err(f"drill {drill.get('id')} computes a scientific consequence")
        if drill.get("writes") != []:
            err(f"drill {drill.get('id')} writes")
        if drill.get("ok") is not True:
            err(f"drill {drill.get('id')} did not produce its expected shape outcome")

    pins = report.get("upstream_input_pins") or {}
    if sorted(pins) != sorted(INPUTS):
        err("upstream pin roles do not exactly match the harness inputs")
    for role, pin in pins.items():
        if pin.get("path") != INPUTS.get(role):
            err(f"upstream pin {role} names the wrong path")
        if pin.get("decision") != EXPECTED_INPUT_DECISIONS.get(role):
            err(f"upstream pin {role} names the wrong decision")
        if not HEX64.fullmatch(str(pin.get("sha256", ""))):
            err(f"upstream pin {role} is not one SHA-256 digest")

    non_actions = report.get("non_actions") or {}
    if not non_actions or not all(value is False for value in non_actions.values()):
        err("at least one forbidden action flag is not false")
    return errors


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


def negative_controls(report_without_controls: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for kind in sorted(CONTROL_WHAT):
        bad = mutation_report(report_without_controls, kind)
        problems = validate_core(bad)
        if kind == "upstream_pin_broken":
            problems.extend(pin_problems(bad))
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
    owner_rows = owner_contracts(objects["owner_deepening"])
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "post_hoc": True,
        "status": "executable_shape_only_barriers_current_no_owner_or_human_action",
        "artifact_meaning": (
            "executable admission, transition and cascade shape controls over existing open owner/FP "
            "evidence machinery; not a decision, attestation, label, external-evidence capture, review, "
            "validation receipt, release action or authorization"
        ),
        "upstream_input_pins": pins,
        "owner_admission_contract": {
            "gates": list(OWNER_GATES),
            "gate_slot_phases": {gate: sorted(phases) for gate, phases in SLOT_GATE_PHASES.items()},
            "option_rows": owner_rows,
            "input_shape": {
                "slot": "slot-id=lowercase-sha256-of-future-evidence-object",
                "attestation": "attestation-id=lowercase-sha256-of-future-attestation-object",
                "decision_file_sha256": "lowercase sha256 hex of the owner-written decision file bytes",
                "content_never_read_or_committed_by_this_harness": True,
            },
        },
        "owner_admission_summary": owner_summary(owner_rows),
        "blind_adjudication_transition_contract": blind_contract(objects["blind_workflow"]),
        "humanpacket_cascade_control_contract": cascade_contract(objects["humanpacket_cascade"]),
        "non_actions": {
            "owner_decision_written": False,
            "option_selected_or_recommended": False,
            "attestation_supplied_or_filled": False,
            "external_evidence_slot_captured": False,
            "human_label_created": False,
            "adjudication_answer_created": False,
            "review_started": False,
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
            "evaluators_are_shape_only_and_write_nothing": True,
            "upstream_cascades_are_pinned_not_reexecuted": True,
            "identifiers_and_hashes_are_not_evidence_content": True,
        },
    }
    report["synthetic_drills"] = drills(report)
    report["negative_controls"] = negative_controls(report)
    return report


def pin_problems(report: dict[str, Any]) -> list[str]:
    problems = []
    for role, pin in (report.get("upstream_input_pins") or {}).items():
        path = ROOT / str(pin.get("path"))
        if not path.is_file():
            problems.append(f"upstream artifact for {role} is absent")
            continue
        if sha_file(path) != pin.get("sha256"):
            problems.append(f"upstream artifact for {role} no longer has the pinned SHA-256")
        if path.stat().st_size != pin.get("bytes"):
            problems.append(f"upstream artifact for {role} no longer has the pinned byte count")
    return problems


def scan_secrets(obj: Any) -> list[str]:
    text = obj if isinstance(obj, str) else canon(obj)
    return sorted({m.group(0)[:12] + "…" for m in SECRET_SHAPE.finditer(text)})


def render(report: dict[str, Any]) -> str:
    summary = report["owner_admission_summary"]
    blind = report["blind_adjudication_transition_contract"]
    cascade = report["humanpacket_cascade_control_contract"]
    lines = [
        "# Owner/FP execution barrier harness",
        "",
        "Generated by `scripts/owner_fp_execution_barrier_harness.py` (D338). This is executable shape-only control machinery over committed owner and blind-adjudication packets. It makes no owner decision, selects or recommends no option, supplies no attestation, captures no external evidence, creates no human label or adjudication answer, reads no credential, contacts no network, uploads nothing, publishes nothing and opens no pull request.",
        "",
        "## Owner admission shape",
        "",
        "| measure | generated value |",
        "|---|---:|",
        f"| owner items | {summary['owner_item_count']} |",
        f"| owner option rows | {summary['option_row_count']} |",
        f"| distinct external slots | {summary['distinct_external_slot_count']} |",
        f"| distinct attestations | {summary['distinct_attestation_count']} |",
        f"| selected options | {summary['selected_option_count']} |",
        f"| recommended options | {summary['recommended_option_count']} |",
        f"| decision files present | {summary['decision_file_present_count']} |",
        "",
        "The evaluator is phase-aware: `execution_start` requires pre-execution slots and execution attestations; `completion` adds execution/post-execution slots; `evidence_reliance` adds before-reliance slots and reliance attestations. Rollback-only slots are not silently promoted into those gates. Inputs are `id=sha256` assignments only; the harness neither reads nor commits evidence content.",
        "",
        "## Blind adjudication transitions",
        "",
        f"* current live state: `{blind['current_state']}`",
        f"* pre-label: `{blind['pre_label_state']}`",
        f"* stages carried: `{blind['stage_count']}`",
        f"* allowed transition pairs: `{len(blind['allowed_transition_pairs'])}`",
        "",
        "The allowed-pair evaluator refuses skipping gates, moving backward, program performance of human operations and unconfirmed write-shaped operations. W07 may move either into the conditional adjudication branch or directly to closure when that branch is not needed. Shape admission writes nothing and authorizes nothing.",
        "",
        "## Human-packet cascade controls",
        "",
        f"* current cascade state: `{cascade['current_state']}`",
        f"* fixture states carried: `{len(cascade['fixture_states'])}`",
        f"* refresh command: `{cascade['refresh_command']}`",
        "",
        "A future refresh claim is represented only as an obligation id plus lowercase SHA-256. Missing, extra or malformed hash assignments are refused. Even a complete shape computes no scientific consequence.",
        "",
        "## Synthetic drills and negative controls",
        "",
        "| row | count |",
        "|---|---:|",
        f"| synthetic drills | {len(report['synthetic_drills'])} |",
        f"| negative controls | {len(report['negative_controls'])} |",
        "",
        "Every drill is synthetic and shape-only. Every negative control is an in-memory mutation and must be rejected. No drill writes a decision, label, attestation, review file or evidence capture.",
        "",
        "## Commands",
        "",
        "```sh",
        "uv run python scripts/owner_fp_execution_barrier_harness.py --check",
        "uv run python scripts/owner_fp_execution_barrier_harness.py verify",
        "uv run python scripts/owner_fp_execution_barrier_harness.py evaluate-owner --owner-item prereg_v3_push --option decline_push --gate execution_start",
        "uv run python scripts/owner_fp_execution_barrier_harness.py evaluate-transition --from-stage W00_no_review_started --to-stage W01_owner_decision --actor owner --operation owner_decision",
        "uv run python scripts/owner_fp_execution_barrier_harness.py evaluate-cascade --fixture-state C01_owner_file_only",
        "```",
        "",
    ]
    return "\n".join(lines)


def readme(report: dict[str, Any]) -> str:
    return (
        "# Owner/FP execution barrier harness artifacts\n\n"
        "Generated by `scripts/owner_fp_execution_barrier_harness.py` under D338. "
        "`EXECUTION_BARRIER_HARNESS.json` binds the committed owner-option, external-slot, "
        "attestation, blind-stage and human-packet cascade contracts into executable hash-only "
        "shape evaluators. The artifacts are not decisions, labels, attestations, external "
        "evidence, review output, validation receipts or authorization.\n\n"
        f"Synthetic drills: {len(report['synthetic_drills'])}; negative controls: "
        f"{len(report['negative_controls'])}. Every drill writes nothing and every control is "
        "an in-memory mutation required to be rejected.\n"
    )


def files() -> dict[str, str]:
    report = build()
    return {
        REPORT_REL: canon(report),
        DOC_REL: render(report),
        README_REL: readme(report),
    }


def write() -> None:
    for rel, text in files().items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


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
    return sorted(set(problems))


def verify() -> list[str]:
    problems = check()
    report = json.loads((ROOT / REPORT_REL).read_text()) if (ROOT / REPORT_REL).is_file() else build()
    for row in report.get("synthetic_drills") or []:
        if row.get("ok") is not True:
            problems.append(f"synthetic drill {row.get('id')} did not hold")
    return sorted(set(problems))


def _print_eval(result: dict[str, Any]) -> int:
    print(canon(result), end="")
    return int(result.get("exit_code", 1))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=("build", "check", "verify", "evaluate-owner", "evaluate-transition", "evaluate-cascade"), default="build")
    parser.add_argument("--check", action="store_true", help="byte-check the committed artifacts")
    parser.add_argument("--owner-item")
    parser.add_argument("--option")
    parser.add_argument("--gate", choices=OWNER_GATES, default="execution_start")
    parser.add_argument("--actor", default="owner")
    parser.add_argument("--decision-file-sha256")
    parser.add_argument("--slot", action="append", default=[])
    parser.add_argument("--attestation", action="append", default=[])
    parser.add_argument("--from-stage")
    parser.add_argument("--to-stage")
    parser.add_argument("--operation", default="read_only_check")
    parser.add_argument("--operator-confirmed", action="store_true")
    parser.add_argument("--fixture-state")
    parser.add_argument("--refreshed", action="append", default=[])
    args = parser.parse_args(argv)
    command = "check" if args.check else args.command
    if command == "build":
        write()
        print(f"wrote {REPORT_REL}, {DOC_REL} and {README_REL}; no owner or human action")
        return 0
    if command in {"evaluate-owner", "evaluate-transition", "evaluate-cascade"}:
        contract = build()
        if command == "evaluate-owner":
            slots, slot_problems = parse_hash_assignments(args.slot, "slot")
            atts, att_problems = parse_hash_assignments(args.attestation, "attestation")
            result = evaluate_owner_admission(
                contract,
                args.owner_item or "",
                args.option or "",
                gate=args.gate,
                actor=args.actor,
                decision_file_sha256=args.decision_file_sha256,
                supplied_slots=slots,
                supplied_attestations=atts,
            )
            result["problems"] = slot_problems + att_problems + result["problems"]
            if result["problems"]:
                result["shape_complete"] = False
                result["shape_state"] = "shape_incomplete_refused"
                result["exit_code"] = 1
            return _print_eval(result)
        if command == "evaluate-transition":
            result = evaluate_blind_transition(
                contract,
                args.from_stage or "",
                args.to_stage or "",
                actor=args.actor,
                operation=args.operation,
                operator_confirmed=args.operator_confirmed,
            )
            return _print_eval(result)
        refreshed, refresh_problems = parse_hash_assignments(args.refreshed, "refresh")
        result = evaluate_cascade_refresh(contract, args.fixture_state or "", refreshed=refreshed)
        result["problems"] = refresh_problems + result["problems"]
        if result["problems"]:
            result["shape_complete"] = False
            result["shape_state"] = "shape_incomplete_refused"
            result["exit_code"] = 1
        return _print_eval(result)
    problems = check() if command == "check" else verify()
    if problems:
        for problem in problems:
            print(f"owner-fp-execution-barrier: {problem}")
        return 1
    print(
        f"owner-fp-execution-barrier {command}: current; no decision, label, attestation, "
        "external evidence, review, upload, publication or authorization"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
