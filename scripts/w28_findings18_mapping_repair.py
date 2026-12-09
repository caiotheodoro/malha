"""Wave-28 findings 1-8 mapping/report-control repair (D372, post hoc).

    uv run python scripts/w28_findings18_mapping_repair.py          # artifact + document
    uv run python scripts/w28_findings18_mapping_repair.py --check  # write nothing
    uv run python scripts/w28_findings18_mapping_repair.py --check-report REPORT.md

The wave-28 verifier's third nonblocking finding repeats the wave-27 reporting-control
defect one wave later: the wave-28 finisher report fails `focused_command_manifest.py
validate` because the eight numbered nonblocking findings of the wave-27 verifier report
are unmapped. D366 preserved the earlier failure and added a mapping-template generator,
but its retrospective table said only "unmapped" for every row.

This control makes the wave-27 findings 1-8 mapping pass the durable validator for a
stated reason: every row carries the exact source excerpt and the disposition the
independent wave-28 verifier itself recorded for that finding, copied mechanically from
its disposition table. Nothing is closed, revalidated or re-observed here. The historical
finisher report is not made retroactively conformant; if no normalized copy of it is
committed, its failure is carried by the verifier's exact words only and is not re-run
or reconstructed. `--check-report` lints a successor finisher report against the
committed wave-28 verifier copy before it is sent.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import focused_command_manifest as FCM

DECISION = "D372"
LANE = "focusedmanifest-findings18-mapping-repair"
SCRIPT = "scripts/w28_findings18_mapping_repair.py"
SCHEMA = "malha-w28-findings18-mapping-repair/1"
OUT_DIR = ROOT / "results" / "focused_command_manifest"
SOURCE_DIR = OUT_DIR / "sources"
W28_INTEGRATION = SOURCE_DIR / "w28_integration.normalized.md"
W28_VERIFIER = SOURCE_DIR / "w28_verifier.normalized.md"
W27_VERIFIER = SOURCE_DIR / "w27_verifier.normalized.md"
RECORD = OUT_DIR / "W28_FINDINGS18_MAPPING_REPAIR.json"
DOC = ROOT / "docs" / "W28_FINDINGS18_MAPPING_REPAIR.md"
W29_WORKER_RUN = OUT_DIR / "W29_WORKER_FOCUSED_RUN.json"

DISPOSITION_HEADING = "## Disposition of the wave-27 nonblocking findings"
PROBLEM = "numbered_nonblocking_findings_missing_from_mapping"
STATE_PREFIX = "Independent wave-28 verifier state: "
READING = (
    "Quoted from the wave-28 verifier's disposition table row \"{label}\"; "
    "this lane re-observed nothing and closes nothing."
)
TODO_STATUS = "TODO — replace with an evidence-backed disposition"
TODO_READING = "TODO — state what this report did or did not do; do not close the finding without evidence"
NORMALIZATION = "machine home path prefixes are replaced by `$HOME` and e-mail-shaped strings by `[email-redacted]`"


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def read(path: Path) -> str:
    return path.read_text()


def parse_verifier_dispositions(verifier_text: str) -> dict[int, dict]:
    """Read the verifier's own per-finding disposition table; `6–8.` rows cover a range."""
    section = FCM.heading_section(verifier_text, DISPOSITION_HEADING)
    rows: dict[int, dict] = {}
    for line in section.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 2:
            continue
        m = re.match(r"^(\d+)(?:\s*[–-]\s*(\d+))?\.\s+(.*\S)$", cells[0])
        if not m:
            continue
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        for number in range(first, last + 1):
            if number in rows:
                raise ValueError(f"verifier disposition table covers finding {number} twice")
            rows[number] = {"label": cells[0], "state": cells[1]}
    return rows


