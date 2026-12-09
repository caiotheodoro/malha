"""Third-party fresh-replication readiness packet and capture wrapper (D271).

Offline focused tests: no clone, no docker, no validation tier, no Tesseract and no
pool regeneration. The capture test runs only a Python one-liner in a temporary
directory; it is a test of durable capture metadata, not reproduction evidence.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _load("thirdparty_replication_readiness_t", ROOT / "scripts" / "thirdparty_replication_readiness.py")
CAP = T.CAP
HEX0 = "0" * 64


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def valid_environment() -> dict:
    return {
        "schema": T.SCHEMA_ENV,
        "manifest_version": 1,
        "operator": {"operator_id": "independent-operator-01",
                     "independent_of_repository_authors": True,
                     "conflict_of_interest_disclosure": "none disclosed"},
        "machine": {"os_name": "Linux", "os_release": "test-kernel", "machine_arch": "x86_64",
                    "cpu_logical_count": 2, "memory_total_bytes": 1024 * 1024 * 1024},
        "software": {"git_version": "git version 2.x", "uv_version": "uv 0.x",
                     "python_version": "3.12.0", "docker_version": "Docker version test",
                     "tesseract_version": "tesseract 5.x"},
        "execution_environment": {"network_setup_use": "git_clone_and_dependency_downloads",
                                  "container_network_disabled": "yes", "cpus_requested": 2,
                                  "workers": 2, "filesystem_free_bytes_at_start": 1024},
        "privacy": {"no_hostname": True, "no_username": True, "no_network_identity": True,
                    "no_absolute_home_paths": True, "no_secrets_or_tokens": True},
        "capture": {"captured_at_utc": "2026-12-06T00:00:00Z",
                    "capture_method": "scripts/thirdparty_capture.py",
                    "capture_tool_sha256": T.sha256_file(ROOT / "scripts" / "thirdparty_capture.py")},
    }


def test_committed_packet_is_deterministic_and_readiness_only():
    assert T.artifact_problems() == []
    idx = json.loads((T.OUT_ROOT / T.INDEX_FILE).read_text())
    assert idx["schema"] == T.SCHEMA_INDEX
    assert idx["decision"] == "D271"
    assert idx["reference"]["commit"] == T.W19_INTEGRATED_HEAD
    assert idx["execution_state"] == "readiness_only_not_executed"
    assert idx["evidence_boundary"]["third_party_execution"] is False
    assert idx["evidence_boundary"]["external_attestation_present"] is False
    assert idx["evidence_boundary"]["schema_validity_is_not_verification"] is True
    instructions = (T.OUT_ROOT / T.INSTRUCTIONS_FILE).read_text()
    assert "did not clone the repository" in instructions
    assert "partial pass" in instructions
    assert "sample receipt is never full-pool reproduction" in instructions
    assert T.W19_INTEGRATED_HEAD in instructions
    for name in (T.ENV_SCHEMA_FILE, T.ATTEST_SCHEMA_FILE):
        schema = json.loads((T.OUT_ROOT / name).read_text())
        assert schema["x-decision"] == "D271"
        assert schema["x-cross-checks"]


def test_environment_schema_accepts_a_complete_manifest_and_rejects_bad_privacy_or_shape():
    env = valid_environment()
    assert T.environment_problems(env) == []
    for mutate in (
        lambda x: x["privacy"].update(no_hostname=False),
        lambda x: x.update(extra_field=True),
        lambda x: x["machine"].update(cpu_logical_count=0),
        lambda x: x["operator"].update(independent_of_repository_authors=False),
        lambda x: x["capture"].update(capture_tool_sha256=HEX0),
        lambda x: x["operator"].update(conflict_of_interest_disclosure="see " + "/" + "home" + "/operator/note"),
    ):
        bad = copy.deepcopy(env)
        mutate(bad)
        assert T.environment_problems(bad)


def test_capture_wrapper_records_a_quiet_run_and_scan_classifies_interruption(tmp_path):
    run = tmp_path / "capture"
    command_cwd = tmp_path / "command-cwd"
    command_cwd.mkdir()
    code = "import pathlib,time; pathlib.Path('cwd-proof').write_text('x'); print('quiet-ok'); time.sleep(0.15)"
    rc = CAP.run_capture(run, ["python3", "-c", code], 0.05, cwd=command_cwd)
    assert rc == 0
    assert (command_cwd / "cwd-proof").read_text() == "x"
    scan = CAP.scan_run(run)
    assert scan["classification"] == "completed_exit_0"
    assert scan["run_lock_held"] is False
    assert scan["journal_malformed_rows"] == 0
    assert {"run.json", "events.jsonl", "command.log", "capture_environment.raw.json",
            "outcome.json"} <= set(scan["files"])
    rows, malformed = CAP.read_jsonl(run / "events.jsonl")
    assert malformed == 0
    assert any(r["event"] == "heartbeat" for r in rows)
    assert rows[-1]["event"] == "run_finished"
    assert (run / "command.log").read_text().strip() == "quiet-ok"
    raw = json.loads((run / "capture_environment.raw.json").read_text())
    assert raw["schema"] == CAP.RAW_ENV_SCHEMA
    assert raw["privacy"] == {"hostname_recorded": False, "username_recorded": False,
                              "network_identity_recorded": False, "absolute_home_path_recorded": False}

    dead = tmp_path / "dead"
    dead.mkdir()
    (dead / "events.jsonl").write_text(json.dumps({"event": "run_started"}) + "\n")
    (dead / "run.lock").write_text("")
    dead_scan = CAP.scan_run(dead)
    assert dead_scan["classification"] == "interrupted_no_terminal_event"
    assert dead_scan["run_lock_held"] is False


def _write_json(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, indent=1) + "\n")


def make_valid_attestation(tmp_path: Path):
    # The attested argv is operator-supplied text and is privacy-scanned, so it names the
    # receipt relative to the command's working directory, never by the machine's absolute path.
    run = tmp_path / "capture"
    receipt_obj = {"git_commit": T.W19_INTEGRATED_HEAD, "outcome": "reproduced_sample"}
    receipt_text = json.dumps(receipt_obj)
    code = ("import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2]); "
            "print('synthetic receipt written')")
    argv = ["python3", "-c", code, f"{run.name}/container_receipt.json", receipt_text]
    rc = CAP.run_capture(run, argv, 0.05, cwd=tmp_path)
    assert rc == 0
    env = valid_environment()
    env_path = tmp_path / "operator-environment.json"
    _write_json(env_path, env)
    receipt_path = run / "container_receipt.json"

    def row(path: Path, name: str):
        return {"name": name, "sha256": _sha(path), "bytes": path.stat().st_size}

    files = [
        row(run / "command.log", "command.log"),
        row(run / "events.jsonl", "events.jsonl"),
        row(run / "capture_environment.raw.json", "capture_environment.raw.json"),
        row(env_path, "operator-environment.json"),
        row(receipt_path, "container_receipt.json"),
    ]
    att = {
        "schema": T.SCHEMA_ATTEST,
        "attestation_version": 1,
        "attestation_id": "test-attestation-0001",
        "operator": copy.deepcopy(env["operator"]),
        "subject": {"repository_url": T.PUBLIC_REMOTE, "commit": T.W19_INTEGRATED_HEAD,
                    "tree": "3cfd68ffbde0eba657252ce6dcd265855bd47359"},
        "execution": {"mode": "container_pool_sample", "pool_scope": "sample",
                      "started_utc": "2026-12-06T00:00:00Z",
                      "finished_utc": "2026-12-06T00:01:00Z",
                      "outcome": "reproduced_sample",
                      "commands": [{"argv": argv, "exit_code": 0,
                                    "log_sha256": _sha(run / "command.log")}],
                      "no_step_rerun": True},
        "artifacts": {"receipt_name": "container_receipt.json", "receipt_sha256": _sha(receipt_path),
                      "environment_manifest_name": "operator-environment.json",
                      "environment_manifest_sha256": _sha(env_path), "files": files},
        "quiet_interruption_evidence": {"capture_wrapper": "scripts/thirdparty_capture.py",
                                        "progress_journal_present": True, "process_lock_used": True,
                                        "heartbeat_seconds": 1, "terminal_event": "run_finished",
                                        "interrupted": False, "no_partial_pass_claimed": True,
                                        "quiet_period_policy": "heartbeats distinguish a live quiet run from interruption"},
        "independence_and_scope": {"independent_operator": True, "sample_is_not_full_pool": True,
                                   "not_tracked_until_intake": True,
                                   "no_registered_result_rescored": True,
                                   "no_frozen_input_modified": True},
        "authentication": {"method": "none", "signed_at_utc": "2026-12-06T00:02:00Z",
                           "signature_sha256": None},
    }
    return att, env_path, receipt_path, run


HOME_SEGMENT = "/" + "home" + "/"


def _intake_root(tmp_path: Path, location: str) -> Path:
    """Where the operator files live: the temp dir as given, or a home-shaped path under it."""
    if location == "default_tmp":
        return tmp_path
    root = tmp_path / "home" / "operator" / "replication"
    root.mkdir(parents=True)
    assert HOME_SEGMENT in str(root)
    return root


@pytest.mark.parametrize("location", ["default_tmp", "home_tmp"])
def test_valid_attestation_intake_is_schema_valid_but_never_evidence(tmp_path, location):
    tmp_path = _intake_root(tmp_path, location)
    att, env_path, receipt_path, run = make_valid_attestation(tmp_path)
    assert not any(str(tmp_path) in s for s in T.strings_deep(att))
    bad = T.attestation_problems(att, environment_path=env_path, receipt_path=receipt_path,
                                 capture_dir=run)
    assert bad == []
    assert T.attestation_classification(att, bad) == (
        "schema_valid_unauthenticated_attestation_not_verified_not_tracked")
    signed = copy.deepcopy(att)
    signed["authentication"].update(method="ssh_signature", signature_sha256=HEX0)
    bad_signed = T.attestation_problems(signed, environment_path=env_path,
                                        receipt_path=receipt_path, capture_dir=run)
    assert bad_signed == []
    assert T.attestation_classification(signed, bad_signed) == (
        "schema_valid_signed_attestation_signature_not_verified_not_tracked")

    att_path = tmp_path / "operator-attestation.json"
    report_path = tmp_path / "intake-report.json"
    _write_json(att_path, att)
    r = subprocess.run([
        "python3", str(ROOT / "scripts" / "thirdparty_replication_readiness.py"),
        "validate-attestation", "--file", str(att_path), "--environment", str(env_path),
        "--receipt", str(receipt_path), "--capture-dir", str(run), "--out", str(report_path),
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "schema_valid_unauthenticated_attestation_not_verified_not_tracked" in r.stdout
    report = json.loads(report_path.read_text())
    assert report["counts_as"] == {
        "schema_valid_attestation": True,
        "verified_third_party_execution": False,
        "tracked_repository_evidence": False,
        "full_pool_evidence_when_scope_is_sample": False,
    }


@pytest.mark.parametrize("location", ["default_tmp", "home_tmp"])
def test_absolute_home_path_in_attested_argv_is_rejected_wherever_the_files_live(tmp_path, location):
    tmp_path = _intake_root(tmp_path, location)
    att, env_path, receipt_path, run = make_valid_attestation(tmp_path)
    leaked = copy.deepcopy(att)
    leaked["execution"]["commands"][0]["argv"][3] = (
        HOME_SEGMENT + "operator/replication/capture/container_receipt.json")
    bad = T.attestation_problems(leaked, environment_path=env_path, receipt_path=receipt_path,
                                 capture_dir=run)
    assert "a field contains an absolute home path" in bad
    assert T.attestation_classification(leaked, bad) == "schema_invalid_attestation_not_evidence"

    att_path = tmp_path / "operator-attestation.json"
    _write_json(att_path, leaked)
    r = subprocess.run([
        "python3", str(ROOT / "scripts" / "thirdparty_replication_readiness.py"),
        "validate-attestation", "--file", str(att_path), "--environment", str(env_path),
        "--receipt", str(receipt_path), "--capture-dir", str(run),
        "--out", str(tmp_path / "intake-report.json"),
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode != 0
    assert "schema_invalid_attestation_not_evidence" in r.stdout + r.stderr


def test_attestation_mutation_controls_reject_scope_interruption_privacy_or_hash_substitution(tmp_path):
    att, env_path, receipt_path, run = make_valid_attestation(tmp_path)
    variants = []
    full = copy.deepcopy(att)
    full["execution"]["outcome"] = "reproduced_full"
    variants.append(full)
    interrupted = copy.deepcopy(att)
    interrupted["execution"]["outcome"] = "interrupted"
    variants.append(interrupted)
    extra = copy.deepcopy(att)
    extra["actually_verified"] = True
    variants.append(extra)
    wrong_hash = copy.deepcopy(att)
    wrong_hash["artifacts"]["receipt_sha256"] = HEX0
    variants.append(wrong_hash)
    dependent = copy.deepcopy(att)
    dependent["operator"]["independent_of_repository_authors"] = False
    variants.append(dependent)
    privacy = copy.deepcopy(att)
    privacy["operator"]["conflict_of_interest_disclosure"] = "notes in " + "/" + "home" + "/operator/private"
    variants.append(privacy)
    full_scope = copy.deepcopy(att)
    full_scope["execution"]["pool_scope"] = "full"
    variants.append(full_scope)
    missing_file = copy.deepcopy(att)
    missing_file["artifacts"]["files"] = [f for f in missing_file["artifacts"]["files"]
                                          if f["name"] != "events.jsonl"]
    variants.append(missing_file)
    wrong_tree = copy.deepcopy(att)
    wrong_tree["subject"]["tree"] = "0" * 40
    variants.append(wrong_tree)
    for variant in variants:
        assert T.attestation_problems(variant, environment_path=env_path,
                                      receipt_path=receipt_path, capture_dir=run)


def test_stale_or_overclaiming_committed_packet_is_rejected(tmp_path):
    import shutil
    shutil.copytree(T.OUT_ROOT, tmp_path / "packet")
    root = tmp_path / "packet"
    assert T.artifact_problems(root) == []
    idx = root / T.INDEX_FILE
    data = json.loads(idx.read_text())
    data["execution_state"] = "executed"
    idx.write_text(json.dumps(data, indent=1) + "\n")
    assert T.artifact_problems(root)
