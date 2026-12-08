#!/usr/bin/env python3
"""Endgame packet format for independent external replication evidence (D343).

    uv run python scripts/external_replication_endgame.py write
    uv run python scripts/external_replication_endgame.py check
    uv run python scripts/external_replication_endgame.py validate-packet PACKET_DIR [--out REPORT.json]

This lane answers the verifier's open third-party/independent-operator boundary
without manufacturing the missing evidence.  It writes a machine-checkable packet
schema, custody-chain rules, consequence controls, an exact negative-state binder,
and an operator procedure for a future independent replication of the exact
wave-25 integrated head.  `write` and `check` clone nothing, contact no network,
build no image, start no container, regenerate no world, validate no external
submission and create no attestation.

`validate-packet` is offline intake machinery for a future submission.  Exit 0
means only that the submitted bytes are internally consistent with the schemas,
hashes, capture journal, custody chain and consequence acknowledgements named in
the report.  It never verifies a signature cryptographically, never proves that
an operator is independent, never proves that an arbitrary machine was used, and
never classifies a packet as tracked evidence.  Promotion, if any, requires a
separate review and dated preservation decision that this lane does not make.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_REL = "scripts/external_replication_endgame.py"
DECISION = "D343"
LANE = "thirdparty-independentoperator-evidence-packet-endgame"
W25_INTEGRATED_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
W25_LABEL = "wave-25 integrated head"
PUBLIC_REMOTE = "https://github.com/caiotheodoro/malha.git"
OUT_ROOT = ROOT / "results" / "repro" / "external_replication_endgame"
INDEX_FILE = "EXTERNAL_REPLICATION_ENDGAME.json"
README_FILE = "README.md"
PROCEDURE_FILE = "OPERATOR_PROCEDURE.md"
PACKET_SCHEMA_FILE = "EXTERNAL_REPLICATION_PACKET.schema.json"
CUSTODY_SCHEMA_FILE = "CUSTODY_EVENT.schema.json"
PACKET_TEMPLATE_FILE = "EXTERNAL_REPLICATION_PACKET.template.json"
SCHEMA_INDEX = "malha.external_replication_endgame/1"
SCHEMA_PACKET = "malha.external_replication_packet/1"
SCHEMA_CUSTODY_EVENT = "malha.external_replication_custody_event/1"
PACKET_MANIFEST_NAME = "packet.json"

INPUTS = {
    "w21_readiness": "results/repro/thirdparty_readiness_w21/THIRD_PARTY_REPLICATION_READINESS.json",
    "execution_proof": "results/repro/thirdparty_execution_proof/THIRD_PARTY_EXECUTION_PROOF.json",
    "w22_full_receipt": "results/repro/pool_env/container_receipt_w22_operator_full.json",
    "w22_full_execution": "results/repro/pool_env/operator_execution_w22_full/FULL_OPERATOR_EXECUTION.json",
    "w22_matrix": "results/repro/pool_env/container_evidence_matrix_w22.json",
    "w24_hosted_receipt": "results/repro/pool_env/container_receipt_w24_hosted_full.json",
    "w24_hosted_binding": "results/repro/pool_env/hosted_container_w25_exactw24_full/HOSTED_CONTAINER_EXACTW24_FULL_BINDING.json",
    "w24_matrix": "results/repro/pool_env/container_evidence_matrix_w24.json",
    "w25_hosted_receipt": "results/repro/pool_env/container_receipt_w25_hosted_full.json",
    "w25_hosted_binding": "results/repro/pool_env/hosted_container_w26_exactw25_full/HOSTED_CONTAINER_EXACTW25_FULL_BINDING.json",
    "w25_matrix": "results/repro/pool_env/container_evidence_matrix_w25.json",
}

ARTIFACT_KEYS = (
    "environment_manifest",
    "attestation",
    "receipt",
    "capture_run_manifest",
    "capture_events",
    "capture_log",
    "capture_environment_raw",
    "capture_outcome",
    "capture_lock",
    "intake_report",
)
ARTIFACT_FILE_NAMES = {
    "capture_run_manifest": "run.json",
    "capture_events": "events.jsonl",
    "capture_log": "command.log",
    "capture_environment_raw": "capture_environment.raw.json",
    "capture_outcome": "outcome.json",
    "capture_lock": "run.lock",
}
CUSTODY_EVENTS = (
    "packet_initialized",
    "validator_bytes_verified",
    "target_clone_verified",
    "environment_captured",
    "execution_started",
    "execution_finished",
    "execution_interrupted",
    "negative_or_interrupted_result_preserved",
    "artifacts_hashed",
    "attestation_completed",
    "packet_sealed",
)
CONSEQUENCE_KEYS = (
    "schema_validity_is_not_verification",
    "machine_consistency_is_not_operator_truth",
    "not_tracked_until_review_and_decision",
    "sample_is_not_full_pool",
    "full_pool_is_not_validation",
    "one_machine_is_not_arbitrary_machine",
    "signed_hash_is_not_signature_verification",
    "negative_or_interrupted_result_preserved",
    "no_frozen_input_modified",
    "no_registered_result_rescored",
)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


T = _load("thirdparty_replication_readiness_for_endgame", ROOT / "scripts" / "thirdparty_replication_readiness.py")
CAP = _load("thirdparty_capture_for_endgame", ROOT / "scripts" / "thirdparty_capture.py")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def json_text(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=False, ensure_ascii=False) + "\n"


def git(*args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def target_tree() -> str:
    tree = git("rev-parse", f"{W25_INTEGRATED_HEAD}^{{tree}}")
    if not tree:
        raise SystemExit("the exact wave-25 target commit is not in this clone")
    return tree


def git_file_bytes(commit: str, rel: str) -> bytes:
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{rel}"], capture_output=True, check=False)
    if r.returncode != 0:
        raise ValueError(f"{rel} is absent at {commit}")
    return r.stdout


def target_tooling_facts() -> dict[str, dict[str, Any]]:
    rows = {}
    for rel in (
        "scripts/thirdparty_capture.py",
        "scripts/thirdparty_replication_readiness.py",
        "results/repro/thirdparty_readiness/HARDWARE_ENVIRONMENT_MANIFEST.template.json",
        "results/repro/thirdparty_readiness/EXTERNAL_ATTESTATION.template.json",
    ):
        data = git_file_bytes(W25_INTEGRATED_HEAD, rel)
        rows[rel] = {"sha256": sha256_bytes(data), "bytes": len(data), "tracked_at_wave25_target": True}
    return rows


def load_input_objects() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    objects: dict[str, dict[str, Any]] = {}
    pins: dict[str, dict[str, Any]] = {}
    for role, rel in INPUTS.items():
        path = ROOT / rel
        if not path.is_file():
            raise SystemExit(f"missing committed upstream artifact: {rel}")
        raw = path.read_bytes()
        obj = json.loads(raw)
        objects[role] = obj
        pins[role] = {
            "path": rel,
            "sha256": sha256_bytes(raw),
            "bytes": len(raw),
            "schema": obj.get("schema"),
            "decision": obj.get("decision"),
            "pin_meaning": "byte pin of the upstream artifact as read by this deterministic endgame binder",
        }
    return objects, pins


def tracked_container_inventory() -> dict[str, Any]:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "results/repro/pool_env/container_receipt*.json"],
        capture_output=True, text=True, check=False,
    )
    paths = sorted(x for x in r.stdout.splitlines() if x.endswith(".json")) if r.returncode == 0 else []
    rows = []
    for rel in paths:
        path = ROOT / rel
        try:
            obj = json.loads(path.read_text())
        except (OSError, ValueError):
            rows.append({"path": rel, "readable": False})
            continue
        inner = (obj.get("inner_receipt") or {}).get("pool_check") or {}
        rows.append({
            "path": rel,
            "readable": True,
            "sha256": sha256_file(path),
            "git_commit": obj.get("git_commit"),
            "pool_scope": obj.get("pool_scope"),
            "outcome": obj.get("outcome"),
            "runner_kind": (obj.get("runner") or {}).get("kind"),
            "network": (obj.get("run") or {}).get("network"),
            "worlds_regenerated": inner.get("worlds_regenerated"),
            "worlds_matching": inner.get("worlds_matching"),
        })
    readable = [row for row in rows if row.get("readable") is True]
    return {
        "inventory_rule": "paths selected by git ls-files under results/repro/pool_env/container_receipt*.json in this tree",
        "receipt_file_count": len(rows),
        "rows": rows,
        "rows_at_exact_wave25_integrated_head": [row["path"] for row in readable if row.get("git_commit") == W25_INTEGRATED_HEAD],
        "rows_with_runner_kind_third_party": [row["path"] for row in readable if row.get("runner_kind") == "third-party"],
        "rows_with_runner_kind_independent_operator": [row["path"] for row in readable if row.get("runner_kind") == "independent-operator"],
    }


def evidence_negative_state(objects: dict[str, dict[str, Any]], inventory: dict[str, Any]) -> dict[str, Any]:
    readiness_boundary = objects["w21_readiness"].get("evidence_boundary") or {}
    proof_boundary = objects["execution_proof"].get("evidence_boundary") or {}
    w22_boundary = objects["w22_full_execution"].get("evidence_boundary") or {}
    w22_counts = objects["w22_full_execution"].get("counts_as") or {}
    w24_counts = objects["w24_hosted_binding"].get("counts_as") or {}
    w24_boundary = objects["w24_hosted_binding"].get("evidence_boundary") or {}
    w22_matrix_claims = objects["w22_matrix"].get("claims") or {}
    w24_matrix_claims = objects["w24_matrix"].get("claims") or {}
    w25_counts = objects["w25_hosted_binding"].get("counts_as") or {}
    w25_boundary = objects["w25_hosted_binding"].get("evidence_boundary") or {}
    entries = [
        {
            "id": "third_party_execution",
            "exact_state": "absent",
            "machine_basis": {
                "readiness_external_attestation_present": readiness_boundary.get("external_attestation_present"),
                "readiness_third_party_execution": readiness_boundary.get("third_party_execution"),
                "execution_proof_third_party_execution": proof_boundary.get("third_party_execution"),
                "w22_matrix_third_party_claim": w22_matrix_claims.get("third_party_container_reproduction_in_tracked_container_receipts"),
                "w24_matrix_third_party_claim": w24_matrix_claims.get("third_party_container_reproduction_in_tracked_container_receipts"),
                "tracked_rows_with_runner_kind_third_party_count": len(inventory["rows_with_runner_kind_third_party"]),
            },
            "negative_statement": "no tracked third-party container execution or external attestation is present",
        },
        {
            "id": "independent_operator_execution",
            "exact_state": "absent",
            "machine_basis": {
                "w24_binding_counts_as": w24_counts.get("independent_operator_execution"),
                "w24_api_observation_is_not_independent_attestation": w24_boundary.get("api_observation_is_not_independent_attestation"),
                "w22_execution_is_third_party_execution": w22_boundary.get("is_third_party_execution"),
                "tracked_rows_with_runner_kind_independent_operator_count": len(inventory["rows_with_runner_kind_independent_operator"]),
            },
            "negative_statement": "no tracked independent-operator execution evidence is present",
        },
        {
            "id": "arbitrary_machine_execution",
            "exact_state": "absent",
            "machine_basis": {
                "w24_binding_counts_as": w24_counts.get("arbitrary_machine_execution"),
                "w24_one_github_machine_is_not_arbitrary_machine_evidence": w24_boundary.get("one_github_machine_is_not_arbitrary_machine_evidence"),
                "w22_extends_to_other_machines": w22_boundary.get("extends_to_other_machines"),
            },
            "negative_statement": "no tracked arbitrary-machine execution evidence is present",
        },
        {
            "id": "wave22_full_pool_receipt_boundary",
            "exact_state": "present_but_local_one_machine_not_independent",
            "machine_basis": {
                "receipt_outcome": objects["w22_full_receipt"].get("outcome"),
                "receipt_scope": objects["w22_full_receipt"].get("pool_scope"),
                "runner_kind": (objects["w22_full_receipt"].get("runner") or {}).get("kind"),
                "container_network": (objects["w22_full_receipt"].get("run") or {}).get("network"),
                "execution_state": objects["w22_full_execution"].get("execution_state"),
                "extends_to_other_machines": w22_boundary.get("extends_to_other_machines"),
                "third_party_execution_counted": w22_counts.get("third_party_execution"),
            },
            "negative_statement": "the wave-22 full-pool receipt remains repository-local one-machine evidence and is not independent evidence",
        },
        {
            "id": "wave24_hosted_full_receipt_boundary",
            "exact_state": "present_but_github_control_plane_one_machine_not_independent",
            "machine_basis": {
                "classification": objects["w24_hosted_binding"].get("classification"),
                "outcome": (objects["w24_hosted_binding"].get("receipt_facts") or {}).get("outcome"),
                "pool_scope": (objects["w24_hosted_binding"].get("receipt_facts") or {}).get("pool_scope"),
                "runner_kind": (objects["w24_hosted_binding"].get("receipt_facts") or {}).get("runner_kind"),
                "third_party_execution_counted": w24_counts.get("third_party_execution"),
                "independent_operator_execution_counted": w24_counts.get("independent_operator_execution"),
                "arbitrary_machine_execution_counted": w24_counts.get("arbitrary_machine_execution"),
                "evidence_for_later_commits_counted": w24_counts.get("evidence_for_later_commits"),
            },
            "negative_statement": "the wave-24 hosted full-pool receipt is corroborated GitHub-hosted evidence but not third-party, independent-operator, arbitrary-machine or later-commit evidence",
        },
        {
            "id": "wave25_integrated_head_container_execution",
            "exact_state": "present_but_github_control_plane_one_machine_not_independent",
            "machine_basis": {
                "tracked_receipt_rows_at_exact_head_count": len(inventory["rows_at_exact_wave25_integrated_head"]),
                "target_commit": W25_INTEGRATED_HEAD,
                "classification": objects["w25_hosted_binding"].get("classification"),
                "outcome": (objects["w25_hosted_binding"].get("receipt_facts") or {}).get("outcome"),
                "pool_scope": (objects["w25_hosted_binding"].get("receipt_facts") or {}).get("pool_scope"),
                "runner_kind": (objects["w25_hosted_binding"].get("receipt_facts") or {}).get("runner_kind"),
                "third_party_execution_counted": w25_counts.get("third_party_execution"),
                "independent_operator_execution_counted": w25_counts.get("independent_operator_execution"),
                "arbitrary_machine_execution_counted": w25_counts.get("arbitrary_machine_execution"),
                "evidence_for_later_commits_counted": w25_counts.get("evidence_for_later_commits"),
                "whole_repository_validation_counted": w25_counts.get("whole_repository_validation"),
                "one_github_machine_is_not_arbitrary_machine_evidence": w25_boundary.get("one_github_machine_is_not_arbitrary_machine_evidence"),
            },
            "negative_statement": "the exact wave-25 hosted full-pool receipt is corroborated GitHub-hosted evidence but not third-party, independent-operator, arbitrary-machine, later-commit or whole-repository validation evidence",
        },
        {
            "id": "wave23_exact_head_container_execution",
            "exact_state": "absent",
            "machine_basis": {
                "w24_binding_counts_as": w24_counts.get("exact_wave23_integrated_head_execution"),
                "wave23_input_current_does_not_make_exact_head_execution": True,
            },
            "negative_statement": "wave-23-input currency is not exact wave-23-head execution evidence",
        },
    ]
    return {
        "state": "exact_negative_state_current_no_external_replication_evidence_tracked",
        "as_of": {"label": W25_LABEL, "commit": W25_INTEGRATED_HEAD, "tree": target_tree()},
        "inventory": inventory,
        "entries": entries,
        "reading": [
            "These are absence statements about tracked evidence in this tree, not claims that no execution anywhere ever occurred.",
            "A future packet can change this state only through preserved external bytes, review and a dated decision; this lane performs none of those acts.",
            "Positive bounded evidence remains visible beside the negative state rather than being hidden or promoted.",
        ],
    }


def consequence_controls() -> dict[str, Any]:
    return {
        "intake_exit_zero_means": "machine-consistent submitted bytes only",
        "cryptographic_signature_verification_performed": False,
        "operator_independence_verified": False,
        "arbitrary_machine_verified": False,
        "classifications_are_not_evidence_promoting": [
            "packet_invalid_not_machine_consistent_not_evidence",
            "packet_machine_consistent_unauthenticated_incomplete_not_verified_not_tracked",
            "packet_machine_consistent_signed_signature_unverified_not_verified_not_tracked",
        ],
        "required_before_any_tracked_evidence_claim": [
            "preservation of the exact packet bytes in the repository or another reviewable store",
            "independent human or owner review of provenance, conflicts and machine custody",
            "cryptographic signature verification under a separately disclosed trust policy when a signature is supplied",
            "a dated DECISIONS entry stating exactly what the packet does and does not count as",
        ],
        "automatic_consequences_never_follow": {
            "counts_as_third_party_execution": False,
            "counts_as_independent_operator_evidence": False,
            "counts_as_arbitrary_machine_evidence": False,
            "closes_container_reproduction_debt": False,
            "validates_the_whole_repository": False,
            "changes_a_registered_result": False,
            "fills_an_owner_external_evidence_slot": False,
            "closes_wave17_or_release_ordering": False,
            "authorizes_publication_upload_or_arxiv_action": False,
        },
        "scope_consequences": {
            "sample_packet_may_at_most_concern_sample_container_reproduction": True,
            "full_packet_may_at_most_concern_full_pool_container_reproduction": True,
            "neither_scope_is_whole_repository_validation": True,
            "a_failure_mismatch_refusal_or_interruption_is_preservable_negative_evidence_never_a_partial_pass": True,
        },
    }


def custody_controls() -> dict[str, Any]:
    return {
        "event_schema": SCHEMA_CUSTODY_EVENT,
        "event_types": list(CUSTODY_EVENTS),
        "chain_rules": [
            "sequences are contiguous integers starting at 1",
            "timestamps are UTC and nondecreasing in sequence order",
            "packet_initialized is first and packet_sealed is last",
            "validator_bytes_verified names the SHA-256 of the unmodified validator script bytes being used",
            "target_clone_verified, environment_captured, execution_started, artifacts_hashed and attestation_completed are present",
            "exactly one of execution_finished or execution_interrupted is present and agrees with the attested outcome",
            "an artifact-bearing custody event names the same SHA-256 as the packet artifact row for that path",
            "every regular file in the sealed packet directory except the self-referential packet manifest is declared exactly once with hash and byte count",
            "a supplied packet or attestation signature hash is backed by additional artifact bytes of that exact hash; backing bytes are not cryptographic verification",
            "a negative, refused, mismatched or interrupted result is preserved rather than replaced",
        ],
        "prohibited_custody_actions": [
            "deleting or editing an interrupted capture directory",
            "rerunning inside a nonempty capture directory",
            "replacing a red, mismatch, refusal or interrupted outcome with a later green one",
            "copying capture or intake tooling into the target checkout outside ignored scratch",
            "using a hostname, user identity, token or absolute home path in the packet",
            "describing GitHub-hosted runner output as independent-operator output",
        ],
        "custody_chain_is_machine_checked_consistency_not_truth": True,
    }


def hex40() -> dict[str, Any]:
    return {"type": "string", "pattern": "^[0-9a-f]{40}$"}


def hex64() -> dict[str, Any]:
    return {"type": "string", "pattern": "^[0-9a-f]{64}$"}


def nullable_hex64() -> dict[str, Any]:
    return {"oneOf": [hex64(), {"type": "null"}]}


def utc_schema() -> dict[str, Any]:
    return {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"}


def relative_path_schema() -> dict[str, Any]:
    return {"type": "string", "pattern": r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$"}


def file_ref_schema() -> dict[str, Any]:
    return {
        "type": "object", "additionalProperties": False,
        "required": ["path", "sha256", "bytes"],
        "properties": {
            "path": relative_path_schema(),
            "sha256": hex64(),
            "bytes": {"type": "integer", "minimum": 0},
        },
    }


def custody_event_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/caiotheodoro/malha/results/repro/external_replication_endgame/" + CUSTODY_SCHEMA_FILE,
        "title": "malha external replication custody event",
        "x-decision": DECISION,
        "x-purpose": "one declared custody event; chain consistency is machine-checkable, truth is not",
        "type": "object", "additionalProperties": False,
        "required": ["sequence", "event", "time_utc", "actor", "note"],
        "properties": {
            "sequence": {"type": "integer", "minimum": 1},
            "event": {"enum": list(CUSTODY_EVENTS)},
            "time_utc": utc_schema(),
            "actor": {"enum": ["operator", "capture_wrapper", "packet_validator", "reviewer"]},
            "note": {"type": "string", "pattern": r"\S"},
            "artifact_path": relative_path_schema(),
            "artifact_sha256": hex64(),
            "validator_sha256": hex64(),
        },
    }


def packet_schema() -> dict[str, Any]:
    tree = target_tree()
    artifact_refs = {key: file_ref_schema() for key in ARTIFACT_KEYS}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/caiotheodoro/malha/results/repro/external_replication_endgame/" + PACKET_SCHEMA_FILE,
        "title": "malha external replication packet manifest",
        "x-decision": DECISION,
        "x-purpose": "the machine-checkable shape of one future external replication submission; never evidence by itself",
        "type": "object", "additionalProperties": False,
        "required": ["schema", "packet_version", "packet_id", "created_utc", "target", "operator",
                     "execution_claim", "artifacts", "custody", "consequence_acknowledgement", "authentication"],
        "properties": {
            "schema": {"const": SCHEMA_PACKET},
            "packet_version": {"const": 1},
            "packet_id": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.:-]{7,120}$"},
            "created_utc": utc_schema(),
            "target": {
                "type": "object", "additionalProperties": False,
                "required": ["repository_url", "commit", "tree", "label"],
                "properties": {
                    "repository_url": {"const": PUBLIC_REMOTE},
                    "commit": {"const": W25_INTEGRATED_HEAD},
                    "tree": {"const": tree},
                    "label": {"const": W25_LABEL},
                },
            },
            "operator": {
                "type": "object", "additionalProperties": False,
                "required": ["operator_id", "independent_of_repository_authors",
                             "independent_of_hosted_runner_control_plane", "conflict_of_interest_disclosure",
                             "machine_relationship_disclosure"],
                "properties": {
                    "operator_id": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,80}$"},
                    "independent_of_repository_authors": {"const": True},
                    "independent_of_hosted_runner_control_plane": {"const": True},
                    "conflict_of_interest_disclosure": {"type": "string"},
                    "machine_relationship_disclosure": {"type": "string"},
                },
            },
            "execution_claim": {
                "type": "object", "additionalProperties": False,
                "required": ["mode", "pool_scope", "outcome", "started_utc", "finished_utc",
                             "capture_dir", "exact_target_commit_executed", "one_command_one_capture",
                             "no_step_rerun", "interrupted"],
                "properties": {
                    "mode": {"enum": ["container_pool_sample", "container_pool_full", "other_disclosed"]},
                    "pool_scope": {"enum": ["sample", "full", "not_applicable"]},
                    "outcome": {"enum": ["reproduced_sample", "reproduced_full", "mismatch",
                                         "refused_environment", "error", "interrupted", "other_disclosed"]},
                    "started_utc": utc_schema(),
                    "finished_utc": utc_schema(),
                    "capture_dir": {"const": "capture"},
                    "exact_target_commit_executed": {"const": True},
                    "one_command_one_capture": {"const": True},
                    "no_step_rerun": {"const": True},
                    "interrupted": {"type": "boolean"},
                },
            },
            "artifacts": {
                "type": "object", "additionalProperties": False,
                "required": list(ARTIFACT_KEYS) + ["additional_files"],
                "properties": {
                    **artifact_refs,
                    "additional_files": {"type": "array", "items": file_ref_schema()},
                },
            },
            "custody": {
                "type": "object", "additionalProperties": False,
                "required": ["chain_id", "events", "chain_complete", "negative_or_interrupted_state_preserved"],
                "properties": {
                    "chain_id": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.:-]{7,120}$"},
                    "events": {"type": "array", "minItems": 8, "items": custody_event_schema()},
                    "chain_complete": {"const": True},
                    "negative_or_interrupted_state_preserved": {"const": True},
                },
            },
            "consequence_acknowledgement": {
                "type": "object", "additionalProperties": False,
                "required": list(CONSEQUENCE_KEYS),
                "properties": {key: {"const": True} for key in CONSEQUENCE_KEYS},
            },
            "authentication": {
                "type": "object", "additionalProperties": False,
                "required": ["packet_signature_method", "packet_signature_sha256"],
                "properties": {
                    "packet_signature_method": {"enum": ["none", "ssh_signature", "gpg_signature",
                                                          "age_signature", "other_disclosed"]},
                    "packet_signature_sha256": nullable_hex64(),
                },
            },
        },
        "x-cross-checks": [
            "exit zero means machine consistency only and never tracked evidence",
            "the packet target is the exact wave-25 integrated head",
            "all file rows are byte-compared with the submission directory",
            "the attestation is validated by the existing non-promoting intake rules",
            "custody sequence, ordering, required events, artifact hashes and final sealing are checked",
            "a signature hash is not cryptographic verification",
        ],
    }


def packet_template() -> dict[str, Any]:
    return {
        "schema": SCHEMA_PACKET,
        "packet_version": 1,
        "packet_id": "REPLACE_WITH_UNIQUE_PACKET_ID",
        "created_utc": None,
        "target": {
            "repository_url": PUBLIC_REMOTE,
            "commit": W25_INTEGRATED_HEAD,
            "tree": target_tree(),
            "label": W25_LABEL,
        },
        "operator": {
            "operator_id": "REPLACE_WITH_PSEUDONYMOUS_OPERATOR_ID",
            "independent_of_repository_authors": None,
            "independent_of_hosted_runner_control_plane": None,
            "conflict_of_interest_disclosure": "REPLACE_WITH_NONE_OR_A_DISCLOSURE",
            "machine_relationship_disclosure": "REPLACE_WITH_MACHINE_OWNERSHIP_CONTROL_DISCLOSURE",
        },
        "execution_claim": {
            "mode": "container_pool_full",
            "pool_scope": "full",
            "outcome": None,
            "started_utc": None,
            "finished_utc": None,
            "capture_dir": "capture",
            "exact_target_commit_executed": None,
            "one_command_one_capture": None,
            "no_step_rerun": None,
            "interrupted": None,
        },
        "artifacts": {
            **{key: {"path": None, "sha256": None, "bytes": None} for key in ARTIFACT_KEYS},
            "additional_files": [],
        },
        "custody": {
            "chain_id": "REPLACE_WITH_UNIQUE_CUSTODY_CHAIN_ID",
            "events": [
                {"sequence": i + 1, "event": event, "time_utc": None, "actor": "operator",
                 "note": "REPLACE_WITH_CUSTODY_NOTE"}
                for i, event in enumerate((
                    "packet_initialized", "validator_bytes_verified", "target_clone_verified",
                    "environment_captured", "execution_started", "execution_finished",
                    "artifacts_hashed", "attestation_completed", "packet_sealed"))
            ],
            "chain_complete": None,
            "negative_or_interrupted_state_preserved": None,
        },
        "consequence_acknowledgement": {key: None for key in CONSEQUENCE_KEYS},
        "authentication": {"packet_signature_method": "none", "packet_signature_sha256": None},
    }


def operator_procedure_text() -> str:
    tree = target_tree()
    tooling = target_tooling_facts()
    capture_sha = tooling["scripts/thirdparty_capture.py"]["sha256"]
    intake_sha = tooling["scripts/thirdparty_replication_readiness.py"]["sha256"]
    validator_sha = sha256_file(ROOT / SCRIPT_REL)
    return f"""# Future independent-operator replication procedure for the exact wave-25 head