def disposition_mapping_table(prior_verifier_text: str, dispositions: dict[int, dict]) -> str:
    """Exact-excerpt mapping whose status cells are the independent verifier's own words."""
    findings = FCM.parse_numbered_findings(prior_verifier_text)
    if sorted(findings) != sorted(dispositions):
        raise ValueError(
            "verifier disposition table does not cover the prior findings exactly: "
            f"findings {sorted(findings)}, dispositions {sorted(dispositions)}"
        )
    lines = [
        "## Wave verifier numbered nonblocking findings",
        "",
        "| # | exact source excerpt | status | reading |",
        "|---:|---|---|---|",
    ]
    for number in sorted(findings):
        row = dispositions[number]
        lines.append(
            f"| {number} | {FCM.exact_source_excerpt(findings[number])} | "
            f"{STATE_PREFIX}{row['state']} | {READING.format(label=row['label'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def without_mapping_row(table: str, number: int) -> str:
    prefix = f"| {number} |"
    return "\n".join(line for line in table.splitlines() if not line.startswith(prefix)) + "\n"


def summary(validation: dict) -> dict:
    return {
        "holds": validation["holds"],
        "validator_problems": validation["problems"],
        "expected_finding_numbers": validation["expected_finding_numbers"],
        "mapped_finding_numbers": validation["mapped_finding_numbers"],
        "missing_finding_numbers": validation["missing_finding_numbers"],
        "rows_without_exact_source_excerpt": validation["rows_without_exact_source_excerpt"],
        "rows_with_template_placeholder": validation["rows_with_template_placeholder"],
    }


def finisher_reading(w27_verifier_text: str) -> dict:
    """Validate the wave-28 finisher report only if a normalized copy is committed."""
    if not W28_INTEGRATION.is_file():
        return {
            "normalized_copy_committed": False,
            "path_reserved_for_a_normalized_copy": rel(W28_INTEGRATION),
            "validator_rerun_on_finisher_report": False,
            "failure_evidence": "the independent wave-28 verifier's exact words only",
            "reconstructed_or_invented": False,
        }
    text = read(W28_INTEGRATION)
    validation = FCM.validate_integration_report(text, w27_verifier_text, manifest_base=ROOT)
    return {
        "normalized_copy_committed": True,
        "path": rel(W28_INTEGRATION),
        "sha256": FCM.sha256_file(W28_INTEGRATION),
        "validator_rerun_on_finisher_report": True,
        "email_shape_count": len(FCM.EMAIL.findall(text)),
        "machine_home_path_count": len(FCM.MACHINE_HOME.findall(text)),
        "reconstructed_or_invented": False,
        **summary(validation),
    }


def build() -> dict:
    w27_text = read(W27_VERIFIER)
    w28_text = read(W28_VERIFIER)
    findings27 = FCM.parse_numbered_findings(w27_text)
    findings28 = FCM.parse_numbered_findings(w28_text)
    dispositions = parse_verifier_dispositions(w28_text)
    table = disposition_mapping_table(w27_text, dispositions)
    positive = FCM.validate_integration_report(table, w27_text, manifest_base=ROOT)
    negative = FCM.validate_integration_report(without_mapping_row(table, 1), w27_text, manifest_base=ROOT)
    skeleton = FCM.mapping_template_markdown(w28_text, status=TODO_STATUS, reading=TODO_READING)
    pending = FCM.validate_integration_report(skeleton, w28_text, manifest_base=ROOT)
    finding3 = findings28.get(3, "")
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "status": "wave27_findings_1_8_mapped_with_verifier_quoted_dispositions_historical_report_not_repaired",
        "what": (
            "machine control for the wave-28 missing numbered-findings mapping: the verifier's "
            "finding is pinned, the wave-27 findings 1-8 are mapped exactly once with exact source "
            "excerpts and the wave-28 verifier's own recorded dispositions, and the successor "
            "wave-29 report gets a pre-generated skeleton plus a one-command lint"
        ),
        "inputs": {
            "wave27_verifier_normalized_copy_existing_evidence": {
                "path": rel(W27_VERIFIER),
                "sha256": FCM.sha256_file(W27_VERIFIER),
                "normalization": "existing normalized evidence copy committed for D366",
            },
            "wave28_verifier_normalized_copy": {
                "path": rel(W28_VERIFIER),
                "sha256": FCM.sha256_file(W28_VERIFIER),
                "normalization": NORMALIZATION,
            },
            "durable_validator_program": {
                "path": FCM.SCRIPT,
                "sha256": FCM.sha256_file(ROOT / FCM.SCRIPT),
                "normalization": "not applicable",
            },
        },
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
            "durable_validator_edited_or_weakened": False,
            "external_reports_edited_in_place": False,
            "wave28_finisher_report_made_retroactively_conformant": False,
            "underlying_wave27_findings_closed_or_revalidated_by_this_lane": False,
            "verifier_dispositions_re_observed_by_this_lane": False,
        },
        "authoritative_wave28_nonblocking_finding_3": {
            "exact_text": finding3,
            "sha256": FCM.sha256_text(finding3),
        },
        "authoritative_wave28_disposition_of_wave27_finding_2": dispositions.get(2, {}),
        "wave28_finisher_report": finisher_reading(w27_text),
        "wave27_findings_mapping": {
            "expected_wave27_nonblocking_findings": sorted(findings27),
            "verifier_disposition_rows": {str(n): dispositions[n] for n in sorted(dispositions)},
            "mapping_table": table,
            "mapping_table_sha256": FCM.sha256_text(table),
            "positive_control": summary(positive),
            "negative_control_row1_removed": summary(negative),
            "why_it_passes": (
                "each wave-27 finding is mapped exactly once, with an exact source excerpt and a "
                "status that is the wave-28 verifier's own recorded disposition; no placeholder, "
                "no paraphrase and no disposition authored by this lane"
            ),
        },
        "successor_wave29_report_control": {
            "prior_verifier": rel(W28_VERIFIER),
            "expected_wave28_nonblocking_findings": sorted(findings28),
            "authoring_skeleton": skeleton,
            "authoring_skeleton_sha256": FCM.sha256_text(skeleton),
            "skeleton_is_refused_until_filled": summary(pending),
            "lint_recipe": f"uv run python {SCRIPT} --check-report WAVE29_FINISHER_REPORT.md",
            "semantic_boundary": (
                "the skeleton supplies exact excerpts and completeness only; the finisher must "
                "replace every TODO with an evidence-backed disposition, and a person still judges "
                "whether a disposition is adequate"
            ),
        },
        "worker_focused_execution_manifest_reference": {
            "path": rel(W29_WORKER_RUN),
            "relationship": (
                "standalone direct-execution evidence validated by the owning test file; not hashed "
                "here because it is produced by running that same test file"
            ),
        },
        "privacy_shape_scan": {
            "wave28_verifier_normalized_copy": {
                "email_shape_count": len(FCM.EMAIL.findall(w28_text)),
                "machine_home_path_count": len(FCM.MACHINE_HOME.findall(w28_text)),
            },
            "wave27_findings_mapping_table": {
                "email_shape_count": len(FCM.EMAIL.findall(table)),
                "machine_home_path_count": len(FCM.MACHINE_HOME.findall(table)),
            },
        },
        "limits": [
            "the wave-28 finisher report is external and stays nonconformant as written; this is not a retroactive repair of it",
            "when no normalized finisher copy is committed, its failure is known here only from the verifier's words",
            "dispositions are the wave-28 verifier's, copied mechanically; this lane re-observed none of them",
            "the control validates machine traceability, not whether a disposition is adequate",
            "no wave, finding, release layer, reproduction debt or owner decision is closed",
        ],
    }
    h["guards"] = {"report": guard_report(h), "route": "a failed guard requires regeneration by the owning program"}
    return h


