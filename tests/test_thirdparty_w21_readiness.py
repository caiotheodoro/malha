"""Exact wave-21-head third-party replication readiness (D292).

Offline tests: they read generated packet bytes and recompute them in memory. They
clone nothing, run no validation tier, build no image, start no container,
regenerate no world and validate no external submission.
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


W = _load("thirdparty_w21_readiness_t", ROOT / "scripts" / "thirdparty_w21_readiness.py")


def test_wave21_packet_is_deterministic_current_target_readiness_only():
    assert W.artifact_problems() == []
    idx = json.loads((W.OUT_ROOT / W.INDEX_FILE).read_text())
    assert idx["schema"] == W.T.SCHEMA_INDEX
    assert idx["decision"] == "D292"
    assert idx["lane"] == "container-replication-currenthead-deepening"
    assert idx["reference"]["commit"] == W.W21_INTEGRATED_HEAD
    assert "wave-21" in idx["reference"]["label"]
    assert idx["execution_state"] == "readiness_only_not_executed"
    readme = (W.OUT_ROOT / "README.md").read_text()
    assert "scripts/thirdparty_w21_readiness.py" in readme
    assert "one-clone operator procedure" in readme
    assert idx["evidence_boundary"]["third_party_execution"] is False
    assert idx["evidence_boundary"]["external_attestation_present"] is False
    assert idx["evidence_boundary"]["schema_validity_is_not_verification"] is True
    tooling = idx["target_contained_tooling"]
    assert tooling["separate_tooling_checkout_required"] is False
    assert tooling["moving_tooling_ref_required"] is False
    assert tooling["operator_must_verify_target_hashes"] is True
    assert tooling["files"]["scripts/thirdparty_capture.py"]["sha256"] == idx["capture_wrapper"]["sha256"]
    bounded = idx["current_head_bounded_container_evidence"]
    assert bounded["receipt"]["path"] == "results/repro/pool_env/container_receipt_w21_operator_sample.json"
    assert bounded["receipt"]["outcome"] == "reproduced_sample"
    assert bounded["receipt"]["pool_scope"] == "sample"
    assert bounded["receipt"]["runner_kind"] == "local"
    assert bounded["receipt"]["container_network"] == "none"
    assert bounded["counts_as"] == {
        "local_exact_commit_sample_container_evidence": True,
        "full_pool_evidence": False,
        "hosted_execution": False,
        "third_party_execution": False,
        "evidence_for_later_commits_or_other_machines": False,
    }


def test_instructions_pin_the_wave21_target_and_use_only_target_contained_tooling():
    text = (W.OUT_ROOT / "INDEPENDENT_CLONE.md").read_text()
    assert W.W21_INTEGRATED_HEAD in text
    assert "Make one independent target clone" in text
    assert "No moving tooling branch or second" in text
    assert "python3 scripts/thirdparty_capture.py run" in text
    assert "python3 scripts/thirdparty_replication_readiness.py" in text
    assert "did not clone the repository" in text
    assert "partial pass" in text
    assert "sample receipt is never full-pool reproduction" in text
    assert "results/repro/thirdparty_readiness/HARDWARE_ENVIRONMENT_MANIFEST.template.json" in text
    assert "malha-readiness-tools" not in text
    assert "hillclimb/w22/" not in text


def test_schema_files_reuse_the_unchanged_d271_contract():
    for name in (W.T.ENV_SCHEMA_FILE, W.T.ATTEST_SCHEMA_FILE):
        schema = json.loads((W.OUT_ROOT / name).read_text())
        assert schema["x-decision"] == "D271"
        assert schema["x-cross-checks"]
        old_schema = json.loads((W.T.OUT_ROOT / name).read_text())
        assert schema == old_schema
    old_idx = json.loads((W.T.OUT_ROOT / W.T.INDEX_FILE).read_text())
    assert old_idx["decision"] == "D271"
    assert old_idx["reference"]["commit"] == W.T.W19_INTEGRATED_HEAD


def test_check_cli_is_offline_green():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "thirdparty_w21_readiness.py"), "check"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "exact wave-21 readiness packet current" in r.stdout
    assert "no execution, attestation or third-party evidence claimed" in r.stdout
