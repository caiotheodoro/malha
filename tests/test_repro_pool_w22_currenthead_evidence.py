"""Exact wave-22-head bounded full-pool container evidence (D310).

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


W = _load("repro_pool_w22_currenthead_evidence_t",
          ROOT / "scripts" / "repro_pool_w22_currenthead_evidence.py")


def test_the_wave22_packet_is_deterministic_executable_preparation_only():
    assert W.packet_problems() == []
    packet = json.loads((W.PACKET_ROOT / "full" / "EXECUTION_PACKET.json").read_text())
    assert packet["reference"]["commit"] == W.W22_INTEGRATED_HEAD
    assert packet["reference"]["label"] == W.W22_LABEL
    assert packet["manual_hosted_dispatch"]["dispatch_ref"] == W.W22_DISPATCH_REF
    assert packet["pool_scope"] == "full"
    assert packet["execution_state"] == "prepared_not_executed"
    assert all(value is False for value in packet["evidence_boundary"].values())


def test_the_prior_wave21_sample_is_harvested_without_generalization():
    assert W.harvest_problems() == []
    harvest = json.loads(W.HARVEST.read_text())
    prior = harvest["prior_evidence"]
    boundary = harvest["harvest_boundary"]
    assert prior["receipt_path"] == "results/repro/pool_env/container_receipt_w21_operator_sample.json"
    assert prior["git_commit"] == W.W21_INTEGRATED_HEAD
    assert prior["outcome"] == "reproduced_sample"
    assert prior["pool_scope"] == "sample"
    assert prior["exact_reference_at_wave21_target"] is True
    assert prior["relation_to_wave22_reference"] in {
        "same_inputs_as_reference", "inputs_changed_since_receipt"
    }
    assert boundary["counts_as_exact_wave22_execution"] is False
    assert boundary["counts_as_wave22_full_pool_reproduction"] is False
    assert boundary["sample_evidence_generalized_to_full_pool"] is False
    assert boundary["counts_as_hosted_execution"] is False
    assert boundary["counts_as_third_party_execution"] is False


def test_the_committed_wave22_full_artifacts_are_bound_and_exact():
    assert W.binding_problems() == []
    assert W.report_problems() == []
    report = json.loads(W.REPORT.read_text())
    receipt = json.loads(W.RECEIPT.read_text())
    binding = json.loads(W.BINDING.read_text())
    assert report["reference"]["commit"] == W.W22_INTEGRATED_HEAD
    assert report["execution_state"] == "executed_local_full_reproduced"
    assert report["packet"]["path"] == "results/repro/pool_env/execution_packet_w22/full"
    assert report["prior_sample_harvested_first"] is True
    command = report["operator_command"]["equivalent_one_command"]
    assert "local-full" in command
    assert "--execute" in command
    assert "--cpus 2" in command
    assert "--workers 2" in command
    actual = report["operator_command"]["actual_command_lines"]
    assert "python3 scripts/repro_pool_container.py build" in actual
    assert any(x.startswith("python3 scripts/repro_pool_container.py run --full --cpus 2 --workers 2")
               for x in actual)
    assert receipt["git_commit"] == W.W22_INTEGRATED_HEAD
    assert receipt["outcome"] == "reproduced_full"
    assert receipt["pool_scope"] == "full"
    assert receipt["runner"]["kind"] == "local"
    assert receipt["run"]["network"] == "none"
    assert receipt["run"]["cpus"] == 2
    assert receipt["run"]["workers"] == 2
    assert receipt["run"]["image_reference"] == receipt["image"]["id"]
    pool_check = receipt["inner_receipt"]["pool_check"]
    inner_report = pool_check["report"]
    expected_worlds = sum(
        len(json.loads(manifest.read_text())["world_hashes"])
        for manifest in (ROOT / "results" / "v22" / "pool").glob("*/POOL_MANIFEST.json")
    )
    assert sum(
        slice_report["worlds_in_committed_manifest"]
        for slice_report in inner_report["slices"].values()
    ) == expected_worlds
    assert pool_check["worlds_regenerated"] == expected_worlds
    assert pool_check["worlds_matching"] == expected_worlds
    assert inner_report["covers_all_selected_slices_in_full"] is True
    assert binding["packet"]["commit"] == W.W22_INTEGRATED_HEAD
    assert binding["counts_as"]["local_exact_commit_container_reproduction"] is True
    assert binding["counts_as"]["local_full_pool_container_reproduction"] is True
    assert binding["counts_as"]["hosted_execution"] is False
    assert binding["counts_as"]["third_party_execution"] is False


def test_the_wave22_matrix_records_exact_full_and_separates_later_hosted_evidence():
    assert W.matrix_problems() == []
    assert W.semantic_problems() == []
    matrix = json.loads(W.MATRIX.read_text())
    claims = matrix["claims"]
    assert matrix["reference"]["commit"] == W.W22_INTEGRATED_HEAD
    assert claims["exact_reference_full_pool_local_container_reproduction"] is True
    assert claims["any_tracked_full_pool_container_reproduction"] is True
    assert claims["hosted_container_reproduction_in_tracked_container_receipts"] is True
    assert claims["third_party_container_reproduction_in_tracked_container_receipts"] is False
    absent = claims["tracked_container_evidence_absent_at_reference"]
    assert "full_pool_container_reproduction" not in absent
    assert "hosted_execution" not in absent
    assert "third_party_execution" in absent
    row = next(r for r in matrix["rows"] if r["file"].endswith("container_receipt_w22_operator_full.json"))
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["evidence_class"] == "exact_reference_full_local_container"
    assert row["counts_as_full_pool_reproduction"] is True
    assert "hosted_execution" in row["never_evidence_for"]
    assert "third_party_execution" in row["never_evidence_for"]
    prior = next(r for r in matrix["rows"] if r["file"].endswith("container_receipt_w21_operator_sample.json"))
    assert prior["reference_relation"] != "exact_reference_commit"
    assert prior["counts_as_full_pool_reproduction"] is False
    assert prior["effective_scope"] == "sample"
    hosted = next(r for r in matrix["rows"] if r["file"].endswith("container_receipt_w24_hosted_sample.json"))
    assert hosted["runner_kind"] == "github-actions"
    assert hosted["reference_relation"] == "same_inputs_as_reference"
    assert hosted["evidence_class"] == "current_input_sample_hosted_container"
    assert hosted["counts_as_full_pool_reproduction"] is False
    assert "third_party_execution" in hosted["never_evidence_for"]


def test_the_lane_check_cli_is_offline_green_and_the_full_dry_run_creates_nothing(tmp_path):
    script = ROOT / "scripts" / "repro_pool_w22_currenthead_evidence.py"
    r = subprocess.run([sys.executable, str(script), "check"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "exact wave-22-head bounded local full-pool" in r.stdout
    assert "prior wave-21 sample remains sample-only" in r.stdout
    assert "separate wave-24 hosted sample stays current-input non-exact" in r.stdout

    workdir = tmp_path / "scratch"
    dry = subprocess.run([
        sys.executable, str(script), "local-full", "--workdir", str(workdir),
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    assert dry.returncode == 0, dry.stderr
    assert "dry run only" in dry.stdout
    assert "local-full" in dry.stdout
    assert "--execute" in dry.stdout
    assert "--cpus 2" in dry.stdout
    assert "--workers 2" in dry.stdout
    assert not workdir.exists()


def test_the_worker_lane_executor_refuses_more_than_two_cpus_or_workers(tmp_path):
    script = ROOT / "scripts" / "repro_pool_w22_currenthead_evidence.py"
    for flag in (("--cpus", "3"), ("--workers", "3")):
        r = subprocess.run([sys.executable, str(script), "local-full", "--execute",
                            "--workdir", str(tmp_path / "work"), *flag],
                           cwd=ROOT, capture_output=True, text=True, check=False)
        assert r.returncode == 2
        assert "bounded" in r.stderr and "no greater than 2" in r.stderr
        assert not (tmp_path / "work").exists()
