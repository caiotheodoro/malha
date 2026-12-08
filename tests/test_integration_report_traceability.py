"""Lane `reporting-traceability-measurement-discipline-repair` controls.

The committed wave-23 report copies are parsed once here. The tests hold the two
reporting defects visible, exercise positive and negative control mutations, and compare
the generated correction artifact byte-for-byte. They run no episode, world, model or
provider.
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


M = _load("integration_report_traceability")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(M.RECORD.read_text())


@pytest.fixture(scope="module")
def rebuilt_outputs() -> dict[Path, str]:
    return M.outputs()


@pytest.fixture(scope="module")
def rebuilt(rebuilt_outputs) -> dict:
    return json.loads(rebuilt_outputs[M.RECORD])


def verifier_text() -> str:
    return "## Nonblocking findings\n\n1. First residual.\n2. Second residual.\n\n## Bottom line\n"


def mapping(rows: str) -> str:
    return ("## Wave verifier nonblocking findings: state\n\n"
            "| # | residual | state |\n|---|---|---|\n" + rows)


def test_wave22_findings_and_original_wave23_defects_are_machine_visible(committed):
    validation = committed["original_wave23_integration_validation"]
    assert validation["expected_finding_numbers"] == list(range(1, 12))
    assert validation["mapped_finding_numbers"] == list(range(1, 11))
    assert validation["missing_finding_numbers"] == [11]
    assert validation["exact_pytest_commands"] == []
    assert validation["focused_pytest_evidence_is_claimed"] is True
    assert validation["holds"] is False
    assert set(validation["problems"]) == {
        "numbered_nonblocking_findings_missing_from_mapping",
        "focused_pytest_evidence_lacks_exact_command_lines",
    }


def test_omitted_finding_11_is_corrected_without_re_adjudicating_present_rows(committed):
    correction = committed["wave23_retrospective_correction"]["omitted_finding_11"]
    assert correction["finding_number"] == 11
    assert "unresolved public object locators" in correction["wave22_finding_exact_text"]
    assert "provenance gate reports zero problems" in correction["wave23_state_independently_verified"]
    assert correction["wave23_verifier_reading"] == "apparently addressed/obsolete; minor reporting omission"
    assert committed["wave23_retrospective_correction"]["rows_already_present_are_not_re_adjudicated"] is True


def test_focused_pytest_absence_is_preserved_not_backfilled(committed):
    focused = committed["wave23_retrospective_correction"]["focused_pytest_commands"]
    assert focused["original_exact_commands_present_in_integration_report"] is False
    assert focused["no_backfill"] is True
    assert "not the exact command lines" in focused["wave23_verifier_evidence_sentence"]
    assert "not reconstructed or invented" in focused["disposition"]
    assert committed["execution_boundary"]["original_focused_pytest_commands_backfilled"] is False


def test_exact_pytest_command_extraction_accepts_test_selecting_invocations():
    text = """Focused pytest evidence consisted of:

```text
uv run pytest tests/test_one.py tests/test_two.py::test_case -q
UV_PROJECT_ENVIRONMENT=/tmp/venv uv run python -m pytest tests/test_three.py -q
```
Inline command: `/opt/venv/bin/python -m pytest tests/test_four.py -q`.
"""
    commands = M.extract_exact_pytest_commands(text)
    assert commands == [
        "uv run pytest tests/test_one.py tests/test_two.py::test_case -q",
        "UV_PROJECT_ENVIRONMENT=/tmp/venv uv run python -m pytest tests/test_three.py -q",
        "/opt/venv/bin/python -m pytest tests/test_four.py -q",
    ]


def test_validator_positive_control_and_negative_mutations():
    good = mapping(
        "| 1 | First residual | Still open. |\n"
        "| 2 | Second residual | Addressed. |\n"
    ) + "\nFocused pytest evidence consisted of:\n\n```text\nuv run pytest tests/test_x.py -q\n```\n"
    result = M.validate_integration_report(good, verifier_text())
    assert result["holds"] is True
    assert result["problems"] == []

    missing = mapping("| 1 | First residual | Still open. |\n") + \
        "\nFocused pytest evidence consisted of: 2 passed.\n"
    result = M.validate_integration_report(missing, verifier_text())
    assert result["missing_finding_numbers"] == [2]
    assert "focused_pytest_evidence_lacks_exact_command_lines" in result["problems"]

    duplicate = mapping(
        "| 1 | First residual | Still open. |\n"
        "| 1 | First residual again | Duplicate. |\n"
        "| 2 | Second residual | Addressed. |\n"
        "| 3 | Unknown residual | Not in the input. |\n"
    ) + "\nFocused pytest evidence consisted of:\n\n`uv run pytest`\n"
    result = M.validate_integration_report(duplicate, verifier_text())
    assert result["duplicate_finding_numbers"] == [1]
    assert result["unknown_finding_numbers"] == [3]
    assert result["exact_pytest_commands_without_test_selection"] == ["uv run pytest"]
    assert "focused_pytest_command_lacks_test_selection" in result["problems"]

    state_only = ("## Wave-23 verifier numbered nonblocking findings\n\n"
                  "| # | wave-23 state at this integration head | reading |\n|---|---|---|\n"
                  "| 1 | First residual is still open. | honest state |\n"
                  "| 2 | Second residual is addressed. | honest state |\n")
    result = M.validate_integration_report(state_only, verifier_text())
    assert result["mapped_finding_numbers"] == [1, 2]
    assert result["mapping_has_prior_finding_column"] is False
    assert "numbered_nonblocking_mapping_lacks_prior_finding_column" in result["problems"]


def test_every_guard_holds_and_self_tests_are_real(committed, rebuilt):
    report = M.guard_report(committed)
    assert report == committed["guards"]["report"]
    assert all(row["holds"] for row in report)
    assert committed["control_self_test"] == {
        "complete_mapping_with_exact_command_passes": True,
        "missing_findings_are_refused": True,
        "count_only_focused_pytest_is_refused": True,
        "state_only_mapping_is_refused": True,
    }
    assert rebuilt == committed


def test_normalized_sources_do_not_reintroduce_privacy_shapes(committed):
    for row in committed["privacy_shape_scan"].values():
        assert row["email_shape_count"] == 0
        assert row["machine_home_path_count"] == 0


def test_committed_outputs_are_exactly_what_the_script_writes(rebuilt_outputs):
    assert M.RECORD.read_text() == rebuilt_outputs[M.RECORD]
    assert M.ADDENDUM.read_text() == rebuilt_outputs[M.ADDENDUM]


def test_addendum_corrects_the_omission_and_preserves_no_backfill_boundary():
    text = M.ADDENDUM.read_text()
    assert "| 11 | My provenance gate passed" in text
    assert "apparently addressed/obsolete; minor reporting omission" in text
    assert "Rows already present" in text
    assert "does not reconstruct them" in text
    assert "inventing a plausible command would be false provenance" in text
    assert "not validation evidence" in text
    assert "does not make the wave-23 tree green" in text


def test_decision_entry_records_posthoc_control_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D324")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "reporting-traceability-measurement-discipline-repair" in entry
    assert "scripts/integration_report_traceability.py" in entry
    assert "scripts/posthoc_h5_measurement_depth.py" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "not reconstructed" in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