def guard_report(h: dict) -> list[dict]:
    finding3 = h["authoritative_wave28_nonblocking_finding_3"]["exact_text"]
    row2 = h["authoritative_wave28_disposition_of_wave27_finding_2"]
    finisher = h["wave28_finisher_report"]
    mapping = h["wave27_findings_mapping"]
    successor = h["successor_wave29_report_control"]
    pending = successor["skeleton_is_refused_until_filled"]
    boundary = h["execution_boundary"]
    expected27 = mapping["expected_wave27_nonblocking_findings"]
    expected28 = successor["expected_wave28_nonblocking_findings"]
    guards = [
        (
            "wave28_nonblocking_finding_3_is_pinned",
            "fails the repo's own traceability control" in finding3 and "prior findings 1–8 unmapped" in finding3,
            "the artifact is anchored in the independent verifier's exact nonblocking finding",
        ),
        (
            "verifier_names_the_exact_problem_class_and_range",
            PROBLEM in row2.get("state", "") and "(1–8)" in row2.get("state", ""),
            "the durable problem class and the missing set come from the verifier, not from this lane",
        ),
        (
            "wave27_findings_are_exactly_1_through_8",
            expected27 == list(range(1, 9)),
            "the mapped set is the set the verifier named",
        ),
        (
            "finisher_report_failure_is_preserved_or_declared_unavailable",
            (
                finisher["normalized_copy_committed"] is False
                and finisher["validator_rerun_on_finisher_report"] is False
            ) or (
                finisher.get("validator_problems") == [PROBLEM]
                and finisher.get("missing_finding_numbers") == expected27
                and finisher.get("email_shape_count") == 0
                and finisher.get("machine_home_path_count") == 0
            ),
            "the historical report is either re-read red for exactly this class or not re-read at all; never invented",
        ),
        (
            "every_wave27_finding_has_one_verifier_disposition",
            sorted(int(n) for n in mapping["verifier_disposition_rows"]) == expected27
            and all(row["state"] and "|" not in row["state"] for row in mapping["verifier_disposition_rows"].values()),
            "no disposition is authored here; each is a row of the verifier's table",
        ),
        (
            "mapping_passes_the_unmodified_durable_validator",
            mapping["positive_control"]["holds"] is True
            and mapping["positive_control"]["validator_problems"] == []
            and mapping["positive_control"]["mapped_finding_numbers"] == expected27
            and mapping["positive_control"]["rows_with_template_placeholder"] == []
            and mapping["positive_control"]["rows_without_exact_source_excerpt"] == [],
            "complete, exact-excerpt, placeholder-free mapping of findings 1-8",
        ),
        (
            "dropping_one_row_is_still_refused",
            mapping["negative_control_row1_removed"]["holds"] is False
            and mapping["negative_control_row1_removed"]["missing_finding_numbers"] == [1]
            and PROBLEM in mapping["negative_control_row1_removed"]["validator_problems"],
            "the pass is not obtained by weakening the missing-finding control",
        ),
        (
            "successor_skeleton_covers_wave28_findings_and_is_refused_unfilled",
            expected28 == list(range(1, len(expected28) + 1))
            and len(expected28) > 0
            and pending["holds"] is False
            and pending["mapped_finding_numbers"] == expected28
            and pending["rows_with_template_placeholder"] == expected28
            and pending["validator_problems"] == ["numbered_finding_mapping_contains_template_placeholder"],
            "the wave-29 finisher has a complete skeleton that cannot pass as a finished report",
        ),
        (
            "committed_text_has_no_email_or_machine_home_shapes",
            all(
                row["email_shape_count"] == 0 and row["machine_home_path_count"] == 0
                for row in h["privacy_shape_scan"].values()
            ),
            "committed evidence copies do not reintroduce privacy shapes",
        ),
        (
            "boundaries_are_explicit",
            not any(boundary.values()),
            "traceability repair is not disguised as validation, closure or a rewritten report",
        ),
    ]
    return [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards]


