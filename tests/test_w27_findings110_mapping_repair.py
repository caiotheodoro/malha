"""Lane `focusedmanifest-findings110-traceability-repair` controls.

The tests keep the wave-27 numbered-mapping failure visible, prove the exact-excerpt
mapping template passes without weakening missing-row refusal, and hold the noninvention
boundary for historical focused pytest invocations. They run no episode, world, model,
provider, container or broad validation.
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


R = _load("w27_findings110_mapping_repair")
FCM = R.FCM


def committed() -> dict:
    return json.loads(R.RECORD.read_text())


def test_wave27_nonblocking_finding_2_is_pinned_and_not_rewritten():
    h = committed()
    finding = h["authoritative_wave27_nonblocking_finding_2"]["exact_text"]
    assert "focused_command_manifest.py validate" in finding
    assert "numbered_nonblocking_findings_missing_from_mapping" in finding
    assert "prior findings 1–10 unmapped" in finding
    assert "makes no focused-pytest claim" in finding
    assert len(h["authoritative_wave27_nonblocking_finding_2"]["sha256"]) == 64
    assert h["execution_boundary"]["external_wave27_reports_edited_in_place"] is False
    assert h["execution_boundary"]["missing_historical_focused_invocation_invented"] is False
    assert h["execution_boundary"]["underlying_wave26_findings_closed_or_revalidated"] is False


def test_wave27_finisher_failure_is_exactly_the_mapping_defect():
    h = committed()
    validation = h["wave27_finisher_validation_against_wave26_verifier"]
    assert validation["problems"] == ["numbered_nonblocking_findings_missing_from_mapping"]
    assert validation["expected_finding_numbers"] == list(range(1, 11))
    assert validation["mapped_finding_numbers"] == []
    assert validation["missing_finding_numbers"] == list(range(1, 11))
    assert validation["unknown_finding_numbers"] == []
    assert validation["duplicate_finding_numbers"] == []
    assert validation["focused_pytest_evidence_is_claimed"] is False
    assert validation["exact_pytest_commands"] == []
    assert validation["machine_generated_manifest_references"] == []


def test_traceability_only_mapping_passes_and_row_removal_still_fails():
    h = committed()
    positive = h["successor_report_control"]["positive_control"]
    negative = h["successor_report_control"]["negative_control_row1_removed"]
    placeholder = h["successor_report_control"]["negative_control_unresolved_template_placeholders"]
    assert positive["holds"] is True
    assert positive["validator_problems"] == []
    assert negative["holds"] is False
    assert negative["missing_finding_numbers"] == [1]
    assert "numbered_nonblocking_findings_missing_from_mapping" in negative["validator_problems"]
    assert placeholder["holds"] is False
    assert placeholder["rows_with_template_placeholder"] == list(range(1, 11))
    assert "numbered_finding_mapping_contains_template_placeholder" in placeholder["validator_problems"]
    assert h["machine_reading"]["retrospective_mapping_row_numbers"] == list(range(1, 11))
    table = h["successor_report_control"]["wave27_traceability_only_mapping_table"]
    assert table.count("| Unmapped in the wave-27 finisher report. |") == 10
    result = FCM.validate_integration_report(table, R.W26_VERIFIER.read_text(), manifest_base=REPO)
    assert result["problems"] == []
    assert result["rows_without_exact_source_excerpt"] == []
    assert result["low_overlap_finding_numbers"] == []


def test_mapping_template_copies_exact_excerpts_and_refuses_paraphrase_only_shape():
    verifier_text = R.W26_VERIFIER.read_text()
    template = FCM.mapping_template_markdown(
        verifier_text,
        status="TODO — replace with an evidence-backed disposition",
        reading="TODO — state what this report did or did not do; do not close the finding without evidence",
    )
    rows = FCM.parse_integration_mapping(template)
    assert [row["number"] for row in rows] == list(range(1, 11))
    findings = FCM.parse_numbered_findings(verifier_text)
    for row in rows:
        excerpt = row["cells"][0]
        assert excerpt in FCM.whitespace_normalized(findings[row["number"]])
        assert len(excerpt) >= 32
        assert len(excerpt.split()) >= 5
    bad = template.replace(
        "Release ordering remains STALE/OPEN because the CI receipt layer does not hold;",
        "A completely different paraphrase that does not quote the source finding;",
        1,
    )
    result = FCM.validate_integration_report(bad, verifier_text, manifest_base=REPO)
    assert "numbered_finding_mapping_lacks_exact_source_excerpt" in result["problems"]


def test_exact_excerpt_selection_handles_pipe_and_refuses_unquotable_finding():
    pipe_finding = (
        "A long pipe-free exact excerpt with enough words for the control | "
        "a suffix that cannot be represented literally in a markdown table"
    )
    assert FCM.exact_source_excerpt(pipe_finding) == (
        "A long pipe-free exact excerpt with enough words for the control"
    )
    with pytest.raises(ValueError, match="pipe-free exact excerpt"):
        FCM.exact_source_excerpt("short | tiny")


def test_mapping_template_cli_writes_skeleton_and_refuses_empty_verifier(tmp_path):
    out = tmp_path / "mapping.md"
    assert FCM.mapping_template_cli(R.W26_VERIFIER, out) == 0
    text = out.read_text()
    assert "## Wave verifier numbered nonblocking findings" in text
    assert "TODO — replace with an evidence-backed disposition" in text
    assert "| 10 | The integration report was accurate at its cutoff" in text
    unresolved = FCM.validate_integration_report(text, R.W26_VERIFIER.read_text(), manifest_base=REPO)
    assert "numbered_finding_mapping_contains_template_placeholder" in unresolved["problems"]
    assert unresolved["rows_with_template_placeholder"] == list(range(1, 11))
    empty = tmp_path / "empty.md"
    empty.write_text("## Nonblocking findings\n\nNo rows.\n")
    assert FCM.mapping_template_cli(empty, tmp_path / "unused.md") == 2


def test_wave28_direct_execution_manifest_is_conformant_hash_only_evidence_when_present():
    if not R.W28_WORKER_RUN.exists():
        pytest.skip("first recorder bootstrap run has not written the manifest yet")
    manifest = json.loads(R.W28_WORKER_RUN.read_text())
    assert FCM.validate_command_manifest(manifest) == []
    assert manifest["capture"]["kind"] == "direct_execution"
    assert manifest["capture"]["label"] == "w28-findings110-worker-focused-tests"
    row = manifest["commands"][0]
    assert row["observed_exit"] == 0
    assert row["timed_out"] is False
    assert row["test_selectors"] == ["tests/test_w27_findings110_mapping_repair.py"]
    assert row["command"].endswith("-m pytest -q tests/test_w27_findings110_mapping_repair.py")
    assert "/home/" not in row["command"]
    assert "stdout" not in row and "stderr" not in row
    assert len(row["stdout_sha256"]) == 64
    assert len(row["stderr_sha256"]) == 64
    assert row["stdout_bytes"] > 0
    assert row["stderr_bytes"] == 0


def test_normalized_sources_are_privacy_clean_and_hashed():
    h = committed()
    for row in h["privacy_shape_scan"].values():
        assert row == {"email_shape_count": 0, "machine_home_path_count": 0}
    for name in (
        "wave27_finisher_report_normalized_copy",
        "wave27_verifier_normalized_copy",
        "wave26_verifier_normalized_copy_existing_evidence",
        "durable_validator_program",
    ):
        row = h["inputs"][name]
        assert len(row["sha256"]) == 64
        assert (REPO / row["path"]).is_file()


def test_every_guard_holds_and_committed_outputs_are_exact():
    h = committed()
    rebuilt_outputs = R.outputs()
    rebuilt = json.loads(rebuilt_outputs[R.RECORD])
    assert h == rebuilt
    assert all(row["holds"] for row in h["guards"]["report"])
    assert R.RECORD.read_text() == rebuilt_outputs[R.RECORD]
    assert R.DOC.read_text() == rebuilt_outputs[R.DOC]


def test_document_keeps_failure_noninvention_and_successor_boundary_visible():
    text = R.DOC.read_text()
    assert "prior findings 1–10 unmapped" in text
    assert "numbered_nonblocking_findings_missing_from_mapping" in text
    assert "does not reconstruct or invent a historical invocation" in text
    assert "mapping-template" in text
    assert "Mechanical completeness is not semantic adequacy" in text
    assert "refuses unresolved TODO placeholders" in text
    assert "negative control removes row 1 and is still refused" in text
    assert "neither closes nor revalidates" in text
    assert "not validation evidence" in text
    assert "does not close wave 26 or wave 27" in text


def test_decision_entry_records_repair_noninvention_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D366")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "focusedmanifest-findings110-traceability-repair" in entry
    assert "scripts/w27_findings110_mapping_repair.py" in entry
    assert "W27_FINDINGS110_MAPPING_REPAIR.json" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "not invent" in entry or "not invented" in entry
    assert "mapping-template" in entry
    assert "numbered_nonblocking_findings_missing_from_mapping" in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
