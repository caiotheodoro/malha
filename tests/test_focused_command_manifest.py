"""Lane `focusedcommand-manifest-traceability-closure` controls.

The tests hold the wave-24 mapping defect visible, prove that wrapped pytest commands are
reconstructed as exact executable selections, exercise the machine-generated manifest route,
and compare generated outputs byte-for-byte. They run no episode, world, model or provider.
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


M = _load("focused_command_manifest")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(M.RECORD.read_text())


@pytest.fixture(scope="module")
def rebuilt_outputs() -> dict[Path, str]:
    return M.outputs()


@pytest.fixture(scope="module")
def rebuilt(rebuilt_outputs) -> dict:
    return json.loads(rebuilt_outputs[M.RECORD])


def test_wave24_mapping_defect_is_machine_visible_without_report_revision(committed):
    validation = committed["wave24_integration_validation_against_wave23_verifier"]
    assert validation["expected_finding_numbers"] == list(range(1, 11))
    assert validation["mapped_finding_numbers"] == list(range(1, 12))
    assert validation["unknown_finding_numbers"] == [11]
    assert validation["missing_finding_numbers"] == []
    assert validation["low_overlap_finding_numbers"] == [4, 5, 6, 8, 9, 10]
    assert validation["rows_without_exact_source_excerpt"] == list(range(1, 11))
    assert validation["problems"] == [
        "unknown_numbered_nonblocking_finding_rows",
        "numbered_finding_mapping_lacks_exact_source_excerpt",
        "numbered_finding_mapping_overlap_below_threshold",
    ]
    assert validation["holds"] is False
    assert committed["execution_boundary"]["external_wave24_reports_edited_in_place"] is False


def test_wave24_verifier_assessment_is_pinned_not_paraphrased(committed):
    assessment = committed["wave24_verifier_misalignment_assessment"]
    assert assessment["section_present"] is True
    assert assessment["machine_reading"] == {
        "mentions_misaligned_mapping": True,
        "mentions_d324_validator_failure": True,
    }
    assert len(assessment["section_sha256"]) == 64


def test_multiline_focused_pytest_commands_become_exact_machine_manifest(committed):
    validation = committed["wave24_integration_validation_against_wave23_verifier"]
    manifest = committed["machine_generated_focused_command_manifest"]
    assert validation["exact_pytest_commands_without_test_selection"] == []
    assert "focused_pytest_evidence_lacks_exact_commands_or_manifest" not in validation["problems"]
    assert committed["machine_generated_focused_command_manifest_problems"] == []
    assert manifest["schema"] == M.MANIFEST_SCHEMA
    assert manifest["machine_generated"] is True
    assert len(manifest["commands"]) == 2
    first, second = manifest["commands"]
    assert first["reported_exit"] == 0
    assert first["test_selectors"] == [
        "tests/test_final_head_transport.py",
        "tests/test_lane_closedwave_debt.py",
        "tests/test_final_head_tests.py",
        "tests/test_release_ci_openlayer_model.py",
        "tests/test_hosted_container_push_execution.py",
        "tests/test_release_exact_finalhead_alignment.py",
        "tests/test_fp_adjudication_humanpacket_ops.py",
        "tests/test_integration_report_traceability.py",
        "tests/test_posthoc_h5_measurement_depth.py",
        "tests/test_w23_verifier_integration_audit.py",
        "tests/test_w17_candidate_push_endgame.py",
    ]
    assert second["test_selectors"] == ["tests/test_lane_check_tier.py"]
    assert first["command"].startswith("$HOME/repos/malha/.venv/bin/python -m pytest -q ")
    assert "/home/" not in first["command"]


def test_shell_continuation_and_inline_extraction_are_exact():
    text = """```bash
UV_PROJECT_ENVIRONMENT=/tmp/venv uv run python -m pytest -q \\
  tests/test_one.py \\
  tests/test_two.py::test_case
# exit 0
```
Inline: `/opt/venv/bin/python -m pytest tests/test_three.py -q`.
"""
    commands = M.extract_exact_pytest_commands(text)
    assert [row["command"] for row in commands] == [
        ("UV_PROJECT_ENVIRONMENT=/tmp/venv uv run python -m pytest -q "
         "tests/test_one.py tests/test_two.py::test_case"),
        "/opt/venv/bin/python -m pytest tests/test_three.py -q",
    ]
    assert commands[0]["reported_exit"] == 0
    assert commands[0]["test_selectors"] == ["tests/test_one.py", "tests/test_two.py::test_case"]
    assert commands[1]["test_selectors"] == ["tests/test_three.py"]


def test_record_refuses_a_non_pytest_command_before_execution(monkeypatch):
    def forbidden(*args, **kwargs):  # pragma: no cover - must never be reached
        raise AssertionError("non-pytest command was executed")

    monkeypatch.setattr(M.subprocess, "run", forbidden)
    with pytest.raises(ValueError, match="exact pytest"):
        M.execution_manifest(["/bin/echo", "not-a-pytest-command"], label="negative-control")


def test_worker_direct_execution_manifest_is_hash_only_and_exact():
    manifest = json.loads(M.WORKER_RUN.read_text())
    assert M.validate_command_manifest(manifest) == []
    assert manifest["schema"] == M.MANIFEST_SCHEMA
    assert manifest["capture"]["kind"] == "direct_execution"
    assert manifest["capture"]["label"] == "w25-worker-focused-tests"
    row = manifest["commands"][0]
    assert row["observed_exit"] == 0
    assert row["timed_out"] is False
    assert row["test_selectors"] == ["tests/test_focused_command_manifest.py"]
    assert row["argv"][:3] == ["$HOME/repos/malha/.venv/bin/python", "-m", "pytest"]
    assert "$HOME/repos/malha/.venv/bin/python" in row["command"]
    assert row["command"].endswith("-m pytest -q tests/test_focused_command_manifest.py")
    assert "/home/" not in row["command"]
    assert "stdout" not in row and "stderr" not in row
    assert len(row["stdout_sha256"]) == 64
    assert len(row["stderr_sha256"]) == 64
    assert row["stdout_bytes"] > 0
    assert row["stderr_bytes"] == 0


def test_positive_control_and_negative_mutations():
    good = M.validate_integration_report(
        M.synthetic_mapping_good(), M.synthetic_verifier(), manifest_base=M.ROOT
    )
    assert good["problems"] == []
    assert good["holds"] is True

    count_only = M.synthetic_mapping_good().split("```bash", 1)[0] + "\nFocused tests: 2 passed.\n"
    result = M.validate_integration_report(count_only, M.synthetic_verifier(), manifest_base=M.ROOT)
    assert "focused_pytest_evidence_lacks_exact_commands_or_manifest" in result["problems"]

    no_selection = M.synthetic_mapping_good().replace(
        "uv run pytest -q \\\n  tests/test_one.py \\\n  tests/test_two.py::test_case",
        "uv run pytest -q",
    )
    result = M.validate_integration_report(no_selection, M.synthetic_verifier(), manifest_base=M.ROOT)
    assert result["exact_pytest_commands_without_test_selection"] == ["uv run pytest -q"]
    assert "focused_pytest_command_lacks_test_selection" in result["problems"]

    misaligned = M.synthetic_mapping_good().replace(
        "Release ordering remains OPEN because the CI receipt layer does not hold | Still open. | intentionally preserved",
        "Lane aggregation remains incomplete across the check target table | unrelated state | unrelated reading",
    )
    result = M.validate_integration_report(misaligned, M.synthetic_verifier(), manifest_base=M.ROOT)
    assert "numbered_finding_mapping_lacks_exact_source_excerpt" in result["problems"]
    assert "numbered_finding_mapping_overlap_below_threshold" in result["problems"]


def test_machine_generated_manifest_reference_can_satisfy_focused_claim(tmp_path):
    source = "```bash\nuv run pytest -q tests/test_one.py\n# exit 0\n```\n"
    commands = M.extract_exact_pytest_commands(source)
    manifest = M.manifest_from_commands(commands, source_path="synthetic", source_sha256="0" * 64)
    manifest_path = tmp_path / "results" / "focused_command_manifest" / "SYNTHETIC.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(manifest))

    report = M.synthetic_mapping_good().split("```bash", 1)[0] + (
        "\nFocused tests are pinned by the machine-generated pytest command manifest "
        "`results/focused_command_manifest/SYNTHETIC.json`.\n"
    )
    result = M.validate_integration_report(report, M.synthetic_verifier(), manifest_base=tmp_path)
    assert result["machine_generated_manifest_references"] == [
        "results/focused_command_manifest/SYNTHETIC.json"
    ]
    assert result["problems"] == []
    assert result["holds"] is True

    missing = report.replace("SYNTHETIC.json", "ABSENT.json")
    result = M.validate_integration_report(missing, M.synthetic_verifier(), manifest_base=tmp_path)
    assert "focused_command_manifest_reference_invalid" in result["problems"]

    unsafe = report.replace(
        "results/focused_command_manifest/SYNTHETIC.json",
        "../outside.json",
    )
    result = M.validate_integration_report(unsafe, M.synthetic_verifier(), manifest_base=tmp_path)
    assert result["machine_generated_manifest_validation"][0]["problems"] == [
        "manifest_reference_path_unsafe"
    ]
    assert "focused_command_manifest_reference_invalid" in result["problems"]


def test_every_guard_holds_and_self_tests_are_real(committed, rebuilt):
    report = M.guard_report(committed)
    assert report == committed["guards"]["report"]
    assert all(row["holds"] for row in report)
    assert committed["control_self_test"] == {
        "complete_mapping_with_exact_multiline_command_passes": True,
        "count_only_focused_pytest_is_refused": True,
        "low_overlap_mapping_is_refused": True,
        "unresolved_mapping_template_placeholders_are_refused": True,
    }
    assert rebuilt == committed


def test_normalized_sources_do_not_reintroduce_privacy_shapes(committed):
    for row in committed["privacy_shape_scan"].values():
        assert row["email_shape_count"] == 0
        assert row["machine_home_path_count"] == 0


def test_committed_outputs_are_exactly_what_the_script_writes(rebuilt_outputs):
    assert M.RECORD.read_text() == rebuilt_outputs[M.RECORD]
    assert M.ADDENDUM.read_text() == rebuilt_outputs[M.ADDENDUM]


def test_addendum_carries_manifest_misalignment_contract_and_boundary():
    text = M.ADDENDUM.read_text()
    assert "Machine-generated focused-command manifest" in text
    assert "This lane's direct execution manifest" in text
    assert "WORKER_FOCUSED_RUN.json" in text
    assert "without copying their text" in text
    assert "tests/test_lane_check_tier.py" in text
    assert "unknown numbered rows `[11]`" in text
    assert "rows 4, 5, 6, 8, 9 and 10" in text
    assert "exact source excerpt of at least 32 characters and five words" in text
    assert "count-only pytest prose is refused" in text
    assert "not an edit of either external wave-24 report in place" in text
    assert "does not make the wave-24 tree green" in text
    assert "not execution evidence" in text


def test_decision_entry_records_posthoc_control_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D332")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "focusedcommand-manifest-traceability-closure" in entry
    assert "scripts/focused_command_manifest.py" in entry
    assert "WORKER_FOCUSED_RUN.json" in entry
    assert "hash-only direct execution manifest" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "external wave-24 reports" in entry
    assert "not execution evidence" in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
