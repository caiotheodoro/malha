"""Synthetic scratch rehearsal proof for the third-party replication packet (D312).

    uv run python scripts/thirdparty_execution_proof.py write
    uv run python scripts/thirdparty_execution_proof.py check
    uv run python scripts/thirdparty_execution_proof.py rehearse --scratch SCRATCH_DIR
    uv run python scripts/thirdparty_execution_proof.py verify-rehearsal SCRATCH_DIR

The committed artifact is a machine-readable proof contract. `write` and `check`
clone nothing, run no container, validation tier, pool regeneration or third-party
command, and validate no external submission.

`rehearse` is a local negative/control rehearsal in scratch. It copies the exact
capture and intake bytes already tracked at the wave-21 replication target into a
target-shaped scratch tree, gives that scratch tree a read-only git object view so
the target commit can be resolved, captures one Python one-liner, and runs the
intake validator on a clearly synthetic schema fixture. The fixture is not an
external attestation and the receipt fixture is not reproduction evidence. No
network, container, independent operator or external party is involved.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D312"
LANE = "thirdparty-replication-packet-execution-proof"
OUT_ROOT = ROOT / "results" / "repro" / "thirdparty_execution_proof"
INDEX_FILE = "THIRD_PARTY_EXECUTION_PROOF.json"
README_FILE = "README.md"
REHEARSAL_FILE = "REHEARSAL.json"
SCHEMA_INDEX = "malha.thirdparty_execution_proof/1"
SCHEMA_REHEARSAL = "malha.thirdparty_execution_rehearsal/1"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _load("thirdparty_replication_readiness_for_execution_proof",
          ROOT / "scripts" / "thirdparty_replication_readiness.py")
W = _load("thirdparty_w21_readiness_for_execution_proof",
          ROOT / "scripts" / "thirdparty_w21_readiness.py")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json_text(obj))


def git(*args: str, cwd: Path = ROOT) -> str | None:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def target_tree() -> str:
    tree = git("rev-parse", f"{W.W21_INTEGRATED_HEAD}^{{tree}}")
    if not tree:
        raise SystemExit("the exact wave-21 target commit is not in this clone")
    return tree


def target_file_bytes(rel: str) -> bytes:
    return W._git_file_bytes(W.W21_INTEGRATED_HEAD, rel)


def target_tooling_rows() -> dict:
    rows = {}
    for rel in (
        "scripts/thirdparty_capture.py",
        "scripts/thirdparty_replication_readiness.py",
    ):
        data = target_file_bytes(rel)
        rows[rel] = {"sha256": sha256_bytes(data), "bytes": len(data)}
    return rows


def proof_obligations() -> list[dict]:
    return [
        {
            "id": "target_contained_tooling_is_copied_byte_for_byte",
            "proof_surface": "capture",
            "requirement": "the scratch rehearsal uses the exact script bytes tracked at the wave-21 target, not edited worktree bytes",
            "rehearsal_control": "copied_file_hashes_match_target_commit",
            "failure_meaning": "the rehearsal is not about the packet's target-contained tooling",
        },
        {
            "id": "capture_runs_outside_the_originating_checkout",
            "proof_surface": "capture",
            "requirement": "the copied capture wrapper executes from a target-shaped scratch tree and runs its command in the chosen scratch working directory",
            "rehearsal_control": "capture_completed_in_scratch_with_cwd_proof",
            "failure_meaning": "the capture procedure is not clone-portable in the narrow sense rehearsed",
        },
        {
            "id": "quiet_period_has_durable_liveness_evidence",
            "proof_surface": "capture",
            "requirement": "a quiet command leaves heartbeat rows before a terminal run_finished row in an fsynced journal",
            "rehearsal_control": "heartbeat_before_terminal_row",
            "failure_meaning": "silence cannot be distinguished from a dead capture by this run",
        },
        {
            "id": "interruption_is_not_a_partial_pass",
            "proof_surface": "capture",
            "requirement": "a free lock with no terminal row scans as interrupted_no_terminal_event",
            "rehearsal_control": "dead_capture_scan_is_interrupted_no_terminal_event",
            "failure_meaning": "an interrupted run could be misread as completion evidence",
        },
        {
            "id": "intake_binds_subject_commit_tree_and_artifact_hashes",
            "proof_surface": "intake",
            "requirement": "the target-local intake resolves the target commit/tree and compares supplied environment, receipt, journal and log bytes with the submitted hashes",
            "rehearsal_control": "positive_fixture_schema_valid_but_never_evidence",
            "failure_meaning": "the schema fixture cannot even be intake-consistent, so the packet is not submittable as designed",
        },
        {
            "id": "intake_never_promotes_schema_validity_to_evidence",
            "proof_surface": "attestation boundary",
            "requirement": "successful intake classifications remain unauthenticated/unverified/untracked or signature-unverified/untracked",
            "rehearsal_control": "classification_not_evidence_promoting",
            "failure_meaning": "schema validity would be overclaimed as verification",
        },
        {
            "id": "scope_interruption_privacy_and_hash_substitution_are_rejected",
            "proof_surface": "intake negative controls",
            "requirement": "mutations exchanging sample/full, relabelling interruption, violating privacy or substituting hashes produce intake problems",
            "rehearsal_control": "all_negative_controls_rejected",
            "failure_meaning": "the intake validator is not a meaningful control against those substitutions",
        },
        {
            "id": "synthetic_fixture_is_not_an_attestation_or_external_evidence",
            "proof_surface": "attestation boundary",
            "requirement": "the rehearsal report states that no external party exists and that operator/independence fields are schema fixture values, not facts about an operator",
            "rehearsal_control": "synthetic_boundary_explicit",
            "failure_meaning": "the rehearsal would be evidence fabrication rather than a control",
        },
    ]


def build_index() -> dict:
    tooling = target_tooling_rows()
    w21_index_path = W.OUT_ROOT / W.INDEX_FILE
    w21_index = json.loads(w21_index_path.read_text()) if w21_index_path.is_file() else {}
    return {
        "schema": SCHEMA_INDEX,
        "decision": DECISION,
        "lane": LANE,
        "what": "a proof contract and scratch-rehearsal harness for the third-party replication packet's capture, intake and attestation boundary; not execution evidence",
        "reference": {
            "label": W.W21_LABEL + " (exact replication target inherited from D298)",
            "commit": W.W21_INTEGRATED_HEAD,
            "tree": target_tree(),
        },
        "generator": {
            "path": "scripts/thirdparty_execution_proof.py",
            "sha256": sha256_file(ROOT / "scripts" / "thirdparty_execution_proof.py"),
        },
        "target_contained_tooling": tooling,
        "readiness_packet": {
            "path": "results/repro/thirdparty_readiness_w21/THIRD_PARTY_REPLICATION_READINESS.json",
            "decision": w21_index.get("decision"),
            "execution_state": w21_index.get("execution_state"),
            "sha256": sha256_file(w21_index_path) if w21_index_path.is_file() else None,
        },
        "proof_obligations": proof_obligations(),
        "rehearsal_contract": {
            "command": "uv run python scripts/thirdparty_execution_proof.py rehearse --scratch SCRATCH_DIR",
            "scratch_is_disposable_evidence_of_the_control_run": True,
            "committed_tree_contains_no_rehearsal_attestation": True,
            "network_contacted": False,
            "container_started": False,
            "validation_tier_run": False,
            "pool_world_regenerated": False,
            "external_party_involved": False,
            "target_git_objects_are_read_only_rehearsal_substitute": True,
            "positive_intake_object_is_schema_fixture_not_an_attestation": True,
            "operator_independence_boolean_is_schema_fixture_not_a_fact": True,
            "report_file": REHEARSAL_FILE,
        },
        "non_promoting_intake_classifications": [
            "schema_invalid_attestation_not_evidence",
            "schema_valid_unauthenticated_attestation_not_verified_not_tracked",
            "schema_valid_signed_attestation_signature_not_verified_not_tracked",
        ],
        "evidence_boundary": {
            "third_party_execution": False,
            "external_attestation_present": False,
            "external_evidence_fabricated": False,
            "rehearsal_is_independent_execution_evidence": False,
            "schema_validity_is_not_verification": True,
            "sample_receipt_is_not_full_pool_evidence": True,
            "readiness_is_execution": False,
            "capture_or_intake_proof_repairs_container_debt": False,
        },
        "reading": [
            "This artifact deepens the proof that the packet can be executed as designed; it does not execute the replication packet.",
            "The scratch positive object is a schema fixture generated by this repository, not an external attestation and not evidence of any operator's independence.",
            "A real submission still requires an independent operator, artifact review and a separate preservation decision; schema validity remains non-promoting.",
            "The rehearsal substitutes a read-only git object view for an independent clone so the target-local intake can resolve the pinned commit without network or a fresh clone; that substitution is part of the control, not provenance evidence.",
            "Full-pool, hosted and third-party reproduction debt remains open.",
        ],
    }


def readme_text() -> str:
    idx = build_index()
    obligations = "\n".join(
        f"| `{row['id']}` | {row['proof_surface']} | `{row['rehearsal_control']}` |"
        for row in idx["proof_obligations"]
    )
    tooling = "\n".join(
        f"| `{rel}` | `{row['sha256']}` | {row['bytes']} |"
        for rel, row in sorted(idx["target_contained_tooling"].items())
    )
    return f"""# Third-party replication packet execution-proof contract

