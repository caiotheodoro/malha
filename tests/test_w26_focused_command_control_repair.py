"""Lane `focusedcommand348-manifest-control-repair` controls.

The tests keep the wave-26 blocker visible without inventing the missing historical
invocation, prove broad pytest evidence is not misclassified as a malformed focused
command, and hold the successor record/snippet path byte-for-byte. They run no episode,
world, model, provider, container or broad validation.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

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


R = _load("w26_focused_command_control_repair")
FCM = R.FCM


def committed() -> dict:
    return json.loads(R.RECORD.read_text())


def test_wave26_blocker3_is_pinned_and_not_rewritten():
    h = committed()
    blocker = h["authoritative_wave26_blocker_3"]["exact_text"]
    assert "348-test focused-battery claim" in blocker
    assert "focused_pytest_command_lacks_test_selection" in blocker
    assert "must either include the exact focused invocation" in blocker
    assert len(h["authoritative_wave26_blocker_3"]["sha256"]) == 64
    assert h["execution_boundary"]["external_wave26_reports_edited_in_place"] is False
    assert h["execution_boundary"]["missing_historical_focused_invocation_invented"] is False
    assert h["execution_boundary"]["historical_348_count_independently_verified"] is False


def test_wave26_report_fails_for_missing_evidence_not_broad_command_shape():
    h = committed()
    validation = h["wave26_integration_validation_against_wave25_verifier"]
    assert validation["problems"] == ["focused_pytest_evidence_lacks_exact_commands_or_manifest"]
    assert validation["focused_pytest_evidence_is_claimed"] is True
    assert validation["machine_generated_manifest_references"] == []
    assert h["machine_reading"]["exact_test_selecting_focused_commands_present"] is False
    assert h["machine_reading"]["claimed_tests_collected"] == 348
    assert h["machine_reading"]["claimed_exit"] == 0
    assert "focused_pytest_command_lacks_test_selection" not in validation["problems"]


def test_broad_and_focused_contexts_are_machine_separated():
    integration_text = R.W26_INTEGRATION.read_text()
    commands = FCM.extract_exact_pytest_commands(integration_text)
    assert len(commands) == 1
    broad = commands[0]
    assert broad["command"] == ".venv/bin/python -m pytest -q -x"
    assert broad["test_selectors"] == []
    assert FCM.pytest_command_is_focused_context(integration_text, broad) is False
    assert "Broad and hosted validation at the report cutoff" in FCM.heading_path_at_line(
        integration_text,
        broad["source_line"],
    )

    focused_text = "### Focused tests\n\n```bash\nuv run pytest -q\n```\n"
    focused = FCM.extract_exact_pytest_commands(focused_text)[0]
    assert FCM.pytest_command_is_focused_context(focused_text, focused) is True
    result = FCM.validate_integration_report(
        FCM.synthetic_mapping_good().split("```bash", 1)[0] + "\n" + focused_text,
        FCM.synthetic_verifier(),
        manifest_base=REPO,
    )
    assert "focused_pytest_command_lacks_test_selection" in result["problems"]


def test_focused_claim_detection_recognizes_wave26_battery_spelling():
    rows = FCM.focused_claim_lines(R.W26_INTEGRATION.read_text())
    assert len(rows) == 1
    assert rows[0]["line"] == 107
    assert rows[0]["claimed_tests_collected"] == 348
    assert rows[0]["claimed_exit"] == 0


def test_successor_manifest_snippet_is_conformant_and_exit_wording_is_exact():
    h = committed()
    positive = h["successor_report_control"]["positive_control"]
    assert positive["holds"] is True
    assert positive["validator_problems"] == []
    manifest = json.loads(R.W27_WORKER_RUN.read_text())
    snippet = FCM.focused_evidence_snippet(
        manifest,
        reference="results/focused_command_manifest/W27_WORKER_FOCUSED_RUN.json",
        manifest_sha256=FCM.sha256_file(R.W27_WORKER_RUN),
    )
    assert "machine-generated pytest command manifest" in snippet
    assert "observed exit `0` from direct execution" in snippet
    assert "tests/test_w26_focused_command_control_repair.py" in snippet
    assert "not newly generated execution evidence" in snippet
    report = FCM.synthetic_mapping_good().split("```bash", 1)[0] + "\n" + snippet
    result = FCM.validate_integration_report(report, FCM.synthetic_verifier(), manifest_base=REPO)
    assert result["problems"] == []
    assert result["machine_generated_manifest_references"] == [
        "results/focused_command_manifest/W27_WORKER_FOCUSED_RUN.json"
    ]


def test_snippet_cli_refuses_invalid_or_unsafe_manifest_reference(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema": "wrong", "commands": []}))
    assert FCM.snippet_cli(bad, None, "results/bad.json") == 2

    good = tmp_path / "results" / "focused_command_manifest" / "GOOD.json"
    good.parent.mkdir(parents=True)
    source = "```bash\nuv run pytest -q tests/test_one.py\n```\n"
    commands = FCM.extract_exact_pytest_commands(source)
    manifest = FCM.manifest_from_commands(commands, source_path="synthetic", source_sha256="0" * 64)
    good.write_text(json.dumps(manifest))
    assert FCM.snippet_cli(good, None, "../outside.json") == 2
    snippet_path = tmp_path / "FOCUSED.md"
    assert FCM.snippet_cli(
        good,
        snippet_path,
        "results/focused_command_manifest/GOOD.json",
    ) == 0
    snippet = snippet_path.read_text()
    assert "results/focused_command_manifest/GOOD.json" in snippet
    assert "uv run pytest -q tests/test_one.py" in snippet
    assert "tests/test_one.py" in snippet


def test_wave27_direct_execution_manifest_is_conformant_hash_only_evidence():
    manifest = json.loads(R.W27_WORKER_RUN.read_text())
    assert FCM.validate_command_manifest(manifest) == []
    assert manifest["capture"]["kind"] == "direct_execution"
    assert manifest["capture"]["label"] == "w27-worker-focused-tests"
    row = manifest["commands"][0]
    assert row["observed_exit"] == 0
    assert row["timed_out"] is False
    assert row["test_selectors"] == ["tests/test_w26_focused_command_control_repair.py"]
    assert row["command"].endswith("-m pytest -q tests/test_w26_focused_command_control_repair.py")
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
        "wave26_integration_report_normalized_copy",
        "wave26_verifier_normalized_copy",
        "wave25_verifier_normalized_copy_existing_evidence",
        "wave27_worker_direct_execution_manifest",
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


def test_document_keeps_unverified_count_and_successor_boundary_visible():
    text = R.DOC.read_text()
    assert "claims `348` tests collected with exit `0`" in text
    assert "selector set was not preserved and is not invented here" in text
    assert "focused_pytest_evidence_lacks_exact_commands_or_manifest" in text
    assert "does not emit the misleading `focused_pytest_command_lacks_test_selection`" in text
    assert "execute the battery through `scripts/focused_command_manifest.py record`" in text
    assert "positive control" in text
    assert "historical 348-test count remains unverified" in text
    assert "not validation evidence" in text
    assert "closes neither the red exact-head validation blocker" in text


def test_decision_entry_records_repair_noninvention_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D353")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "focusedcommand348-manifest-control-repair" in entry
    assert "scripts/w26_focused_command_control_repair.py" in entry
    assert "W26_348_CONTROL_REPAIR.json" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "not invent" in entry or "not invented" in entry
    assert "348-test count remains unverified" in entry
    assert "broad" in entry and "misclassified" in entry
    assert "Reversal clause" in entry
    assert "/home/" not in entry
