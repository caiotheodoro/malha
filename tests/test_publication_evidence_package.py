"""D270: the credential-bound GitHub/Hugging Face publication evidence package.

The tests read the committed package and mutate copies in memory. They do not run an
upload, contact GitHub or Hugging Face, read a credential, or make an owner decision.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import publication_evidence_package as pep

REPORT = json.loads((ROOT / pep.REPORT_REL).read_text())
DOC = (ROOT / pep.DOC_REL).read_text()
HF_PLAN = json.loads((ROOT / "release/hf-v2.2/UPLOAD_PLAN.json").read_text())
GH_RELEASE = json.loads((ROOT / "release/v22-exploratory/RELEASE.json").read_text())


def test_committed_package_validates_and_is_generated_consistently():
    assert pep.validate_report(REPORT) == []
    assert DOC == pep.render(REPORT)
    assert REPORT["generated_artifact"] is True
    assert REPORT["schema"] == pep.SCHEMA


def test_scope_is_github_and_huggingface_only_and_no_owner_action_is_claimed():
    assert sorted(x["kind"] for x in REPORT["scope"]["targets"]) == [
        "github_release",
        "huggingface_dataset",
    ]
    assert "arXiv" in REPORT["scope"]["excluded_targets"]
    state = REPORT["publication_state"]
    assert state["upload_performed"] is False
    assert state["github_release_created"] is False
    assert state["huggingface_uploaded"] is False
    assert state["owner_decision_made"] is False
    assert state["credential_embedded"] is False
    assert state["credential_value_read"] is False


def test_closure_phase_evidence_is_semantic_not_byte_pinned():
    pinning = REPORT["input_pinning"]
    assert "results/release/hf_offline_proof.json" in pinning["semantic_not_byte_pinned"]
    assert "results/release/hf_builder_cascade.json" in pinning["semantic_not_byte_pinned"]
    assert "release/hf-v2.2/MANIFEST.json" in pinning["byte_pinned"]
    assert "Makefile" in pinning["semantic_not_byte_pinned"]
    assert sorted(set(REPORT["inputs_sha256"]) - set(pinning["byte_pinned"])) == []
    assert not any(
        path in REPORT["inputs_sha256"] for path in pinning["semantic_not_byte_pinned"]
    )
    assert "fixed-point defect" in pinning["why"]


def test_checksums_bind_the_committed_indexes_and_plan_digests():
    gh = REPORT["checksum_binding"]["github_release"]
    hf = REPORT["checksum_binding"]["huggingface_dataset"]
    assert gh["asset_count"] == len(gh["assets"]) == 11
    assert all(re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) for row in gh["assets"])
    assert {row["path"] for row in gh["assets"]} >= {
        "RELEASE.json",
        "FILES.sha256",
        "SHA256SUMS",
        "snapshot/malha-v22-exploratory-slim.tar.gz",
    }
    assert all(gh["manifest_crosscheck"].values())
    assert hf["manifest_sha256"] == HF_PLAN["manifest_sha256"]
    assert hf["sha256sums_sha256"] == HF_PLAN["sha256sums_sha256"]
    assert hf["commit_invariant_sha256"] == json.loads(
        (ROOT / "release/hf-v2.2/MANIFEST.json").read_text()
    )["commit_invariant_sha256"]


def test_dry_run_evidence_is_honestly_bounded_and_negative_residuals_survive():
    hf = REPORT["offline_and_dry_run_evidence"]["huggingface"]
    assert hf["dry_run_replay"]["hub_changed"] is False
    assert hf["dry_run_replay"]["marked_token_in_output_or_files"] is False
    assert hf["dry_run_replay"]["requests"]["with_authorization"] == 0
    assert hf["dry_run_replay"]["requests"]["with_body"] == 0
    assert hf["attack_summary"]["all_hold"] is True
    assert hf["attack_summary"]["rows_with_the_marked_token"] == 0
    assert hf["attack_summary"]["not_caught"] == [
        "listing_short_in_both_reads",
        "v21_tag_made_after_the_head_moved",
    ]
    probe = REPORT["offline_and_dry_run_evidence"]["github"]["cli_probe"]
    assert probe["measured"] is True
    assert probe["external_network"] is False
    assert probe["loopback_only"] is True
    assert probe["endpoint"] == "https://127.0.0.1:9"
    assert probe["release_created"] is False
    assert probe["asset_uploaded"] is False
    assert probe["marked_token_in_output"] is False
    assert "GitHub acceptance" in probe["does_not_show"]
    assert "refused loopback connection" in probe["does_not_show"]


def test_owner_authorization_path_is_all_null_and_not_a_decision():
    path = REPORT["owner_authorization_path"]
    assert path["decision_record_written"] is False
    assert path["nulls_mean_not_decided"] is True
    assert all(v is None for v in path["template_not_a_decision"].values())
    assert "the owner chooses the GitHub release tag" in path["required_before_any_execution"]

    bad = copy.deepcopy(REPORT)
    bad["owner_authorization_path"]["template_not_a_decision"]["publish_huggingface_dataset"] = True
    assert any("all-null/not-decided" in e for e in pep.validate_report(bad))


def test_operator_commands_are_templates_or_committed_plan_and_do_not_embed_secrets():
    contract = REPORT["credential_contract"]
    ghargv = contract["github_release"]["operator_command_argv_template"]
    assert ghargv[0:3] == ["gh", "release", "create"]
    assert pep.OWNER_TAG_PLACEHOLDER in ghargv
    assert "--repo" in ghargv and pep.GH_REPO in ghargv
    assert "--target" in ghargv
    assert not any("--token" in x for x in ghargv)
    materialize = contract["github_release"]["materialize_commands"]
    assert materialize[0] == (
        "uv run python scripts/build_release.py build --ref "
        + GH_RELEASE["source"]["commit"]
        + " --out dist/release"
    )
    assert materialize[1].endswith("--index release/v22-exploratory")
    assert "not the repository root" in contract["github_release"]["working_directory"]
    hfsteps = contract["huggingface_dataset"]["planned_steps"]
    assert [s["command"] for s in hfsteps] == [s["command"] for s in HF_PLAN["steps"]]
    assert all("arxiv" not in s["command"].lower() for s in hfsteps)
    assert all("--token" not in s["command"] for s in hfsteps)
    assert pep.scan_secrets(REPORT) == []
    assert pep.scan_secrets(DOC) == []


def test_validate_refuses_upload_claims_scope_expansion_and_credential_material():
    bad = copy.deepcopy(REPORT)
    bad["publication_state"]["upload_performed"] = True
    assert any("upload_performed" in e for e in pep.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["scope"]["targets"].append({"kind": "arxiv_submission"})
    assert any("targets are not GitHub/HF only" in e for e in pep.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["credential_contract"]["github_release"]["leaked"] = "ghp_" + "a" * 36
    assert any("credential-shaped material" in e for e in pep.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["offline_and_dry_run_evidence"]["github"]["cli_probe"]["external_network"] = True
    assert any("external_network" in e for e in pep.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["inputs_sha256"]["results/release/hf_offline_proof.json"] = "0" * 64
    assert any("semantic or unknown input was byte-pinned" in e for e in pep.validate_report(bad))


def test_validate_refuses_checksum_or_provenance_substitution():
    bad = copy.deepcopy(REPORT)
    bad["checksum_binding"]["github_release"]["assets"][0]["sha256"] = "0" * 64
    assert any("GitHub asset aggregate digest" in e for e in pep.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["source_provenance"]["generation_head_descends_from_source_commit"] = False
    assert any("does not descend" in e for e in pep.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["source_provenance"]["finding_10_clarification"] = "exact final head upload plan"
    bad["source_provenance"][
        "source_commit_is_the_release_input_not_necessarily_the_package_commit"
    ] = False
    assert any("ancestor-source-commit qualification" in e for e in pep.validate_report(bad))


def test_makefile_targets_do_not_publish_and_rendering_keeps_limits_visible():
    text = (ROOT / "Makefile").read_text()
    build = re.search(r"^publication-evidence-package:.*?(?=^publication-evidence-package-check:)", text, re.MULTILINE | re.DOTALL)
    check = re.search(r"^publication-evidence-package-check:.*?(?=^\S)", text, re.MULTILINE | re.DOTALL)
    assert build and "publication_evidence_package.py build" in build.group(0)
    assert check and "publication_evidence_package.py check" in check.group(0)
    assert "hf upload" not in build.group(0) + check.group(0)
    assert "gh release create" not in build.group(0) + check.group(0)
    normalized = " ".join(DOC.split())
    for phrase in (
        "decides and publishes nothing",
        "not an arXiv package",
        "residual",
        "does not close the release ordering",
    ):
        assert phrase in normalized


def test_static_check_does_not_read_moving_inputs(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("static validation read moving evidence")

    for name in ("read_bytes", "read_json", "github_release", "git_ancestor"):
        monkeypatch.setattr(pep, name, boom)
    assert pep.validate_report(REPORT) == []
