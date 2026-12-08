"""D325 (post hoc): the hostile audit of the wave-23 integration/verifier outcome."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
key = "_test_w23_verifier_integration_audit"
if key not in sys.modules:
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts/w23_verifier_integration_audit.py")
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


def test_topology_frozen_boundary_and_lane_acceptance_are_the_verified_shape():
    scope = REC["audited_scope"]
    assert scope["audited_head"] == au.AUDITED_HEAD
    assert scope["wave22_head"] == au.WAVE22_HEAD
    assert scope["merge_base_is_exactly_wave22_head"] is True
    assert (scope["range_commits"], scope["range_merge_commits"]) == (28, 10)
    assert (scope["range_files_changed_by_numstat"], scope["range_insertions"], scope["range_deletions"]) == (139, 15442, 807)
    assert scope["frozen_or_sealed_paths_changed_in_wave23_range"] == []
    assert scope["readme_changed_in_wave23_range"] == []
    assert scope["decision_log_append_only_in_range"] is True
    assert scope["ai_attribution_trailer_lines"] == []
    assert scope["range_author_committer_identity_count"] == 1
    assert len(scope["range_author_committer_identity_sha256_12"]) == 1
    assert "@" not in json.dumps(scope)
    assert scope["accepted_lane_count"] == 10
    assert scope["merge_lane_order_is_reported_acceptance_order"] is True
    assert scope["every_worker_head_is_ancestor"] is True


def test_the_two_blocking_defects_are_reproduced_at_the_exact_audited_head():
    fixed = REC["generated_defects_at_audited_head"]
    assert fixed["exactly_the_two_verified_blocking_defects"] is True
    tr = fixed["transport_scope"]
    assert tr["committed_scope_is_rendering_of_all_pins"] is False
    assert tr["scope_table_missing_pins"] == [au.MISSING_TRANSPORT_PIN]
    assert tr["invalid_pinned_observations"] == []
    debt = fixed["lane_closedwave_debt"]
    assert debt["revenue_lane_placement_at_audited_head"] == "suite"
    assert debt["slot_lane_placement_at_audited_head"] == "worker_only"
    assert debt["test_still_requires_every_target_worker_only"] is True
    assert debt["historical_record_says_both_remain_worker_only"] is True
    assert debt["contradiction_reproduced"] is True


def test_exact_red_classification_is_terminal_failure_not_environmental_or_green():
    red = REC["exact_red_classification"]
    assert (red["run_id"], red["status"], red["conclusion"], red["run_attempt"]) == (
        au.RED_RUN_ID, "completed", "failure", 1)
    assert red["tests_verdict"] == "red" and red["exact_head_is_red_not_green"] is True
    assert red["failing_tests_are_the_verified_two"] is True
    assert tuple(red["failing_tests"]) == au.EXPECTED_FAILURES
    assert red["jobs_not_succeeded"] == ["fresh-clone-tex", "fresh-clone"]
    tiers = {t["tier"]: t for t in red["tiers"]}
    assert (tiers["full"]["collected"], tiers["full"]["passed"], tiers["full"]["failed"], tiers["full"]["skipped"]) == (3140, 3138, 2, 0)
    assert (tiers["extended"]["collected"], tiers["extended"]["passed"], tiers["extended"]["failed"], tiers["extended"]["skipped"]) == (3140, 3136, 2, 2)
    assert red["all_non_test_steps_passed_in_both_receipts"] is True
    assert all(red["privacy_provenance_frozen_steps"][tier][name] == "passed"
               for tier in ("full", "extended")
               for name in ("privacy_gate", "provenance_gate", "frozen_gate"))


def test_the_smallest_corrections_are_current_and_do_not_validate_the_audited_head():
    corr = REC["corrections_in_this_lane"]
    assert corr["transport_scope_current"] is True
    assert corr["transport_pin_count"] == 3
    assert corr["closedwave_debt_outputs_current"] is True
    assert corr["closedwave_test_distinguishes_suite_from_worker_debt"] is True
    assert corr["closedwave_record_no_longer_freezes_live_placement"] is True
    assert corr["measurement_depth_decision_present"] is True
    assert corr["frozen_base_advanced_to_audited_wave23_head"] is True
    assert corr["frozen_or_sealed_content_unchanged_by_this_lane"] is True
    assert corr["wave23_red_pin_present"] is True
    assert corr["wave23_red_evidence_stored"] is True
    assert corr["d325_names_audited_head_and_red"] is True
    assert corr["d325_explicitly_corrects_checkpoint_overlap_framing"] is True
    assert corr["smallest_corrections_implemented"] is True
    assert "does not make the audited head green" in corr["reading"]


def test_container_reproduction_owner_and_reporting_boundaries_remain_visible():
    repro = REC["container_reproduction_boundaries"]
    assert repro["wave22_local_reference_is_wave22_head"] is True
    assert repro["container_boundary_holds"] is True
    assert repro["wave22_local_boundary"]["is_hosted_execution"] is False
    assert repro["wave22_local_boundary"]["extends_to_later_commits"] is False
    assert repro["hosted_intake_boundary"]["is_hosted_container_execution"] is False
    assert repro["thirdparty_proof_boundary"]["third_party_execution"] is False
    owner = REC["owner_boundaries"]
    assert owner["owner_boundary_holds"] is True
    assert owner["owner_decision_files_present"] == []
    assert owner["owner_decision_made"] is False and owner["upload_performed"] is False
    omit = REC["reporting_omissions"]
    assert omit["integration_report_wave22_mapping_omits_finding_11"] is True
    assert omit["integration_report_exact_focused_pytest_command_lines_absent"] is True
    assert omit["external_verifier_and_integration_reports_are_not_repository_evidence"] is True
    finding_rows = {x["id"]: x for x in REC["findings"]}
    assert finding_rows["container_reproduction_debt_substantial"]["state"].startswith("at the audited wave-23 head")
    states = {x["id"]: x["closed_here"] for x in REC["findings"]}
    assert states["d307_transport_scope_stale"] is True
    assert states["d313_closedwave_classification_contradiction"] is True
    assert states["measurement_depth_decision_traceability_missing"] is True
    for key in ("wave23_exact_head_validation_red", "container_reproduction_debt_substantial",
                "owner_decisions_and_adjudication_open", "no_exact_green_validation_of_audited_or_repaired_head"):
        assert states[key] is False


def test_the_semantic_gate_refuses_the_overreadings_it_exists_for():
    rec = copy.deepcopy(REC)
    rec["exact_red_classification"]["exact_head_is_red_not_green"] = False
    assert any("red evidence" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    rec["corrections_in_this_lane"]["smallest_corrections_implemented"] = False
    assert any("smallest corrections" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    rec["container_reproduction_boundaries"]["container_boundary_holds"] = False
    assert any("reproduction evidence is overclaimed" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    rec["owner_boundaries"]["owner_boundary_holds"] = False
    assert any("owner boundary" in p for p in au.semantic_problems(rec))

    rec = copy.deepcopy(REC)
    for row in rec["findings"]:
        if row["id"] == "wave23_exact_head_validation_red":
            row["closed_here"] = True
    assert any("open finding wave23_exact_head_validation_red" in p for p in au.semantic_problems(rec))
