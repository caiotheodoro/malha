#!/usr/bin/env python3
"""Endgame orchestration over the open owner/FP evidence machinery.

POST HOC (docs/DECISIONS.md D351). This script decides nothing. It writes no
owner decision file, supplies no attestation, fills no external-evidence slot,
creates no label or adjudication answer, reads no credential, contacts no
network, uploads nothing, publishes nothing and opens no pull request. It
deepens the D344 shape-only execution barrier into an executable endgame
orchestration layer:

    uv run python scripts/owner_fp_endgame_orchestration.py          # write artifacts
    uv run python scripts/owner_fp_endgame_orchestration.py --check  # byte check + guards
    uv run python scripts/owner_fp_endgame_orchestration.py verify   # read-only audit

    uv run python scripts/owner_fp_endgame_orchestration.py simulate-owner \
        --owner-item human_fp_adjudication --option two_raters --gate execution_start

    uv run python scripts/owner_fp_endgame_orchestration.py simulate-blind-route \
        --adjudication-required

    uv run python scripts/owner_fp_endgame_orchestration.py export-cards --out <new-dir>

The simulations use deterministic synthetic hashes inside memory only. They are
shape drills, not evidence. The operator cards contain placeholders for hashes
that only the owner or named humans can ever supply. A shape-complete drill is
not execution authorization, evidence reliance authorization, a scientific
consequence or permission to write. In this committed tree every owner decision,
attestation, external-evidence capture, human label and adjudication remains
absent.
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
import owner_fp_execution_barrier_harness as barrier

SCRIPT = "scripts/owner_fp_endgame_orchestration.py"
SCHEMA = "malha-w27-owner-fp-endgame-orchestration/1"
DECISION = "D351"
LANE = "owner-fp-externaldecision-evidence-endgame"
OUT_DIR = "results/v27_owner_fp_endgame_orchestration"
REPORT_REL = f"{OUT_DIR}/ENDGAME_ORCHESTRATION.json"
DOC_REL = "docs/OWNER_FP_ENDGAME_ORCHESTRATION.md"
README_REL = f"{OUT_DIR}/README.md"
CHECK_SH_REL = f"{OUT_DIR}/OPERATOR_PACKET_CHECKS.sh"
REPORT = ROOT / REPORT_REL
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)

OWNER_GATES = barrier.OWNER_GATES
NO_ADJUDICATION_ROUTE = [
    ("W00_no_review_started", "W01_owner_decision", "owner", "owner_decision"),
    ("W01_owner_decision", "W02_packet_issue_and_verification", "coordinator", "dry_run"),
    ("W02_packet_issue_and_verification", "W03_independent_blind_labeling", "first_rater", "human_labeling"),
    ("W03_independent_blind_labeling", "W04_rater_return_validation_before_import", "coordinator", "archive_validation"),
    ("W04_rater_return_validation_before_import", "W05_guarded_import", "coordinator", "dry_run"),
    ("W05_guarded_import", "W06_reconciliation_lock", "coordinator", "dry_run"),
    ("W06_reconciliation_lock", "W07_worksheet_open_and_check", "coordinator", "read_only_check"),
    ("W07_worksheet_open_and_check", "W09_closure_and_seals", "coordinator", "dry_run"),
    ("W09_closure_and_seals", "W10_consequence_refresh", "coordinator", "dry_run"),
]
ADJUDICATION_ROUTE = [
    *NO_ADJUDICATION_ROUTE[:7],
    ("W07_worksheet_open_and_check", "W08_adjudication_branch_only_if_needed", "adjudicator", "human_adjudication"),
    ("W08_adjudication_branch_only_if_needed", "W09_closure_and_seals", "coordinator", "dry_run"),
    ("W09_closure_and_seals", "W10_consequence_refresh", "coordinator", "dry_run"),
]


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_text(text: str) -> str:
    return sha_bytes(text.encode())


def load_barrier() -> tuple[dict[str, Any], dict[str, Any]]:
    path = ROOT / barrier.REPORT_REL
    if not path.is_file():
        raise SystemExit(f"missing committed upstream artifact: {barrier.REPORT_REL}")
    raw = path.read_bytes()
    committed = json.loads(raw)
    rebuilt = barrier.build()
    if committed != rebuilt:
        raise SystemExit(
            f"upstream {barrier.REPORT_REL} is stale; repair it with {barrier.SCRIPT}, never by hand"
        )
    pin = {
        "path": barrier.REPORT_REL,
        "sha256": sha_bytes(raw),
        "bytes": len(raw),
        "schema": committed.get("schema"),
        "decision": committed.get("decision"),
        "generated_by": committed.get("generated_by"),
        "pin_meaning": "byte pin of the committed D344 barrier artifact orchestrated here",
    }
    return committed, pin


def compact_owner_eval(result: dict[str, Any], row: dict[str, Any], gate: str, synthetic: bool) -> dict[str, Any]:
    return {
        "owner_item": row["owner_item"],
        "option": row["option"],
        "gate": gate,
        "synthetic_in_memory_inputs": synthetic,
        "shape_complete": result.get("shape_complete"),
        "exit_code": result.get("exit_code"),
        "problem_codes": sorted({p.get("code") for p in result.get("problems") or []}),
        "required_slot_count": len(result.get("required_slot_ids") or []),
        "required_attestation_count": len(result.get("required_attestation_ids") or []),
        "execution_authorized": result.get("execution_authorized"),
        "evidence_reliance_authorized": result.get("evidence_reliance_authorized"),
        "write_count": len(result.get("writes") or []),
    }


def owner_synthetic_matrix(contract: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for row in contract["owner_admission_contract"]["option_rows"]:
        for gate in OWNER_GATES:
            slots, atts = barrier.complete_owner_inputs(row, gate)
            result = barrier.evaluate_owner_admission(
                contract,
                row["owner_item"],
                row["option"],
                gate=gate,
                decision_file_sha256=barrier.synthetic_hex(
                    f"orchestration-decision-{row['owner_item']}-{row['option']}"
                ),
                supplied_slots=slots,
                supplied_attestations=atts,
            )
            rows.append(compact_owner_eval(result, row, gate, True))
    return {
        "meaning": (
            "every owner option at every admission gate with deterministic synthetic hashes; "
            "shape completeness only, never evidence or authorization"
        ),
        "row_count": len(rows),
        "shape_complete_count": sum(1 for row in rows if row["shape_complete"] is True),
        "execution_authorized_count": sum(1 for row in rows if row["execution_authorized"] is not False),
        "evidence_reliance_authorized_count": sum(
            1 for row in rows if row["evidence_reliance_authorized"] is not False
        ),
        "write_count": sum(row["write_count"] for row in rows),
        "rows": rows,
    }


def owner_insufficiency_matrix(contract: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for row in contract["owner_admission_contract"]["option_rows"]:
        result = barrier.evaluate_owner_admission(
            contract,
            row["owner_item"],
            row["option"],
            gate="execution_start",
        )
        missing_slots = []
        missing_atts = []
        for problem in result.get("problems") or []:
            if problem.get("code") == "OA05":
                missing_slots = problem.get("ids") or []
            if problem.get("code") == "OA08":
                missing_atts = problem.get("ids") or []
        rows.append({
            "owner_item": row["owner_item"],
            "option": row["option"],
            "gate": "execution_start",
            "shape_complete": result.get("shape_complete"),
            "exit_code": result.get("exit_code"),
            "problem_codes": sorted({p.get("code") for p in result.get("problems") or []}),
            "missing_decision_file_hash": any(
                p.get("code") == "OA04" for p in result.get("problems") or []
            ),
            "missing_slot_ids": missing_slots,
            "missing_attestation_ids": missing_atts,
            "execution_authorized": result.get("execution_authorized"),
            "write_count": len(result.get("writes") or []),
        })
    return {
        "meaning": "the same twenty options with nothing supplied: the current tree remains refused",
        "row_count": len(rows),
        "refused_count": sum(1 for row in rows if row["shape_complete"] is not True),
        "rows": rows,
    }


def slot_phase_monotonicity(contract: dict[str, Any]) -> dict[str, Any]:
    violations = []
    rows = []
    for row in contract["owner_admission_contract"]["option_rows"]:
        seq = [set(barrier.required_slots_for_gate(row, gate)) for gate in OWNER_GATES]
        rollback = set((row.get("slot_ids_by_phase") or {}).get("rollback_only") or [])
        row_bad = []
        if not seq[0] <= seq[1] <= seq[2]:
            row_bad.append("gate requirement sets are not monotone")
        if rollback & set().union(*seq):
            row_bad.append("rollback_only slot appears in a forward gate")
        if row_bad:
            violations.append({"owner_item": row["owner_item"], "option": row["option"], "problems": row_bad})
        rows.append({
            "owner_item": row["owner_item"],
            "option": row["option"],
            "execution_start_slot_count": len(seq[0]),
            "completion_slot_count": len(seq[1]),
            "evidence_reliance_slot_count": len(seq[2]),
            "rollback_only_slot_count": len(rollback),
            "execution_start_slot_ids": sorted(seq[0]),
            "completion_slot_ids": sorted(seq[1]),
            "evidence_reliance_slot_ids": sorted(seq[2]),
            "rollback_only_slot_ids": sorted(rollback),
            "monotone": not row_bad,
        })
    return {
        "rule": "execution_start slots subset completion slots subset evidence_reliance slots; rollback_only stays outside",
        "checked_option_count": len(rows),
        "violations": violations,
        "rows": rows,
    }


def simulate_blind_route(contract: dict[str, Any], adjudication_required: bool) -> dict[str, Any]:
    route = ADJUDICATION_ROUTE if adjudication_required else NO_ADJUDICATION_ROUTE
    steps = []
    for from_stage, to_stage, actor, operation in route:
        result = barrier.evaluate_blind_transition(
            contract,
            from_stage,
            to_stage,
            actor=actor,
            operation=operation,
        )
        steps.append({
            "from_stage": from_stage,
            "to_stage": to_stage,
            "actor": actor,
            "operation": operation,
            "shape_complete": result.get("shape_complete"),
            "exit_code": result.get("exit_code"),
            "problem_codes": sorted({p.get("code") for p in result.get("problems") or []}),
            "execution_authorized": result.get("execution_authorized"),
            "write_count": len(result.get("writes") or []),
        })
    return {
        "kind": "blind_adjudication_route_shape_simulation",
        "adjudication_required": adjudication_required,
        "synthetic_shape_only": True,
        "step_count": len(steps),
        "all_steps_shape_complete": all(step["shape_complete"] is True for step in steps),
        "execution_authorized_count": sum(1 for step in steps if step["execution_authorized"] is not False),
        "write_count": sum(step["write_count"] for step in steps),
        "steps": steps,
        "meaning": "a route-shape rehearsal over stage names and roles only; no human label or adjudication content exists",
    }


def negative_transition_drills(contract: dict[str, Any]) -> list[dict[str, Any]]:
    raw = [
        (
            "skip_owner_and_packet_gates",
            ("W00_no_review_started", "W03_independent_blind_labeling", "first_rater", "human_labeling", False),
            ["BT03"],
        ),
        (
            "program_cannot_label",
            ("W02_packet_issue_and_verification", "W03_independent_blind_labeling", "program", "human_labeling", False),
            ["BT04", "BT05", "BT06"],
        ),
        (
            "write_needs_operator_confirmation",
            ("W09_closure_and_seals", "W10_consequence_refresh", "coordinator", "consequence_refresh", False),
            ["BT07"],
        ),
        (
            "backward_transition_refused",
            ("W09_closure_and_seals", "W07_worksheet_open_and_check", "coordinator", "read_only_check", False),
            ["BT03"],
        ),
        (
            "first_rater_cannot_adjudicate",
            ("W07_worksheet_open_and_check", "W08_adjudication_branch_only_if_needed", "first_rater", "human_adjudication", False),
            ["BT04"],
        ),
    ]
    rows = []
    for ident, (src, dst, actor, operation, confirmed), expected in raw:
        result = barrier.evaluate_blind_transition(
            contract,
            src,
            dst,
            actor=actor,
            operation=operation,
            operator_confirmed=confirmed,
        )
        observed = sorted({p.get("code") for p in result.get("problems") or []})
        rows.append({
            "id": ident,
            "expected_refusal_codes": sorted(expected),
            "observed_refusal_codes": observed,
            "ok": observed == sorted(expected) and result.get("exit_code") == 1,
            "execution_authorized": result.get("execution_authorized"),
            "write_count": len(result.get("writes") or []),
        })
    return rows


def compact_cascade_eval(state: dict[str, Any], result: dict[str, Any], supplied: bool) -> dict[str, Any]:
    return {
        "fixture_state": state["id"],
        "obligation_count": len(state.get("obligations") or []),
        "supplied_synthetic_refresh_hashes": supplied,
        "shape_complete": result.get("shape_complete"),
        "exit_code": result.get("exit_code"),
        "problem_codes": sorted({p.get("code") for p in result.get("problems") or []}),
        "scientific_consequence_computed": result.get("scientific_consequence_computed"),
        "execution_authorized": result.get("execution_authorized"),
        "write_count": len(result.get("writes") or []),
    }


def cascade_orchestration(contract: dict[str, Any]) -> dict[str, Any]:
    states = contract["humanpacket_cascade_control_contract"]["fixture_states"]
    rows = []
    for state in states:
        empty = barrier.evaluate_cascade_refresh(contract, state["id"])
        refreshed = {
            obligation: barrier.synthetic_hex(f"orchestration-refresh-{obligation}")
            for obligation in state.get("obligations") or []
        }
        full = barrier.evaluate_cascade_refresh(contract, state["id"], refreshed=refreshed)
        rows.append({
            "fixture_state": state["id"],
            "active_groups": state.get("active_groups") or [],
            "obligation_ids": state.get("obligations") or [],
            "empty_evaluation": compact_cascade_eval(state, empty, False),
            "synthetic_complete_evaluation": compact_cascade_eval(state, full, True),
        })
    violations = []
    previous: set[str] = set()
    for row in rows:
        current = set(row["obligation_ids"])
        if not previous <= current:
            violations.append({
                "fixture_state": row["fixture_state"],
                "missing_carried_obligations": sorted(previous - current),
            })
        previous = current
    return {
        "meaning": "all fixture-state cascade obligation shapes; complete synthetic hashes still compute no science",
        "fixture_state_count": len(rows),
        "monotonic_obligation_rule": "once an obligation appears in the ordered fixture states it is carried forward",
        "monotonicity_violations": violations,
        "scientific_consequence_computed_count": sum(
            1
            for row in rows
            for side in ("empty_evaluation", "synthetic_complete_evaluation")
            if row[side]["scientific_consequence_computed"] is not False
        ),
        "rows": rows,
    }


def shell_quote_always(parts: list[str]) -> str:
    return " ".join("'" + part.replace("'", "'\\''") + "'" for part in parts)


def owner_eval_template(row: dict[str, Any], gate: str) -> str:
    parts = [
        "uv", "run", "python", barrier.SCRIPT, "evaluate-owner",
        "--owner-item", row["owner_item"],
        "--option", row["option"],
        "--gate", gate,
        "--actor", "owner",
        "--decision-file-sha256", "<lowercase-sha256-of-owner-decision-file>",
    ]
    for slot in barrier.required_slots_for_gate(row, gate):
        parts.extend(["--slot", f"{slot}=<lowercase-sha256-of-evidence-for-{slot}>"])
    attestations = list(row.get("execution_attestation_ids") or [])
    if gate == "evidence_reliance":
        attestations += list(row.get("reliance_attestation_ids") or [])
    for attestation in sorted(set(attestations)):
        parts.extend(["--attestation", f"{attestation}=<lowercase-sha256-of-attestation-{attestation}>"])
    return shell_quote_always(parts)


def owner_cards(contract: dict[str, Any]) -> list[dict[str, Any]]:
    cards = []
    for row in contract["owner_admission_contract"]["option_rows"]:
        cards.append({
            "id": f"{row['owner_item']}__{row['option']}",
            "owner_item": row["owner_item"],
            "option": row["option"],
            "owner_question": row.get("owner_question"),
            "external_effect_class": row.get("external_effect_class"),
            "frozen_or_guarded_surface_class": row.get("frozen_or_guarded_surface_class"),
            "rollback_truth_class": row.get("rollback_truth_class"),
            "decision_file_path": row.get("decision_file_path"),
            "decision_template_command": row.get("decision_template_command"),
            "required_slots_by_gate": {
                gate: barrier.required_slots_for_gate(row, gate) for gate in OWNER_GATES
            },
            "required_attestations": {
                "execution": row.get("execution_attestation_ids") or [],
                "evidence_reliance": row.get("reliance_attestation_ids") or [],
                "not_triggered_by_this_option": row.get("not_triggered_attestation_ids") or [],
            },
            "shape_check_command_templates": {
                gate: owner_eval_template(row, gate) for gate in OWNER_GATES
            },
            "operator_fill_sequence": [
                "the owner alone writes the decision file outside this repository or through the already committed owner route",
                "the operator hashes bytes locally and substitutes lowercase SHA-256 placeholders; no content is pasted into the card",
                "run the shape-check template only after every required slot and attestation hash exists",
                "a zero exit is shape completeness only and still does not authorize execution or evidence reliance",
            ],
            "contains_no_owner_decision": True,
            "contains_no_attestation": True,
            "contains_no_external_evidence": True,
            "contains_no_human_label_or_adjudication": True,
            "executable_owner_action": False,
        })
    return cards


def blind_route_cards() -> dict[str, Any]:
    def route_card(name: str, route: list[tuple[str, str, str, str]], adjudication_required: bool) -> dict[str, Any]:
        return {
            "id": name,
            "adjudication_required": adjudication_required,
            "stage_sequence": [route[0][0], *[dst for _src, dst, _actor, _operation in route]],
            "transition_count": len(route),
            "transitions": [
                {"from_stage": src, "to_stage": dst, "actor": actor, "operation_shape": operation}
                for src, dst, actor, operation in route
            ],
            "operator_rules": [
                "the coordinator does not show key.csv, truth files, another rater's sheet or the adjudication key to a blind rater",
                "write-shaped operations require explicit operator confirmation outside this shape layer",
                "W08 is conditional and is entered only when the locked worksheet says adjudication is needed",
                "no generated program may perform human labeling, reconciliation, adjudication or the owner decision",
            ],
            "contains_no_human_label_or_adjudication": True,
            "executable_review_action": False,
        }
    return {
        "no_adjudication_needed": route_card("no_adjudication_needed", NO_ADJUDICATION_ROUTE, False),
        "adjudication_required": route_card("adjudication_required", ADJUDICATION_ROUTE, True),
    }


def check_sh() -> str:
    return """#!/bin/sh