Generated by `scripts/thirdparty_execution_proof.py`; do not edit by hand.

This artifact deepens the wave-21 third-party replication packet's capture,
intake and attestation boundary. It is a proof contract plus a scratch rehearsal
harness. It is **not third-party replication evidence**: generation and checking
clone nothing, contact no network, start no container, regenerate no world, run
no validation tier and validate no external submission.

Reference target: `{W.W21_INTEGRATED_HEAD}` ({W.W21_LABEL}), tree `{idx['reference']['tree']}`.

## Target-contained tooling pinned by the rehearsal

| file | SHA-256 | bytes |
|---|---:|---:|
{tooling}

## Proof obligations

| obligation | surface | rehearsal control |
|---|---|---|
{obligations}

## Scratch rehearsal boundary

`rehearse` copies the two target-tracked script files byte-for-byte into a
scratch target-shaped tree, uses a read-only git object view only so the
target-local intake can resolve the pinned commit, captures one Python
one-liner, and validates a clearly synthetic schema fixture. The positive
intake object is **not an attestation**: no external party exists, and the
operator/independence fields are schema fixture values rather than facts about
a person or organization. The receipt file written by the one-liner is a
fixture with outcome `other_disclosed`, not a container or reproduction receipt.

A successful rehearsal proves only the narrow mechanics named in the table:
copied target tooling can run outside this checkout, quiet-period and no-terminal
capture states are classified, supplied artifact hashes are cross-checked, the
non-promoting intake classification is emitted, and scope/interruption/privacy/
hash mutations are rejected. It does not make full-pool, hosted or third-party
reproduction evidence exist.
"""


def build_files() -> dict[str, str]:
    readme = readme_text()
    idx = build_index()
    idx["files"] = {
        README_FILE: {"sha256": sha256_bytes(readme.encode()), "bytes": len(readme.encode())},
    }
    # The index cannot contain its own final hash without a fixed-point trick. The
    # byte-for-byte artifact check is the gate over the index itself. Its byte count
    # is not self-referential in practice: iterate the small integer until stable.
    idx["index_file"] = {
        "path": INDEX_FILE,
        "bytes": 0,
        "hash_policy": "not self-hashed; artifact_problems byte-compares the exact rendering",
    }
    for _ in range(8):
        size = len(json_text(idx).encode())
        if idx["index_file"]["bytes"] == size:
            break
        idx["index_file"]["bytes"] = size
    return {README_FILE: readme, INDEX_FILE: json_text(idx)}


def artifact_problems(root: Path = OUT_ROOT) -> list[str]:
    expected = build_files()
    bad = []
    for rel, text in expected.items():
        path = root / rel
        if not path.is_file():
            bad.append(f"missing generated execution-proof file {rel}")
        elif path.read_text() != text:
            bad.append(f"stale generated execution-proof file {rel}")
    extra = sorted(p.name for p in root.iterdir() if p.is_file() and p.name not in expected) if root.is_dir() else []
    if extra:
        bad.append(f"unexpected files in the generated execution-proof packet: {extra}")
    if bad:
        return bad
    idx = json.loads((root / INDEX_FILE).read_text())
    boundary = idx.get("evidence_boundary") or {}
    for key in ("third_party_execution", "external_attestation_present",
                "external_evidence_fabricated", "rehearsal_is_independent_execution_evidence",
                "readiness_is_execution", "capture_or_intake_proof_repairs_container_debt"):
        if boundary.get(key) is not False:
            bad.append(f"evidence boundary does not keep {key} false")
    for key in ("schema_validity_is_not_verification", "sample_receipt_is_not_full_pool_evidence"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    readiness = idx.get("readiness_packet") or {}
    if readiness.get("execution_state") != "readiness_only_not_executed":
        bad.append("the bound wave-21 readiness packet is not readiness-only/not-executed")
    contract = idx.get("rehearsal_contract") or {}
    if contract.get("committed_tree_contains_no_rehearsal_attestation") is not True:
        bad.append("the rehearsal contract does not forbid a committed rehearsal attestation")
    text = "".join((root / rel).read_text() for rel in expected)
    for forbidden in ("/home/", "/Users/", "third_party_evidence"):
        if forbidden in text:
            bad.append(f"generated execution-proof artifact contains forbidden text {forbidden!r}")
    return sorted(set(bad))


# ---------------------------------------------------------------------------
# scratch rehearsal

def _run(cmd: list[str], cwd: Path, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False, timeout=timeout)


def _file_row(path: Path, name: str) -> dict:
    return {"name": name, "sha256": sha256_file(path), "bytes": path.stat().st_size}


def _load_copied_intake(target: Path):
    return _load("thirdparty_target_intake_rehearsal", target / "scripts" / "thirdparty_replication_readiness.py")


def _prepare_target_scratch(scratch: Path) -> tuple[Path, dict]:
    target = scratch / "target-shaped-scratch"
    (target / "scripts").mkdir(parents=True)
    copied = {}
    for rel in ("scripts/thirdparty_capture.py", "scripts/thirdparty_replication_readiness.py"):
        data = target_file_bytes(rel)
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        copied[rel] = {"sha256": sha256_bytes(data), "bytes": len(data)}
    init = _run(["git", "init", "-q"], target)
    if init.returncode != 0:
        raise RuntimeError("scratch git init failed: " + init.stderr.strip())
    objects = (ROOT / ".git" / "objects").resolve()
    alternates = target / ".git" / "objects" / "info" / "alternates"
    alternates.parent.mkdir(parents=True, exist_ok=True)
    alternates.write_text(str(objects) + "\n")
    tree = git("rev-parse", f"{W.W21_INTEGRATED_HEAD}^{{tree}}", cwd=target)
    if tree != target_tree():
        raise RuntimeError("the scratch git object view cannot resolve the target tree")
    return target, copied


def _environment_fixture(raw: dict, capture_sha: str) -> dict:
    return {
        "schema": T.SCHEMA_ENV,
        "manifest_version": 1,
        "operator": {
            "operator_id": "synthetic-schema-fixture",
            "independent_of_repository_authors": True,
            "conflict_of_interest_disclosure": (
                "synthetic schema fixture generated inside the repository rehearsal; "
                "not an operator independence or conflict disclosure"
            ),
        },
        "machine": copy.deepcopy(raw["machine"]),
        "software": {
            "git_version": raw["software"].get("git_version") or "unavailable in rehearsal",
            "uv_version": raw["software"].get("uv_version") or "unavailable in rehearsal",
            "python_version": raw["software"]["python_version"],
            "docker_version": raw["software"].get("docker_version"),
            "tesseract_version": raw["software"].get("tesseract_version"),
        },
        "execution_environment": {
            "network_setup_use": "none",
            "container_network_disabled": "not_applicable",
            "cpus_requested": 1,
            "workers": 1,
            "filesystem_free_bytes_at_start": raw["resources"]["filesystem_free_bytes_at_capture_start"],
        },
        "privacy": {
            "no_hostname": True,
            "no_username": True,
            "no_network_identity": True,
            "no_absolute_home_paths": True,
            "no_secrets_or_tokens": True,
        },
        "capture": {
            "captured_at_utc": raw["captured_at_utc"],
            "capture_method": "scripts/thirdparty_capture.py",
            "capture_tool_sha256": capture_sha,
        },
    }


def _write_receipt_fixture() -> str:
    fixture = {
        "schema": "malha.thirdparty_execution_rehearsal_receipt_fixture/1",
        "what": "synthetic intake fixture written by a Python one-liner; not a container or reproduction receipt",
        "git_commit": W.W21_INTEGRATED_HEAD,
        "outcome": "other_disclosed",
        "replication_evidence": False,
        "independent_replication_evidence": False,
    }
    return json.dumps(fixture, sort_keys=True, separators=(",", ":"))


def _capture_fixture_run(target: Path) -> tuple[Path, subprocess.CompletedProcess]:
    receipt_text = _write_receipt_fixture()
    code = (
        "import pathlib,sys,time; "
        "pathlib.Path(sys.argv[1]).write_text(sys.argv[2]); "
        "print('synthetic capture fixture written'); time.sleep(1.35)"
    )
    cmd = [
        sys.executable, "scripts/thirdparty_capture.py", "run", "capture-run",
        "--heartbeat", "1", "--", "python3", "-c", code,
        "capture-run/container_receipt.json", receipt_text,
    ]
    proc = _run(cmd, target, timeout=15)
    return target / "capture-run", proc


def _fixture_files(run: Path, env_path: Path, receipt_path: Path) -> list[dict]:
    return [
        _file_row(run / "command.log", "command.log"),
        _file_row(run / "events.jsonl", "events.jsonl"),
        _file_row(run / "capture_environment.raw.json", "capture_environment.raw.json"),
        _file_row(env_path, "synthetic-environment-fixture.json"),
        _file_row(receipt_path, "container_receipt.json"),
    ]


def _attestation_schema_fixture(run: Path, env_path: Path, receipt_path: Path,
                                env: dict, scan: dict) -> dict:
    manifest = json.loads((run / "run.json").read_text())
    events, _ = T.CAP.read_jsonl(run / "events.jsonl")
    started = next((r["time_utc"] for r in events if r.get("event") == "run_started"), None)
    finished = next((r["time_utc"] for r in reversed(events) if r.get("event") == "run_finished"), None)
    argv = manifest["argv"]
    return {
        "schema": T.SCHEMA_ATTEST,
        "attestation_version": 1,
        "attestation_id": "synthetic-schema-fixture-0001",
        "operator": copy.deepcopy(env["operator"]),
        "subject": {"repository_url": T.PUBLIC_REMOTE, "commit": W.W21_INTEGRATED_HEAD,
                    "tree": target_tree()},
        "execution": {
            "mode": "other_disclosed",
            "pool_scope": "not_applicable",
            "started_utc": started,
            "finished_utc": finished,
            "outcome": "other_disclosed",
            "commands": [{"argv": argv, "exit_code": scan["terminal_event"]["command_exit_code"],
                          "log_sha256": sha256_file(run / "command.log")}],
            "no_step_rerun": True,
        },
        "artifacts": {
            "receipt_name": "container_receipt.json",
            "receipt_sha256": sha256_file(receipt_path),
            "environment_manifest_name": "synthetic-environment-fixture.json",
            "environment_manifest_sha256": sha256_file(env_path),
            "files": _fixture_files(run, env_path, receipt_path),
        },
        "quiet_interruption_evidence": {
            "capture_wrapper": "scripts/thirdparty_capture.py",
            "progress_journal_present": True,
            "process_lock_used": True,
            "heartbeat_seconds": 1,
            "terminal_event": "run_finished",
            "interrupted": False,
            "no_partial_pass_claimed": True,
            "quiet_period_policy": "heartbeats distinguish a live quiet run from interruption",
        },
        "independence_and_scope": {
            "independent_operator": True,
            "sample_is_not_full_pool": True,
            "not_tracked_until_intake": True,
            "no_registered_result_rescored": True,
            "no_frozen_input_modified": True,
        },
        "authentication": {"method": "none", "signed_at_utc": finished,
                           "signature_sha256": None},
    }


def _negative_controls(copied_T, fixture: dict, env_path: Path, receipt_path: Path,
                       run: Path) -> list[dict]:
    variants = []
    full = copy.deepcopy(fixture)
    full["execution"].update(mode="container_pool_sample", pool_scope="sample", outcome="reproduced_full")
    variants.append(("sample_scope_claims_full_outcome", full, "full-pool outcome"))
    interrupted = copy.deepcopy(fixture)
    interrupted["execution"]["outcome"] = "interrupted"
    variants.append(("interruption_relabelled_without_interruption_evidence", interrupted, "interrupted"))
    wrong_hash = copy.deepcopy(fixture)
    wrong_hash["artifacts"]["receipt_sha256"] = "0" * 64
    variants.append(("receipt_hash_substitution", wrong_hash, "receipt"))
    privacy = copy.deepcopy(fixture)
    privacy["operator"]["conflict_of_interest_disclosure"] = "notes in " + "/" + "home" + "/operator/private"
    variants.append(("absolute_home_path_privacy_violation", privacy, "home path"))
    dependent = copy.deepcopy(fixture)
    dependent["operator"]["independent_of_repository_authors"] = False
    variants.append(("independence_required_by_schema", dependent, "independent"))
    wrong_tree = copy.deepcopy(fixture)
    wrong_tree["subject"]["tree"] = "0" * 40
    variants.append(("wrong_subject_tree", wrong_tree, "tree"))
    rows = []
    for name, obj, expected in variants:
        problems = copied_T.attestation_problems(obj, environment_path=env_path,
                                                 receipt_path=receipt_path, capture_dir=run)
        rows.append({
            "control": name,
            "expected_substitution": expected,
            "rejected": bool(problems),
            "problem_count": len(problems),
            "pass": bool(problems),
        })
    return rows


def verify_rehearsal(scratch: Path) -> list[str]:
    scratch = Path(scratch)
    report_path = scratch / REHEARSAL_FILE
    bad = []
    if not report_path.is_file():
        return ["missing rehearsal report"]
    try:
        report = json.loads(report_path.read_text())
    except ValueError:
        return ["rehearsal report is not JSON"]
    if report.get("schema") != SCHEMA_REHEARSAL:
        bad.append("rehearsal report schema differs")
    boundary = report.get("boundary") or {}
    for key in ("external_party_involved", "network_contacted", "container_started",
                "validation_tier_run", "pool_world_regenerated", "positive_object_is_external_attestation",
                "operator_independence_boolean_is_a_fact", "replication_evidence_created"):
        if boundary.get(key) is not False:
            bad.append(f"rehearsal boundary does not keep {key} false")
    for key in ("positive_object_is_schema_fixture", "operator_independence_boolean_is_schema_fixture_not_a_fact",
                "synthetic_boundary_explicit"):
        if boundary.get(key) is not True:
            bad.append(f"rehearsal boundary does not keep {key} true")
    copied = report.get("copied_target_tooling") or {}
    if report.get("copied_file_hashes_match_target_commit") is not True:
        bad.append("the report does not hold copied tooling byte-identical to the target commit")
    for rel, row in copied.items():
        p = scratch / "target-shaped-scratch" / rel
        if not p.is_file() or sha256_file(p) != row.get("sha256"):
            bad.append(f"copied target tooling hash does not match report for {rel}")
    target = scratch / "target-shaped-scratch"
    run = target / "capture-run"
    copied_report = report.get("capture") or {}
    scan_path_hash = sha256_file(run / "events.jsonl") if (run / "events.jsonl").is_file() else None
    if scan_path_hash != copied_report.get("events_jsonl_sha256"):
        bad.append("the capture journal bytes changed after the rehearsal report")
    env_path = scratch / "synthetic-environment-fixture.json"
    receipt_path = run / "container_receipt.json"
    fixture_path = scratch / "synthetic-intake-fixture.json"
    if not fixture_path.is_file() or sha256_file(fixture_path) != (report.get("positive_fixture") or {}).get("sha256"):
        bad.append("the positive schema fixture bytes do not match the rehearsal report")
    try:
        copied_T = _load_copied_intake(target)
        scan = copied_T.CAP.scan_run(run)
        events, malformed = copied_T.CAP.read_jsonl(run / "events.jsonl")
        if scan.get("classification") != copied_report.get("classification"):
            bad.append("a fresh capture scan classification differs from the rehearsal report")
        if (scan.get("terminal_event") or {}).get("event") != copied_report.get("terminal_event"):
            bad.append("a fresh capture scan terminal event differs from the rehearsal report")
        if malformed != copied_report.get("journal_malformed_rows"):
            bad.append("the malformed journal row count differs from the rehearsal report")
        heartbeat_rows = sum(1 for r in events if r.get("event") == "heartbeat")
        if heartbeat_rows != copied_report.get("heartbeat_rows"):
            bad.append("the heartbeat row count differs from the rehearsal report")
        if sha256_file(run / "command.log") != copied_report.get("command_log_sha256"):
            bad.append("the command log bytes changed after the rehearsal report")
        if copied_report.get("classification") != "completed_exit_0":
            bad.append("the rehearsal capture did not complete with exit zero")
        if copied_report.get("terminal_event") != "run_finished":
            bad.append("the rehearsal capture has no run_finished terminal row")
        if copied_report.get("heartbeat_before_terminal_row") is not True:
            bad.append("the rehearsal capture has no heartbeat before its terminal row")
        interruption = report.get("interruption_control") or {}
        if interruption.get("classification") != "interrupted_no_terminal_event":
            bad.append("the dead-capture control is not interrupted_no_terminal_event")
        if interruption.get("free_lock_no_terminal_is_not_partial_pass") is not True:
            bad.append("the dead-capture control does not forbid a partial pass")
        positive = report.get("positive_fixture") or {}
        if positive.get("mode") != "other_disclosed" or positive.get("outcome") != "other_disclosed":
            bad.append("the positive fixture does not stay in the synthetic other_disclosed lane")
        if positive.get("pool_scope") != "not_applicable":
            bad.append("the positive fixture carries a pool scope")
        fixture = json.loads(fixture_path.read_text())
        positive_problems = copied_T.attestation_problems(
            fixture, environment_path=env_path, receipt_path=receipt_path, capture_dir=run)
        if positive_problems:
            bad.append("the positive schema fixture no longer passes semantic intake")
        recomputed = _negative_controls(copied_T, fixture, env_path, receipt_path, run)
        recorded = {r.get("control"): r for r in report.get("negative_controls") or []}
        for row in recomputed:
            old = recorded.get(row["control"])
            if old is None or old.get("rejected") != row["rejected"] or old.get("pass") != row["pass"]:
                bad.append(f"negative control {row['control']} does not recompute to the recorded rejection")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        bad.append(f"rehearsal artifacts cannot be revalidated: {type(exc).__name__}")
    controls = report.get("negative_controls") or []
    if not controls or not all(r.get("pass") is True and r.get("rejected") is True for r in controls):
        bad.append("not every negative intake control rejected its mutation")
    intake_row = report.get("intake") or {}
    if intake_row.get("classification") != (
            "schema_valid_unauthenticated_attestation_not_verified_not_tracked"):
        bad.append("the positive schema fixture classification moved")
    if intake_row.get("exit_code") != 0:
        bad.append("the copied intake command did not exit zero")
    intake_report = scratch / "synthetic-intake-report.json"
    if not intake_report.is_file() or sha256_file(intake_report) != intake_row.get("report_sha256"):
        bad.append("the intake report bytes do not match the rehearsal report")
    counts = report.get("counts_as") or {}
    if counts.get("schema_fixture_intake_consistent") is not True:
        bad.append("counts_as does not hold the schema fixture intake-consistent")
    for key in ("verified_third_party_execution", "tracked_repository_evidence",
                "external_attestation", "replication_evidence", "full_pool_evidence"):
        if counts.get(key) is not False:
            bad.append(f"counts_as does not keep {key} false")
    return sorted(set(bad))


def rehearse(scratch: Path) -> dict:
    scratch = Path(scratch)
    if scratch.exists() and any(scratch.iterdir()):
        raise SystemExit(f"rehearsal scratch {scratch} is not empty; refusing to merge rehearsals")
    scratch.mkdir(parents=True, exist_ok=True)
    target, copied = _prepare_target_scratch(scratch)
    expected = target_tooling_rows()
    copied_match = copied == expected
    run, proc = _capture_fixture_run(target)
    if proc.returncode != 0:
        raise RuntimeError("the synthetic captured command failed: " + proc.stderr[-500:])
    copied_T = _load_copied_intake(target)
    scan = copied_T.CAP.scan_run(run)
    events, malformed = copied_T.CAP.read_jsonl(run / "events.jsonl")
    event_names = [r.get("event") for r in events]
    heartbeat_before_terminal = (
        "heartbeat" in event_names and "run_finished" in event_names
        and event_names.index("heartbeat") < len(event_names) - 1 - event_names[::-1].index("run_finished")
    )
    raw = json.loads((run / "capture_environment.raw.json").read_text())
    capture_sha = copied["scripts/thirdparty_capture.py"]["sha256"]
    env = _environment_fixture(raw, capture_sha)
    env_path = scratch / "synthetic-environment-fixture.json"
    write_json(env_path, env)
    receipt_path = run / "container_receipt.json"
    fixture = _attestation_schema_fixture(run, env_path, receipt_path, env, scan)
    fixture_path = scratch / "synthetic-intake-fixture.json"
    write_json(fixture_path, fixture)
    intake_report = scratch / "synthetic-intake-report.json"
    cmd = [
        sys.executable, "scripts/thirdparty_replication_readiness.py", "validate-attestation",
        "--file", "../synthetic-intake-fixture.json",
        "--environment", "../synthetic-environment-fixture.json",
        "--receipt", "capture-run/container_receipt.json",
        "--capture-dir", "capture-run",
        "--out", "../synthetic-intake-report.json",
    ]
    intake_proc = _run(cmd, target, timeout=15)
    intake = json.loads(intake_report.read_text()) if intake_report.is_file() else {}
    problems = copied_T.attestation_problems(fixture, environment_path=env_path,
                                             receipt_path=receipt_path, capture_dir=run)
    controls = _negative_controls(copied_T, fixture, env_path, receipt_path, run)
    dead = scratch / "dead-capture-control"
    dead.mkdir()
    (dead / "events.jsonl").write_text(json.dumps({"event": "run_started"}) + "\n")
    (dead / "run.lock").write_text("")
    dead_scan = copied_T.CAP.scan_run(dead)
    report = {
        "schema": SCHEMA_REHEARSAL,
        "decision": DECISION,
        "lane": LANE,
        "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "reference": {"commit": W.W21_INTEGRATED_HEAD, "tree": target_tree(), "label": W.W21_LABEL},
        "copied_target_tooling": copied,
        "copied_file_hashes_match_target_commit": copied_match,
        "capture": {
            "classification": scan.get("classification"),
            "terminal_event": (scan.get("terminal_event") or {}).get("event"),
            "events_jsonl_sha256": sha256_file(run / "events.jsonl"),
            "command_log_sha256": sha256_file(run / "command.log"),
            "journal_malformed_rows": malformed,
            "heartbeat_rows": sum(1 for r in events if r.get("event") == "heartbeat"),
            "heartbeat_before_terminal_row": heartbeat_before_terminal,
            "cwd_proof": "the captured command ran through the copied wrapper in the scratch target tree",
        },
        "interruption_control": {
            "classification": dead_scan.get("classification"),
            "free_lock_no_terminal_is_not_partial_pass": dead_scan.get("classification") == "interrupted_no_terminal_event",
        },
        "positive_fixture": {
            "file": fixture_path.name,
            "sha256": sha256_file(fixture_path),
            "mode": fixture["execution"]["mode"],
            "pool_scope": fixture["execution"]["pool_scope"],
            "outcome": fixture["execution"]["outcome"],
        },
        "intake": {
            "exit_code": intake_proc.returncode,
            "classification": intake.get("classification"),
            "report_sha256": sha256_file(intake_report) if intake_report.is_file() else None,
            "semantic_problem_count": len(problems),
        },
        "negative_controls": controls,
        "counts_as": {
            "schema_fixture_intake_consistent": not problems and intake_proc.returncode == 0,
            "verified_third_party_execution": False,
            "tracked_repository_evidence": False,
            "external_attestation": False,
            "replication_evidence": False,
            "full_pool_evidence": False,
        },
        "boundary": {
            "external_party_involved": False,
            "network_contacted": False,
            "container_started": False,
            "validation_tier_run": False,
            "pool_world_regenerated": False,
            "positive_object_is_external_attestation": False,
            "positive_object_is_schema_fixture": True,
            "operator_independence_boolean_is_a_fact": False,
            "operator_independence_boolean_is_schema_fixture_not_a_fact": True,
            "replication_evidence_created": False,
            "synthetic_boundary_explicit": True,
            "git_object_view_is_read_only_rehearsal_substitute": True,
        },
    }
    write_json(scratch / REHEARSAL_FILE, report)
    bad = verify_rehearsal(scratch)
    if bad:
        raise RuntimeError("rehearsal verification failed: " + "; ".join(bad))
    return report


def cmd_write(a) -> int:
    files = build_files()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        (OUT_ROOT / rel).write_text(text)
    print(f"thirdparty_execution_proof: wrote {OUT_ROOT}; proof contract only, no execution or attestation")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for b in bad:
        print(f"thirdparty_execution_proof check: {b}", file=sys.stderr)
    if bad:
        return 1
    print("thirdparty_execution_proof check: ok: deterministic proof contract current; no execution, attestation or third-party evidence claimed")
    return 0


def cmd_rehearse(a) -> int:
    report = rehearse(Path(a.scratch))
    print("thirdparty_execution_proof rehearsal: ok: synthetic scratch control; "
          f"classification {report['intake']['classification']}; no external attestation or replication evidence")
    return 0


def cmd_verify_rehearsal(a) -> int:
    bad = verify_rehearsal(Path(a.scratch))
    for b in bad:
        print(f"thirdparty_execution_proof rehearsal verification: {b}", file=sys.stderr)
    if bad:
        return 1
    print("thirdparty_execution_proof rehearsal verification: ok: synthetic boundary and controls hold")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    r = sub.add_parser("rehearse")
    r.add_argument("--scratch", required=True)
    r.set_defaults(fn=cmd_rehearse)
    v = sub.add_parser("verify-rehearsal")
    v.add_argument("scratch")
    v.set_defaults(fn=cmd_verify_rehearsal)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
