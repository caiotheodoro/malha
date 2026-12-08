"""Lane `terminalgreen-integration-report-cascade-update` controls.

The tests hold terminal green exact-head evidence to its stored bytes, prove that the
original cutoff-pending report state remains historical and visible, exercise positive and
negative successor-document controls, and compare generated outputs byte-for-byte. They run
no episode, world, model, provider, network or validation tier.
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


M = _load("terminalgreen_validation_cascade")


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


def test_terminal_green_evidence_is_exact_head_and_never_closure_or_third_party(binding):
    assert binding["schema"] == M.BINDING_SCHEMA
    assert binding["decision"] == "D340"
    assert binding["run"]["id"] == 48049938119
    assert binding["run"]["commit"] == "888beb69f653aeb1b3b4a30112df14af17df563c"
    assert binding["run"]["branch"] == "hillclimb/w25-integrated-malha"
    assert binding["run"]["status"] == "completed"
    assert binding["run"]["conclusion"] == "success"
    assert sorted(job["name"] for job in binding["run"]["jobs"]) == ["fresh-clone", "fresh-clone-tex"]
    assert all(job["conclusion"] == "success" for job in binding["run"]["jobs"])
    assert binding["verdict"] == "green"
    assert binding["tests_verdict"] == "green"
    assert binding["jobs_not_succeeded"] == []
    assert binding["other_runs_of_the_commit_not_green"] == []
    assert binding["failing_tests"] == []
    assert binding["steps_not_passed"] == []
    assert len(binding["content_tree_sha256_at_final_head"]) == 64
    counts = binding["counts_as"]
    assert counts["terminal_exact_head_hosted_validation_evidence"] is True
    assert counts["green_validation_evidence"] is True
    assert counts["red_validation_evidence"] is False
    for key in (
        "wave17_closure_evidence",
        "wave25_closure_evidence",
        "release_ordering_or_receipt_slot_transfer_evidence",
        "container_reproduction_evidence",
        "third_party_or_independent_operator_evidence",
        "owner_decision_or_adjudication_evidence",
        "publication_upload_or_release_evidence",
    ):
        assert counts[key] is False


def test_both_receipt_tiers_recompute_green_from_stored_bytes(binding):
    assert sorted(t["tier"] for t in binding["tiers"]) == ["extended", "full"]
    for tier in binding["tiers"]:
        assert tier["receipt_stored"] is True
        assert tier["green"] is True
        assert tier["tests_green"] is True
        assert tier["commit"] == binding["run"]["commit"]
        assert tier["steps_not_passed"] == []
        tests = tier["tests"]
        assert tests["collected"] == tests["passed"] + tests["skipped"]
        assert tests["failed"] == []
        assert tests["errors"] == []
        assert len(tier["sha256"]) == 64
        assert tier["sha256"] == tier["stored_receipt_sha256"]
        assert str(tier["artifact_zip_digest"]).startswith("sha256:")
        assert tier["artifact_name"].endswith(binding["run"]["commit"])


def test_original_cutoff_state_and_verifier_finding_are_machine_visible(control):
    original = control["original_wave25_integration_report_reading"]
    assert original["exact_validation_rerun_section_present"] is True
    assert original["mentions_run_id"] is True
    assert original["mentions_report_cutoff"] is True
    assert original["mentions_jobs_still_in_progress_at_cutoff"] is True
    assert original["makes_no_terminal_claim_at_cutoff"] is True
    assert original["edited_in_place"] is False
    excerpt = original["exact_cutoff_section_excerpt"]
    assert "48049938119" in excerpt
    assert "2026-12-08T11:46:07Z" in excerpt
    assert "No terminal green or red claim is made" in excerpt

    verifier = control["wave25_verifier_reading"]
    assert verifier["terminal_green_section_present"] is True
    assert verifier["finding_10_requires_successor_terminal_state"] is True
    finding = verifier["nonblocking_finding_10_exact_text"]
    assert "cutoff report" in finding
    assert "48049938119" in finding
    assert "must use the terminal green run" in finding


def test_generated_addendum_and_synthetic_successor_pass_document_lint(control):
    addendum = M.ADDENDUM.read_text()
    positive = M.validate_readiness_document(addendum)
    assert positive["problems"] == []
    assert positive["holds"] is True
    assert control["generated_addendum_positive_control"]["holds"] is True
    assert M.validate_readiness_document(M.synthetic_successor_document())["holds"] is True


def test_stale_pending_missing_citation_missing_success_and_overclaim_mutations_fail():
    minimal = M.synthetic_successor_document()

    stale = minimal + "\nExact validation is still in progress and no terminal green claim is made.\n"
    result = M.validate_readiness_document(stale)
    assert "cutoff_pending_state_repeated_as_current" in result["problems"]
    assert result["stale_pending_lines"]

    missing_citation = minimal.replace(M.BINDING_REPO_PATH, "results/repro/terminal_validation_w25_green/ABSENT.json")
    assert "terminal_green_binding_not_cited" in M.validate_readiness_document(missing_citation)["problems"]

    missing_success = minimal.replace("terminal green; it completed with conclusion success", "terminal validation evidence")
    assert "terminal_completed_success_state_missing" in M.validate_readiness_document(missing_success)["problems"]

    wrong_head = minimal.replace(M.FINAL_HEAD, "0" * 40)
    assert "exact_head_missing" in M.validate_readiness_document(wrong_head)["problems"]

    closure = minimal + "\nThis closes wave 17.\n"
    result = M.validate_readiness_document(closure)
    assert "wave17_closure_overclaim" in result["problems"]
    assert result["overclaim_lines"]


def test_historical_cutoff_quotation_and_negated_boundary_are_not_false_positives():
    text = (
        M.synthetic_successor_document()
        + "\nAt the explicit 2026-12-08T11:46:07Z cutoff in the original report, no terminal green claim is made; "
        + "that sentence is historical and superseded by the terminal evidence cited above.\n"
        + "This evidence does not close wave 17 and is not third-party validation evidence.\n"
    )
    result = M.validate_readiness_document(text)
    assert result["stale_pending_lines"] == []
    assert result["overclaim_lines"] == []
    assert result["problems"] == []


def test_control_negative_rows_and_guards_are_real(control):
    rows = control["negative_controls"]["rows"]
    assert "cutoff_pending_state_repeated_as_current" in rows["current_pending_wording_is_refused"]["problems"]
    assert "terminal_green_binding_not_cited" in rows["missing_binding_citation_is_refused"]["problems"]
    assert "terminal_completed_success_state_missing" in rows["missing_terminal_success_is_refused"]["problems"]
    assert "exact_head_missing" in rows["wrong_or_missing_exact_head_is_refused"]["problems"]
    assert "wave17_closure_overclaim" in rows["wave17_closure_overclaim_is_refused"]["problems"]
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
    for path in (M.W25_INTEGRATION, M.W25_VERIFIER):
        text = path.read_text()
        assert "/home/" not in text
        assert "/Users/" not in text
        assert not M.EMAIL_RE.search(text)


def test_decision_entry_records_posthoc_control_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D340")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "terminalgreen-integration-report-cascade-update" in entry
    assert "48049938119" in entry
    assert "888beb69f653aeb1b3b4a30112df14af17df563c" in entry
    assert "scripts/terminalgreen_validation_cascade.py" in entry
    assert "validate-doc --document PATH" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "does not close wave" in entry
    assert "not a substantive readiness verdict" in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
