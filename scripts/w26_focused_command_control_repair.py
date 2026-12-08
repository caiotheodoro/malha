"""Wave-26 348-test focused-command reporting repair control (D353, post hoc).

    uv run python scripts/w26_focused_command_control_repair.py          # artifact + document
    uv run python scripts/w26_focused_command_control_repair.py --check  # write nothing

The wave-26 verifier's third blocking finding is honest evidence about a historical report:
the report claimed a 348-test focused pytest battery but preserved neither the exact selector
set nor a schema-conformant machine-generated command manifest. This control does not invent
that missing invocation. It normalizes and commits the wave-26 report/verifier evidence copies,
validates the report with the repaired durable validator, and pins the successor-report path:
execute a focused battery through `record`, emit the machine-generated snippet through
`snippet`, and cite or embed that snippet/manifest in the successor report.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import focused_command_manifest as FCM

DECISION = "D353"
LANE = "focusedcommand348-manifest-control-repair"
SCRIPT = "scripts/w26_focused_command_control_repair.py"
SCHEMA = "malha-w26-focused-command-348-control-repair/1"
OUT_DIR = ROOT / "results" / "focused_command_manifest"
SOURCE_DIR = OUT_DIR / "sources"
W26_INTEGRATION = SOURCE_DIR / "w26_integration.normalized.md"
W26_VERIFIER = SOURCE_DIR / "w26_verifier.normalized.md"
W25_VERIFIER = (
    ROOT / "results" / "repro" / "terminal_validation_w25_green" / "sources" / "w25_verifier.normalized.md"
)
RECORD = OUT_DIR / "W26_348_CONTROL_REPAIR.json"
W27_WORKER_RUN = OUT_DIR / "W27_WORKER_FOCUSED_RUN.json"
DOC = ROOT / "docs" / "W26_FOCUSED_COMMAND_348_CONTROL_REPAIR.md"


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def read(path: Path) -> str:
    return path.read_text()


def numbered_section_items(text: str, heading: str) -> dict[int, str]:
    """Parse numbered markdown items and indented continuations in one heading section."""
    section = FCM.heading_section(text, heading)
    rows: dict[int, str] = {}
    current = None
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith(("1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.")):
            number_text, rest = stripped.split(".", 1)
            if number_text.isdigit():
                current = int(number_text)
                rows[current] = rest.strip()
                continue
        if current is not None and line.startswith((" ", "\t")) and stripped:
            rows[current] += " " + stripped
    return rows


def input_rows() -> dict:
    rows = {}
    for name, path, note in (
        (
            "wave26_integration_report_normalized_copy",
            W26_INTEGRATION,
            "machine home path prefixes are replaced by `$HOME` and e-mail-shaped strings by `[email-redacted]`",
        ),
        (
            "wave26_verifier_normalized_copy",
            W26_VERIFIER,
            "machine home path prefixes are replaced by `$HOME` and e-mail-shaped strings by `[email-redacted]`",
        ),
        (
            "wave25_verifier_normalized_copy_existing_evidence",
            W25_VERIFIER,
            "existing normalized evidence copy committed for the terminal-green cascade",
        ),
    ):
        rows[name] = {
            "path": rel(path),
            "sha256": FCM.sha256_file(path),
            "normalization": note,
        }
    rows["wave27_worker_direct_execution_manifest"] = {
        "path": rel(W27_WORKER_RUN),
        "sha256": FCM.sha256_file(W27_WORKER_RUN),
        "normalization": "machine home path prefixes in argv are replaced by `$HOME`; output text is hash-only",
    }
    rows["durable_validator_program"] = {
        "path": FCM.SCRIPT,
        "sha256": FCM.sha256_file(ROOT / FCM.SCRIPT),
        "normalization": "not applicable",
    }
    return rows


def command_context_rows(integration_text: str, validation: dict) -> list[dict]:
    rows = []
    for command in validation["exact_pytest_commands"]:
        rows.append({
            "command_sha256": command["command_sha256"],
            "command": command["command"],
            "source_line": command["source_line"],
            "test_selector_count": len(command["test_selectors"]),
            "heading_path": FCM.heading_path_at_line(integration_text, command["source_line"]),
            "classified_as_focused_evidence_context": FCM.pytest_command_is_focused_context(
                integration_text,
                command,
            ),
        })
    return rows


def snippet_positive_control() -> dict:
    """A synthetic successor report citing a real valid manifest must pass the validator."""
    manifest = json.loads(W27_WORKER_RUN.read_text())
    reference = rel(W27_WORKER_RUN)
    snippet = FCM.focused_evidence_snippet(
        manifest,
        reference=reference,
        manifest_sha256=FCM.sha256_file(W27_WORKER_RUN),
    )
    report = FCM.synthetic_mapping_good().split("```bash", 1)[0] + "\n" + snippet
    validation = FCM.validate_integration_report(report, FCM.synthetic_verifier(), manifest_base=ROOT)
    return {
        "manifest_reference": reference,
        "snippet_sha256": FCM.sha256_text(snippet),
        "validator_problems": validation["problems"],
        "holds": validation["holds"],
        "scientific_boundary": (
            "the control proves machine traceability only; it does not judge whether the "
            "manifest's selection is the battery a real report describes"
        ),
    }


def build() -> dict:
    integration_text = read(W26_INTEGRATION)
    verifier_text = read(W26_VERIFIER)
    w25_verifier_text = read(W25_VERIFIER)
    validation = FCM.validate_integration_report(
        integration_text,
        w25_verifier_text,
        manifest_base=ROOT,
    )
    blocking = numbered_section_items(verifier_text, "## Blocking findings")
    blocker3 = blocking.get(3, "")
    claim_rows = FCM.focused_claim_lines(integration_text)
    context_rows = command_context_rows(integration_text, validation)
    positive = snippet_positive_control()
    privacy_rows = {
        "wave26_integration_report_normalized_copy": {
            "email_shape_count": len(FCM.EMAIL.findall(integration_text)),
            "machine_home_path_count": len(FCM.MACHINE_HOME.findall(integration_text)),
        },
        "wave26_verifier_normalized_copy": {
            "email_shape_count": len(FCM.EMAIL.findall(verifier_text)),
            "machine_home_path_count": len(FCM.MACHINE_HOME.findall(verifier_text)),
        },
    }
    claim = claim_rows[0] if claim_rows else {}
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "status": "historical_defect_preserved_successor_control_implemented",
        "what": (
            "machine control for the wave-26 348-test focused-battery reporting defect: "
            "the historical invocation is not invented, the broad pytest command is not "
            "misclassified as a focused command, and successor reports get a conformant "
            "record-plus-snippet path"
        ),
        "inputs": input_rows(),
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
            "external_wave26_reports_edited_in_place": False,
            "missing_historical_focused_invocation_invented": False,
            "historical_348_count_independently_verified": False,
        },
        "authoritative_wave26_blocker_3": {
            "exact_text": blocker3,
            "sha256": FCM.sha256_text(blocker3),
        },
        "wave26_integration_validation_against_wave25_verifier": validation,
        "machine_reading": {
            "focused_claim_rows": claim_rows,
            "pytest_command_context_rows": context_rows,
            "claimed_tests_collected": claim.get("claimed_tests_collected"),
            "claimed_exit": claim.get("claimed_exit"),
            "machine_generated_manifest_references": validation["machine_generated_manifest_references"],
            "exact_test_selecting_focused_commands_present": any(
                row["test_selectors"] for row in validation["exact_pytest_commands"]
            ),
            "historical_selector_set_available": False,
            "historical_invocation_reconstructed": False,
        },
        "successor_report_control": {
            "required_shape": (
                "a focused pytest battery claim must carry exact test-selecting pytest "
                "invocations or cite a schema-conformant machine-generated command manifest"
            ),
            "recording_recipe": (
                "uv run python scripts/focused_command_manifest.py record --output MANIFEST.json "
                "--label LABEL -- python -m pytest -q TEST_SELECTOR..."
            ),
            "snippet_recipe": (
                "uv run python scripts/focused_command_manifest.py snippet --manifest MANIFEST.json "
                "--output FOCUSED_EVIDENCE.md"
            ),
            "broad_commands_rule": (
                "a broad or unfiltered pytest invocation in a broad-validation context is disclosed "
                "as broad evidence but neither satisfies nor obstructs a properly pinned focused battery"
            ),
            "noninvention_rule": (
                "when the historical invocation was not preserved, later machinery must mark the count "
                "unverified rather than reconstructing selectors from inclination or outcome"
            ),
            "positive_control": positive,
        },
        "privacy_shape_scan": privacy_rows,
        "limits": [
            "the wave-26 integration report is external evidence and is not edited in place",
            "the normalized copies are reporting evidence inputs, not validation receipts",
            "the historical 348-test count remains unverified because its exact invocation was not preserved",
            "the control validates machine traceability, not whether a reported selection was scientifically appropriate",
            "the direct-execution manifest used in the positive control is this lane's focused worker-phase evidence, not broad validation",
        ],
    }
    h["guards"] = {"report": guard_report(h), "route": "a failed guard requires regeneration by the owning program"}
    return h


def guard_report(h: dict) -> list[dict]:
    validation = h["wave26_integration_validation_against_wave25_verifier"]
    claim_rows = h["machine_reading"]["focused_claim_rows"]
    contexts = h["machine_reading"]["pytest_command_context_rows"]
    positive = h["successor_report_control"]["positive_control"]
    worker_manifest = json.loads(W27_WORKER_RUN.read_text())
    worker_row = worker_manifest["commands"][0]
    guards = [
        (
            "wave26_blocker_3_is_pinned",
            "348-test focused-battery claim" in h["authoritative_wave26_blocker_3"]["exact_text"]
            and "focused_command_manifest.py validate" in h["authoritative_wave26_blocker_3"]["exact_text"],
            "the artifact is anchored in the independent verifier's exact blocking finding",
        ),
        (
            "wave26_focused_battery_claim_is_line_locally_recognized",
            len(claim_rows) == 1
            and claim_rows[0]["claimed_tests_collected"] == 348
            and claim_rows[0]["claimed_exit"] == 0,
            "the count/exit shape is machine-visible even though the invocation is absent",
        ),
        (
            "historical_report_fails_for_missing_exact_focused_evidence",
            validation["problems"] == ["focused_pytest_evidence_lacks_exact_commands_or_manifest"],
            "the historical defect remains visible under the accurate durable problem class",
        ),
        (
            "broad_nonterminal_pytest_is_not_misclassified_as_focused",
            len(contexts) == 1
            and contexts[0]["test_selector_count"] == 0
            and contexts[0]["classified_as_focused_evidence_context"] is False
            and any("Broad and hosted validation" in row for row in contexts[0]["heading_path"]),
            "the broad command no longer produces the misleading focused-selection problem",
        ),
        (
            "old_focused_selection_problem_is_absent_for_broad_context",
            "focused_pytest_command_lacks_test_selection" not in validation["problems"],
            "the wave-26 broad command is not treated as a malformed focused command",
        ),
        (
            "wave26_report_has_no_machine_manifest_or_selecting_command",
            validation["machine_generated_manifest_references"] == []
            and h["machine_reading"]["exact_test_selecting_focused_commands_present"] is False,
            "the missing historical evidence is machine-visible rather than invented",
        ),
        (
            "wave27_worker_execution_manifest_is_valid_and_exact",
            FCM.validate_command_manifest(worker_manifest) == []
            and worker_manifest["capture"]["label"] == "w27-worker-focused-tests"
            and worker_row["observed_exit"] == 0
            and worker_row["test_selectors"] == ["tests/test_w26_focused_command_control_repair.py"]
            and len(worker_row["stdout_sha256"]) == 64
            and "stdout" not in worker_row
            and "stderr" not in worker_row,
            "this lane's recorder produced a conformant hash-only direct-execution manifest",
        ),
        (
            "successor_snippet_positive_control_passes",
            positive["holds"] is True and positive["validator_problems"] == [],
            "a synthetic successor report citing a valid manifest and machine snippet is conformant",
        ),
        (
            "normalized_sources_have_no_email_or_machine_home_shapes",
            all(
                row["email_shape_count"] == 0 and row["machine_home_path_count"] == 0
                for row in h["privacy_shape_scan"].values()
            ),
            "committed evidence copies do not reintroduce privacy shapes",
        ),
        (
            "noninvention_boundary_is_explicit",
            h["execution_boundary"]["missing_historical_focused_invocation_invented"] is False
            and h["execution_boundary"]["historical_348_count_independently_verified"] is False
            and h["machine_reading"]["historical_invocation_reconstructed"] is False,
            "the artifact refuses to manufacture the missing historical invocation",
        ),
    ]
    return [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards]


def doc_md(h: dict) -> str:
    validation = h["wave26_integration_validation_against_wave25_verifier"]
    claim = h["machine_reading"]["focused_claim_rows"][0]
    context = h["machine_reading"]["pytest_command_context_rows"][0]
    lines = [
        "# Wave-26 348-test focused-command control repair",
        "",
        ("Generated by `scripts/w26_focused_command_control_repair.py` from the normalized evidence "
         "copies named in `results/focused_command_manifest/W26_348_CONTROL_REPAIR.json`. This is "
         "post hoc reporting discipline, not validation evidence and not an edit of either external "
         "wave-26 report in place."),
        "",
        "## 1. Machine reading of the historical defect",
        "",
        (f"The normalized wave-26 integration report line `{claim['line']}` claims "
         f"`{claim['claimed_tests_collected']}` tests collected with exit `{claim['claimed_exit']}` "
         "for the focused wave-26 affected-surface pytest battery. The durable validator finds no "
         "exact test-selecting pytest command and no schema-conformant machine-generated manifest "
         "reference for that claim. Its problem list is:"),
        "",
    ]
    lines += [f"- `{problem}`" for problem in validation["problems"]]
    lines += [
        "",
        ("The exact pytest invocation `.venv/bin/python -m pytest -q -x` appears at line "
         f"`{context['source_line']}` under `{context['heading_path'][-1]}` and is classified as "
         "broad/nonterminal validation context, not focused evidence. The repaired control therefore "
         "does not emit the misleading `focused_pytest_command_lacks_test_selection` problem for it. "
         "That repair does not make the historical 348 count reproducible: the selector set was not "
         "preserved and is not invented here."),
        "",
        "## 2. Durable successor-report path",
        "",
        "A successor report making a focused-battery claim must preserve the evidence before writing prose:",
        "",
        ("1. execute the battery through `scripts/focused_command_manifest.py record`, producing a "
         "schema-conformant hash-only direct-execution manifest;"),
        ("2. emit the machine-generated review snippet with `scripts/focused_command_manifest.py snippet`;"),
        ("3. embed that snippet or cite the repository-relative manifest in the report;"),
        ("4. leave broad/unfiltered pytest commands labelled as broad evidence; they neither satisfy "
         "nor obstruct a properly pinned focused battery."),
        "",
        ("The positive control in the JSON artifact shows that a synthetic successor report citing "
         "`results/focused_command_manifest/W27_WORKER_FOCUSED_RUN.json` through the generated "
         "snippet passes the validator. That manifest is this lane's genuine direct execution of "
         "`tests/test_w26_focused_command_control_repair.py`; it is a mechanics control and focused "
         "worker-phase evidence only, not evidence about the historical wave-26 battery."),
        "",
        "## 3. Boundary",
        "",
        ("The external wave-26 integration and verifier reports are not edited. The historical "
         "348-test count remains unverified. This control runs no episode, world, model, provider, "
         "container, owner action, upload, publication or broad validation, and it closes neither "
         "the red exact-head validation blocker nor the missing extended-tier evidence blocker."),
    ]
    return "\n".join(lines) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs() -> dict[Path, str]:
    h = build()
    bad = [row["id"] for row in h["guards"]["report"] if not row["holds"]]
    if bad:
        raise SystemExit("w26 focused-command repair guard failure: " + ", ".join(bad))
    return {RECORD: _json(h), DOC: doc_md(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail if a committed output differs")
    args = ap.parse_args(argv)
    outs = outputs()
    if args.check:
        stale = [rel(path) for path, text in outs.items() if not path.exists() or path.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("w26 focused-command repair: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