Generated by `scripts/external_replication_endgame.py`; do not edit by hand.

This is a procedure for a future operator. Writing or checking it **did not clone
the repository, install dependencies, build an image, start a container,
regenerate a world, run a validation tier, contact a network, or produce external
replication evidence**. Do not cite it as an executed replication.

Replication target: `{W25_INTEGRATED_HEAD}` ({W25_LABEL}), tree `{tree}`.
Public remote: `{PUBLIC_REMOTE}`.

## 1. Establish the exact target and target-local tooling

```sh
git clone {PUBLIC_REMOTE} malha-external-target
cd malha-external-target
git fetch origin 'refs/tags/*:refs/tags/*'
git checkout --detach {W25_INTEGRATED_HEAD}
test "$(git rev-parse HEAD)" = {W25_INTEGRATED_HEAD}
test "$(git rev-parse 'HEAD^{{tree}}')" = {tree}
git status --short
sha256sum scripts/thirdparty_capture.py
sha256sum scripts/thirdparty_replication_readiness.py
```

Expected script SHA-256 values, in that order:

```text
{capture_sha}
{intake_sha}
```

Stop on a mismatch. Do not copy tooling into the target checkout. The target
already contains the capture wrapper and the non-promoting attestation intake.
The endgame packet validator is post-target tooling: if it is supplied from a
later checkout, record and verify the validator script SHA-256 in the custody
chain. The validator bytes expected for this packet format are:

