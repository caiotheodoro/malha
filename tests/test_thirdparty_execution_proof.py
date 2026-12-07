"""Scratch execution-proof contract for the third-party replication packet (D304).

Focused offline tests. One test runs the synthetic scratch rehearsal: it copies the
wave-21 target-contained capture/intake bytes, executes a Python one-liner, and
validates a schema fixture. It contacts no network, clones no repository, starts no
container, runs no validation tier, regenerates no pool world and creates no external
attestation or replication evidence.
"""
from __future__ import annotations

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
    spec.loader.exec_module(mod)
    return mod


P = _load("thirdparty_execution_proof_t", ROOT / "scripts" / "thirdparty_execution_proof.py")


def test_committed_proof_contract_is_deterministic_and_never_execution_evidence():
    assert P.artifact_problems() == []
    idx = json.loads((P.OUT_ROOT / P.INDEX_FILE).read_text())
    assert idx["schema"] == P.SCHEMA_INDEX
    assert idx["decision"] == "D304"
    assert idx["lane"] == "thirdparty-replication-packet-execution-proof"
    assert idx["reference"]["commit"] == P.W.W21_INTEGRATED_HEAD
    assert idx["reference"]["tree"] == P.target_tree()
    boundary = idx["evidence_boundary"]
    assert boundary == {
        "third_party_execution": False,
        "external_attestation_present": False,
        "external_evidence_fabricated": False,
        "rehearsal_is_independent_execution_evidence": False,
        "schema_validity_is_not_verification": True,
        "sample_receipt_is_not_full_pool_evidence": True,
        "readiness_is_execution": False,
        "capture_or_intake_proof_repairs_container_debt": False,
    }
    contract = idx["rehearsal_contract"]
    assert contract["committed_tree_contains_no_rehearsal_attestation"] is True
    assert contract["positive_intake_object_is_schema_fixture_not_an_attestation"] is True
    assert contract["operator_independence_boolean_is_schema_fixture_not_a_fact"] is True
    assert len(idx["proof_obligations"]) == 8
    assert len(idx["non_promoting_intake_classifications"]) == 3
    assert not any("verified_third_party" in c or c == "third_party_evidence"
                   for c in idx["non_promoting_intake_classifications"])
    tooling = idx["target_contained_tooling"]
    assert tooling == P.target_tooling_rows()
    index_path = P.OUT_ROOT / P.INDEX_FILE
    assert idx["index_file"]["bytes"] == index_path.stat().st_size
    assert "not self-hashed" in idx["index_file"]["hash_policy"]
    readme = (P.OUT_ROOT / P.README_FILE).read_text()
    assert "not third-party replication evidence" in readme
    assert "not an attestation" in readme
    assert "schema fixture values" in readme
    assert "does not make full-pool, hosted or third-party" in readme


def test_synthetic_scratch_rehearsal_proves_capture_intake_and_negative_controls(tmp_path):
    scratch = tmp_path / "rehearsal"
    report = P.rehearse(scratch)
    assert P.verify_rehearsal(scratch) == []
    assert report["schema"] == P.SCHEMA_REHEARSAL
    assert report["copied_file_hashes_match_target_commit"] is True
    assert report["copied_target_tooling"] == P.target_tooling_rows()
    capture = report["capture"]
    assert capture["classification"] == "completed_exit_0"
    assert capture["terminal_event"] == "run_finished"
    assert capture["journal_malformed_rows"] == 0
    assert capture["heartbeat_rows"] >= 1
    assert capture["heartbeat_before_terminal_row"] is True
    assert report["interruption_control"] == {
        "classification": "interrupted_no_terminal_event",
        "free_lock_no_terminal_is_not_partial_pass": True,
    }
    assert report["positive_fixture"]["mode"] == "other_disclosed"
    assert report["positive_fixture"]["pool_scope"] == "not_applicable"
    assert report["positive_fixture"]["outcome"] == "other_disclosed"
    assert report["intake"]["exit_code"] == 0
    assert report["intake"]["semantic_problem_count"] == 0
    assert report["intake"]["classification"] == (
        "schema_valid_unauthenticated_attestation_not_verified_not_tracked")
    controls = {r["control"]: r for r in report["negative_controls"]}
    assert set(controls) == {
        "sample_scope_claims_full_outcome",
        "interruption_relabelled_without_interruption_evidence",
        "receipt_hash_substitution",
        "absolute_home_path_privacy_violation",
        "independence_required_by_schema",
        "wrong_subject_tree",
    }
    assert all(r["rejected"] is True and r["pass"] is True for r in controls.values())
    assert report["counts_as"] == {
        "schema_fixture_intake_consistent": True,
        "verified_third_party_execution": False,
        "tracked_repository_evidence": False,
        "external_attestation": False,
        "replication_evidence": False,
        "full_pool_evidence": False,
    }
    boundary = report["boundary"]
    assert boundary["external_party_involved"] is False
    assert boundary["positive_object_is_external_attestation"] is False
    assert boundary["positive_object_is_schema_fixture"] is True
    assert boundary["operator_independence_boolean_is_a_fact"] is False
    assert boundary["operator_independence_boolean_is_schema_fixture_not_a_fact"] is True
    fixture = json.loads((scratch / "synthetic-intake-fixture.json").read_text())
    assert "not an operator independence or conflict disclosure" in (
        fixture["operator"]["conflict_of_interest_disclosure"])
    receipt_text = (scratch / "target-shaped-scratch" / "capture-run" / "container_receipt.json").read_text()
    receipt = json.loads(receipt_text)
    assert receipt["outcome"] == "other_disclosed"
    assert receipt["replication_evidence"] is False
    assert receipt["independent_replication_evidence"] is False
    assert "/home/" not in json.dumps(fixture)
    assert "/home/" not in json.dumps(json.loads((scratch / "synthetic-environment-fixture.json").read_text()))


def test_rehearsal_verification_notices_report_or_capture_tampering(tmp_path):
    scratch = tmp_path / "rehearsal"
    P.rehearse(scratch)
    moved = tmp_path / "moved"
    shutil.copytree(scratch, moved)
    report_path = moved / P.REHEARSAL_FILE
    report = json.loads(report_path.read_text())
    report["boundary"]["positive_object_is_schema_fixture"] = False
    report_path.write_text(json.dumps(report, indent=1) + "\n")
    assert P.verify_rehearsal(moved)

    moved2 = tmp_path / "moved2"
    shutil.copytree(scratch, moved2)
    events = moved2 / "target-shaped-scratch" / "capture-run" / "events.jsonl"
    with events.open("a") as fh:
        fh.write('{"event":"tampered"}\n')
    problems = P.verify_rehearsal(moved2)
    assert problems
    assert any("journal bytes changed" in p for p in problems)


def test_check_cli_is_offline_green():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "thirdparty_execution_proof.py"), "check"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "deterministic proof contract current" in r.stdout
    assert "no execution, attestation or third-party evidence claimed" in r.stdout


def test_stale_or_overclaiming_committed_artifact_is_rejected(tmp_path):
    shutil.copytree(P.OUT_ROOT, tmp_path / "packet")
    root = tmp_path / "packet"
    assert P.artifact_problems(root) == []
    idx = root / P.INDEX_FILE
    data = json.loads(idx.read_text())
    data["evidence_boundary"]["external_attestation_present"] = True
    idx.write_text(json.dumps(data, indent=1) + "\n")
    assert P.artifact_problems(root)
