"""Lane `focusedmanifest-findings18-mapping-repair` controls.

The tests pin the wave-28 verifier's numbered-mapping finding, prove the wave-27 findings
1-8 mapping passes the unmodified durable validator only because it is complete, exact and
carries the verifier's own dispositions, and keep the wave-29 skeleton refused until filled.
They run no episode, world, model, provider, container or broad validation.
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


R = _load("w28_findings18_mapping_repair")
FCM = R.FCM


def committed() -> dict:
    return json.loads(R.RECORD.read_text())


def test_wave28_finding_3_and_problem_class_are_pinned_from_the_verifier():
    h = committed()
    finding = h["authoritative_wave28_nonblocking_finding_3"]["exact_text"]
    assert finding == FCM.parse_numbered_findings(R.W28_VERIFIER.read_text())[3]
    assert "prior findings 1–8 unmapped" in finding
    assert h["authoritative_wave28_nonblocking_finding_3"]["sha256"] == FCM.sha256_text(finding)
    state = h["authoritative_wave28_disposition_of_wave27_finding_2"]["state"]
    assert R.PROBLEM in state
    assert "(1–8)" in state
    assert state in R.W28_VERIFIER.read_text()


def test_finisher_report_is_reread_red_or_declared_unavailable_never_invented():
    finisher = committed()["wave28_finisher_report"]
    assert finisher["reconstructed_or_invented"] is False
    assert finisher["normalized_copy_committed"] is R.W28_INTEGRATION.is_file()
    if finisher["normalized_copy_committed"]:
        assert finisher["validator_problems"] == [R.PROBLEM]
        assert finisher["missing_finding_numbers"] == list(range(1, 9))
    else:
        assert finisher["validator_rerun_on_finisher_report"] is False
        assert "holds" not in finisher
        assert "validator_problems" not in finisher


def test_dispositions_are_the_verifiers_rows_and_ranges_expand():
    text = R.W28_VERIFIER.read_text()
    rows = R.parse_verifier_dispositions(text)
    assert sorted(rows) == list(range(1, 9))
    assert rows[6] == rows[7] == rows[8]
    assert rows[6]["label"].startswith("6–8.")
    for row in rows.values():
        assert f"| {row['label']} | {row['state']} |" in text
    assert committed()["wave27_findings_mapping"]["verifier_disposition_rows"] == {
        str(n): rows[n] for n in sorted(rows)
    }


def test_mapping_passes_unmodified_validator_and_weakened_shapes_are_refused():
    h = committed()
    table = h["wave27_findings_mapping"]["mapping_table"]
    verifier = R.W27_VERIFIER.read_text()
    result = FCM.validate_integration_report(table, verifier, manifest_base=REPO)
    assert result["holds"] is True
    assert result["problems"] == []
    assert result["mapped_finding_numbers"] == list(range(1, 9))
    assert result["rows_without_exact_source_excerpt"] == []
    assert result["rows_with_template_placeholder"] == []
    dispositions = R.parse_verifier_dispositions(R.W28_VERIFIER.read_text())
    for row in FCM.parse_integration_mapping(table):
        assert row["cells"][1] == R.STATE_PREFIX + dispositions[row["number"]]["state"]
    for number in range(1, 9):
        dropped = FCM.validate_integration_report(R.without_mapping_row(table, number), verifier, manifest_base=REPO)
        assert dropped["missing_finding_numbers"] == [number]
        assert R.PROBLEM in dropped["problems"]
    duplicated = table + next(line for line in table.splitlines() if line.startswith("| 3 |")) + "\n"
    assert "duplicate_numbered_nonblocking_finding_rows" in FCM.validate_integration_report(
        duplicated, verifier, manifest_base=REPO
    )["problems"]
    extra = table + "| 9 | A row for a finding the prior verifier never numbered at all | Open. | none |\n"
    assert "unknown_numbered_nonblocking_finding_rows" in FCM.validate_integration_report(
        extra, verifier, manifest_base=REPO
    )["problems"]


def test_incomplete_or_overlapping_disposition_table_is_a_hard_failure():
    verifier = R.W27_VERIFIER.read_text()
    dispositions = R.parse_verifier_dispositions(R.W28_VERIFIER.read_text())
    partial = {n: row for n, row in dispositions.items() if n != 5}
    with pytest.raises(ValueError, match="does not cover the prior findings exactly"):
        R.disposition_mapping_table(verifier, partial)
    overlapping = f"{R.DISPOSITION_HEADING}\n\n| Finding | State |\n|---|---|\n| 1–2. A | x |\n| 2. B | y |\n"
    with pytest.raises(ValueError, match="twice"):
        R.parse_verifier_dispositions(overlapping)


def test_wave29_skeleton_is_complete_and_refused_until_filled(tmp_path, capsys):
    h = committed()["successor_wave29_report_control"]
    expected = sorted(FCM.parse_numbered_findings(R.W28_VERIFIER.read_text()))
    assert expected == list(range(1, 10))
    assert h["expected_wave28_nonblocking_findings"] == expected
    assert h["skeleton_is_refused_until_filled"]["holds"] is False
    assert h["skeleton_is_refused_until_filled"]["rows_with_template_placeholder"] == expected
    report = tmp_path / "report.md"
    report.write_text(h["authoring_skeleton"])
    assert R.check_report_cli(report) == 1
    report.write_text(h["authoring_skeleton"].replace(R.TODO_STATUS, "Still open.").replace(R.TODO_READING, "Not addressed."))
    assert R.check_report_cli(report) == 0
    report.write_text("# A report with no mapping\n")
    assert R.check_report_cli(report) == 1
    assert R.PROBLEM in capsys.readouterr().out


def test_every_guard_holds_boundaries_are_false_and_committed_outputs_are_exact():
    h = committed()
    rebuilt = R.outputs()
    assert R.RECORD.read_text() == rebuilt[R.RECORD]
    assert R.DOC.read_text() == rebuilt[R.DOC]
    assert all(row["holds"] for row in h["guards"]["report"])
    assert not any(h["execution_boundary"].values())
    for row in h["privacy_shape_scan"].values():
        assert row == {"email_shape_count": 0, "machine_home_path_count": 0}
    for row in h["inputs"].values():
        assert FCM.sha256_file(REPO / row["path"]) == row["sha256"]


def test_wave29_direct_execution_manifest_is_conformant_hash_only_evidence():
    manifest = json.loads(R.W29_WORKER_RUN.read_text())
    assert FCM.validate_command_manifest(manifest) == []
    assert manifest["capture"]["kind"] == "direct_execution"
    assert manifest["capture"]["label"] == "w29-findings18-worker-focused-tests"
    row = manifest["commands"][0]
    assert row["observed_exit"] == 0
    assert row["timed_out"] is False
    assert row["test_selectors"] == ["tests/test_w28_findings18_mapping_repair.py"]
    assert "/home/" not in row["command"]
    assert "stdout" not in row and "stderr" not in row


def test_document_and_decision_entry_keep_the_boundary_visible():
    doc = R.DOC.read_text()
    assert "prior findings 1–8 unmapped" in doc
    assert "re-observed none of the dispositions" in doc
    assert "stays nonconformant as written" in doc
    assert "Mechanical completeness is not semantic adequacy" in doc
    assert "not validation evidence" in doc
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index(f"lane `{R.LANE}`")
    start = text.rindex("\n## D", 0, start) + 1
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert R.SCRIPT in entry
    assert R.PROBLEM in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