```text
{validator_sha}
```

## 2. Capture the operator machine declaration before execution

```sh
mkdir -p results/generated/external-replication/capture
python3 scripts/thirdparty_capture.py environment \\
  results/generated/external-replication/operator-environment.raw.initial.json
```

Use the target-checkout hardware/environment template to write a reviewed
`operator-environment.json`. Fill in independence, conflicts, machine control,
network setup use, container network state, CPU and worker limits. Keep every
privacy field true. Never write a hostname, user identity, token or absolute home
path.

## 3. Prepare the exact-image route and run one captured attempt

```sh
bash scripts/bootstrap.sh --with-tesseract
uv run python scripts/repro_pool_env.py probe
uv run python scripts/repro_pool_container.py preflight
uv run python scripts/repro_pool_container.py build
```

For a full-pool attempt, from the clean target checkout:

```sh
python3 scripts/thirdparty_capture.py run \\
  results/generated/external-replication/capture -- \\
  uv run python scripts/repro_pool_container.py run --full --cpus 2 --workers 2 \\
    --out results/generated/external-replication/capture/container_receipt.json
python3 scripts/thirdparty_capture.py scan results/generated/external-replication/capture
```

For a sample attempt omit `--full` and use a separate empty capture directory.
A sample is never full-pool evidence. Do not rerun inside a nonempty capture
directory. If the command is refused, mismatches, errors or is interrupted,
preserve that exact capture; it is never a partial pass and must not be replaced
by a later green run.

