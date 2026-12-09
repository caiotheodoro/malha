"""Wave-27 findings 1-10 mapping/report-control repair (D362, post hoc).

    uv run python scripts/w27_findings110_mapping_repair.py          # artifact + document
    uv run python scripts/w27_findings110_mapping_repair.py --check  # write nothing

The wave-27 verifier's second nonblocking finding is a reporting-control defect: the
wave-27 finisher report fails `focused_command_manifest.py validate` because all ten
numbered nonblocking findings in the wave-26 verifier report are unmapped. The same
verifier states that the finisher report makes no focused-pytest claim. This control
therefore preserves the mapping failure exactly, does not invent any historical pytest
invocation, and adds a machine-generated exact-excerpt mapping-template path for wave-27
and successor reports.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import focused_command_manifest as FCM

DECISION = "D362"
LANE = "focusedmanifest-findings110-traceability-repair"
SCRIPT = "scripts/w27_findings110_mapping_repair.py"
SCHEMA = "malha-w27-findings110-mapping-repair/1"
OUT_DIR = ROOT / "results" / "focused_command_manifest"
SOURCE_DIR = OUT_DIR / "sources"
W27_INTEGRATION = SOURCE_DIR / "w27_integration.normalized.md"
W27_VERIFIER = SOURCE_DIR / "w27_verifier.normalized.md"
W26_VERIFIER = SOURCE_DIR / "w26_verifier.normalized.md"
RECORD = OUT_DIR / "W27_FINDINGS110_MAPPING_REPAIR.json"
DOC = ROOT / "docs" / "W27_FINDINGS110_MAPPING_REPAIR.md"
W28_WORKER_RUN = OUT_DIR / "W28_WORKER_FOCUSED_RUN.json"

MAPPING_STATUS = "Unmapped in the wave-27 finisher report."
MAPPING_READING = (
    "Traceability is preserved here; the underlying finding is neither closed nor revalidated."
)


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def read(path: Path) -> str:
    return path.read_text()


def input_rows() -> dict:
    rows = {}
    for name, path, note in (
        (
            "wave27_finisher_report_normalized_copy",
            W27_INTEGRATION,
            "machine home path prefixes are replaced by `$HOME` and e-mail-shaped strings by `[email-redacted]`",
        ),
        (
            "wave27_verifier_normalized_copy",
            W27_VERIFIER,
            "machine home path prefixes are replaced by `$HOME` and e-mail-shaped strings by `[email-redacted]`",
        ),
        (
            "wave26_verifier_normalized_copy_existing_evidence",
            W26_VERIFIER,
            "existing normalized evidence copy committed for the wave-26 focused-command control",
        ),
    ):
        rows[name] = {
            "path": rel(path),
            "sha256": FCM.sha256_file(path),
            "normalization": note,
        }
    rows["durable_validator_program"] = {
        "path": FCM.SCRIPT,
        "sha256": FCM.sha256_file(ROOT / FCM.SCRIPT),
        "normalization": "not applicable",
    }
    return rows


def retrospective_mapping_table(verifier_text: str) -> str:
    """Exact-excerpt mapping table that repairs traceability without semantic overclaim."""
    return FCM.mapping_template_markdown(
        verifier_text,
        status=MAPPING_STATUS,
        reading=MAPPING_READING,
    )


def without_mapping_row(table: str, number: int) -> str:
    prefix = f"| {number} |"
    return "\n".join(line for line in table.splitlines() if not line.startswith(prefix)) + "\n"


def build() -> dict:
    integration_text = read(W27_INTEGRATION)
    w27_verifier_text = read(W27_VERIFIER)
    w26_verifier_text = read(W26_VERIFIER)
    validation = FCM.validate_integration_report(
        integration_text,
        w26_verifier_text,
        manifest_base=ROOT,
    )
    findings27 = FCM.parse_numbered_findings(w27_verifier_text)
    finding2 = findings27.get(2, "")
    mapping_table = retrospective_mapping_table(w26_verifier_text)
    positive = FCM.validate_integration_report(mapping_table, w26_verifier_text, manifest_base=ROOT)
    negative = FCM.validate_integration_report(
        without_mapping_row(mapping_table, 1),
        w26_verifier_text,
        manifest_base=ROOT,
    )
    unresolved_template = FCM.mapping_template_markdown(
        w26_verifier_text,
        status="TODO — replace with an evidence-backed disposition",
        reading="TODO — state what this report did or did not do; do not close the finding without evidence",
    )
    placeholder = FCM.validate_integration_report(unresolved_template, w26_verifier_text, manifest_base=ROOT)
    mapping_rows = FCM.parse_integration_mapping(mapping_table)
    privacy_rows = {
        "wave27_finisher_report_normalized_copy": {
            "email_shape_count": len(FCM.EMAIL.findall(integration_text)),
            "machine_home_path_count": len(FCM.MACHINE_HOME.findall(integration_text)),
        },
        "wave27_verifier_normalized_copy": {
            "email_shape_count": len(FCM.EMAIL.findall(w27_verifier_text)),
            "machine_home_path_count": len(FCM.MACHINE_HOME.findall(w27_verifier_text)),
        },
    }
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "status": "historical_mapping_failure_preserved_successor_control_implemented",
        "what": (
            "machine control for the wave-27 missing numbered-findings mapping: the failure is "
            "preserved exactly, a conformant exact-excerpt mapping table is generated without "
            "claiming scientific disposition, and the durable validator grows a mapping-template "
            "authoring command for successor reports"
        ),
        "inputs": input_rows(),
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
            "external_wave27_reports_edited_in_place": False,
            "external_wave26_verifier_edited_in_place": False,
            "missing_historical_focused_invocation_invented": False,
            "underlying_wave26_findings_closed_or_revalidated": False,
        },
        "authoritative_wave27_nonblocking_finding_2": {
            "exact_text": finding2,
            "sha256": FCM.sha256_text(finding2),
        },
        "wave27_finisher_validation_against_wave26_verifier": validation,
        "machine_reading": {
            "expected_wave26_nonblocking_findings": sorted(FCM.parse_numbered_findings(w26_verifier_text)),
            "mapping_row_count_in_finisher_report": len(validation["mapped_finding_numbers"]),
            "focused_pytest_claim_present_in_finisher_report": validation["focused_pytest_evidence_is_claimed"],
            "exact_pytest_command_count_in_finisher_report": len(validation["exact_pytest_commands"]),
            "machine_manifest_reference_count_in_finisher_report": len(validation["machine_generated_manifest_references"]),
            "retrospective_mapping_table_sha256": FCM.sha256_text(mapping_table),
            "retrospective_mapping_row_numbers": [row["number"] for row in mapping_rows],
            "historical_focused_invocation_available": False,
            "historical_focused_invocation_reconstructed": False,
        },
        "successor_report_control": {
            "required_shape": (
                "every prior verifier numbered nonblocking finding must be mapped exactly once, "
                "with an exact source excerpt and no unknown or duplicate row; focused pytest claims "
                "remain subject to the separate exact-command-or-manifest rule"
            ),
            "mapping_template_recipe": (
                "uv run python scripts/focused_command_manifest.py mapping-template "
                "--verifier-report PRIOR_VERIFIER.md --output MAPPING.md"
            ),
            "validation_recipe": (
                "uv run python scripts/focused_command_manifest.py validate "
                "--integration-report INTEGRATION.md --verifier-report PRIOR_VERIFIER.md"
            ),
            "noninvention_rule": (
                "when a historical focused invocation was not preserved, later machinery must mark "
                "it unavailable rather than reconstructing selectors from inclination or outcome"
            ),
            "semantic_boundary": (
                "the mapping template supplies exact excerpts and completeness only; a report writer "
                "must replace disposition wording with evidence-backed text, and a person still judges "
                "whether a disposition is adequate"
            ),
            "wave27_traceability_only_mapping_table": mapping_table,
            "positive_control": {
                "validator_problems": positive["problems"],
                "holds": positive["holds"],
                "meaning": (
                    "the traceability-only table is mechanically conformant; it does not close or "
                    "revalidate the underlying findings"
                ),
            },
            "negative_control_row1_removed": {
                "validator_problems": negative["problems"],
                "missing_finding_numbers": negative["missing_finding_numbers"],
                "holds": negative["holds"],
            },
            "negative_control_unresolved_template_placeholders": {
                "validator_problems": placeholder["problems"],
                "rows_with_template_placeholder": placeholder["rows_with_template_placeholder"],
                "holds": placeholder["holds"],
            },
        },
        "worker_focused_execution_manifest_reference": {
            "path": rel(W28_WORKER_RUN),
            "relationship": (
                "standalone direct-execution evidence validated by the owning test file; not embedded "
                "here because a byte-fixed control artifact must not hash the manifest produced by "
                "running that same test file"
            ),
        },
        "privacy_shape_scan": privacy_rows,
        "limits": [
            "the wave-27 finisher and verifier reports are external evidence and are not edited in place",
            "the normalized copies are reporting evidence inputs, not validation receipts",
            "the conformant mapping table is traceability repair only and assigns no scientific disposition",
            "the control validates machine traceability, not whether a future report's disposition is adequate",
            "no historical pytest invocation is reconstructed because the wave-27 finisher report makes no focused-pytest claim",
        ],
    }
    h["guards"] = {"report": guard_report(h), "route": "a failed guard requires regeneration by the owning program"}
    return h


def guard_report(h: dict) -> list[dict]:
    validation = h["wave27_finisher_validation_against_wave26_verifier"]
    positive = h["successor_report_control"]["positive_control"]
    negative = h["successor_report_control"]["negative_control_row1_removed"]
    placeholder = h["successor_report_control"]["negative_control_unresolved_template_placeholders"]
    reading = h["machine_reading"]
    guards = [
        (
            "wave27_nonblocking_finding_2_is_pinned",
            "numbered_nonblocking_findings_missing_from_mapping" in h["authoritative_wave27_nonblocking_finding_2"]["exact_text"]
            and "prior findings 1–10 unmapped" in h["authoritative_wave27_nonblocking_finding_2"]["exact_text"]
            and "makes no focused-pytest claim" in h["authoritative_wave27_nonblocking_finding_2"]["exact_text"],
            "the artifact is anchored in the independent verifier's exact nonblocking finding",
        ),
        (
            "wave27_finisher_failure_is_preserved_exactly",
            validation["problems"] == ["numbered_nonblocking_findings_missing_from_mapping"],
            "the historical report remains red for the accurate durable problem class",
        ),
        (
            "prior_wave26_findings_1_through_10_are_the_missing_set",
            validation["expected_finding_numbers"] == list(range(1, 11))
            and validation["missing_finding_numbers"] == list(range(1, 11))
            and validation["mapped_finding_numbers"] == [],
            "the unmapped set is exactly the verifier-named prior findings 1 through 10",
        ),
        (
            "wave26_focused_command_defect_is_not_repeated_or_invented",
            validation["focused_pytest_evidence_is_claimed"] is False
            and validation["exact_pytest_commands"] == []
            and validation["machine_generated_manifest_references"] == []
            and reading["historical_focused_invocation_available"] is False
            and reading["historical_focused_invocation_reconstructed"] is False,
            "the wave-27 report has no focused-pytest claim, and this control invents no invocation",
        ),
        (
            "traceability_only_mapping_table_is_complete_and_conformant",
            positive["holds"] is True
            and positive["validator_problems"] == []
            and reading["retrospective_mapping_row_numbers"] == list(range(1, 11)),
            "exact excerpts for all ten prior findings pass the strengthened durable validator",
        ),
        (
            "dropping_one_template_row_is_still_refused",
            negative["holds"] is False
            and negative["missing_finding_numbers"] == [1]
            and "numbered_nonblocking_findings_missing_from_mapping" in negative["validator_problems"],
            "the repair does not weaken the missing-finding control",
        ),
        (
            "unresolved_template_placeholders_are_refused",
            placeholder["holds"] is False
            and placeholder["rows_with_template_placeholder"] == list(range(1, 11))
            and "numbered_finding_mapping_contains_template_placeholder" in placeholder["validator_problems"],
            "copying the authoring skeleton without replacing TODO dispositions cannot pass as a finished report",
        ),
        (
            "durable_mapping_template_generator_exists",
            hasattr(FCM, "mapping_template_markdown") and hasattr(FCM, "mapping_template_cli"),
            "successor reports have a machine path that copies exact excerpts rather than hand-aligning rows",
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
            "semantic_and_noninvention_boundaries_are_explicit",
            h["execution_boundary"]["external_wave27_reports_edited_in_place"] is False
            and h["execution_boundary"]["missing_historical_focused_invocation_invented"] is False
            and h["execution_boundary"]["underlying_wave26_findings_closed_or_revalidated"] is False,
            "the artifact does not disguise traceability repair as scientific adjudication",
        ),
    ]
    return [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards]


def doc_md(h: dict) -> str:
    validation = h["wave27_finisher_validation_against_wave26_verifier"]
    table = h["successor_report_control"]["wave27_traceability_only_mapping_table"]
    lines = [
        "# Wave-27 findings 1-10 mapping/report-control repair",
        "",
        ("Generated by `scripts/w27_findings110_mapping_repair.py` from the normalized evidence "
         "copies named in `results/focused_command_manifest/W27_FINDINGS110_MAPPING_REPAIR.json`. "
         "This is post hoc reporting discipline, not validation evidence and not an edit of either "
         "external wave-27 report in place."),
        "",
        "## 1. Machine reading of the wave-27 defect",
        "",
        "The independent wave-27 verifier's second nonblocking finding is preserved in the JSON artifact:",
        "",
        f"> {h['authoritative_wave27_nonblocking_finding_2']['exact_text']}",
        "",
        ("Validated against the wave-26 verifier report, the normalized wave-27 finisher report "
         "still fails with exactly:"),
        "",
    ]
    lines += [f"- `{problem}`" for problem in validation["problems"]]
    lines += [
        "",
        (f"The expected findings are `{validation['expected_finding_numbers']}`, the mapped rows are "
         f"`{validation['mapped_finding_numbers']}`, and the missing rows are "
         f"`{validation['missing_finding_numbers']}`. The report has no focused-pytest claim, no exact "
         "pytest command and no machine-generated command-manifest reference. Because there is no "
         "focused-pytest claim, this lane does not reconstruct or invent a historical invocation."),
        "",
        "## 2. Durable successor-report control",
        "",
        ("`scripts/focused_command_manifest.py` now has a `mapping-template` subcommand. It parses a "
         "prior verifier report and emits one row for every numbered nonblocking finding, copying a "
         "pipe-safe exact source excerpt mechanically rather than asking a report writer to hand-align "
         "row numbers. The generated skeleton deliberately carries TODO disposition wording; a successor "
         "report must replace that wording with evidence-backed dispositions, and the durable validator "
         "refuses unresolved TODO placeholders rather than mistaking the skeleton for a finished report. "
         "Mechanical completeness is not semantic adequacy."),
        "",
        "The authoring and checking recipes are:",
        "",
        "```bash",
        "uv run python scripts/focused_command_manifest.py mapping-template \\",
        "  --verifier-report PRIOR_VERIFIER.md --output MAPPING.md",
        "uv run python scripts/focused_command_manifest.py validate \\",
        "  --integration-report INTEGRATION.md --verifier-report PRIOR_VERIFIER.md",
        "```",
        "",
        ("A traceability-only wave-27 table is included below. It passes the strengthened validator because "
         "it maps every prior finding exactly once with exact excerpts. Its status wording says only that "
         "the finisher report left the finding unmapped; it neither closes nor revalidates the underlying "
         "finding. The JSON negative control removes row 1 and is still refused."),
        "",
        table,
        "## 3. Boundary",
        "",
        ("The external wave-27 finisher and verifier reports and the external wave-26 verifier report are "
         "not edited. This control runs no episode, world, model, provider, container, owner action, upload, "
         "publication or broad validation. It does not close wave 26 or wave 27, does not make the wave-27 "
         "finisher report retroactively conformant, and does not adjudicate any underlying finding. The "
         "lane's separate direct execution manifest is focused worker-phase evidence only."),
    ]
    return "\n".join(lines) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs() -> dict[Path, str]:
    h = build()
    bad = [row["id"] for row in h["guards"]["report"] if not row["holds"]]
    if bad:
        raise SystemExit("w27 findings-1-10 mapping repair guard failure: " + ", ".join(bad))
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
        print("w27 findings-1-10 mapping repair: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
