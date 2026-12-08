"""Lane `terminalred-48109241008-harvest-reportcascade` controls.

The tests hold terminal red/incomplete exact-head evidence to its stored bytes, prove
that the original cutoff-pending report state remains historical and visible, exercise
positive and negative successor-document controls, and compare generated outputs
byte-for-byte. They run no episode, world, model, provider, network or validation tier.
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


M = _load("terminalred_validation_cascade")
EXTENDED_LOG_SHA256 = "6f9e41f3e792445223cb09cc86641adf6cf5237a99e7cf844034f882c11b590c"
FULL_LOG_SHA256 = "2aed8f443b2385a187ee96340b462ce7493d20e624e1aecc36c16712ba4aee24"
ARTIFACT_ZIP_SHA256 = "fa0c86a2dce876bfcc78a4b8244efa582fc44f43c707fb4d734b3e77b5ebaab1"
RECEIPT_SHA256 = "af041ecce609d0e25dcfbbec3235e9dbb12f1b93c76161b914e1bb4ca4bfdbbd"


@pytest.fixture(scope="module")
def binding() -> dict:
    return json.loads(M.BINDING.read_text())


@pytest.fixture(scope="module")
def control() -> dict:
    return json.loads(M.CONTROL.read_text())


@pytest.fixture(scope="module")
def rebuilt() -> tuple[dict, str, dict]:
    expected_binding = M.build_binding()
    expected_addendum = M.render_addendum(expected_binding)
    expected_control = M.build_control(expected_binding, expected_addendum)
    return expected_binding, expected_addendum, expected_control


def test_terminal_red_evidence_is_exact_head_and_never_green_or_closure(binding):
    assert binding["schema"] == M.BINDING_SCHEMA
    assert binding["decision"] == "D351"
    assert binding["run"]["id"] == 48109241008
    assert binding["run"]["commit"] == "537ea1fefc3de9433682fb43659dba851e30799f"
    assert binding["run"]["branch"] == "hillclimb/w26-integrated-malha"
    assert binding["run"]["status"] == "completed"
    assert binding["run"]["conclusion"] == "failure"
    assert sorted(job["name"] for job in binding["run"]["jobs"]) == ["fresh-clone", "fresh-clone-tex"]
    assert all(job["conclusion"] == "failure" for job in binding["run"]["jobs"])
    assert binding["verdict"] == "red"
    assert binding["tests_verdict"] == "red"
    assert sorted(binding["jobs_not_succeeded"]) == ["fresh-clone", "fresh-clone-tex"]
    assert len(binding["failing_tests"]) == 8
    assert binding["steps_not_passed"] == ["test"]
    assert binding["content_tree_sha256_at_final_head"] == "8dc5d1072087b0d4c0bc66d71ca1d5155d3d8fa15cb214f957006519241d6420"
    counts = binding["counts_as"]
    assert counts["terminal_exact_head_hosted_validation_evidence"] is True
    assert counts["red_validation_evidence"] is True
    assert counts["incomplete_validation_evidence"] is True
    assert counts["green_validation_evidence"] is False
    for key in (
        "evidence_for_this_later_preservation_commit",
        "wave17_closure_evidence",
        "wave26_closure_evidence",
        "release_ordering_or_receipt_slot_transfer_evidence",
        "container_reproduction_evidence",
        "third_party_or_independent_operator_evidence",
        "owner_decision_or_adjudication_evidence",
        "publication_upload_or_release_evidence",
    ):
        assert counts[key] is False


def test_receipt_tiers_preserve_red_full_evidence_and_missing_extended_evidence(binding):
    tiers = {t["tier"]: t for t in binding["tiers"]}
    assert sorted(tiers) == ["extended", "full"]
    extended = tiers["extended"]
    assert extended["receipt_stored"] is False
    assert extended["tests"] is None
    assert extended["path"] is None
    full = tiers["full"]
    assert full["receipt_stored"] is True
    assert full["green"] is False
    assert full["tests_green"] is False
    assert full["commit"] == binding["run"]["commit"]
    assert full["steps_not_passed"] == ["test"]
    assert full["sha256"] == RECEIPT_SHA256
    assert full["stored_receipt_sha256"] == RECEIPT_SHA256
    assert full["artifact_zip_digest"] == "sha256:" + ARTIFACT_ZIP_SHA256
    assert full["artifact_name"] == "validation-receipt-full-" + binding["run"]["commit"]
    tests = full["tests"]
    assert tests["collected"] == 3290
    assert tests["passed"] == 3282
    assert len(tests["failed"]) == 8
    assert tests["errors"] == []
    assert tests["skipped"] == 0
    assert "tests.test_w17_adversarial_audit::test_the_committed_record_is_current_and_is_its_rendering" in tests["failed"]
    assert "tests.test_w24_verifier_integration_audit::test_committed_audit_is_current_and_every_guard_holds" in tests["failed"]
    facts = binding["red_incomplete_facts"]
    assert facts["extended_receipt_stored"] is False
    assert facts["full_receipt_stored"] is True
    assert facts["extended_failed_before_validation"] is True
    assert facts["full_validation_ran_and_recorded_failures"] is True


def test_canonical_final_head_red_store_is_current_and_also_red():
    assert M.FT.RED_FINAL_HEADS["w26"] == M.PIN
    evidence = M.FT.evidence("w26")
    assert evidence["verdict"] == "final_head_run_red_stored"
    assert evidence["problems"] == []
    assert evidence["pinned_run_id"] == 48109241008
    assert evidence["final_head"] == M.FINAL_HEAD
    assert evidence["run_conclusion"] == "failure"
    assert evidence["tests_verdict"] == "red"
    assert sorted(evidence["jobs_not_succeeded"]) == ["fresh-clone", "fresh-clone-tex"]
    tiers = {t["tier"]: t for t in evidence["tiers"]}
    assert tiers["extended"]["receipt_stored"] is False
    assert tiers["full"]["receipt_stored"] is True
    where, problems = M.FT.placement("w26")
    assert where["stored"] is True
    assert problems == []


def test_job_logs_are_byte_stored_and_classify_the_two_failure_modes(binding):
    rows = {row["tier"]: row for row in binding["job_logs"]}
    assert sorted(rows) == ["extended", "full"]
    assert rows["extended"]["sha256"] == EXTENDED_LOG_SHA256
    assert rows["extended"]["micromamba_http_500_seen"] is True
    assert rows["extended"]["test_count_summary_seen"] is False
    assert rows["full"]["sha256"] == FULL_LOG_SHA256
    assert rows["full"]["micromamba_http_500_seen"] is False
    assert rows["full"]["test_count_summary_seen"] is True
    for row in rows.values():
        path = REPO / row["path"]
        assert path.is_file()
        assert M.sha256(path.read_bytes()) == row["sha256"]
        assert len(path.read_bytes()) == row["bytes"]


def test_original_cutoff_state_and_verifier_finding_are_machine_visible(control):
    original = control["original_wave26_integration_report_reading"]
    assert original["broad_hosted_cutoff_section_present"] is True
    assert original["mentions_run_id"] is True
    assert original["mentions_report_cutoff"] is True
    assert original["mentions_full_validation_still_in_progress_at_cutoff"] is True
    assert original["makes_no_terminal_green_claim_at_cutoff"] is True
    assert original["extended_infrastructure_failure_disclosed_at_cutoff"] is True
    assert original["edited_in_place"] is False
    excerpt = original["exact_cutoff_section_excerpt"]
    assert "48109241008" in excerpt
    assert "2026-12-08T17:21Z" in excerpt
    assert "still in progress" in excerpt
    assert "no terminal exact-wave-26 hosted green claim is made" in excerpt

    verifier = control["wave26_verifier_reading"]
    assert verifier["terminal_red_section_present"] is True
    assert verifier["finding_10_requires_successor_terminal_red_state"] is True
    finding = verifier["nonblocking_finding_10_exact_text"]
    assert "48109241008" in finding
    assert "terminal red" in finding
    assert "not pending" in finding
    assert "8 failed" in verifier["blocking_finding_1_exact_text"]
    assert "no extended-tier validation evidence" in verifier["blocking_finding_2_exact_text"]


def test_generated_addendum_and_synthetic_successor_pass_document_lint(control):
    addendum = M.ADDENDUM.read_text()
    positive = M.validate_readiness_document(addendum)
    assert positive["problems"] == []
    assert positive["holds"] is True
    assert control["generated_addendum_positive_control"]["holds"] is True
    assert M.validate_readiness_document(M.synthetic_successor_document())["holds"] is True


def test_stale_pending_missing_citation_missing_red_green_and_overclaim_mutations_fail():
    minimal = M.synthetic_successor_document()

    stale = minimal + "\nThe full-tier validation step is still in progress and no terminal exact-wave-26 hosted green claim is made.\n"
    result = M.validate_readiness_document(stale)
    assert "cutoff_pending_state_repeated_as_current" in result["problems"]
    assert result["stale_pending_lines"]

    missing_citation = minimal.replace(M.BINDING_REPO_PATH, "results/repro/terminal_validation_w26_red/ABSENT.json")
    assert "terminal_red_binding_not_cited" in M.validate_readiness_document(missing_citation)["problems"]

    missing_red = minimal.replace("terminal red; it completed with conclusion failure", "terminal validation evidence")
    assert "terminal_completed_failure_state_missing" in M.validate_readiness_document(missing_red)["problems"]

    wrong_head = minimal.replace(M.FINAL_HEAD, "0" * 40)
    assert "exact_head_missing" in M.validate_readiness_document(wrong_head)["problems"]

    missing_incomplete = minimal.replace("The evidence is incomplete because the extended tier failed before validation and uploaded no receipt.", "The run ended.")
    assert "red_incomplete_extended_state_missing" in M.validate_readiness_document(missing_incomplete)["problems"]

    green = minimal + "\nRun 48109241008 is green validation for wave 26.\n"
    result = M.validate_readiness_document(green)
    assert "green_validation_overclaim" in result["problems"]
    assert result["overclaim_lines"]

    closure = minimal + "\nThis closes wave 26.\n"
    result = M.validate_readiness_document(closure)
    assert "wave26_closure_overclaim" in result["problems"]
    assert result["overclaim_lines"]


def test_historical_cutoff_quotation_and_negated_boundary_are_not_false_positives():
    text = (
        M.synthetic_successor_document()
        + "\nAt the explicit 2026-12-08T17:21Z cutoff in the original report, the full-tier validation step was still in progress "
        + "and no terminal exact-wave-26 hosted green claim is made; that sentence is historical and superseded by the terminal evidence cited above.\n"
        + "This evidence does not close wave 26, is not green validation of this run, and is not third-party validation evidence.\n"
    )
    result = M.validate_readiness_document(text)
    assert result["stale_pending_lines"] == []
    assert result["overclaim_lines"] == []
    assert result["problems"] == []


def test_control_negative_rows_and_guards_are_real(control):
    rows = control["negative_controls"]["rows"]
    assert "cutoff_pending_state_repeated_as_current" in rows["current_pending_wording_is_refused"]["problems"]
    assert "terminal_red_binding_not_cited" in rows["missing_binding_citation_is_refused"]["problems"]
    assert "terminal_completed_failure_state_missing" in rows["missing_terminal_red_is_refused"]["problems"]
    assert "exact_head_missing" in rows["wrong_or_missing_exact_head_is_refused"]["problems"]
    assert "red_incomplete_extended_state_missing" in rows["missing_red_incomplete_state_is_refused"]["problems"]
    assert "green_validation_overclaim" in rows["green_validation_overclaim_is_refused"]["problems"]
    assert "wave26_closure_overclaim" in rows["wave26_closure_overclaim_is_refused"]["problems"]
    assert control["negative_controls"]["holds"] is True
    assert all(row["holds"] for row in control["guards"]["report"])


def test_committed_outputs_are_exactly_what_the_script_writes(rebuilt):
    expected_binding, expected_addendum, expected_control = rebuilt
    assert json.loads(M.BINDING.read_text()) == expected_binding
    assert json.loads(M.CONTROL.read_text()) == expected_control
    assert M.ADDENDUM.read_text() == expected_addendum
    assert M.README.read_text() == M.render_readme(expected_binding)
    assert M.artifact_problems() == []


def test_normalized_sources_do_not_reintroduce_privacy_shapes():
    for path in (M.W26_INTEGRATION, M.W26_VERIFIER):
        text = path.read_text()
        assert "/home/" not in text
        assert "/Users/" not in text
        assert not M.EMAIL_RE.search(text)


def test_immutable_runner_logs_have_only_a_nested_binary_diff_attribute():
    attr = M.LOG_DIR / ".gitattributes"
    assert attr.read_text() == "*.log binary\n"
    assert attr.parent == M.LOG_DIR


def test_decision_entry_records_posthoc_control_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D351")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "terminalred-48109241008-harvest-reportcascade" in entry
    assert "48109241008" in entry
    assert "537ea1fefc3de9433682fb43659dba851e30799f" in entry
    assert "scripts/terminalred_validation_cascade.py" in entry
    assert "validate-doc --document PATH" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "does not close wave" in entry
    assert "not a substantive readiness verdict" in entry
    assert "terminal red" in entry
    assert "incomplete" in entry
    assert "No green claim is made" in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
