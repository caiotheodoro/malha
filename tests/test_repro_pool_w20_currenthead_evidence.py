"""Exact wave-20-head operator execution evidence (D286).

Offline tests: they read committed artifacts, recompute static inputs in memory and use
git objects only. They run no docker command, contact no GitHub API, dispatch no
workflow, run no Tesseract and regenerate no world.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


W = _load("repro_pool_w20_currenthead_evidence_t",
          ROOT / "scripts" / "repro_pool_w20_currenthead_evidence.py")


def test_the_wave20_packet_is_deterministic_executable_preparation_only():
    assert W.packet_problems() == []
    packet = json.loads((W.PACKET_ROOT / "sample" / "EXECUTION_PACKET.json").read_text())
    assert packet["reference"]["commit"] == W.W20_INTEGRATED_HEAD
    assert packet["reference"]["label"] == W.W20_LABEL
    assert packet["manual_hosted_dispatch"]["dispatch_ref"] == W.W20_DISPATCH_REF
    assert packet["execution_state"] == "prepared_not_executed"
    assert all(value is False for value in packet["evidence_boundary"].values())


def test_the_committed_wave20_operator_artifacts_are_bound_and_exact():
    assert W.operator_problems() == []
    report = json.loads(W.REPORT.read_text())
    receipt = json.loads(W.RECEIPT.read_text())
    binding = json.loads(W.BINDING.read_text())
    assert report["reference"]["commit"] == W.W20_INTEGRATED_HEAD
    assert report["execution_state"] == "executed_local_sample_reproduced"
    assert report["packet"]["path"] == "results/repro/pool_env/execution_packet_w20/sample"
    command = report["operator_command"]["one_command"]
    assert "--packet results/repro/pool_env/execution_packet_w20/sample" in command
    assert "--install-receipt results/repro/pool_env/container_receipt_w20_operator_sample.json" in command
    assert "--binding-out results/repro/pool_env/operator_execution_w20/LOCAL_BINDING.json" in command
    assert "--report-out results/repro/pool_env/operator_execution_w20/OPERATOR_EXECUTION.json" in command
    assert receipt["git_commit"] == W.W20_INTEGRATED_HEAD
    assert receipt["outcome"] == "reproduced_sample"
    assert receipt["pool_scope"] == "sample"
    assert receipt["runner"]["kind"] == "local"
    assert receipt["run"]["network"] == "none"
    assert receipt["run"]["image_reference"] == receipt["image"]["id"]
    assert binding["packet"]["commit"] == W.W20_INTEGRATED_HEAD
    assert binding["counts_as"]["local_exact_commit_container_reproduction"] is True
    assert binding["counts_as"]["local_full_pool_container_reproduction"] is False
    assert binding["counts_as"]["hosted_execution"] is False
    assert binding["counts_as"]["third_party_execution"] is False


def test_the_wave20_matrix_records_exact_sample_and_separates_later_hosted_evidence():
    assert W.matrix_problems() == []
    assert W.semantic_problems() == []
    matrix = json.loads(W.MATRIX.read_text())
    claims = matrix["claims"]
    assert matrix["reference"]["commit"] == W.W20_INTEGRATED_HEAD
    assert claims["exact_reference_sample_local_container_reproduction"] is True
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["any_tracked_full_pool_container_reproduction"] is True
    assert claims["hosted_container_reproduction_in_tracked_container_receipts"] is True
    assert claims["third_party_container_reproduction_in_tracked_container_receipts"] is False
    absent = claims["tracked_container_evidence_absent_at_reference"]
    assert "full_pool_container_reproduction" in absent
    assert "hosted_execution" not in absent
    assert "third_party_execution" in absent
    row = next(r for r in matrix["rows"] if r["file"].endswith("container_receipt_w20_operator_sample.json"))
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["evidence_class"] == "exact_reference_sample_local_container"
    assert row["counts_as_full_pool_reproduction"] is False
    assert "full_pool_reproduction" in row["never_evidence_for"]
    assert "hosted_execution" in row["never_evidence_for"]
    assert "third_party_execution" in row["never_evidence_for"]
    hosted = next(r for r in matrix["rows"] if r["file"].endswith("container_receipt_w24_hosted_sample.json"))
    assert hosted["runner_kind"] == "github-actions"
    assert hosted["reference_relation"] == "same_inputs_as_reference"
    assert hosted["evidence_class"] == "current_input_sample_hosted_container"
    assert hosted["counts_as_full_pool_reproduction"] is False
    assert "third_party_execution" in hosted["never_evidence_for"]


def test_the_lane_check_cli_is_offline_green_and_the_custom_packet_dry_run_creates_nothing(tmp_path):
    script = ROOT / "scripts" / "repro_pool_w20_currenthead_evidence.py"
    r = subprocess.run([sys.executable, str(script), "check"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "exact wave-20-head local sample" in r.stdout
    assert "exact-reference full-pool and third-party evidence remain absent" in r.stdout
    assert "separate wave-24 hosted sample remains current-input non-exact" in r.stdout

    operator = ROOT / "scripts" / "repro_pool_operator_execution.py"
    workdir = tmp_path / "scratch"
    dry = subprocess.run([
        sys.executable, str(operator), "local-sample",
        "--packet", "results/repro/pool_env/execution_packet_w20/sample",
        "--workdir", str(workdir),
        "--install-receipt", "results/repro/pool_env/container_receipt_w20_operator_sample.json",
        "--binding-out", "results/repro/pool_env/operator_execution_w20/LOCAL_BINDING.json",
        "--report-out", "results/repro/pool_env/operator_execution_w20/OPERATOR_EXECUTION.json",
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    assert dry.returncode == 0, dry.stderr
    assert "dry run only" in dry.stdout
    assert "--packet results/repro/pool_env/execution_packet_w20/sample" in dry.stdout
    assert "--install-receipt results/repro/pool_env/container_receipt_w20_operator_sample.json" in dry.stdout
    assert "--binding-out results/repro/pool_env/operator_execution_w20/LOCAL_BINDING.json" in dry.stdout
    assert "--report-out results/repro/pool_env/operator_execution_w20/OPERATOR_EXECUTION.json" in dry.stdout
    assert "--execute" in dry.stdout
    assert not workdir.exists()
