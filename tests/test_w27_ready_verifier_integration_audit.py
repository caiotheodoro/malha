"""Wave-27 ready verifier/integration hostile-audit artifact controls (D362).

These tests read and rebuild the committed audit artifact. They run no model,
provider, network, container, episode or broad validation tier.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load():
    key = "_malha_test_w27_ready_verifier_integration_audit"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "w27_ready_verifier_integration_audit.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(M.RECORD.read_text())


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    return json.loads(M.outputs()[M.RECORD])


def test_committed_audit_is_current_and_every_guard_holds(committed, rebuilt):
    assert rebuilt == committed
    assert M.DOC.read_text() == M.outputs()[M.DOC]
    assert all(row["holds"] for row in committed["guards"])
    assert committed["schema"] == M.SCHEMA and committed["decision"] == "D362"


def test_terminal_run_ledger_is_exact_and_narrow(committed):
    ledger = committed["hosted_run_ledger"]
    assert ledger["green"]["run_id"] == 48192175921
    assert ledger["green"]["audited_head"] == M.AUDITED_HEAD
    assert ledger["green"]["terminal_outcome"] == "success"
    assert ledger["green"]["full_tier"]["artifact_id"] == 16236296597
    assert ledger["green"]["full_tier"]["passed"] == 3367
    assert ledger["green"]["full_tier"]["receipt_sha256"] == "d5d877b212b7e10d6d73524c93cf93ffebb7b154c1dc0b314393052ebff4dd72"
    assert ledger["green"]["extended_tier"]["artifact_id"] == 16234337606
    assert ledger["green"]["extended_tier"]["passed"] == 3364
    assert ledger["green"]["extended_tier"]["skipped"] == 3
    assert ledger["green"]["extended_tier"]["receipt_sha256"] == "3565bbc0a825c9daf0871d26027d44112033280b1d891eb20aee06eeb5ec7834"
    assert [r["run_id"] for r in ledger["terminal_red"]] == [48163460750, 48176237659]
    assert all(r["terminal_outcome"] == "failure" for r in ledger["terminal_red"])
    assert ledger["red_artifact_identifiers_and_hash_prefixes"]["full"]["artifact_id"] == 16227088333
    assert ledger["red_artifact_identifiers_and_hash_prefixes"]["extended"]["artifact_id"] == 16229570028
    scope = committed["hosted_green_scope"]
    assert scope["verifier_verdict_ready_as_integration_checkpoint_only"] is True
    assert scope["verifier_relies_on_hosted_for_green_claim"] is True
    assert scope["no_single_pass_all_green_local_verifier_run"] is True
    assert all(scope["hosted_green_scope_boundaries"].values())


def test_environmental_brittle_test_corrections_are_exact(committed):
    env = committed["environmental_local_failure_rechallenge"]
    assert env["verifier_reports_two_completed_local_runs_each_with_one_environmental_failure"] is True
    assert env["file_mode_brittle_test_named"] is True
    assert env["partial_history_brittle_test_named"] is True
    assert env["file_mode_cause_is_checkout_shape_not_content"] is True
    assert env["partial_history_cause_is_missing_remote_branches"] is True
    corrections = env["smallest_corrections_in_this_lane"]
    assert corrections["scratch_modes_are_canonicalized_to_git_representable_modes"] is True
    assert corrections["w25_rebuild_skips_only_when_pinned_history_is_absent"] is True
    assert corrections["complete_clone_gate_not_weakened"] is True


def test_traceability_worker_repro_and_author_email_findings_are_visible(committed):
    trace = committed["focused_traceability_rechallenge"]
    validation = trace["wave27_integration_report_validation_against_wave26_verifier"]
    assert validation["expected_finding_numbers"] == list(range(1, 11))
    assert validation["mapped_finding_numbers"] == []
    assert validation["missing_finding_numbers"] == list(range(1, 11))
    assert validation["problems"] == ["numbered_nonblocking_findings_missing_from_mapping"]
    assert validation["focused_pytest_evidence_is_claimed"] is False
    assert trace["no_focused_pytest_claim_so_wave26_defect_not_repeated"] is True

    worker = committed["worker_repro_omission"]
    assert worker["verifier_reports_all_ten_worker_repro_runs_failed"] is True
    assert worker["verifier_observed_conclusions_only"] is True
    assert worker["integration_report_mentions_worker_repro_runs"] is False

    author = committed["author_email_inconsistency"]
    assert author["shape_counts"] == {"commits": 31, "service_noreply": 28, "not_service_noreply": 3}
    assert len(author["commits_with_non_noreply_author_email_shape"]) == 3
    assert "gmail" not in json.dumps(author)


def test_scope_privacy_sources_and_open_boundaries_hold(committed):
    scope = committed["scope"]
    assert scope["merge_base_is_exactly_wave26_head"] is True
    assert scope["range_commits"] == 31 and scope["range_merge_commits"] == 10
    assert scope["frozen_or_sealed_paths_changed_in_wave27_range"] == []
    assert scope["decision_log_append_only_in_range"] is True
    assert scope["git_diff_check_clean"] is True
    assert scope["privacy_scan_of_added_range_lines_clean"] is True
    for row in committed["sources"].values():
        assert row["email_shape_count"] == 0
        assert row["machine_home_path_count"] == 0

    bounds = committed["release_owner_container_hf_boundaries"]
    assert all(bounds.values())
    omissions = committed["verifier_omissions_and_dispositions"]
    assert omissions["verifier_numbered_nonblocking_findings_are_eight"] is True
    assert omissions["run_identifier_omission_corrected_in_tree"] is True
    assert omissions["traceability_failure_made_machine_visible"] is True
    assert omissions["environmental_brittle_tests_corrected_without_weakening"] is True
    assert omissions["worker_repro_omission_made_visible"] is True
    assert omissions["author_email_inconsistency_made_visible_without_copying_email"] is True
    assert omissions["owning_d362_entry_present"] is True
