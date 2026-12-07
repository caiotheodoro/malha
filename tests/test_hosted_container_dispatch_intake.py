"""Hosted/manual container dispatch intake evidence (D304).

Offline tests: no docker, no GitHub API, no dispatch, no Tesseract and no world
regeneration.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


H = _load("hosted_container_dispatch_intake_t", ROOT / "scripts" / "hosted_container_dispatch_intake.py")


def _report():
    return json.loads(H.OUT_JSON.read_text())


def test_the_committed_intake_artifacts_are_the_deterministic_rendering():
    assert H.check_files() == []
    observation = H.load_observation()
    report = _report()
    assert report == H.build_report(observation)
    assert H.OUT_MD.read_text() == H.render_md(report)
    assert report["schema"] == H.SCHEMA_REPORT
    assert report["decision"] == "D304"
    assert report["observation"]["sha256"] == H.observation_sha256()


def test_registration_readiness_and_execution_are_separate():
    report = _report()
    gi = report["github_intake"]
    assert gi["manual_container_workflow_registered_observed"] is False
    assert gi["manual_workflow_lookup"]["http_status"] == 404
    assert gi["validation_workflow_lookup"]["http_status"] == 200
    assert gi["validation_workflow_lookup"]["path"] == ".github/workflows/repro.yml"
    assert gi["manual_dispatch_intake_status"] == "blocked_registration_absent_observed"
    assert [w["path"] for w in gi["registered_workflows"]] == [".github/workflows/repro.yml"]

    decision = report["intake_decision"]
    assert decision["readiness_state"] == "static_wiring_present_but_manual_registration_absent_observed"
    assert decision["execution_state"] == "not_executed_no_hosted_container_replication_evidence"
    assert decision["existing_lawful_hosted_container_machinery_without_external_branch_action"] == "none_observed"
    assert "no repro-pool-container workflow registration" in decision["blocking_facts"][0]

    boundary = report["evidence_boundary"]
    for key, value in boundary.items():
        assert value is False, key


def test_default_branch_and_exact_target_facts_are_pinned_not_overclaimed():
    report = _report()
    default = report["default_branch_bytes"]
    assert default["branch"] == "main"
    assert default["object_present_in_clone"] is True
    assert default["workflow_files"] == []
    assert default["manual_container_workflow_present"] is False

    rows = {r["label"]: r for r in report["target_tree_facts"]}
    assert rows["wave-17 integrated head"]["harness"]["harness_version"] == 2
    assert rows["wave-17 integrated head"]["manual_container_workflow"]["present"] is False
    for label in ("wave-18 integrated head", "wave-21 integrated head", "wave-22 integrated head"):
        assert rows[label]["harness"]["harness_version"] == 3
        wf = rows[label]["manual_container_workflow"]
        assert wf["present"] is True
        assert wf["static_facts"]["manual_dispatch_only"] is True
        assert wf["static_facts"]["push_triggered"] is False
    assert all(r["matches_expected_exact_commit"] for r in report["remote_refs"])


def test_registered_repro_workflow_is_validation_not_container_replication():
    report = _report()
    reading = report["existing_hosted_machinery_reading"]
    assert reading["repro_workflow_registered_observed"] is True
    assert reading["repro_workflow_push_triggered_in_wave22_tree"] is True
    assert reading["repro_workflow_invokes_container_harness"] is False
    assert reading["manual_container_workflow_statically_wired_in_wave22_tree"] is True
    assert reading["existing_lawful_hosted_container_replication_machinery_observed"] is False


def test_semantic_guards_reject_execution_or_machinery_overclaiming():
    report = _report()
    executed = copy.deepcopy(report)
    executed["evidence_boundary"]["is_hosted_container_execution"] = True
    assert H.semantic_problems(executed)

    machinery = copy.deepcopy(report)
    machinery["existing_hosted_machinery_reading"]["repro_workflow_invokes_container_harness"] = True
    assert H.semantic_problems(machinery)

    lawful = copy.deepcopy(report)
    lawful["intake_decision"]["existing_lawful_hosted_container_machinery_without_external_branch_action"] = "available"
    assert H.semantic_problems(lawful)

    default = copy.deepcopy(report)
    default["default_branch_bytes"]["manual_container_workflow_present"] = True
    assert H.semantic_problems(default)


def test_observation_guards_reject_dispatch_or_remote_write():
    observation = H.load_observation()
    dispatched = copy.deepcopy(observation)
    dispatched["observer"]["dispatched_workflow"] = True
    assert H.observation_problems(dispatched)

    wrote = copy.deepcopy(observation)
    wrote["observer"]["wrote_remote"] = True
    assert H.observation_problems(wrote)

    wrong_endpoint = copy.deepcopy(observation)
    wrong_endpoint["manual_workflow_lookup"]["endpoint"] = "repos/example/other/actions/workflows/x"
    assert H.observation_problems(wrong_endpoint)

    missing_positive = copy.deepcopy(observation)
    missing_positive["validation_workflow_lookup"]["http_status"] = 404
    assert H.observation_problems(missing_positive)


def test_a_stale_markdown_or_json_is_rejected(tmp_path, monkeypatch):
    report = _report()
    stale = copy.deepcopy(report)
    stale["intake_decision"]["execution_state"] = "executed"
    bad_json = tmp_path / "bad.json"
    bad_md = tmp_path / "bad.md"
    bad_json.write_text(json.dumps(stale, indent=1) + "\n")
    bad_md.write_text(H.render_md(stale))
    monkeypatch.setattr(H, "OUT_JSON", bad_json)
    monkeypatch.setattr(H, "OUT_MD", bad_md)
    assert H.check_files()

    good_json = tmp_path / "good.json"
    good_md = tmp_path / "good.md"
    good_json.write_text(H.render_json(report))
    good_md.write_text(H.render_md(report) + "extra\n")
    monkeypatch.setattr(H, "OUT_JSON", good_json)
    monkeypatch.setattr(H, "OUT_MD", good_md)
    assert any("HOSTED_CONTAINER_DISPATCH_INTAKE.md" in x for x in H.check_files())
