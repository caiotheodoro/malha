"""Lane `workerrepro10failures-ledger-reportcascade` controls.

The tests pin the harvested worker-run conclusions, exact cancellation refinement,
stored receipt bytes, integration-report omission, successor-document lint and
byte-exact generated outputs. They run no episode, world, model, provider, network
or validation tier.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("w27_worker_repro_failure_cascade")


@pytest.fixture(scope="module")
def ledger() -> dict:
    return json.loads(M.LEDGER.read_text())


@pytest.fixture(scope="module")
def control() -> dict:
    return json.loads(M.CONTROL.read_text())


@pytest.fixture(scope="module")
def observation() -> dict:
    return json.loads(M.OBSERVATION.read_text())


def test_harvest_has_exactly_ten_worker_runs_and_none_is_green(ledger):
    assert ledger["schema"] == M.LEDGER_SCHEMA
    assert ledger["decision"] == "D365"
    summary = ledger["summary"]
    assert summary["worker_branch_count"] == 10
    assert summary["worker_run_count"] == 10
    assert summary["conclusion_counts"] == {"cancelled": 1, "failure": 9}
    assert summary["completed_failure_count"] == 9
    assert summary["completed_cancelled_count"] == 1
    assert summary["success_count"] == 0
    assert summary["non_success_count"] == 10
    assert summary["exact_tip_failure_count"] == 9
    assert summary["branch_tips_without_exact_tip_repro_run_in_harvest"] == 1
    assert summary["validation_receipt_files_stored"] == 17
    assert summary["validation_artifact_count"] == 18
    assert summary["validation_artifacts_without_receipt_file"] == 1
    assert summary["worker_branch_green_repro_evidence_present"] is False
    assert len(ledger["branches"]) == 10
    assert {row["run"]["id"] for row in ledger["branches"]} == set(M.EXPECTED_RUN_IDS.values())
    counts = ledger["counts_as"]
    assert counts["negative_or_incomplete_worker_branch_hosted_evidence"] is True
    for key in (
        "green_worker_branch_validation_evidence",
        "integrated_head_validation_evidence",
        "wave27_closure_evidence",
        "release_or_receipt_slot_evidence",
        "container_or_third_party_reproduction_evidence",
        "owner_or_adjudication_evidence",
        "publication_upload_or_release_evidence",
    ):
        assert counts[key] is False


def test_every_failure_row_is_exact_tip_and_validation_step_failure(ledger):
    rows = [r for r in ledger["branches"] if r["run"]["conclusion"] == "failure"]
    assert len(rows) == 9
    for row in rows:
        assert row["exact_tip_matches_run_head"] is True
        assert row["tip_relation"] == "exact_tip_validated_by_this_run"
        assert row["negative_evidence_classification"].startswith("completed_failure")
        assert row["receipt_count"] >= 1
        assert any(job["validation_step_conclusion"] == "failure" for job in row["jobs"])
    adversarial = next(r for r in rows if r["run"]["id"] == 48141298585)
    assert adversarial["negative_evidence_classification"] == (
        "completed_failure_validation_failed_with_cancelled_sibling_job"
    )
    assert sorted(job["conclusion"] for job in adversarial["jobs"]) == ["cancelled", "failure"]
    assert adversarial["receipt_count"] == 1
    assert len(adversarial["artifact_receipt_errors"]) == 1
    error = adversarial["artifact_receipt_errors"][0]
    assert error["artifact_id"] == 16212400003
    assert "no readable validation_receipt.json" in error["error"]
    assert error["artifact_digest_matches_zip_bytes"] is True


def test_container_cancellation_and_skip_ci_tip_boundary_are_not_flattened(ledger):
    row = next(r for r in ledger["branches"] if r["branch"] == M.CONTAINER_BRANCH)
    assert row["run"]["id"] == 48129881256
    assert row["run"]["status"] == "completed"
    assert row["run"]["conclusion"] == "cancelled"
    assert row["run"]["head_sha"] == "0e8954cff860c945553531e83cd49e90b5231f66"
    assert row["tip_sha_observed"] == "38d13287beaa315c4c1cc4321aecaf0a53dac4c5"
    assert row["exact_tip_matches_run_head"] is False
    assert row["tip_commit_skip_ci_marker"] is True
    assert "[skip ci]" in row["tip_commit_subject"]
    assert row["tip_relation"] == "tip_commit_has_skip_ci_and_has_no_exact_tip_repro_run_in_harvest"
    assert row["negative_evidence_classification"] == "completed_cancelled_before_validation_with_no_receipt"
    assert row["receipt_count"] == 0
    assert all(job["conclusion"] == "cancelled" for job in row["jobs"])
    assert all(job["validation_step_conclusion"] == "skipped" for job in row["jobs"])


def test_stored_receipts_match_the_observation_hashes_and_have_no_secret_shape(ledger):
    paths = []
    for row in ledger["branches"]:
        for receipt in row["receipts"]:
            path = REPO / receipt["path"]
            paths.append(receipt["path"])
            assert path.is_file()
            data = path.read_bytes()
            assert M.sha256(data) == receipt["sha256"]
            assert len(data) == receipt["bytes"]
            assert receipt["artifact_digest_matches_zip_bytes"] is True
            assert receipt["commit"] == row["run"]["head_sha"]
            assert receipt["tier"] in {"extended", "full"}
            assert not M.SECRET_RE.search(data)
    assert len(paths) == 17
    assert len(set(paths)) == 17
    assert M.receipt_file_problems() == []


def test_verifier_finding_and_integration_omission_are_machine_visible(control):
    verifier = control["verifier_reading"]
    assert "All ten `hillclimb/w27/*` worker-branch `repro` runs concluded failure" in (
        verifier["nonblocking_finding_4_exact_text"]
    )
    assert verifier["finding_4_reports_all_ten_as_failure"] is True
    assert verifier["finding_4_reports_finisher_omission"] is True
    assert verifier["harvest_exact_conclusion_counts"] == {"cancelled": 1, "failure": 9}
    assert "nine failure and one cancelled" in verifier["exact_count_refinement"]
    integration = control["integration_report_reading"]
    assert integration["worker_run_ids_present"] == []
    assert integration["worker_branch_names_present"] == []
    assert integration["omits_worker_run_ids"] is True
    assert integration["edited_in_place"] is False


def test_generated_document_and_synthetic_successor_pass_the_lint(control):
    positive = M.validate_successor_document(M.DOC.read_text())
    assert positive["problems"] == []
    assert positive["holds"] is True
    assert control["generated_addendum_positive_control"]["holds"] is True
    assert M.validate_successor_document(M.synthetic_successor_document())["holds"] is True


def test_missing_citation_counts_cancellation_greenwashing_and_overclaims_fail():
    minimal = M.synthetic_successor_document()
    missing_citation = minimal.replace(M.LEDGER_REPO_PATH, "results/repro/w27_worker_repro_failures/ABSENT.json")
    assert "worker_repro_failure_ledger_not_cited" in M.validate_successor_document(missing_citation)["problems"]

    missing_counts = minimal.replace(
        "nine failure conclusions and one cancelled conclusion", "worker run conclusions"
    )
    assert "exact_failure_and_cancellation_counts_missing" in M.validate_successor_document(missing_counts)["problems"]

    missing_cancel = minimal.replace(f"`{M.CANCELLED_RUN_ID}`", "`0`")
    assert "cancelled_run_id_missing" in M.validate_successor_document(missing_cancel)["problems"]

    all_ten = minimal.replace(
        "nine failure conclusions and one cancelled conclusion", "all ten concluded failure"
    )
    result = M.validate_successor_document(all_ten)
    assert "all_ten_failure_exact_conclusion_error" in result["problems"]

    invalidate = minimal + "\nThe worker repro failures invalidate the integrated head green validation.\n"
    result = M.validate_successor_document(invalidate)
    assert "worker_failures_invalidate_integrated_green_overclaim" in result["problems"]

    green = minimal + "\nAll worker repro runs passed green.\n"
    assert "worker_green_overclaim" in M.validate_successor_document(green)["problems"]

    closure = minimal + "\nThis closes wave 27.\n"
    assert "wave27_closure_overclaim" in M.validate_successor_document(closure)["problems"]


def test_control_guards_and_negative_controls_are_real(control):
    rows = control["negative_controls"]["rows"]
    assert "worker_repro_failure_ledger_not_cited" in rows["missing_citation_is_refused"]["problems"]
    assert "exact_failure_and_cancellation_counts_missing" in rows["missing_exact_counts_is_refused"]["problems"]
    assert "cancelled_run_id_missing" in rows["missing_cancelled_run_id_is_refused"]["problems"]
    assert "all_ten_failure_exact_conclusion_error" in rows[
        "unqualified_all_ten_failure_claim_is_refused"]["problems"]
    assert "worker_failures_invalidate_integrated_green_overclaim" in rows[
        "integrated_green_invalidation_overclaim_is_refused"]["problems"]
    assert "worker_green_overclaim" in rows["worker_green_overclaim_is_refused"]["problems"]
    assert "wave27_closure_overclaim" in rows["wave27_closure_overclaim_is_refused"]["problems"]
    assert control["negative_controls"]["holds"] is True
    assert all(row["holds"] for row in control["guards"]["report"])


def test_committed_outputs_are_exactly_what_the_script_writes():
    ledger = M.build_ledger()
    doc = M.render_doc(ledger)
    control = M.build_control(ledger, doc)
    assert json.loads(M.LEDGER.read_text()) == ledger
    assert M.DOC.read_text() == doc
    assert json.loads(M.CONTROL.read_text()) == control
    assert M.README.read_text() == M.render_readme(ledger)
    assert M.semantic_problems() == []
    assert M.artifact_problems() == []


def test_normalized_sources_do_not_reintroduce_privacy_shapes():
    for path in (M.INTEGRATION_SOURCE, M.VERIFIER_SOURCE):
        text = path.read_text()
        assert "/home/" not in text
        assert "/Users/" not in text
        assert not M.SECRET_RE.search(text.encode())
