"""Focused offline tests for the external replication endgame packet (D343).

The packet fixture built here is synthetic scratch data. It is not an external
attestation, not evidence of an independent operator or machine, and not a
replication. No test contacts a network, clones a repository, builds an image,
starts a container, regenerates a world or runs a validation tier.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load("external_replication_endgame_t", ROOT / "scripts" / "external_replication_endgame.py")
T = _load("thirdparty_replication_readiness_t", ROOT / "scripts" / "thirdparty_replication_readiness.py")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1) + "\n")


def file_row(path: Path, root: Path) -> dict:
    return {"path": str(path.relative_to(root)), "sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}


def attestation_file_row(name: str, path: Path) -> dict:
    return {"name": name, "sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}


def synthetic_packet(root: Path) -> dict:
    """Build one internally consistent synthetic packet in scratch and return its manifest."""
    cap = root / "capture"
    cap.mkdir(parents=True)
    commit, tree = E.W25_INTEGRATED_HEAD, E.target_tree()
    (cap / "command.log").write_text("synthetic command log\n")
    raw = {
        "schema": "synthetic-raw-capture",
        "machine": {"os_name": "Linux", "os_release": "test", "machine_arch": "x86_64",
                    "cpu_logical_count": 2, "memory_total_bytes": 1024},
        "software": {"git_version": "git version 2", "uv_version": "uv 1", "python_version": "3.12.16",
                     "docker_version": "docker 1", "tesseract_version": "tesseract 5"},
        "resources": {"filesystem_free_bytes_at_capture_start": 1000},
    }
    write_json(cap / "capture_environment.raw.json", raw)
    events = [
        {"schema": "e", "run_id": "r", "time_utc": "2026-12-08T00:00:00Z", "event": "run_started",
         "argv": ["synthetic"], "heartbeat_seconds": 30},
        {"schema": "e", "run_id": "r", "time_utc": "2026-12-08T00:00:01Z", "event": "heartbeat"},
        {"schema": "e", "run_id": "r", "time_utc": "2026-12-08T00:00:02Z", "event": "run_finished",
         "command_exit_code": 0},
    ]
    (cap / "events.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in events))
    write_json(cap / "run.json", {"schema": "run", "run_id": "r", "argv": ["synthetic"]})
    write_json(cap / "outcome.json", {"schema": "outcome", "run_id": "r", "terminal_event": "run_finished", "command_exit_code": 0})
    (cap / "run.lock").write_text("{\"schema\":\"run-lock\",\"pid\":1}\n")
    write_json(cap / "container_receipt.json", {
        "schema": "synthetic-receipt-not-replication-evidence", "git_commit": commit,
        "outcome": "reproduced_full", "replication_evidence": False,
    })
    operator = {
        "operator_id": "synthetic-operator",
        "independent_of_repository_authors": True,
        "conflict_of_interest_disclosure": "synthetic test fixture; not a fact about an operator",
    }
    env = {
        "schema": T.SCHEMA_ENV, "manifest_version": 1, "operator": operator,
        "machine": raw["machine"],
        "software": {"git_version": "git version 2", "uv_version": "uv 1", "python_version": "3.12.16",
                     "docker_version": "docker 1", "tesseract_version": "tesseract 5"},
        "execution_environment": {"network_setup_use": "none", "container_network_disabled": "yes",
                                  "cpus_requested": 2, "workers": 2, "filesystem_free_bytes_at_start": 1000},
        "privacy": {"no_hostname": True, "no_username": True, "no_network_identity": True,
                    "no_absolute_home_paths": True, "no_secrets_or_tokens": True},
        "capture": {"captured_at_utc": "2026-12-08T00:00:00Z", "capture_method": "scripts/thirdparty_capture.py",
                    "capture_tool_sha256": E.target_tooling_facts()["scripts/thirdparty_capture.py"]["sha256"]},
    }
    write_json(root / "operator-environment.json", env)
    files = [
        attestation_file_row("command.log", cap / "command.log"),
        attestation_file_row("events.jsonl", cap / "events.jsonl"),
        attestation_file_row("capture_environment.raw.json", cap / "capture_environment.raw.json"),
        attestation_file_row("operator-environment.json", root / "operator-environment.json"),
        attestation_file_row("container_receipt.json", cap / "container_receipt.json"),
    ]
    attestation = {
        "schema": T.SCHEMA_ATTEST, "attestation_version": 1, "attestation_id": "synthetic-attestation",
        "operator": operator,
        "subject": {"repository_url": E.PUBLIC_REMOTE, "commit": commit, "tree": tree},
        "execution": {"mode": "container_pool_full", "pool_scope": "full",
                      "started_utc": "2026-12-08T00:00:00Z", "finished_utc": "2026-12-08T00:00:02Z",
                      "outcome": "reproduced_full",
                      "commands": [{"argv": ["uv", "run", "python", "scripts/repro_pool_container.py", "run"],
                                    "exit_code": 0, "log_sha256": sha((cap / "command.log").read_bytes())}],
                      "no_step_rerun": True},
        "artifacts": {"receipt_name": "container_receipt.json",
                      "receipt_sha256": sha((cap / "container_receipt.json").read_bytes()),
                      "environment_manifest_name": "operator-environment.json",
                      "environment_manifest_sha256": sha((root / "operator-environment.json").read_bytes()),
                      "files": files},
        "quiet_interruption_evidence": {"capture_wrapper": "scripts/thirdparty_capture.py",
                                        "progress_journal_present": True, "process_lock_used": True,
                                        "heartbeat_seconds": 30, "terminal_event": "run_finished",
                                        "interrupted": False, "no_partial_pass_claimed": True,
                                        "quiet_period_policy": "synthetic test"},
        "independence_and_scope": {"independent_operator": True, "sample_is_not_full_pool": True,
                                   "not_tracked_until_intake": True, "no_registered_result_rescored": True,
                                   "no_frozen_input_modified": True},
        "authentication": {"method": "gpg_signature", "signed_at_utc": "2026-12-08T00:00:03Z",
                           "signature_sha256": sha(b"signature")},
    }
    write_json(root / "operator-attestation.json", attestation)
    write_json(root / "intake-report.json", {
        "schema": "malha.thirdparty_replication_attestation_intake/1",
        "attestation_file": "operator-attestation.json",
        "attestation_sha256": sha((root / "operator-attestation.json").read_bytes()),
        "classification": "schema_valid_signed_attestation_signature_not_verified_not_tracked",
        "problems": [],
        "counts_as": {
            "schema_valid_attestation": True,
            "verified_third_party_execution": False,
            "tracked_repository_evidence": False,
            "full_pool_evidence_when_scope_is_sample": False,
        },
    })
    (root / "attestation.signature").write_bytes(b"signature")
    (root / "packet.signature").write_bytes(b"packet signature")
    refs = {
        "environment_manifest": file_row(root / "operator-environment.json", root),
        "attestation": file_row(root / "operator-attestation.json", root),
        "receipt": file_row(cap / "container_receipt.json", root),
        "capture_run_manifest": file_row(cap / "run.json", root),
        "capture_events": file_row(cap / "events.jsonl", root),
        "capture_log": file_row(cap / "command.log", root),
        "capture_environment_raw": file_row(cap / "capture_environment.raw.json", root),
        "capture_outcome": file_row(cap / "outcome.json", root),
        "capture_lock": file_row(cap / "run.lock", root),
        "intake_report": file_row(root / "intake-report.json", root),
    }
    additional_files = [file_row(root / "attestation.signature", root), file_row(root / "packet.signature", root)]

    def event(seq: int, name: str, rel: str | None = None) -> dict:
        row = {"sequence": seq, "event": name, "time_utc": f"2026-12-08T00:00:0{seq}Z",
               "actor": "operator", "note": "synthetic custody fixture"}
        if name == "validator_bytes_verified":
            row["validator_sha256"] = E.sha256_file(ROOT / "scripts" / "external_replication_endgame.py")
        if rel:
            ref = next(row for row in refs.values() if row["path"] == rel)
            row["artifact_path"] = rel
            row["artifact_sha256"] = ref["sha256"]
        return row

    custody_events = [
        event(1, "packet_initialized"),
        event(2, "validator_bytes_verified"),
        event(3, "target_clone_verified"),
        event(4, "environment_captured", "operator-environment.json"),
        event(5, "execution_started"),
        event(6, "execution_finished"),
        event(7, "artifacts_hashed", "capture/container_receipt.json"),
        event(8, "attestation_completed", "operator-attestation.json"),
        event(9, "packet_sealed"),
    ]
    packet = {
        "schema": E.SCHEMA_PACKET, "packet_version": 1, "packet_id": "synthetic-packet",
        "created_utc": "2026-12-08T00:00:09Z",
        "target": {"repository_url": E.PUBLIC_REMOTE, "commit": commit, "tree": tree, "label": E.W25_LABEL},
        "operator": {**operator, "independent_of_hosted_runner_control_plane": True,
                     "machine_relationship_disclosure": "synthetic fixture"},
        "execution_claim": {"mode": "container_pool_full", "pool_scope": "full", "outcome": "reproduced_full",
                            "started_utc": "2026-12-08T00:00:00Z", "finished_utc": "2026-12-08T00:00:02Z",
                            "capture_dir": "capture", "exact_target_commit_executed": True,
                            "one_command_one_capture": True, "no_step_rerun": True, "interrupted": False},
        "artifacts": {**refs, "additional_files": additional_files},
        "custody": {"chain_id": "synthetic-chain", "events": custody_events,
                    "chain_complete": True, "negative_or_interrupted_state_preserved": True},
        "consequence_acknowledgement": {key: True for key in E.CONSEQUENCE_KEYS},
        "authentication": {"packet_signature_method": "gpg_signature", "packet_signature_sha256": sha(b"packet signature")},
    }
    write_json(root / "packet.json", packet)
    return packet


def test_committed_endgame_artifacts_are_deterministic_and_keep_the_exact_negative_state():
    assert E.artifact_problems() == []
    idx = json.loads((E.OUT_ROOT / E.INDEX_FILE).read_text())
    assert idx["schema"] == E.SCHEMA_INDEX
    assert idx["decision"] == "D343"
    assert idx["lane"] == "thirdparty-independentoperator-evidence-packet-endgame"
    assert idx["reference"]["commit"] == E.W25_INTEGRATED_HEAD
    assert idx["reference"]["tree"] == E.target_tree()
    assert idx["execution_state"] == "packet_format_and_negative_state_only_not_executed"
    boundary = idx["evidence_boundary"]
    for key in ("third_party_execution", "independent_operator_execution", "arbitrary_machine_execution",
                "external_attestation_present", "external_packet_submitted", "external_evidence_fabricated"):
        assert boundary[key] is False
    entries = {row["id"]: row for row in idx["exact_negative_state"]["entries"]}
    assert entries["third_party_execution"]["exact_state"] == "absent"
    assert entries["independent_operator_execution"]["exact_state"] == "absent"
    assert entries["arbitrary_machine_execution"]["exact_state"] == "absent"
    assert entries["wave22_full_pool_receipt_boundary"]["exact_state"] == "present_but_local_one_machine_not_independent"
    assert entries["wave24_hosted_full_receipt_boundary"]["exact_state"] == "present_but_github_control_plane_one_machine_not_independent"
    wave25 = entries["wave25_integrated_head_container_execution"]
    assert wave25["exact_state"] == "present_but_github_control_plane_one_machine_not_independent"
    assert wave25["machine_basis"]["tracked_receipt_rows_at_exact_head_count"] == 1
    assert wave25["machine_basis"]["runner_kind"] == "github-actions"
    assert wave25["machine_basis"]["third_party_execution_counted"] is False
    assert wave25["machine_basis"]["independent_operator_execution_counted"] is False
    assert wave25["machine_basis"]["arbitrary_machine_execution_counted"] is False
    automatic = idx["consequence_controls"]["automatic_consequences_never_follow"]
    assert all(value is False for value in automatic.values())
    assert idx["consequence_controls"]["cryptographic_signature_verification_performed"] is False
    assert len(idx["non_actions"]) == 6
    assert idx["index_file"]["bytes"] == (E.OUT_ROOT / E.INDEX_FILE).stat().st_size
    procedure = (E.OUT_ROOT / E.PROCEDURE_FILE).read_text()
    assert E.W25_INTEGRATED_HEAD in procedure
    assert "did not clone" in procedure
    assert "never a partial pass" in procedure
    assert "machine consistency only" in procedure


def test_packet_schemas_template_and_index_mutation_controls_are_machine_checked():
    schema = json.loads((E.OUT_ROOT / E.PACKET_SCHEMA_FILE).read_text())
    custody_schema = json.loads((E.OUT_ROOT / E.CUSTODY_SCHEMA_FILE).read_text())
    assert schema["properties"]["target"]["properties"]["commit"]["const"] == E.W25_INTEGRATED_HEAD
    assert schema["properties"]["target"]["properties"]["tree"]["const"] == E.target_tree()
    assert custody_schema["properties"]["event"]["enum"] == list(E.CUSTODY_EVENTS)
    template = json.loads((E.OUT_ROOT / E.PACKET_TEMPLATE_FILE).read_text())
    assert template["schema"] == E.SCHEMA_PACKET
    assert template["target"]["commit"] == E.W25_INTEGRATED_HEAD
    rows = E.negative_controls()
    assert len(rows) == 6
    assert all(row["pass"] is True and row["rejected"] is True for row in rows)
    assert {row["control"] for row in rows} == {
        "third_party_overclaim", "independent_overclaim", "arbitrary_overclaim",
        "wave25_execution_overclaim", "signature_verification_overclaim", "automatic_promotion_overclaim",
    }


def test_validate_packet_accepts_only_machine_consistent_synthetic_bytes_without_evidence_promotion(tmp_path):
    packet_dir = tmp_path / "packet"
    synthetic_packet(packet_dir)
    report = E.validate_packet(packet_dir)
    assert report["problems"] == []
    assert report["classification"] == "packet_machine_consistent_signed_signature_unverified_not_verified_not_tracked"
    assert report["cryptographic_signatures_verified"] is False
    assert report["operator_independence_verified"] is False
    assert report["arbitrary_machine_verified"] is False
    assert report["tracked_evidence_promotion"] is False
    assert all(value is False for value in report["counts_as"].values())
    assert "never external, independent, arbitrary-machine or tracked evidence" in report["exit_zero_meaning_when_no_problems"]


def test_validate_packet_rejects_hash_custody_target_consequence_and_privacy_mutations(tmp_path):
    base = tmp_path / "base"
    synthetic_packet(base)

    def mutated(kind: str) -> Path:
        dst = tmp_path / kind
        shutil.copytree(base, dst)
        packet_path = dst / "packet.json"
        packet = json.loads(packet_path.read_text())
        if kind == "receipt_hash_substitution":
            packet["artifacts"]["receipt"]["sha256"] = "0" * 64
        elif kind == "custody_sequence_gap":
            packet["custody"]["events"][3]["sequence"] = 99
        elif kind == "wrong_target_commit":
            packet["target"]["commit"] = "0" * 40
        elif kind == "consequence_denied":
            packet["consequence_acknowledgement"]["machine_consistency_is_not_operator_truth"] = False
        elif kind == "privacy_violation":
            packet["operator"]["machine_relationship_disclosure"] = "operator home was /" + "home/example"
        elif kind == "unsealed_chain":
            packet["custody"]["events"][-1]["event"] = "artifacts_hashed"
        elif kind == "sample_scope_claims_full_outcome":
            packet["execution_claim"]["mode"] = "container_pool_sample"
            packet["execution_claim"]["pool_scope"] = "sample"
            attestation_path = dst / "operator-attestation.json"
            attestation = json.loads(attestation_path.read_text())
            attestation["execution"]["mode"] = "container_pool_sample"
            attestation["execution"]["pool_scope"] = "sample"
            attestation_path.write_text(json.dumps(attestation, indent=1) + "\n")
            packet["artifacts"]["attestation"] = file_row(attestation_path, dst)
        elif kind == "signature_bytes_missing":
            (dst / "packet.signature").unlink()
            packet["artifacts"]["additional_files"] = [
                row for row in packet["artifacts"]["additional_files"] if row["path"] != "packet.signature"
            ]
        elif kind == "noncanonical_artifact_path":
            packet["artifacts"]["environment_manifest"]["path"] = "capture/../operator-environment.json"
        elif kind == "undeclared_extra_file":
            pass
        else:
            raise AssertionError(kind)
        packet_path.write_text(json.dumps(packet, indent=1) + "\n")
        if kind == "undeclared_extra_file":
            (dst / "undeclared.txt").write_text("not in the manifest\n")
        return dst

    for kind in ("receipt_hash_substitution", "custody_sequence_gap", "wrong_target_commit",
                 "consequence_denied", "privacy_violation", "unsealed_chain",
                 "sample_scope_claims_full_outcome", "signature_bytes_missing", "noncanonical_artifact_path",
                 "undeclared_extra_file"):
        report = E.validate_packet(mutated(kind))
        assert report["classification"] == "packet_invalid_not_machine_consistent_not_evidence"
        assert report["problems"], kind


def test_validate_packet_cli_is_explicit_that_exit_zero_is_not_evidence(tmp_path):
    packet_dir = tmp_path / "packet"
    synthetic_packet(packet_dir)
    out = tmp_path / "report.json"
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "external_replication_endgame.py"), "validate-packet",
         str(packet_dir), "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert r.returncode == 0, r.stderr
    assert "machine-consistent bytes only" in r.stderr
    assert "not evidence" in r.stderr
    report = json.loads(out.read_text())
    assert report["problems"] == []
    assert report["tracked_evidence_promotion"] is False


def test_check_cli_is_offline_green():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "external_replication_endgame.py"), "check"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "deterministic packet format" in r.stdout
    assert "no execution, attestation or external evidence claimed" in r.stdout
    assert "6 mutation controls rejected" in r.stdout


def test_stale_or_overclaiming_committed_artifact_is_rejected(tmp_path):
    shutil.copytree(E.OUT_ROOT, tmp_path / "packet")
    root = tmp_path / "packet"
    assert E.artifact_problems(root) == []
    index = root / E.INDEX_FILE
    data = json.loads(index.read_text())
    data["evidence_boundary"]["independent_operator_execution"] = True
    index.write_text(json.dumps(data, indent=1) + "\n")
    assert E.artifact_problems(root)
