"""Offline tests for exact wave-27 hosted full-pool container evidence.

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


H = _load("hosted_container_exactw27_full_execution_t",
          ROOT / "scripts" / "hosted_container_exactw27_full_execution.py")
WORKFLOW = ROOT / ".github" / "workflows" / "repro-pool-container-w28-exactw27-full.yml"
TRIGGER_COMMIT = "a579cd62754a8822393e273002431deb34394b92"
RUN_ID = "48219549373"


def _binding():
    return json.loads(H.BINDING.read_text())


def _receipt():
    return json.loads(H.RECEIPT.read_text())


def test_the_branch_scoped_workflow_is_push_only_token_gated_exact_full_and_one_worker():
    text = WORKFLOW.read_text()
    assert "workflow_dispatch:" not in text
    assert H.BRANCH in text
    assert "contains(github.event.head_commit.message, '[hosted-container-exactw27-full]')" in text
    assert "ref: 758b382ee96fedc8392300fed3824c673b568267" in text
    assert "run --full --cpus 2 --workers 1" in text
    assert "reproduced_full" in text
    assert "gh workflow run" not in text
    assert "actions/upload-artifact@v4" in text


def test_the_committed_binding_is_current_and_exactly_bounded():
    assert H.artifact_problems() == []
    binding = _binding()
    receipt = _receipt()
    assert binding["schema"] == H.SCHEMA_BINDING
    assert binding["decision"] == "D362"
    assert receipt["git_commit"] == H.W27_INTEGRATED_HEAD
    ref = binding["execution_reference"]
    assert ref["reproduction_commit"] == receipt["git_commit"]
    assert ref["actions_trigger_commit"] == TRIGGER_COMMIT
    assert ref["trigger_descends_from_reproduction_commit"] is True
    facts = binding["receipt_facts"]
    assert facts["outcome"] == "reproduced_full"
    assert facts["pool_scope"] == "full"
    assert facts["runner_kind"] == "github-actions"
    assert facts["network"] == "none"
    assert facts["workers"] == 1
    assert facts["covers_all_selected_slices_in_full"] is True
    assert facts["worlds_regenerated"] > 0
    assert facts["worlds_regenerated"] == facts["worlds_matching"]
    portability = binding["portability_reading"]
    assert portability["input_changes_from_wave26_integrated_head"] == [
        "scripts/install_tesseract5.sh", "tools/repro-pool.Dockerfile"]
    assert portability["wave26_input_current_when_empty_list"] is False
    assert portability["exact_wave26_integrated_head_execution"] is False
    assert portability["exact_wave27_integrated_head_execution"] is True


def test_the_actions_observation_corroborates_hosted_runner_metadata_without_conflating_commits():
    run = H.observation_payload(H.RUN_OBS)
    jobs = H.observation_payload(H.JOB_OBS)
    receipt = _receipt()
    gh = receipt["runner"]["github"]
    assert str(run["id"]) == gh["GITHUB_RUN_ID"] == RUN_ID
    assert run["event"] == "push"
    assert run["status"] == "completed"
    assert run["conclusion"] == "success"
    assert run["head_branch"] == H.BRANCH
    assert run["head_sha"] == gh["GITHUB_SHA"] == TRIGGER_COMMIT
    assert receipt["git_commit"] == H.W27_INTEGRATED_HEAD != TRIGGER_COMMIT
    harness = H.at_commit(H.W27_INTEGRATED_HEAD, H.HARNESS_REL)
    assert H.sha256_bytes(harness) == receipt["harness_script_sha256"]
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
    assert artifact["workflow_run"]["id"] == int(RUN_ID)
    assert artifact["workflow_run"]["head_sha"] == TRIGGER_COMMIT
    assert artifact["workflow_run"]["head_branch"] == H.BRANCH


def test_the_boundary_keeps_full_hosted_one_machine_and_independence_separate():
    counts = _binding()["counts_as"]
    assert counts["github_hosted_container_execution"] is True
    assert counts["exact_wave27_integrated_head_full_pool_container_reproduction"] is True
    assert counts["full_pool_reproduction"] is True
    assert counts["one_machine_other_than_the_prior_shared_vm_execution"] is True
    assert counts["third_party_execution"] is False
    assert counts["independent_operator_execution"] is False
    assert counts["arbitrary_machine_execution"] is False
    assert counts["exact_wave26_integrated_head_execution"] is False
    assert counts["evidence_for_later_commits"] is False
    assert counts["whole_repository_validation"] is False
    boundary = _binding()["evidence_boundary"]
    assert boundary["github_hosted_is_not_third_party"] is True
    assert boundary["one_github_machine_is_not_arbitrary_machine_evidence"] is True
    assert boundary["full_pool_reproduction_is_not_whole_repository_validation"] is True
    assert boundary["trigger_commit_is_not_the_reproduction_commit"] is True
    assert any("wave-22 full-pool receipt remains self-reported one-machine local" in x
               for x in _binding()["reading"])
    w22 = _binding()["wave22_full_pool_receipt_boundary"]
    assert w22["git_commit"] == "76a3876505b24e3b76c41c9696735d62ab21eb9f"
    assert w22["outcome"] == "reproduced_full"
    assert w22["pool_scope"] == "full"
    assert w22["runner_kind"] == "local"
    assert w22["github_metadata"] is None
    assert w22["self_reported_one_machine_local_evidence"] is True
    assert w22["upgraded_or_reexecuted_by_this_wave27_receipt"] is False


def test_semantic_guards_reject_independence_promotion_and_scope_demotion():
    good = _binding()
    assert H.semantic_problems(good) == []
    for key in ("third_party_execution", "independent_operator_execution",
                "arbitrary_machine_execution", "evidence_for_later_commits",
                "whole_repository_validation"):
        changed = copy.deepcopy(good)
        changed["counts_as"][key] = True
        assert H.semantic_problems(changed), key
    demoted = copy.deepcopy(good)
    demoted["counts_as"]["full_pool_reproduction"] = False
    assert H.semantic_problems(demoted)
    exact_prior = copy.deepcopy(good)
    exact_prior["counts_as"]["exact_wave26_integrated_head_execution"] = True
    assert H.semantic_problems(exact_prior)
    upgraded = copy.deepcopy(good)
    upgraded["wave22_full_pool_receipt_boundary"]["upgraded_or_reexecuted_by_this_wave27_receipt"] = True
    assert H.semantic_problems(upgraded)


def test_the_pinned_observations_redact_email_addresses():
    observed = json.loads(H.RUN_OBS.read_text())
    assert observed["response_json_redaction"].startswith("e-mail addresses")
    combined = "".join(p.read_text() for p in (H.RUN_OBS, H.JOB_OBS, H.ARTIFACT_OBS,
                                               H.BINDING, H.README, H.RECEIPT))
    assert H.EMAIL_RE.search(combined) is None
    synthetic_email = "person" + "@" + "example.org"
    assert H.privacy_sanitized({"email": synthetic_email}) == {"email": "[redacted-email]"}


def test_the_check_command_passes_without_network_or_docker():
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "hosted_container_exactw27_full_execution.py"), "check"],
        cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert "not third-party, independent-operator, arbitrary-machine or later-commit evidence" in r.stdout