## 4. Complete the existing non-promoting attestation intake

Fill the target-checkout external-attestation template with the target commit,
tree, command log, journal, raw environment, reviewed environment manifest and
receipt hashes. Then run the target-local intake:

```sh
python3 scripts/thirdparty_replication_readiness.py validate-attestation \\
  --file results/generated/external-replication/operator-attestation.json \\
  --environment results/generated/external-replication/operator-environment.json \\
  --receipt results/generated/external-replication/capture/container_receipt.json \\
  --capture-dir results/generated/external-replication/capture \\
  --out results/generated/external-replication/intake-report.json
```

Even a zero exit is only schema/intake consistency. It remains unverified and
untracked.

## 5. Seal one endgame packet

Copy `EXTERNAL_REPLICATION_PACKET.template.json` into the ignored scratch area as
`packet.json`, fill every null, and list the exact artifact byte hashes. The
required inventory includes the reviewed environment manifest, attestation,
receipt, intake report and every capture file, including `capture/run.lock`. If a
packet or attestation signature is supplied, include the exact signature bytes as
additional artifacts; their hashes prove byte custody only, never cryptographic
validity. Every regular file in the sealed packet directory other than the
self-referential `packet.json` must be declared exactly once. Append a custody
event for each material act. The chain must begin with `packet_initialized`,
include validator-byte, target-clone, environment, execution, hashing and
attestation events, and end with `packet_sealed`. If the result is red, refused,
mismatched or interrupted, the chain must say it was preserved.