# Generated by scripts/owner_fp_endgame_orchestration.py (D351); do not edit.
# This is a verification packet only. It makes no owner decision, writes no label,
# supplies no attestation and captures no external evidence.
set -eu
uv run python scripts/owner_fp_endgame_orchestration.py --check
uv run python scripts/owner_fp_execution_barrier_harness.py --check
uv run python scripts/owner_fp_hf_endgame.py --check
uv run python scripts/fp_adjudication_blind_workflow.py verify
uv run python scripts/fp_adjudication_humanpacket_ops.py verify
echo "owner/FP endgame operator packet checks: ok (no decision, label, attestation or external evidence)"
"""


def pin_problems(report: dict[str, Any]) -> list[str]:
    pin = report.get("upstream_execution_barrier_pin") or {}
    path = ROOT / str(pin.get("path", ""))
    problems = []
    if pin.get("path") != barrier.REPORT_REL:
        problems.append("upstream pin names the wrong barrier artifact")
    elif not path.is_file():
        problems.append("upstream barrier artifact is missing")
    elif sha_bytes(path.read_bytes()) != pin.get("sha256"):
        problems.append("upstream barrier artifact bytes differ from the pin")
    if not HEX64.fullmatch(str(pin.get("sha256", ""))):
        problems.append("upstream barrier pin is not one lowercase SHA-256 digest")
    return problems


def validate_core(report: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    def err(what: str) -> None:
        errors.append(what)

    if report.get("schema") != SCHEMA:
        err("schema is not this orchestration schema")
    if report.get("decision") != DECISION:
        err("decision is not D351")
    if report.get("lane") != LANE:
        err("lane is not owner-fp-externaldecision-evidence-endgame")
    if report.get("status") != "blocked_owner_inputs_absent_shape_orchestration_current":
        err("status no longer says owner inputs are absent")

    space = report.get("owner_decision_space") or {}
    rows = space.get("option_rows") or []
    if len(rows) != 20:
        err("owner decision space does not carry twenty option rows")
    for row in rows:
        name = f"{row.get('owner_item')}/{row.get('option')}"
        if row.get("selected") is not False or row.get("recommended") is not False:
            err(f"{name}: option is represented as selected or recommended")
        if row.get("decision_file_exists_now") is not False:
            err(f"{name}: decision file is represented as present")
        if row.get("all_slots_unfilled") is not True or row.get("all_captures_absent") is not True:
            err(f"{name}: a slot or capture is represented as present")

    matrix = space.get("exhaustive_synthetic_shape_matrix") or {}
    matrix_rows = matrix.get("rows") or []
    if matrix.get("row_count") != 60 or len(matrix_rows) != 60:
        err("synthetic owner matrix is not twenty options times three gates")
    if matrix.get("shape_complete_count") != 60:
        err("a synthetic shape-complete owner row no longer holds")
    if matrix.get("execution_authorized_count") != 0 or matrix.get("evidence_reliance_authorized_count") != 0:
        err("synthetic owner matrix overclaims authorization")
    if matrix.get("write_count") != 0:
        err("synthetic owner matrix writes")
    for row in matrix_rows:
        if row.get("shape_complete") is not True or row.get("exit_code") != 0 or row.get("problem_codes") != []:
            err(f"synthetic owner row {row.get('owner_item')}/{row.get('option')}/{row.get('gate')} is not shape-complete")
        if row.get("synthetic_in_memory_inputs") is not True:
            err("a synthetic owner row is not marked synthetic")
    insufficient = space.get("current_insufficiency_matrix") or {}
    if insufficient.get("row_count") != 20 or insufficient.get("refused_count") != 20:
        err("current owner insufficiency matrix no longer refuses every empty option")
    for row in insufficient.get("rows") or []:
        if row.get("shape_complete") is not False or row.get("missing_decision_file_hash") is not True:
            err(f"empty owner row {row.get('owner_item')}/{row.get('option')} is not refused for missing inputs")
    mono = space.get("slot_phase_monotonicity") or {}
    if mono.get("checked_option_count") != 20 or mono.get("violations") != []:
        err("slot phase monotonicity is incomplete or violated")
    for row in mono.get("rows") or []:
        counts = [
            row.get("execution_start_slot_count"),
            row.get("completion_slot_count"),
            row.get("evidence_reliance_slot_count"),
        ]
        if row.get("monotone") is not True or counts != sorted(counts):
            err(f"slot phase counts are inverted for {row.get('owner_item')}/{row.get('option')}")
        start_ids = set(row.get("execution_start_slot_ids") or [])
        completion_ids = set(row.get("completion_slot_ids") or [])
        reliance_ids = set(row.get("evidence_reliance_slot_ids") or [])
        rollback_ids = set(row.get("rollback_only_slot_ids") or [])
        if not start_ids <= completion_ids <= reliance_ids:
            err(f"slot phase id sets are not nested for {row.get('owner_item')}/{row.get('option')}")
        if rollback_ids & (start_ids | completion_ids | reliance_ids):
            err(f"rollback-only slot enters a forward gate for {row.get('owner_item')}/{row.get('option')}")
        if [len(start_ids), len(completion_ids), len(reliance_ids), len(rollback_ids)] != [
            row.get("execution_start_slot_count"),
            row.get("completion_slot_count"),
            row.get("evidence_reliance_slot_count"),
            row.get("rollback_only_slot_count"),
        ]:
            err(f"slot phase counts do not match ids for {row.get('owner_item')}/{row.get('option')}")

    blind = report.get("blind_adjudication_orchestration") or {}
    expected_routes = {"no_adjudication_needed": 9, "adjudication_required": 10}
    for name, count in expected_routes.items():
        route = (blind.get("routes") or {}).get(name) or {}
        if route.get("step_count") != count or len(route.get("steps") or []) != count:
            err(f"blind route {name} does not have {count} steps")
        if route.get("all_steps_shape_complete") is not True:
            err(f"blind route {name} is not shape-complete")
        if route.get("execution_authorized_count") != 0 or route.get("write_count") != 0:
            err(f"blind route {name} overclaims execution or writes")
    branch = blind.get("conditional_branch_contract") or {}
    if branch.get("adjudication_is_conditional") is not True:
        err("adjudication is represented as unconditional")
    if branch.get("only_branchless_skip") != ["W07_worksheet_open_and_check", "W09_closure_and_seals"]:
        err("the only adjudication-branch skip is not W07 directly to W09")
    for drill in blind.get("negative_transition_drills") or []:
        if drill.get("ok") is not True or drill.get("execution_authorized") is not False or drill.get("write_count") != 0:
            err(f"negative transition drill {drill.get('id')} did not refuse as expected")

    cascade = report.get("cascade_orchestration") or {}
    cascade_rows = cascade.get("rows") or []
    if cascade.get("fixture_state_count") != 6 or len(cascade_rows) != 6:
        err("cascade orchestration does not cover all six fixture states")
    if cascade.get("monotonicity_violations") != []:
        err("cascade obligation monotonicity is violated")
    if cascade.get("scientific_consequence_computed_count") != 0:
        err("cascade orchestration computes a scientific consequence")
    for row in cascade_rows:
        empty = row.get("empty_evaluation") or {}
        full = row.get("synthetic_complete_evaluation") or {}
        should_empty_pass = row.get("fixture_state") == "C00_no_review_file"
        if empty.get("shape_complete") is not should_empty_pass:
            err(f"cascade state {row.get('fixture_state')} empty evaluation is wrong")
        if full.get("shape_complete") is not True or full.get("scientific_consequence_computed") is not False:
            err(f"cascade state {row.get('fixture_state')} synthetic completion fails or computes science")
        if empty.get("write_count") != 0 or full.get("write_count") != 0:
            err(f"cascade state {row.get('fixture_state')} writes")

    packet = report.get("operator_packet_contract") or {}
    cards = packet.get("owner_option_cards") or []
    if packet.get("owner_option_card_count") != 20 or len(cards) != 20:
        err("operator packet does not carry twenty owner option cards")
    for card in cards:
        if card.get("contains_no_owner_decision") is not True:
            err(f"operator card {card.get('id')} contains a decision")
        if card.get("contains_no_attestation") is not True or card.get("contains_no_external_evidence") is not True:
            err(f"operator card {card.get('id')} contains attestation or evidence")
        if card.get("contains_no_human_label_or_adjudication") is not True:
            err(f"operator card {card.get('id')} contains human review content")
        if card.get("executable_owner_action") is not False:
            err(f"operator card {card.get('id')} is represented as an executable owner action")
        for template in (card.get("shape_check_command_templates") or {}).values():
            if "<lowercase-sha256" not in template:
                err(f"operator card {card.get('id')} template lacks explicit hash placeholders")
    route_cards = packet.get("blind_route_cards") or {}
    if sorted(route_cards) != ["adjudication_required", "no_adjudication_needed"]:
        err("operator packet does not carry both blind route cards")
    for name, card in route_cards.items():
        sequence = card.get("stage_sequence") or []
        if len(sequence) != int(card.get("transition_count") or 0) + 1:
            err(f"blind route card {name} stage sequence does not cover every transition endpoint")
        if sequence[:1] != ["W00_no_review_started"] or sequence[-1:] != ["W10_consequence_refresh"]:
            err(f"blind route card {name} does not run from no review to consequence refresh")
        if card.get("contains_no_human_label_or_adjudication") is not True or card.get("executable_review_action") is not False:
            err(f"blind route card {name} overclaims review content or action")
    if packet.get("check_shell_path") != CHECK_SH_REL:
        err("operator packet names the wrong check shell")
    if packet.get("export_writes_real_evidence") is not False or packet.get("export_executes_owner_or_review_action") is not False:
        err("operator packet export overclaims action or evidence")

    non_actions = report.get("non_actions") or {}
    if not non_actions or not all(value is False for value in non_actions.values()):
        err("at least one forbidden action flag is not false")
    return errors


CONTROL_WHAT = {
    "owner_authorization_overclaim": "one synthetic owner matrix row is represented as authorizing execution",
    "current_absence_overclaim": "one current owner option is represented as already having its decision file",
    "slot_phase_inversion": "the slot phase monotonicity violations are erased after reversing the gate order",
    "unconditional_adjudication_overclaim": "the conditional adjudication branch is represented as unconditional",
    "blind_route_write_overclaim": "a blind route is represented as writing review artifacts",
    "cascade_science_overclaim": "one complete synthetic cascade evaluation is represented as computing science",
    "operator_card_action_overclaim": "one operator card is represented as itself executing the owner action",
    "upstream_pin_broken": "the upstream barrier byte pin no longer matches the committed artifact",
}


def mutation_report(report: dict[str, Any], kind: str) -> dict[str, Any]:
    bad = copy.deepcopy(report)
    if kind == "owner_authorization_overclaim":
        bad["owner_decision_space"]["exhaustive_synthetic_shape_matrix"]["rows"][0]["execution_authorized"] = True
        bad["owner_decision_space"]["exhaustive_synthetic_shape_matrix"]["execution_authorized_count"] = 1
    elif kind == "current_absence_overclaim":
        row = bad["owner_decision_space"]["option_rows"][0]
        row["decision_file_exists_now"] = True
    elif kind == "slot_phase_inversion":
        mono = bad["owner_decision_space"]["slot_phase_monotonicity"]
        mono["violations"] = []
        first = next(
            row for row in mono["rows"]
            if row["owner_item"] == "human_fp_adjudication" and row["option"] == "two_raters"
        )
        first["monotone"] = True
        first["execution_start_slot_count"], first["evidence_reliance_slot_count"] = (
            first["evidence_reliance_slot_count"],
            first["execution_start_slot_count"],
        )
    elif kind == "unconditional_adjudication_overclaim":
        bad["blind_adjudication_orchestration"]["conditional_branch_contract"]["adjudication_is_conditional"] = False
    elif kind == "blind_route_write_overclaim":
        route = bad["blind_adjudication_orchestration"]["routes"]["no_adjudication_needed"]
        route["steps"][0]["write_count"] = 1
        route["write_count"] = 1
    elif kind == "cascade_science_overclaim":
        row = bad["cascade_orchestration"]["rows"][1]
        row["synthetic_complete_evaluation"]["scientific_consequence_computed"] = True
        bad["cascade_orchestration"]["scientific_consequence_computed_count"] = 1
    elif kind == "operator_card_action_overclaim":
        bad["operator_packet_contract"]["owner_option_cards"][0]["executable_owner_action"] = True
    elif kind == "upstream_pin_broken":
        bad["upstream_execution_barrier_pin"]["sha256"] = "0" * 64
    else:
        raise AssertionError(kind)
    return bad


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


def compact_option_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "owner_item": row["owner_item"],
        "option": row["option"],
        "selected": row.get("selected"),
        "recommended": row.get("recommended"),
        "decision_file_path": row.get("decision_file_path"),
        "decision_file_exists_now": row.get("decision_file_exists_now"),
        "decision_template_command": row.get("decision_template_command"),
        "external_effect_class": row.get("external_effect_class"),
        "frozen_or_guarded_surface_class": row.get("frozen_or_guarded_surface_class"),
        "rollback_truth_class": row.get("rollback_truth_class"),
        "slot_ids_by_phase": row.get("slot_ids_by_phase") or {},
        "execution_attestation_ids": row.get("execution_attestation_ids") or [],
        "reliance_attestation_ids": row.get("reliance_attestation_ids") or [],
        "not_triggered_attestation_ids": row.get("not_triggered_attestation_ids") or [],
        "all_slots_unfilled": all(
            status == "unfilled_no_execution" for status in (row.get("slot_statuses_now") or {}).values()
        ),
        "all_captures_absent": all(
            state == "absent_not_executed" for state in (row.get("slot_captured_states_now") or {}).values()
        ),
    }


def build() -> dict[str, Any]:
    contract, pin = load_barrier()
    option_rows = [compact_option_row(row) for row in contract["owner_admission_contract"]["option_rows"]]
    cards = owner_cards(contract)
    routes = {
        "no_adjudication_needed": simulate_blind_route(contract, False),
        "adjudication_required": simulate_blind_route(contract, True),
    }
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "post_hoc": True,
        "status": "blocked_owner_inputs_absent_shape_orchestration_current",
        "artifact_meaning": (
            "executable endgame orchestration over owner decision-space, blind-adjudication route, "
            "human-packet cascade and operator-card controls; not a decision, attestation, label, "
            "external-evidence capture, review, validation receipt or authorization"
        ),
        "upstream_execution_barrier_pin": pin,
        "owner_decision_space": {
            "summary": contract.get("owner_admission_summary"),
            "option_rows": option_rows,
            "exhaustive_synthetic_shape_matrix": owner_synthetic_matrix(contract),
            "current_insufficiency_matrix": owner_insufficiency_matrix(contract),
            "slot_phase_monotonicity": slot_phase_monotonicity(contract),
        },
        "blind_adjudication_orchestration": {
            "current_state": contract["blind_adjudication_transition_contract"].get("current_state"),
            "pre_label_state": contract["blind_adjudication_transition_contract"].get("pre_label_state"),
            "routes": routes,
            "conditional_branch_contract": {
                "adjudication_is_conditional": True,
                "only_branchless_skip": ["W07_worksheet_open_and_check", "W09_closure_and_seals"],
                "branch_stage": "W08_adjudication_branch_only_if_needed",
                "branch_rule": "W08 is entered only when the locked reconciliation worksheet requires adjudication",
            },
            "negative_transition_drills": negative_transition_drills(contract),
        },
        "cascade_orchestration": cascade_orchestration(contract),
        "operator_packet_contract": {
            "check_shell_path": CHECK_SH_REL,
            "owner_option_card_count": len(cards),
            "owner_option_cards": cards,
            "blind_route_cards": blind_route_cards(),
            "export_command": f"uv run python {SCRIPT} export-cards --out <new-empty-directory>",
            "export_writes_real_evidence": False,
            "export_executes_owner_or_review_action": False,
            "operator_packet_meaning": (
                "placeholder-bearing shape-check cards and a verification shell; no card is itself an owner action"
            ),
        },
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
            "verify_rechecks_negative_controls_and_shape_matrix": True,
            "synthetic_hashes_are_never_evidence": True,
            "operator_cards_use_hash_placeholders_not_content": True,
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


def scan_secrets(obj: Any) -> list[str]:
    text = obj if isinstance(obj, str) else canon(obj)
    return sorted(set(SECRET_SHAPE.findall(text)))


def render(report: dict[str, Any]) -> str:
    space = report["owner_decision_space"]
    matrix = space["exhaustive_synthetic_shape_matrix"]
    insufficient = space["current_insufficiency_matrix"]
    blind = report["blind_adjudication_orchestration"]
    cascade = report["cascade_orchestration"]
    packet = report["operator_packet_contract"]
    lines = [
        "# Owner/FP endgame orchestration (D351)",
        "",
        "Generated by `scripts/owner_fp_endgame_orchestration.py`; do not edit.",
        "",
        "This is executable shape-only orchestration over the already committed owner packets, blind-labeling workflow and human-packet cascade controls. It makes no owner decision, selects or recommends no option, supplies no attestation, captures no external evidence, creates no human label or adjudication answer, reads no credential, contacts no network, uploads nothing, publishes nothing and opens no pull request.",
        "",
        "## Owner decision-space controls",
        "",
        "| control | count/state |",
        "|---|---:|",
        f"| owner option rows | {len(space['option_rows'])} |",
        f"| synthetic shape rows | {matrix['row_count']} |",
        f"| synthetic shape-complete rows | {matrix['shape_complete_count']} |",
        f"| current empty rows refused | {insufficient['refused_count']} |",
        f"| execution authorizations | {matrix['execution_authorized_count']} |",
        f"| evidence-reliance authorizations | {matrix['evidence_reliance_authorized_count']} |",
        f"| slot-phase monotonicity violations | {len(space['slot_phase_monotonicity']['violations'])} |",
        "",
        "The synthetic rows use deterministic in-memory hashes only. The current empty rows prove the tree is still refused because owner decision-file hashes, evidence-slot hashes and attestation hashes are absent. Neither matrix is evidence.",
        "",
        "## Blind adjudication route controls",
        "",
        "| route | steps | shape | writes |",
        "|---|---:|---|---:|",
    ]
    for name, route in sorted(blind["routes"].items()):
        lines.append(
            f"| `{name}` | {route['step_count']} | "
            f"{'complete' if route['all_steps_shape_complete'] else 'refused'} | {route['write_count']} |"
        )
    lines += [
        "",
        "The adjudication branch remains conditional: the only branchless skip is W07 directly to W09. Route rehearsals carry stage names, roles and operation classes only; no person judged anything here.",
        "",
        "## Cascade controls",
        "",
        "| control | count/state |",
        "|---|---:|",
        f"| fixture states | {cascade['fixture_state_count']} |",
        f"| obligation monotonicity violations | {len(cascade['monotonicity_violations'])} |",
        f"| scientific consequences computed | {cascade['scientific_consequence_computed_count']} |",
        "",
        "Even a complete synthetic refresh set computes no scientific consequence. Real refreshes remain generated artifacts owned by their own programs.",
        "",
        "## Operator packet contract",
        "",
        f"- owner option cards: {packet['owner_option_card_count']}",
        f"- verification shell: `{packet['check_shell_path']}`",
        f"- export command: `{packet['export_command']}`",
        "- export writes real evidence: false",
        "- export executes owner/review action: false",
        "",
        "Cards contain placeholders of the form `<lowercase-sha256-...>`. They do not contain decision bytes, evidence bytes, attestation bytes, labels or adjudications. A zero exit from a substituted future shape check would still be only shape completeness, never authorization.",
        "",
        "## Negative controls",
        "",
        "| row | count |",
        "|---|---:|",
        f"| negative controls | {len(report['negative_controls'])} |",
        "",
        "Every negative control is a synthetic in-memory mutation and must be rejected. No control writes or captures anything.",
        "",
        "## Commands",
        "",
        "```sh",
        "uv run python scripts/owner_fp_endgame_orchestration.py --check",
        "uv run python scripts/owner_fp_endgame_orchestration.py verify",
        "uv run python scripts/owner_fp_endgame_orchestration.py simulate-owner --owner-item human_fp_adjudication --option two_raters --gate execution_start",
        "uv run python scripts/owner_fp_endgame_orchestration.py simulate-blind-route --adjudication-required",
        "uv run python scripts/owner_fp_endgame_orchestration.py export-cards --out <new-empty-directory>",
        "```",
        "",
    ]
    return "\n".join(lines)


def readme(report: dict[str, Any]) -> str:
    matrix = report["owner_decision_space"]["exhaustive_synthetic_shape_matrix"]
    return (
        "# Owner/FP endgame orchestration artifacts\n\n"
        "Generated by `scripts/owner_fp_endgame_orchestration.py` under D351. "
        "`ENDGAME_ORCHESTRATION.json` orchestrates the owner decision space, blind-adjudication "
        "routes, cascade fixture states and operator-card boundary over the D344 barrier. "
        "`OPERATOR_PACKET_CHECKS.sh` is verification-only. These artifacts are not decisions, labels, "
        "attestations, external evidence, review output, validation receipts or authorization.\n\n"
        f"Synthetic owner shape rows: {matrix['row_count']}; negative controls: "
        f"{len(report['negative_controls'])}. Every row writes nothing and every mutation is "
        "required to be rejected.\n"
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
    matrix = report.get("owner_decision_space", {}).get("exhaustive_synthetic_shape_matrix", {})
    if matrix.get("shape_complete_count") != matrix.get("row_count"):
        problems.append("not every synthetic owner shape row holds")
    for drill in report.get("blind_adjudication_orchestration", {}).get("negative_transition_drills") or []:
        if drill.get("ok") is not True:
            problems.append(f"negative transition drill {drill.get('id')} did not hold")
    for row in report.get("negative_controls") or []:
        if row.get("rejected") is not True:
            problems.append(f"negative control {row.get('id')} was not rejected")
    return sorted(set(problems))


def simulate_owner(contract: dict[str, Any], owner_item: str, option: str, gate: str) -> dict[str, Any]:
    row = barrier._lookup_owner_row(contract, owner_item, option)
    if row is None or gate not in OWNER_GATES:
        result = barrier.evaluate_owner_admission(contract, owner_item, option, gate=gate)
        return {
            "schema": SCHEMA,
            "kind": "owner_option_synthetic_simulation",
            "decision": DECISION,
            "generated_by": SCRIPT,
            "simulation_inputs": "none because the owner item, option or gate is unknown",
            "shape_complete": result.get("shape_complete"),
            "evaluation": result,
            "synthetic_not_evidence": True,
            "exit_code": result.get("exit_code"),
        }
    slots, atts = barrier.complete_owner_inputs(row, gate)
    result = barrier.evaluate_owner_admission(
        contract,
        owner_item,
        option,
        gate=gate,
        decision_file_sha256=barrier.synthetic_hex(f"cli-decision-{owner_item}-{option}"),
        supplied_slots=slots,
        supplied_attestations=atts,
    )
    return {
        "schema": SCHEMA,
        "kind": "owner_option_synthetic_simulation",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "owner_item": owner_item,
        "option": option,
        "gate": gate,
        "simulation_inputs": "deterministic synthetic hashes in memory only",
        "shape_complete": result.get("shape_complete"),
        "evaluation": result,
        "synthetic_not_evidence": True,
        "execution_authorized": False,
        "evidence_reliance_authorized": False,
        "writes": [],
        "exit_code": result.get("exit_code"),
    }


def export_cards(out: Path) -> dict[str, Any]:
    out = out.resolve()
    if out.exists():
        raise SystemExit(f"export-cards refuses an existing path: {out}")
    report = build()
    packet = report["operator_packet_contract"]
    out.mkdir(parents=True)
    owner_obj = {
        "schema": SCHEMA + "-owner-cards-export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "meaning": "placeholder-bearing owner shape-check cards; no decision, evidence, attestation or authorization",
        "cards": packet["owner_option_cards"],
    }
    blind_obj = {
        "schema": SCHEMA + "-blind-routes-export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "meaning": "blind route cards with stage/role shapes only; no label or adjudication",
        "routes": packet["blind_route_cards"],
    }
    (out / "OWNER_OPTION_CARDS.json").write_text(canon(owner_obj))
    (out / "BLIND_ROUTE_CARDS.json").write_text(canon(blind_obj))
    (out / "OPERATOR_PACKET_CHECKS.sh").write_text(check_sh())
    os.chmod(out / "OPERATOR_PACKET_CHECKS.sh", 0o755)
    (out / "README.md").write_text(
        "# Owner/FP operator cards export\n\n"
        "Generated locally by `scripts/owner_fp_endgame_orchestration.py export-cards`. "
        "These cards contain hash placeholders only. They are not owner decisions, labels, "
        "attestations, external evidence or authorization. Substituting hashes and obtaining a "
        "zero shape-check exit in the future still would not authorize execution.\n"
    )
    return {
        "schema": SCHEMA,
        "kind": "operator_cards_export",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "out": str(out),
        "files": sorted(p.name for p in out.iterdir()),
        "contains_no_owner_decision": True,
        "contains_no_attestation": True,
        "contains_no_external_evidence": True,
        "contains_no_human_label_or_adjudication": True,
        "executed_owner_or_review_action": False,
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
        choices=("build", "check", "verify", "simulate-owner", "simulate-blind-route", "export-cards"),
        default="build",
    )
    parser.add_argument("--check", action="store_true", help="byte-check the committed artifacts")
    parser.add_argument("--owner-item")
    parser.add_argument("--option")
    parser.add_argument("--gate", choices=OWNER_GATES, default="execution_start")
    parser.add_argument("--adjudication-required", action="store_true")
    parser.add_argument("--no-adjudication-required", action="store_true")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    command = "check" if args.check else args.command
    if command == "build":
        write()
        print(f"wrote {REPORT_REL}, {DOC_REL}, {README_REL} and {CHECK_SH_REL}; no owner or human action")
        return 0
    if command == "check":
        problems = check()
        for problem in problems:
            print(f"owner/FP endgame orchestration: {problem}")
        if not problems:
            print(
                "owner/FP endgame orchestration check: ok: artifacts current; no decision, label, "
                "attestation or external evidence"
            )
        return 1 if problems else 0
    if command == "verify":
        problems = verify()
        for problem in problems:
            print(f"owner/FP endgame orchestration: {problem}")
        if not problems:
            print(
                "owner/FP endgame orchestration verify: ok: matrices, routes, cascade and controls hold; "
                "review remains unstarted"
            )
        return 1 if problems else 0
    contract, _pin = load_barrier()
    if command == "simulate-owner":
        return _print(simulate_owner(contract, args.owner_item or "", args.option or "", args.gate))
    if command == "simulate-blind-route":
        required = bool(args.adjudication_required and not args.no_adjudication_required)
        result = simulate_blind_route(contract, required)
        result.update({
            "schema": SCHEMA,
            "decision": DECISION,
            "generated_by": SCRIPT,
            "exit_code": 0 if result["all_steps_shape_complete"] else 1,
        })
        return _print(result)
    if command == "export-cards":
        if not args.out:
            parser.error("export-cards needs --out <new-empty-directory>")
        return _print(export_cards(Path(args.out)))
    return 2


if __name__ == "__main__":
    sys.exit(main())
