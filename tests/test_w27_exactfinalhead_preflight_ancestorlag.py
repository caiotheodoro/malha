"""D362: wave-27 exact-final-head/release and arXiv-preflight residual binding."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    key = "w27_exactfinalhead_preflight_ancestorlag"
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{key}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


def test_committed_residual_binding_is_current_and_rendered():
    mod = _load()
    report = json.loads((ROOT / mod.REPORT_REL).read_text())
    assert mod.validate_report(report) == []
    assert report == mod.build()
    assert (ROOT / mod.DOC_REL).read_text() == mod.render(report)


def test_wave27_alignment_is_negative_and_not_publication_evidence():
    mod = _load()
    report = json.loads((ROOT / mod.REPORT_REL).read_text())
    alignment = report["wave27_exact_finalhead_release_alignment"]
    assert alignment["exact_final_head"] == mod.W27_HEAD
    assert alignment["artifact_source_commit"] == mod.EXPECTED_SOURCE
    assert alignment["source_is_ancestor"] is True
    assert alignment["alignment_state"] == "not_aligned_as_measured_here"
    assert alignment["d107_source_digest_equal"] is False
    assert alignment["source_movement_count"] > 0
    assert alignment["exact_final_head_publication_evidence"] is False
    assert alignment["claim_statuses"]["release_artifacts_are_exact_final_head_publication_evidence"] == "contradicted"


def test_terminal_green_and_preflight_residual_states_are_visible_not_hidden():
    mod = _load()
    report = json.loads((ROOT / mod.REPORT_REL).read_text())
    green = report["wave27_terminal_green_validation"]
    assert green["verdict"] == "green"
    assert green["tests_verdict"] == "green"
    assert len(green["failing_tests"]) == 0
    tiers = {row["tier"]: row for row in green["tiers"]}
    assert tiers["extended"]["receipt_stored"] is True
    assert tiers["full"]["receipt_stored"] is True
    assert all(row["tests_green"] is True for row in tiers.values())

    preflight = report["arxiv_preflight_residual"]
    assert preflight["fail_count"] == 0
    assert preflight["link_annotation_measurement"]["status"] == "pass"
    assert preflight["link_annotation_measurement"]["classification"] == "machine_measurement_repaired"
    assert preflight["unused_macro_observation"]["classification"] == "intentional_generated_bytes"
    assert preflight["release_index_observation"]["classification"] == "intentional_evidence_boundary"
    hyphen = preflight["hyphen_minus_observation"]
    assert hyphen["classification"] == "real_cosmetic_defect_unrepaired"
    assert hyphen["status"] == "note"
    assert hyphen["detail_summary"]["hyphen"] > 0


def test_validation_refuses_publication_green_or_typography_repair_overclaims():
    mod = _load()
    report = json.loads((ROOT / mod.REPORT_REL).read_text())

    bad = copy.deepcopy(report)
    bad["claim_boundary"]["release_hf_artifacts_are_exact_wave27_finalhead_publication_evidence"] = True
    assert any("publication_evidence" in row for row in mod.validate_report(bad))

    bad = copy.deepcopy(report)
    bad["claim_boundary"]["wave27_exact_head_has_terminal_green_validation_evidence"] = False
    assert any("green_validation" in row for row in mod.validate_report(bad))

    bad = copy.deepcopy(report)
    bad["arxiv_preflight_residual"]["hyphen_minus_observation"]["classification"] = "machine_measurement_repaired"
    assert any("hyphen/minus" in row for row in mod.validate_report(bad))

    bad = copy.deepcopy(report)
    bad["wave27_terminal_green_validation"]["verdict"] = "red"
    assert any("not reported green" in row for row in mod.validate_report(bad))


def test_owner_upload_network_and_later_commit_boundaries_are_false():
    mod = _load()
    report = json.loads((ROOT / mod.REPORT_REL).read_text())
    boundary = report["claim_boundary"]
    assert boundary["owner_action_authorized"] is False
    assert boundary["upload_tag_publication_or_arxiv_action_occurred"] is False
    assert boundary["release_order_or_any_wave_closed"] is False
    assert boundary["evidence_validates_this_later_worker_commit"] is False
    network = report["network_and_credential_boundary"]
    assert network["network_contacted_by_this_generator"] is False
    assert network["credential_read_by_this_generator"] is False
    assert network["credential_embedded"] is False
    assert network["remote_written"] is False
    assert mod.scan_secrets(report) == []