Validate the sealed directory offline with the endgame script from the separate
post-target checkout that supplied this procedure; it is intentionally absent
from the wave-25 target checkout. Verify its bytes first, and write the
validation report outside the sealed packet directory so the report does not
become an undeclared packet file:

```sh
VALIDATOR=/path/to/post-target-checkout/scripts/external_replication_endgame.py
test "$(sha256sum "$VALIDATOR" | cut -d' ' -f1)" = {validator_sha}
python3 "$VALIDATOR" validate-packet \\
  results/generated/external-replication \\
  --out results/generated/external-replication-validation-report.json
```

Exit zero means machine consistency only. It does not verify a signature, prove
independence, prove an arbitrary machine, promote the packet to tracked evidence,
close container-reproduction debt, validate the repository, fill an owner
evidence slot, close wave 17 or release ordering, or authorize publication,
upload or arXiv action. Those consequences require separate review and a dated
decision that has not happened here.
"""


def readme_text() -> str:
    return f"""# External replication evidence-packet endgame

Generated by `scripts/external_replication_endgame.py`; do not edit by hand.

This packet supplies machine-verifiable intake structure for a future independent
external replication of `{W25_INTEGRATED_HEAD}` ({W25_LABEL}):

- `{PROCEDURE_FILE}` — the exact operator procedure;
- `{PACKET_SCHEMA_FILE}` — the packet manifest schema;
- `{CUSTODY_SCHEMA_FILE}` — the custody-event schema;
- `{PACKET_TEMPLATE_FILE}` — the fill-in packet manifest;
- `{INDEX_FILE}` — upstream byte pins, custody controls, consequence controls and
  the exact negative state.

