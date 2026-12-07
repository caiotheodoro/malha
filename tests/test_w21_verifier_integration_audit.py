"""D292 (post hoc): the hostile audit of the wave-21 integration/verifier outcome."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
key = "_test_w21_verifier_integration_audit"
if key not in sys.modules:
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts/w21_verifier_integration_audit.py")
    sys.modules[key] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules[key])
au = sys.modules[key]
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_wholly_compared_and_is_its_rendering():
    bad, now = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)
    rec = json.loads((ROOT / au.RECORD).read_text())
    rec["findings"][0]["state"] = "closed everywhere"
    assert rec != now


def test_the_two_generated_fixedpoint_misses_are_reproduced_at_the_exact_audited_head():
    f = REC["generated_fixedpoint_misses_at_audited_head"]
    assert f["exactly_the_two_verified_families"] is True
    assert f["stale_generated_outputs_at_audited_head"] == [
        "results/audit/w19_ready_verifier/AUDIT.json",
        "results/ci/SKIP_RECONCILIATION.json",
        "results/ci/SKIP_RECONCILIATION.md",
    ]
    assert f["skip_reconciliation"]["logical_problems_in_rebuild"] == 0
    assert f["w19_ready_verifier_audit"]["changed_top_level_sections"] == ["scientific_and_frozen_boundary"]
    assert f["w19_ready_verifier_audit"]["last_decision_committed"] == "D281"
    assert f["w19_ready_verifier_audit"]["last_decision_rebuilt"] == "D291"


def test_the_smallest_corrections_are_generated_repairs_not_validation():
    c = REC["corrections_in_this_lane"]
    assert c["skip_reconciliation_current"] is True
    assert c["skip_reconciliation_logical_problems"] == 0
    assert c["w19_audit_record_current"] is True
    assert c["w19_audit_doc_is_rendering"] is True
    assert c["wave21_red_pin_present"] is True
    assert c["wave21_red_evidence_stored"] is True
    assert c["smallest_corrections_implemented"] is True
    assert "does not mean the audited head became green" in c["reading"]


def test_release_open_red_run_and_cancelled_attempt_semantics_are_not_blurred():
    rel = REC["release_open_semantics"]
    assert rel["command_exit_code"] == 1
    assert rel["verdict"] == "open" and rel["first_open_layer"] == "ci"
    assert rel["verdict_is_open_not_stale"] is True
    assert rel["pre_ci_layers_hold"] is True
    assert "upload failed" in rel["open_does_not_mean"]
    red = REC["red_and_cancelled_run_accounting"]
    w21 = red["w21_final_run"]
    assert (w21["run_id"], w21["status"], w21["conclusion"], w21["run_attempt"]) == (
        47710382492, "completed", "failure", 1)
    assert w21["tests_verdict"] == "red"
    assert tuple(w21["failing_tests"]) == au.EXPECTED_FAILURES
    assert red["w21_is_not_validation"] is True
    assert red["w13_cancelled_attempt_is_not_counted"] is True
    assert red["red_w17_w18_attempts_are_not_counted"] is True
    assert red["cancelled_attempts_counted_as_validation_anywhere"] == []


def test_lane_acceptance_scientific_and_owner_boundaries_remain_visible():
    lane = REC["lane_acceptance"]
    assert lane["accepted_lane_count"] == 9
    assert lane["merge_lane_order_is_d291_acceptance_order"] is True
    assert lane["every_worker_head_is_ancestor"] is True
    assert lane["rejected_lane_disclosed_in_d291"] is True
    assert lane["d291_says_not_independent_scientific_results"] is True
    sci = REC["scientific_framing"]
    assert sci["frozen_or_sealed_paths_changed_in_wave21_range"] == []
    assert sci["decision_log_deleted_lines_in_range"] == 0
    assert sci["h5_false_positive_artifact_has_no_verdict"] is True
    owner = REC["owner_boundaries"]
    assert owner["owner_boundary_holds"] is True
    assert owner["owner_decision_files_present"] == []
    assert owner["hf_uploaded"] is False and owner["github_release_created"] is False
    omit = REC["verifier_omissions_and_correction"]
    assert omit["red_failure_is_now_portable_in_repository"] is True
    assert omit["exact_audited_head_green_validation_present"] is False
    states = {x["id"]: x["closed_here"] for x in REC["findings"]}
    assert states["generated_fixedpoint_misses_at_exact_head"] is True
    assert states["adversarial_w21_audit_missing"] is True
    for key in ("wave21_final_head_validation_absent", "release_ordering_ci_layer_open",
                "owner_decisions_open", "no_independent_broad_green_receipt"):
        assert states[key] is False


def test_the_semantic_gate_refuses_the_overreadings_it_exists_for():
    rec = copy.deepcopy(REC)
    rec["release_open_semantics"]["verdict"] = "closed"
    rec["release_open_semantics"]["verdict_is_open_not_stale"] = False
    assert any("release semantics" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    rec["red_and_cancelled_run_accounting"]["cancelled_attempts_counted_as_validation_anywhere"] = [1]
    assert any("cancelled attempt" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    rec["owner_boundaries"]["owner_boundary_holds"] = False
    assert any("owner boundary" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    rec["verifier_omissions_and_correction"]["exact_audited_head_green_validation_present"] = True
    assert any("green exact-head validation" in p for p in au.semantic_problems(rec))