def doc_md(h: dict) -> str:
    finisher = h["wave28_finisher_report"]
    mapping = h["wave27_findings_mapping"]
    successor = h["successor_wave29_report_control"]
    lines = [
        "# Wave-28 findings 1-8 mapping/report-control repair",
        "",
        (f"Generated by `{SCRIPT}` from the normalized evidence copies named in "
         f"`{rel(RECORD)}`. This is post hoc reporting discipline, not validation evidence and "
         "not an edit of any external report."),
        "",
        "## 1. The defect",
        "",
        "The independent wave-28 verifier's third nonblocking finding:",
        "",
        f"> {h['authoritative_wave28_nonblocking_finding_3']['exact_text']}",
        "",
        "Its disposition of wave-27 finding 2 names the problem class:",
        "",
        f"> {h['authoritative_wave28_disposition_of_wave27_finding_2']['state']}",
        "",
    ]
    if finisher["normalized_copy_committed"]:
        lines += [
            (f"The normalized wave-28 finisher report at `{finisher['path']}` was re-read by the durable "
             f"validator: problems `{finisher['validator_problems']}`, missing rows "
             f"`{finisher['missing_finding_numbers']}`."),
        ]
    else:
        lines += [
            ("No normalized copy of the wave-28 finisher report is committed, so the validator was "
             "not re-run on it here. The failure is carried by the verifier's exact words above; "
             "nothing about the report is reconstructed or invented. A normalized copy placed at "
             f"`{finisher['path_reserved_for_a_normalized_copy']}` is re-read by this program and "
             "must fail for exactly this class."),
        ]
    lines += [
        "",
        "## 2. Wave-27 findings 1-8, mapped",
        "",
        ("Each row carries an exact excerpt of the wave-27 verifier finding and the disposition the "
         "wave-28 verifier recorded for it, copied mechanically from its disposition table. The table "
         "passes the unmodified durable validator "
         f"(problems `{mapping['positive_control']['validator_problems']}`); removing row 1 is still "
         f"refused with `{mapping['negative_control_row1_removed']['validator_problems']}`. This lane "
         "re-observed none of the dispositions and neither closes nor revalidates any finding. The "
         "wave-28 finisher report itself stays nonconformant as written."),
        "",
        mapping["mapping_table"],
        "## 3. Wave-29 finisher report",
        "",
        (f"The successor report must map the wave-28 verifier's findings "
         f"`{successor['expected_wave28_nonblocking_findings']}`. The skeleton below is generated from "
         f"`{successor['prior_verifier']}`; the validator refuses it until every TODO is replaced "
         f"(`{successor['skeleton_is_refused_until_filled']['validator_problems']}`). "
         "Mechanical completeness is not semantic adequacy."),
        "",
        "```bash",
        successor["lint_recipe"],
        "```",
        "",
        successor["authoring_skeleton"],
        "## 4. Boundary",
        "",
        ("No external report and no frozen or sealed file is edited, and the durable validator is "
         "unchanged. This control runs no episode, world, model, provider, container, owner action, "
         "upload, publication or broad validation, and closes no wave, finding, release layer or "
         "reproduction debt. The lane's direct execution manifest is focused worker-phase evidence only."),
    ]
    return "\n".join(lines) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs() -> dict[Path, str]:
    h = build()
    bad = [row["id"] for row in h["guards"]["report"] if not row["holds"]]
    if bad:
        raise SystemExit("w28 findings-1-8 mapping repair guard failure: " + ", ".join(bad))
    return {RECORD: _json(h), DOC: doc_md(h)}


def check_report_cli(report: Path) -> int:
    """Lint one successor finisher report against the committed wave-28 verifier copy."""
    result = FCM.validate_integration_report(read(report), read(W28_VERIFIER), manifest_base=ROOT)
    print(json.dumps(summary(result), indent=1, sort_keys=True))
    return 0 if result["holds"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail if a committed output differs")
    ap.add_argument("--check-report", type=Path, help="lint a successor finisher report against the wave-28 verifier")
    args = ap.parse_args(argv)
    if args.check_report:
        return check_report_cli(args.check_report)
    outs = outputs()
    if args.check:
        stale = [rel(path) for path, text in outs.items() if not path.exists() or path.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("w28 findings-1-8 mapping repair: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