It is **not execution evidence**. Generating or checking it ran no independent
clone, validation tier, docker build, container, world regeneration, network call
or external-party command. No third-party execution evidence, independent-operator
evidence or arbitrary-machine evidence exists in this repository as a result of
this lane. The exact wave-22 local full-pool evidence and exact wave-24 hosted
full-pool evidence remain visible with their existing machine/runner boundaries.
"""


def build_index() -> dict[str, Any]:
    objects, pins = load_input_objects()
    inventory = tracked_container_inventory()
    negative = evidence_negative_state(objects, inventory)
    tooling = target_tooling_facts()
    return {
        "schema": SCHEMA_INDEX,
        "decision": DECISION,
        "lane": LANE,
        "what": "external replication packet schemas, custody/attestation/consequence controls and exact negative state for the open third-party/independent-operator/arbitrary-machine boundary; preparation and intake machinery only",
        "reference": {"label": W25_LABEL, "commit": W25_INTEGRATED_HEAD, "tree": target_tree()},
        "generator": {"path": SCRIPT_REL, "sha256": sha256_file(ROOT / SCRIPT_REL)},
        "target_contained_capture_and_intake": tooling,
        "post_target_validator": {
            "path": SCRIPT_REL,
            "sha256": sha256_file(ROOT / SCRIPT_REL),
            "reason": "the exact wave-25 target predates this packet format; packet validation is post-target intake tooling and never part of the executed target",
            "custody_rule": "a validator_bytes_verified event must name this script hash when this validator is used",
        },
        "upstream_input_pins": pins,
        "tracked_container_inventory": inventory,
        "exact_negative_state": negative,
        "custody_controls": custody_controls(),
        "consequence_controls": consequence_controls(),
        "execution_state": "packet_format_and_negative_state_only_not_executed",
        "evidence_boundary": {
            "third_party_execution": False,
            "independent_operator_execution": False,
            "arbitrary_machine_execution": False,
            "external_attestation_present": False,
            "external_packet_submitted": False,
            "external_evidence_fabricated": False,
            "machine_consistency_is_not_verification": True,
            "schema_validity_is_not_verification": True,
            "signature_hash_is_not_signature_verification": True,
            "sample_receipt_is_not_full_pool_evidence": True,
            "full_pool_reproduction_is_not_whole_repository_validation": True,
            "packet_format_repairs_no_container_debt_by_itself": True,
        },
        "non_actions": [
            "no repository clone was made by this generator",
            "no network was contacted",
            "no image was built and no container was started",
            "no world was regenerated and no validation tier was run",
            "no external party was contacted or invented",
            "no attestation, owner decision, evidence-slot fill, publication, upload, tag or pull request was made",
        ],
        "reading": [
            "This endgame narrows the open debt only by making a future external submission machine-checkable and by pinning the exact current negative state.",
            "The wave-22 full-pool receipt remains repository-local one-machine evidence; the wave-24 and wave-25 hosted full-pool receipts remain GitHub-control-plane one-machine evidence.",
            "No existing positive row is third-party, independent-operator or arbitrary-machine evidence; the hosted rows are not later-commit or whole-repository validation evidence.",
            "A future machine-consistent packet still enters quarantine as unverified/untracked until independent review and a dated preservation decision.",
        ],
    }


def build_files() -> dict[str, str]:
    schema_text = json_text(packet_schema())
    custody_schema_text = json_text(custody_event_schema())
    template_text = json_text(packet_template())
    procedure = operator_procedure_text()
    readme = readme_text()
    idx = build_index()
    idx["files"] = {
        rel: {"sha256": sha256_bytes(text.encode()), "bytes": len(text.encode())}
        for rel, text in sorted({
            README_FILE: readme,
            PROCEDURE_FILE: procedure,
            PACKET_SCHEMA_FILE: schema_text,
            CUSTODY_SCHEMA_FILE: custody_schema_text,
            PACKET_TEMPLATE_FILE: template_text,
        }.items())
    }
    idx["index_file"] = {
        "path": INDEX_FILE,
        "bytes": 0,
        "hash_policy": "not self-hashed; artifact_problems byte-compares the exact deterministic rendering",
    }
    for _ in range(8):
        size = len(json_text(idx).encode())
        if idx["index_file"]["bytes"] == size:
            break
        idx["index_file"]["bytes"] = size
    return {
        README_FILE: readme,
        PROCEDURE_FILE: procedure,
        PACKET_SCHEMA_FILE: schema_text,
        CUSTODY_SCHEMA_FILE: custody_schema_text,
        PACKET_TEMPLATE_FILE: template_text,
        INDEX_FILE: json_text(idx),
    }


def validate_core(idx: dict[str, Any]) -> list[str]:
    bad: list[str] = []
    if idx.get("schema") != SCHEMA_INDEX:
        bad.append("the endgame index has the wrong schema")
    if idx.get("decision") != DECISION or idx.get("lane") != LANE:
        bad.append("the endgame index does not carry the D343 lane identity")
    if idx.get("execution_state") != "packet_format_and_negative_state_only_not_executed":
        bad.append("the endgame index is not typed packet-format/negative-state only")
    boundary = idx.get("evidence_boundary") or {}
    for key in ("third_party_execution", "independent_operator_execution", "arbitrary_machine_execution",
                "external_attestation_present", "external_packet_submitted", "external_evidence_fabricated"):
        if boundary.get(key) is not False:
            bad.append(f"the evidence boundary does not keep {key} false")
    for key in ("machine_consistency_is_not_verification", "schema_validity_is_not_verification",
                "signature_hash_is_not_signature_verification", "sample_receipt_is_not_full_pool_evidence",
                "full_pool_reproduction_is_not_whole_repository_validation",
                "packet_format_repairs_no_container_debt_by_itself"):
        if boundary.get(key) is not True:
            bad.append(f"the evidence boundary does not keep {key} true")
    negative = idx.get("exact_negative_state") or {}
    entries = {row.get("id"): row for row in negative.get("entries") or []}
    expected_states = {
        "third_party_execution": "absent",
        "independent_operator_execution": "absent",
        "arbitrary_machine_execution": "absent",
        "wave22_full_pool_receipt_boundary": "present_but_local_one_machine_not_independent",
        "wave24_hosted_full_receipt_boundary": "present_but_github_control_plane_one_machine_not_independent",
        "wave25_integrated_head_container_execution": "present_but_github_control_plane_one_machine_not_independent",
        "wave23_exact_head_container_execution": "absent",
    }
    if set(entries) != set(expected_states):
        bad.append("the exact negative state does not carry exactly the required entries")
    for key, state in expected_states.items():
        if entries.get(key, {}).get("exact_state") != state:
            bad.append(f"the exact negative state entry {key} is not {state}")
    third = entries.get("third_party_execution", {}).get("machine_basis") or {}
    if third.get("readiness_external_attestation_present") is not False or third.get("execution_proof_third_party_execution") is not False:
        bad.append("the third-party negative state is not bound to the readiness/proof false boundaries")
    if third.get("tracked_rows_with_runner_kind_third_party_count") != 0:
        bad.append("the third-party negative state sees a nonzero tracked third-party runner count")
    independent = entries.get("independent_operator_execution", {}).get("machine_basis") or {}
    if independent.get("w24_binding_counts_as") is not False or independent.get("tracked_rows_with_runner_kind_independent_operator_count") != 0:
        bad.append("the independent-operator negative state is not exactly absent")
    arbitrary = entries.get("arbitrary_machine_execution", {}).get("machine_basis") or {}
    if arbitrary.get("w24_binding_counts_as") is not False or arbitrary.get("w22_extends_to_other_machines") is not False:
        bad.append("the arbitrary-machine negative state is not exactly absent")
    w25 = entries.get("wave25_integrated_head_container_execution", {}).get("machine_basis") or {}
    if (w25.get("tracked_receipt_rows_at_exact_head_count") != 1 or w25.get("target_commit") != W25_INTEGRATED_HEAD
            or w25.get("runner_kind") != "github-actions" or w25.get("outcome") != "reproduced_full"
            or w25.get("third_party_execution_counted") is not False
            or w25.get("independent_operator_execution_counted") is not False
            or w25.get("arbitrary_machine_execution_counted") is not False
            or w25.get("evidence_for_later_commits_counted") is not False
            or w25.get("whole_repository_validation_counted") is not False):
        bad.append("the wave-25 container bounded-positive state is not exact")
    consequences = idx.get("consequence_controls") or {}
    automatic = consequences.get("automatic_consequences_never_follow") or {}
    for key in ("counts_as_third_party_execution", "counts_as_independent_operator_evidence",
                "counts_as_arbitrary_machine_evidence", "closes_container_reproduction_debt",
                "validates_the_whole_repository", "changes_a_registered_result",
                "fills_an_owner_external_evidence_slot", "closes_wave17_or_release_ordering",
                "authorizes_publication_upload_or_arxiv_action"):
        if automatic.get(key) is not False:
            bad.append(f"consequence control {key} is not false")
    if consequences.get("cryptographic_signature_verification_performed") is not False:
        bad.append("the consequence controls claim cryptographic signature verification")
    custody = idx.get("custody_controls") or {}
    if custody.get("custody_chain_is_machine_checked_consistency_not_truth") is not True:
        bad.append("the custody controls do not separate consistency from truth")
    if custody.get("event_types") != list(CUSTODY_EVENTS):
        bad.append("the custody event enumeration changed")
    return sorted(set(bad))


def artifact_problems(root: Path = OUT_ROOT) -> list[str]:
    expected = build_files()
    bad: list[str] = []
    if not root.is_dir():
        return ["the external replication endgame packet is absent"]
    for rel, text in expected.items():
        path = root / rel
        if not path.is_file():
            bad.append(f"missing generated endgame file {rel}")
        elif path.read_text() != text:
            bad.append(f"stale generated endgame file {rel}")
    extra = sorted(p.name for p in root.iterdir() if p.is_file() and p.name not in expected)
    if extra:
        bad.append(f"unexpected files in the external replication endgame packet: {extra}")
    if bad:
        return bad
    idx = json.loads((root / INDEX_FILE).read_text())
    bad += validate_core(idx)
    combined = "".join((root / rel).read_text() for rel in expected)
    for forbidden in ("/home/", "/Users/", "-----BEGIN", "ghp_", "github_pat_", "sk-"):
        if forbidden in combined:
            bad.append(f"the generated endgame packet contains forbidden text {forbidden!r}")
    return sorted(set(bad))


# ---------------------------------------------------------------------------
# future packet intake: offline machine consistency, never evidence promotion


def artifact_refs(packet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    artifacts = packet.get("artifacts") or {}
    refs = {key: artifacts.get(key) for key in ARTIFACT_KEYS if isinstance(artifacts.get(key), dict)}
    for row in artifacts.get("additional_files") or []:
        if isinstance(row, dict) and row.get("path"):
            refs["additional:" + row["path"]] = row
    return refs


def safe_join(packet_dir: Path, rel: str) -> Path | None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", rel or ""):
        return None
    parts = Path(rel).parts
    if any(part in (".", "..") for part in parts):
        return None
    cursor = packet_dir
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            return None
    path = (packet_dir / rel).resolve()
    root = packet_dir.resolve()
    if path != root and root not in path.parents:
        return None
    return path


def artifact_file_problems(packet: dict[str, Any], packet_dir: Path) -> tuple[list[str], dict[str, Path]]:
    bad: list[str] = []
    paths: dict[str, Path] = {}
    refs = artifact_refs(packet)
    seen_paths: dict[str, str] = {}
    for key, ref in refs.items():
        rel = ref.get("path")
        lexical = packet_dir / (rel or "")
        path = safe_join(packet_dir, rel or "")
        if path is None:
            bad.append(f"artifact {key} has an unsafe or missing relative path")
            continue
        if lexical.is_symlink():
            bad.append(f"artifact {key} is a symlink")
            continue
        if rel in seen_paths:
            bad.append(f"artifact {key} repeats path {rel} used by {seen_paths[rel]}")
        seen_paths[rel or ""] = key
        if not path.is_file():
            bad.append(f"artifact {key} is absent at {rel}")
            continue
        data = path.read_bytes()
        if sha256_bytes(data) != ref.get("sha256"):
            bad.append(f"artifact {key} bytes do not match its SHA-256 row")
        if len(data) != ref.get("bytes"):
            bad.append(f"artifact {key} byte count does not match its row")
        paths[key] = path
    artifacts = packet.get("artifacts") or {}
    fixed_paths = {
        "environment_manifest": "operator-environment.json",
        "attestation": "operator-attestation.json",
        "receipt": "capture/container_receipt.json",
        "intake_report": "intake-report.json",
    }
    fixed_paths.update({key: "capture/" + filename for key, filename in ARTIFACT_FILE_NAMES.items()})
    for key, expected in fixed_paths.items():
        ref = artifacts.get(key) or {}
        if ref.get("path") != expected:
            bad.append(f"artifact {key} must be at {expected}")
    declared_paths = {ref.get("path") for ref in refs.values() if ref.get("path")}
    declared_paths.add(PACKET_MANIFEST_NAME)
    actual_paths = {
        str(path.relative_to(packet_dir))
        for path in packet_dir.rglob("*")
        if path.is_file() or path.is_symlink()
    }
    for rel in sorted(actual_paths - declared_paths):
        bad.append(f"packet directory carries undeclared file {rel}")
    for rel in sorted(declared_paths - actual_paths - {PACKET_MANIFEST_NAME}):
        if not any(f"artifact {key} is absent at {rel}" == problem for key in refs for problem in bad):
            bad.append(f"packet artifact row declares missing file {rel}")
    return sorted(set(bad)), paths


def parse_utc(value: str):
    return T.parse_utc(value)


def custody_problems(packet: dict[str, Any], refs: dict[str, Path]) -> list[str]:
    bad: list[str] = []
    custody = packet.get("custody") or {}
    events = custody.get("events") or []
    if not events:
        return ["the custody chain has no events"]
    sequences = [row.get("sequence") for row in events if isinstance(row, dict)]
    if sequences != list(range(1, len(events) + 1)):
        bad.append("custody event sequences are not contiguous integers starting at 1")
    times = [parse_utc(row.get("time_utc", "")) for row in events if isinstance(row, dict)]
    if any(t is None for t in times):
        bad.append("a custody event has no parseable UTC timestamp")
    elif times != sorted(times):
        bad.append("custody event timestamps decrease within the chain")
    kinds = [row.get("event") for row in events if isinstance(row, dict)]
    if kinds[0] != "packet_initialized" or kinds[-1] != "packet_sealed":
        bad.append("the custody chain does not begin packet_initialized and end packet_sealed")
    required = {"validator_bytes_verified", "target_clone_verified", "environment_captured",
                "execution_started", "artifacts_hashed", "attestation_completed"}
    missing = sorted(required - set(kinds))
    if missing:
        bad.append("the custody chain lacks required events: " + ", ".join(missing))
    outcome = (packet.get("execution_claim") or {}).get("outcome")
    interrupted = outcome == "interrupted" or (packet.get("execution_claim") or {}).get("interrupted") is True
    finished_count = kinds.count("execution_finished")
    interrupted_count = kinds.count("execution_interrupted")
    if interrupted:
        if interrupted_count != 1 or finished_count != 0:
            bad.append("an interrupted packet does not carry exactly one execution_interrupted custody event")
        if "negative_or_interrupted_result_preserved" not in kinds:
            bad.append("an interrupted packet does not record preservation of the interrupted state")
    elif interrupted_count != 0 or finished_count != 1:
        bad.append("a non-interrupted packet does not carry exactly one execution_finished custody event")
    validator_hash = sha256_file(ROOT / SCRIPT_REL)
    validator_events = [row for row in events if isinstance(row, dict) and row.get("event") == "validator_bytes_verified"]
    if len(validator_events) != 1 or validator_events[0].get("validator_sha256") != validator_hash:
        bad.append("the custody chain does not bind exactly one validator_bytes_verified event to this validator's bytes")
    # Compare by the packet-declared relative path rather than filesystem spelling.
    declared = {}
    for key, ref in artifact_refs(packet).items():
        if key in refs and ref.get("path"):
            declared[ref["path"]] = ref
    for row in events:
        if not isinstance(row, dict):
            continue
        rel = row.get("artifact_path")
        artifact_hash = row.get("artifact_sha256")
        if (rel is None) != (artifact_hash is None):
            bad.append("a custody artifact event carries exactly one of artifact_path and artifact_sha256")
        if row.get("validator_sha256") is not None and row.get("event") != "validator_bytes_verified":
            bad.append("a non-validator custody event carries validator_sha256")
        if rel is not None:
            ref = declared.get(rel)
            if ref is None:
                bad.append(f"a custody artifact event names undeclared path {rel}")
            elif artifact_hash != ref.get("sha256"):
                bad.append(f"a custody artifact hash for {rel} differs from the packet artifact row")
    return sorted(set(bad))


def cross_consistency_problems(packet: dict[str, Any], paths: dict[str, Path]) -> list[str]:
    bad: list[str] = []
    try:
        att = json.loads(paths["attestation"].read_text())
    except (KeyError, OSError, ValueError):
        return ["the attestation artifact is absent or not JSON"]
    try:
        receipt = json.loads(paths["receipt"].read_text())
    except (KeyError, OSError, ValueError):
        receipt = None
    target = packet.get("target") or {}
    if (att.get("subject") or {}) != {
        "repository_url": target.get("repository_url"),
        "commit": target.get("commit"),
        "tree": target.get("tree"),
    }:
        bad.append("the attestation subject does not exactly equal the packet target")
    op = packet.get("operator") or {}
    att_op = att.get("operator") or {}
    for key in ("operator_id", "independent_of_repository_authors", "conflict_of_interest_disclosure"):
        if att_op.get(key) != op.get(key):
            bad.append(f"the attestation operator block differs at {key}")
    claim = packet.get("execution_claim") or {}
    ex = att.get("execution") or {}
    for key in ("mode", "pool_scope", "outcome", "started_utc", "finished_utc", "no_step_rerun"):
        if ex.get(key) != claim.get(key):
            bad.append(f"the attestation execution block differs at {key}")
    try:
        intake = json.loads(paths["intake_report"].read_text())
    except (KeyError, OSError, ValueError):
        intake = None
        bad.append("the intake report artifact is absent or not JSON")
    if intake is not None:
        att_ref = (packet.get("artifacts") or {}).get("attestation") or {}
        att_method_for_class = ((att.get("authentication") or {}).get("method"))
        expected_class = ("schema_valid_unauthenticated_attestation_not_verified_not_tracked"
                          if att_method_for_class == "none" else
                          "schema_valid_signed_attestation_signature_not_verified_not_tracked")
        if intake.get("schema") != "malha.thirdparty_replication_attestation_intake/1":
            bad.append("the intake report is not the existing attestation-intake schema")
        if intake.get("attestation_file") != Path(att_ref.get("path", "")).name:
            bad.append("the intake report names a different attestation file")
        if intake.get("attestation_sha256") != att_ref.get("sha256"):
            bad.append("the intake report attestation hash differs from the packet artifact row")
        if intake.get("classification") != expected_class:
            bad.append("the intake report classification is not the expected non-promoting classification")
        if intake.get("problems") != []:
            bad.append("the intake report carries semantic problems in a machine-consistent packet")
        counts = intake.get("counts_as") or {}
        if counts.get("schema_valid_attestation") is not True:
            bad.append("the intake report does not record schema-valid attestation status")
        for key in ("verified_third_party_execution", "tracked_repository_evidence",
                    "full_pool_evidence_when_scope_is_sample"):
            if counts.get(key) is not False:
                bad.append(f"the intake report does not keep {key} false")
    art = att.get("artifacts") or {}
    env_ref = (packet.get("artifacts") or {}).get("environment_manifest") or {}
    receipt_ref = (packet.get("artifacts") or {}).get("receipt") or {}
    if art.get("environment_manifest_sha256") != env_ref.get("sha256"):
        bad.append("the attestation environment hash differs from the packet artifact row")
    if art.get("receipt_sha256") != receipt_ref.get("sha256"):
        bad.append("the attestation receipt hash differs from the packet artifact row")
    if receipt is not None:
        if receipt.get("git_commit") not in (None, target.get("commit")):
            bad.append("the receipt names a commit other than the packet target")
        if receipt.get("outcome") not in (None, claim.get("outcome")):
            bad.append("the receipt outcome differs from the packet execution claim")
    auth = packet.get("authentication") or {}
    method = auth.get("packet_signature_method")
    sig = auth.get("packet_signature_sha256")
    additional = (packet.get("artifacts") or {}).get("additional_files") or []
    additional_hashes = {row.get("sha256") for row in additional if isinstance(row, dict)}
    if method == "none" and sig is not None:
        bad.append("an unauthenticated packet carries a packet signature hash")
    if method not in (None, "none"):
        if sig is None:
            bad.append("a signed packet carries no packet signature hash")
        elif sig not in additional_hashes:
            bad.append("a signed packet carries no additional artifact whose bytes hash to packet_signature_sha256")
    att_auth = att.get("authentication") or {}
    att_method = att_auth.get("method")
    att_sig = att_auth.get("signature_sha256")
    if att_method not in (None, "none") and att_sig not in additional_hashes:
        bad.append("a signed attestation carries no additional artifact whose bytes hash to signature_sha256")
    return sorted(set(bad))


def validate_packet(packet_dir: Path) -> dict[str, Any]:
    packet_dir = Path(packet_dir)
    report: dict[str, Any] = {
        "schema": "malha.external_replication_packet_validation/1",
        "packet_dir_name": packet_dir.name,
        "validator": {"path": SCRIPT_REL, "sha256": sha256_file(ROOT / SCRIPT_REL)},
        "cryptographic_signatures_verified": False,
        "operator_independence_verified": False,
        "arbitrary_machine_verified": False,
        "tracked_evidence_promotion": False,
        "problems": [],
    }
    manifest = packet_dir / PACKET_MANIFEST_NAME
    if not manifest.is_file():
        report["problems"] = [f"{PACKET_MANIFEST_NAME} is absent"]
        report["classification"] = "packet_invalid_not_machine_consistent_not_evidence"
        return report
    try:
        packet = json.loads(manifest.read_text())
    except ValueError:
        report["problems"] = [f"{PACKET_MANIFEST_NAME} is not JSON"]
        report["classification"] = "packet_invalid_not_machine_consistent_not_evidence"
        return report
    schema = packet_schema()
    problems = T.schema_errors(packet, schema, schema)
    problems += T.privacy_problems(packet)
    file_bad, paths = artifact_file_problems(packet, packet_dir)
    problems += file_bad
    if "attestation" in paths and "environment_manifest" in paths and "receipt" in paths:
        try:
            att = json.loads(paths["attestation"].read_text())
            capture_dir = packet_dir / "capture"
            att_bad = T.attestation_problems(
                att,
                environment_path=paths["environment_manifest"],
                receipt_path=paths["receipt"],
                capture_dir=capture_dir,
            )
            # The inherited intake compares the capture hash with the validator's
            # current tree. For this exact target the pinned target bytes are the
            # authoritative comparison; they are currently identical, and keeping
            # the rule target-relative prevents a later tooling edit from rewriting
            # the meaning of an old packet.
            target_capture_sha = target_tooling_facts()["scripts/thirdparty_capture.py"]["sha256"]
            filtered = []
            inherited_capture_error = "supplied environment manifest: capture_tool_sha256 is not the hash of this tree's scripts/thirdparty_capture.py"
            env_capture_sha = None
            try:
                env_capture_sha = (json.loads(paths["environment_manifest"].read_text()).get("capture") or {}).get("capture_tool_sha256")
            except ValueError:
                pass
            for problem in att_bad:
                if problem == inherited_capture_error and env_capture_sha == target_capture_sha:
                    continue
                filtered.append(problem)
            problems += filtered
        except ValueError:
            problems.append("the attestation artifact is not JSON")
    else:
        problems.append("attestation, environment manifest and receipt artifacts are not all available for intake")
    problems += cross_consistency_problems(packet, paths)
    problems += custody_problems(packet, paths)
    problems = sorted(set(problems))
    report["problems"] = problems
    report["packet_id"] = packet.get("packet_id")
    report["target"] = packet.get("target")
    if problems:
        classification = "packet_invalid_not_machine_consistent_not_evidence"
    else:
        att_method = "none"
        try:
            att_method = (json.loads(paths["attestation"].read_text()).get("authentication") or {}).get("method") or "none"
        except (KeyError, OSError, ValueError):
            pass
        packet_method = (packet.get("authentication") or {}).get("packet_signature_method") or "none"
        if att_method == "none" or packet_method == "none":
            classification = "packet_machine_consistent_unauthenticated_incomplete_not_verified_not_tracked"
        else:
            classification = "packet_machine_consistent_signed_signature_unverified_not_verified_not_tracked"
    report["classification"] = classification
    report["counts_as"] = copy.deepcopy(consequence_controls()["automatic_consequences_never_follow"])
    report["exit_zero_meaning_when_no_problems"] = "machine consistency only; never external, independent, arbitrary-machine or tracked evidence"
    return report


def mutation_index(kind: str) -> dict[str, Any]:
    idx = copy.deepcopy(build_index())
    if kind == "third_party_overclaim":
        idx["evidence_boundary"]["third_party_execution"] = True
    elif kind == "independent_overclaim":
        idx["exact_negative_state"]["entries"][1]["exact_state"] = "present"
    elif kind == "arbitrary_overclaim":
        idx["exact_negative_state"]["entries"][2]["machine_basis"]["w24_binding_counts_as"] = True
    elif kind == "wave25_execution_overclaim":
        idx["exact_negative_state"]["entries"][5]["machine_basis"]["third_party_execution_counted"] = True
    elif kind == "signature_verification_overclaim":
        idx["consequence_controls"]["cryptographic_signature_verification_performed"] = True
    elif kind == "automatic_promotion_overclaim":
        idx["consequence_controls"]["automatic_consequences_never_follow"]["counts_as_independent_operator_evidence"] = True
    else:
        raise AssertionError(kind)
    return idx


def negative_controls() -> list[dict[str, Any]]:
    rows = []
    for kind, what in (
        ("third_party_overclaim", "tracked third-party execution is asserted"),
        ("independent_overclaim", "independent-operator evidence is asserted present"),
        ("arbitrary_overclaim", "the arbitrary-machine negative state is flipped"),
        ("wave25_execution_overclaim", "the exact wave-25 hosted receipt is promoted to third-party evidence"),
        ("signature_verification_overclaim", "a hash is represented as cryptographic verification"),
        ("automatic_promotion_overclaim", "machine consistency is represented as automatic evidence promotion"),
    ):
        bad = validate_core(mutation_index(kind))
        rows.append({"control": kind, "what": what, "rejected": bool(bad), "pass": bool(bad)})
    return rows


def cmd_write(a) -> int:
    files = build_files()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        (OUT_ROOT / rel).write_text(text)
    print(f"external_replication_endgame: wrote {OUT_ROOT}; packet format and exact negative state only, no execution")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    controls = negative_controls()
    failed = [row for row in controls if row["pass"] is not True]
    if failed:
        bad += ["negative control did not reject: " + row["control"] for row in failed]
    for problem in bad:
        print(f"external_replication_endgame check: {problem}", file=sys.stderr)
    if bad:
        return 1
    print("external_replication_endgame check: ok: deterministic packet format, custody/consequence controls and exact negative state current; no execution, attestation or external evidence claimed; "
          f"{len(controls)} mutation controls rejected")
    return 0


def cmd_validate_packet(a) -> int:
    report = validate_packet(Path(a.packet_dir))
    text = json_text(report)
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
    else:
        print(text, end="")
    if report["problems"]:
        print("external_replication_endgame validate-packet: NOT machine-consistent; not evidence", file=sys.stderr)
        return 1
    print("external_replication_endgame validate-packet: machine-consistent bytes only; unverified and untracked; not evidence", file=sys.stderr)
    return 0


def cmd_controls(a) -> int:
    rows = negative_controls()
    print(json_text({"schema": "malha.external_replication_endgame_controls/1", "controls": rows}), end="")
    return 0 if all(row["pass"] for row in rows) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    v = sub.add_parser("validate-packet")
    v.add_argument("packet_dir")
    v.add_argument("--out")
    v.set_defaults(fn=cmd_validate_packet)
    n = sub.add_parser("controls")
    n.set_defaults(fn=cmd_controls)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
