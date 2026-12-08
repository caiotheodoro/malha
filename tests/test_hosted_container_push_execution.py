"""Offline tests for the wave-24 push-triggered hosted container evidence.

These tests read the preserved receipt and API observations. They contact no
network, build no image, start no container and regenerate no world.
"""
from __future__ import annotations

import copy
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


H = _load("hosted_container_push_execution_t", ROOT / "scripts" / "hosted_container_push_execution.py")
WORKFLOW = ROOT / ".github" / "workflows" / "repro-pool-container-w24-worker.yml"


def _binding():
    return json.loads(H.BINDING.read_text())


def _receipt():
    return json.loads(H.RECEIPT.read_text())


def test_the_branch_scoped_workflow_is_push_only_token_gated_sample_and_one_worker():
    text = WORKFLOW.read_text()
    assert "workflow_dispatch:" not in text
    assert "hillclimb/w24/malha-HEAVY_ALLOWED-container-hosted-thirdparty-reproduction" in text
    assert "contains(github.event.head_commit.message, '[hosted-container-sample]')" in text
    assert "--cpus 2 --workers 1" in text
    assert "--full" not in text
    assert "reproduced_sample" in text
    assert "gh workflow run" not in text
    assert "actions/upload-artifact@v4" in text


def test_the_committed_binding_is_current_and_exactly_bounded():
    assert H.artifact_problems() == []
    binding = _binding()
    receipt = _receipt()
    assert binding["schema"] == H.SCHEMA_BINDING
    assert binding["decision"] == "D321"
    assert receipt["git_commit"] == "03420b25780b4d8e1c7c7872c921b2c87be75e55"
    assert binding["execution_reference"]["commit"] == receipt["git_commit"]
    assert binding["receipt_facts"]["outcome"] == "reproduced_sample"
    assert binding["receipt_facts"]["pool_scope"] == "sample"
    assert binding["receipt_facts"]["runner_kind"] == "github-actions"
    assert binding["receipt_facts"]["network"] == "none"
    assert binding["receipt_facts"]["workers"] == 1
    assert binding["receipt_facts"]["worlds_regenerated"] == 12
    assert binding["receipt_facts"]["worlds_matching"] == 12
    assert binding["portability_reading"]["input_changes_from_wave23_integrated_head"] == []
    assert binding["portability_reading"]["wave23_input_current_when_empty_list"] is True
    assert binding["portability_reading"]["exact_wave23_integrated_head_execution"] is False


def test_the_actions_observation_corroborates_the_self_reported_runner_metadata():
    run = H.observation_payload(H.RUN_OBS)
    jobs = H.observation_payload(H.JOB_OBS)
    receipt = _receipt()
    gh = receipt["runner"]["github"]
    assert str(run["id"]) == gh["GITHUB_RUN_ID"] == "47998244457"
    assert run["event"] == "push"
    assert run["status"] == "completed"
    assert run["conclusion"] == "success"
    assert run["head_branch"] == H.BRANCH
    assert run["head_sha"] == receipt["git_commit"] == gh["GITHUB_SHA"]
    assert run["path"] == H.WORKFLOW_REL
    job = next(j for j in jobs["jobs"] if j["name"] == H.JOB_NAME)
    assert job["status"] == "completed"
    assert job["conclusion"] == "success"
    artifacts = H.observation_payload(H.ARTIFACT_OBS)["artifacts"]
    expected = H.artifact_name(receipt["git_commit"], gh["GITHUB_RUN_ID"])
    artifact = next(a for a in artifacts if a["name"] == expected)
    assert artifact["expired"] is False
    assert artifact["id"]
    assert artifact["digest"].startswith("sha256:")


def test_the_boundary_keeps_hosted_sample_other_machine_and_third_party_separate():
    binding = _binding()
    counts = binding["counts_as"]
    assert counts["github_hosted_container_execution"] is True
    assert counts["exact_receipt_commit_sample_container_reproduction"] is True
    assert counts["one_machine_other_than_the_prior_shared_vm_execution"] is True
    assert counts["full_pool_reproduction"] is False
    assert counts["third_party_execution"] is False
    assert counts["independent_operator_execution"] is False
    assert counts["evidence_for_later_commits"] is False
    assert binding["evidence_boundary"]["sample_is_not_full_pool"] is True
    assert binding["evidence_boundary"]["github_hosted_is_not_third_party"] is True


def test_semantic_guards_reject_promotion_and_runner_substitution():
    good = _binding()
    assert H.semantic_problems(good) == []

    full = copy.deepcopy(good)
    full["counts_as"]["full_pool_reproduction"] = True
    assert H.semantic_problems(full)

    third = copy.deepcopy(good)
    third["counts_as"]["third_party_execution"] = True
    assert H.semantic_problems(third)

    later = copy.deepcopy(good)
    later["counts_as"]["evidence_for_later_commits"] = True
    assert H.semantic_problems(later)


def test_the_pinned_observations_redact_email_addresses():
    observed = json.loads(H.RUN_OBS.read_text())
    assert observed["response_json_redaction"].startswith("e-mail addresses")
    combined = "".join(p.read_text() for p in (H.RUN_OBS, H.JOB_OBS, H.ARTIFACT_OBS, H.BINDING, H.README, H.RECEIPT))
    assert H.EMAIL_RE.search(combined) is None
    synthetic_email = "person" + "@" + "example.org"
    assert H.privacy_sanitized({"email": synthetic_email}) == {"email": "[redacted-email]"}


def test_the_check_command_passes_without_network_or_docker():
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "hosted_container_push_execution.py"), "check"],
        cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "not full-pool or third-party evidence" in r.stdout
