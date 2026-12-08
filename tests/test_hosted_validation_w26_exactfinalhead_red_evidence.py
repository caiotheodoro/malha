"""D351: terminal red hosted validation evidence of the wave-26 exact final head."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    key = "hosted_validation_w26_exactfinalhead_red_evidence"
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{key}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


def test_committed_red_binding_is_deterministic_current_and_checked():
    mod = _load()
    assert mod.artifact_problems() == []
    assert json.loads(mod.BINDING.read_bytes()) == mod.build_binding()
    assert mod.README.read_text() == mod.render_md(mod.build_binding())


def test_red_binding_is_exact_head_terminal_failure_evidence_with_full_receipt():
    mod = _load()
    binding = json.loads(mod.BINDING.read_bytes())
    assert binding["run"] == {
        "id": 48109241008,
        "commit": "537ea1fefc3de9433682fb43659dba851e30799f",
        "branch": "hillclimb/w26-integrated-malha",
        "workflow_file": mod.CI.WORKFLOW_FILE,
        "conclusion": "failure",
    }
    assert binding["verdict"] == "red"
    assert binding["tests_verdict"] == "red"
    assert len(binding["failing_tests"]) == 8
    assert binding["steps_not_passed"] == ["test"]
    assert binding["jobs_not_succeeded"] == ["fresh-clone", "fresh-clone-tex"]
    tiers = {row["tier"]: row for row in binding["tiers"]}
    assert tiers["extended"]["receipt_stored"] is False
    assert tiers["full"]["receipt_stored"] is True
    assert tiers["full"]["tests_green"] is False
    assert tiers["full"]["tests"]["passed"] == 3282
    assert len(tiers["full"]["tests"]["failed"]) == 8


def test_red_binding_does_not_become_green_publication_closure_or_owner_evidence():
    mod = _load()
    binding = json.loads(mod.BINDING.read_bytes())
    assert binding["counts_as"] == {
        "completed_hosted_validation_run_evidence_at_exact_final_head": True,
        "green_validation_evidence": False,
        "red_validation_evidence": True,
        "container_reproduction_evidence": False,
        "exact_final_head_publication_evidence_for_release_artifacts": False,
        "evidence_for_any_other_commit": False,
        "independent_or_third_party_execution": False,
        "release_order_closure": False,
        "upload_tag_publication_or_owner_decision": False,
    }
    assert all(value is True for value in binding["evidence_boundary"].values())


def test_semantic_validation_refuses_overclaims_and_missing_red_detail():
    mod = _load()
    binding = json.loads(mod.BINDING.read_bytes())

    bad = copy.deepcopy(binding)
    bad["counts_as"]["green_validation_evidence"] = True
    assert any("green_validation_evidence" in row for row in mod.semantic_problems(bad))

    bad = copy.deepcopy(binding)
    bad["counts_as"]["exact_final_head_publication_evidence_for_release_artifacts"] = True
    assert any("exact_final_head_publication" in row for row in mod.semantic_problems(bad))

    bad = copy.deepcopy(binding)
    bad["verdict"] = "green"
    assert any("not red" in row for row in mod.semantic_problems(bad))
