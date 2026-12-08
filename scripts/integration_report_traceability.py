"""Machine control for integration-report traceability omissions (D324, post hoc).

    uv run python scripts/integration_report_traceability.py          # artifact + addendum
    uv run python scripts/integration_report_traceability.py --check  # write nothing; fail if stale
    uv run python scripts/integration_report_traceability.py validate \
        --verifier-report VERIFIER.md --integration-report REPORT.md  # lint a report

The wave-23 verifier found two reporting-discipline defects: the wave-23 integration
report mapped only ten of the eleven numbered wave-22 nonblocking findings, and its
focused-pytest evidence gave counts without the exact command lines. This script makes
both defects machine-visible instead of repairing them by unverifiable prose.

The wave-23 source reports are committed as privacy-normalized evidence copies under
`results/integration_report_traceability/sources/`. Normalization replaces machine home
paths and e-mail-shaped strings only; the findings, tables, hashes, validation status and
command-reporting content are otherwise the report text used here. The original exact
focused-pytest command lines are not reconstructed: the harvested evidence says they were
not present. This control therefore refuses count-only command reporting for future
integration reports and records the wave-23 omission openly.

No episode, world, model, provider, owner decision, upload, publication, tag or pull
request is part of this script. It changes no frozen file or sealed result input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D324"
LANE = "reporting-traceability-measurement-discipline-repair"
SCRIPT = "scripts/integration_report_traceability.py"
SCHEMA = "malha-integration-report-traceability-control/1"
OUT_DIR = ROOT / "results" / "integration_report_traceability"
RECORD = OUT_DIR / "TRACEABILITY.json"
ADDENDUM = ROOT / "docs" / "W23_INTEGRATION_REPORT_TRACEABILITY_ADDENDUM.md"
SOURCE_DIR = OUT_DIR / "sources"
W22_VERIFIER = SOURCE_DIR / "w22_verifier.normalized.md"
W23_INTEGRATION = SOURCE_DIR / "w23_integration.normalized.md"
W23_VERIFIER = SOURCE_DIR / "w23_verifier.normalized.md"
SOURCES = {
    "wave22_verifier_normalized_copy": W22_VERIFIER,
    "wave23_integration_report_normalized_copy": W23_INTEGRATION,
    "wave23_verifier_normalized_copy": W23_VERIFIER,
}
DISPOSITIONS = {
    "preserved_open",
    "improved_not_closed",
    "addressed",
    "obsolete",
    "not_applicable",
    "negative_closure",
    "clarified_boundary",
}
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-/])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")
HOME_PATH = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\?Users\\?)[A-Za-z0-9._\-]+")


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> str:
    return path.read_text()


def heading_section(text: str, needle: str) -> str:
    """Return the markdown section whose heading contains `needle`, case-insensitively."""
    lines = text.splitlines()
    start = None
    level = 0
    wanted = needle.lower()
    for i, line in enumerate(lines):
        if line.startswith("#") and wanted in line.lower():
            start = i + 1
            level = len(line) - len(line.lstrip("#"))
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        line = lines[i]
        if line.startswith("#"):
            here = len(line) - len(line.lstrip("#"))
            if here <= level:
                end = i
                break
    return "\n".join(lines[start:end])


def parse_numbered_findings(verifier_text: str) -> dict[int, str]:
    """Parse the verifier's numbered nonblocking findings, continuations included."""
    section = heading_section(verifier_text, "## Nonblocking findings")
    rows: dict[int, str] = {}
    current = None
    for line in section.splitlines():
        m = re.match(r"^(\d+)\.\s+(.*\S)\s*$", line)
        if m:
            current = int(m.group(1))
            rows[current] = m.group(2).strip()
        elif current is not None and line.startswith((" ", "\t")) and line.strip():
            rows[current] += " " + line.strip()
    return rows


def markdown_table_rows(section: str) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0].isdigit():
            rows.append(cells)
    return rows


def integration_mapping_section(integration_text: str) -> str:
    """The mapping section, accepting the explicit `numbered` wording used by
    wave-24 as well as the original wave-23 heading."""
    return (heading_section(integration_text, "verifier numbered nonblocking findings")
            or heading_section(integration_text, "verifier nonblocking findings"))


def markdown_table_header(section: str) -> list[str]:
    for line in section.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0] in ("#", "number"):
            return cells
    return []


def parse_integration_mapping(integration_text: str) -> list[dict]:
    section = integration_mapping_section(integration_text)
    rows = []
    for cells in markdown_table_rows(section):
        rows.append({
            "number": int(cells[0]),
            "residual": cells[1] if len(cells) > 1 else "",
            "state": cells[2] if len(cells) > 2 else "",
            "cell_count": len(cells),
        })
    return rows


def parse_w23_verifier_mapping(verifier_text: str) -> dict[int, dict]:
    section = heading_section(verifier_text, "Wave-22 numbered nonblocking findings")
    rows = {}
    for cells in markdown_table_rows(section):
        if len(cells) >= 4:
            rows[int(cells[0])] = {
                "wave22_finding_as_mapped_by_wave23_verifier": cells[1],
                "wave23_state_independently_verified": cells[2],
                "wave23_verifier_reading": cells[3],
            }
    return rows


def shell_tokens(line: str) -> list[str]:
    try:
        return shlex.split(line, posix=True)
    except ValueError:
        return []


def pytest_tokens(line: str) -> list[str]:
    """Return tokens when `line` is an exact pytest invocation, else an empty list."""
    tokens = shell_tokens(line.strip().removeprefix("$ ").strip())
    while tokens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S+$", tokens[0]):
        tokens = tokens[1:]
    if len(tokens) >= 2 and tokens[:2] == ["uv", "run"]:
        tokens = tokens[2:]
    if tokens and tokens[0] == "pytest":
        return tokens
    if len(tokens) >= 3 and Path(tokens[0]).name.startswith("python") and tokens[1:3] == ["-m", "pytest"]:
        return tokens
    return []


def extract_exact_pytest_commands(text: str) -> list[str]:
    """Exact pytest invocations in fenced code blocks or inline code spans."""
    commands = []
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence and pytest_tokens(stripped):
            commands.append(stripped.removeprefix("$ ").strip())
    for match in re.finditer(r"`([^`\n]+)`", text):
        candidate = match.group(1).strip()
        if pytest_tokens(candidate):
            commands.append(candidate)
    return list(dict.fromkeys(commands))


def validate_integration_report(integration_text: str, verifier_text: str) -> dict:
    """Validate the two reporting controls against a prior verifier report.

    The control is deliberately narrow: it does not judge whether a disposition is
    scientifically adequate. It requires every numbered nonblocking finding to appear
    exactly once in the mapping table, and it refuses focused-pytest count reporting
    that does not preserve exact test-selecting command lines.
    """
    expected = parse_numbered_findings(verifier_text)
    section = integration_mapping_section(integration_text)
    header = markdown_table_header(section)
    rows = parse_integration_mapping(integration_text)
    numbers = [row["number"] for row in rows]
    has_prior_finding_column = any(
        re.search(r"\b(?:residual|finding)\b", cell, re.IGNORECASE) for cell in header[1:]
    )
    missing = sorted(set(expected) - set(numbers))
    unknown = sorted(set(numbers) - set(expected))
    duplicate = sorted({n for n in numbers if numbers.count(n) > 1})
    malformed = [row["number"] for row in rows if row["cell_count"] < 3 or not row["state"]]
    commands = extract_exact_pytest_commands(integration_text)
    without_selection = [
        command for command in commands
        if "tests/" not in command and "::" not in command
    ]
    claims_focused = bool(re.search(
        r"focused\s+(?:pytest\s+evidence|tests)\s+(?:at|consisted|was|were|:)",
        integration_text,
        re.IGNORECASE,
    ))
    problems = []
    if missing:
        problems.append("numbered_nonblocking_findings_missing_from_mapping")
    if unknown:
        problems.append("unknown_numbered_nonblocking_finding_rows")
    if duplicate:
        problems.append("duplicate_numbered_nonblocking_finding_rows")
    if malformed:
        problems.append("malformed_numbered_nonblocking_finding_rows")
    if rows and not has_prior_finding_column:
        problems.append("numbered_nonblocking_mapping_lacks_prior_finding_column")
    if claims_focused and not commands:
        problems.append("focused_pytest_evidence_lacks_exact_command_lines")
    if without_selection:
        problems.append("focused_pytest_command_lacks_test_selection")
    return {
        "expected_finding_numbers": sorted(expected),
        "mapped_finding_numbers": numbers,
        "missing_finding_numbers": missing,
        "unknown_finding_numbers": unknown,
        "duplicate_finding_numbers": duplicate,
        "malformed_finding_numbers": malformed,
        "mapping_header": header,
        "mapping_has_prior_finding_column": has_prior_finding_column,
        "focused_pytest_evidence_is_claimed": claims_focused,
        "exact_pytest_commands": commands,
        "exact_pytest_commands_without_test_selection": without_selection,
        "problems": problems,
        "holds": not problems,
    }


def focused_log_sentence(text: str) -> str:
    for line in text.splitlines():
        if "harvested the integrator's focused logs" in line:
            return line.strip()
    raise KeyError("wave-23 verifier focused-log sentence")


def control_self_test() -> dict:
    verifier = "## Nonblocking findings\n\n1. First residual.\n2. Second residual.\n\n## Bottom line\n"
    good_rows = (
        "## Wave verifier nonblocking findings: state\n\n"
        "| # | residual | state |\n|---|---|---|\n"
        "| 1 | First residual | Still open. |\n"
        "| 2 | Second residual | Addressed without closure evidence. |"
    )
    good = (
        good_rows
        + "\n\nFocused pytest evidence consisted of:\n\n```text\n"
        + "uv run pytest tests/test_example.py -q\n```\n"
    )
    missing = (
        "## Wave verifier nonblocking findings: state\n\n"
        "| # | residual | state |\n|---|---|---|\n"
        "| 1 | First residual | Still open. |\n\n"
        "Focused pytest evidence consisted of: 2 passed.\n"
    )
    no_finding_column = (
        "## Wave verifier numbered nonblocking findings\n\n"
        "| # | state at this integration head | reading |\n|---|---|---|\n"
        "| 1 | First residual is still open. | honest state |\n"
        "| 2 | Second residual is addressed. | honest state |\n\n"
        "Focused pytest evidence consisted of:\n\n```text\n"
        "uv run pytest tests/test_example.py -q\n```\n"
    )
    good_result = validate_integration_report(good, verifier)
    missing_result = validate_integration_report(missing, verifier)
    no_finding_column_result = validate_integration_report(no_finding_column, verifier)
    return {
        "complete_mapping_with_exact_command_passes": good_result["holds"] is True,
        "missing_findings_are_refused": missing_result["missing_finding_numbers"] == [2],
        "count_only_focused_pytest_is_refused":
            "focused_pytest_evidence_lacks_exact_command_lines" in missing_result["problems"],
        "state_only_mapping_is_refused":
            "numbered_nonblocking_mapping_lacks_prior_finding_column"
            in no_finding_column_result["problems"],
    }


def privacy_shape_scan() -> dict:
    rows = {}
    for name, path in SOURCES.items():
        text = read(path)
        rows[name] = {
            "email_shape_count": len(EMAIL.findall(text)),
            "machine_home_path_count": len(HOME_PATH.findall(text)),
        }
    return rows


def omitted_finding_correction(w22_text: str, w23_verifier_text: str) -> dict:
    """The one row the wave-23 integration report omitted.

    Rows already present are not re-adjudicated here: the control checks numbered-row
    presence, not whether a paraphrased residual is substantively correct. That limit is
    explicit rather than silently turning this addendum into a new verifier verdict.
    """
    expected = parse_numbered_findings(w22_text)
    mapped = parse_w23_verifier_mapping(w23_verifier_text)
    number = 11
    state = mapped.get(number, {})
    return {
        "finding_number": number,
        "wave22_finding_exact_text": expected[number],
        **state,
    }


def input_rows() -> dict:
    return {
        name: {
            "path": rel(path),
            "sha256": sha256_file(path),
            "privacy_normalization": (
                "machine home paths are replaced by `<normalized-home>` and e-mail-shaped "
                "strings by `[email-redacted]`; no finding, mapping, validation status or "
                "command-reporting sentence is rewritten by that normalization"
            ),
        }
        for name, path in SOURCES.items()
    }


def guard_report(h: dict) -> list[dict]:
    expected = parse_numbered_findings(read(W22_VERIFIER))
    correction = h["wave23_retrospective_correction"]["omitted_finding_11"]
    privacy = h["privacy_shape_scan"]
    guards = [
        ("wave22_verifier_has_eleven_contiguous_numbered_findings",
         sorted(expected) == list(range(1, 12)),
         "the input parse sees findings 1 through 11 exactly"),
        ("original_report_validation_reproduces_the_omission",
         h["original_wave23_integration_validation"]["missing_finding_numbers"] == [11],
         "the committed wave-23 integration copy omits only numbered finding 11 from the mapping"),
        ("original_report_has_no_exact_focused_pytest_commands",
         h["original_wave23_integration_validation"]["exact_pytest_commands"] == []
         and "focused_pytest_evidence_lacks_exact_command_lines"
         in h["original_wave23_integration_validation"]["problems"],
         "the count-only focused-pytest reporting defect is machine-visible"),
        ("omitted_finding_11_correction_is_explicit",
         correction["finding_number"] == 11
         and bool(correction.get("wave23_state_independently_verified")),
         "the correction supplies the omitted eleventh row without re-adjudicating rows already present"),
        ("finding_11_is_explicitly_addressed_or_obsolete_not_dropped",
         "apparently addressed/obsolete" in correction["wave23_verifier_reading"],
         "the eleventh wave-22 finding is named rather than silently omitted"),
        ("focused_pytest_absence_is_not_backfilled",
         h["wave23_retrospective_correction"]["focused_pytest_commands"]["no_backfill"] is True,
         "the missing original command lines remain absent rather than invented"),
        ("control_negative_and_positive_self_tests_hold",
         all(h["control_self_test"].values()),
         "the validator accepts a complete synthetic report and refuses omission/count-only mutations"),
        ("normalized_sources_have_no_email_or_machine_home_shapes",
         all(row["email_shape_count"] == 0 and row["machine_home_path_count"] == 0
             for row in privacy.values()),
         "the evidence copies do not reintroduce privacy-shape findings"),
    ]
    return [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards]


def build() -> dict:
    w22_text = read(W22_VERIFIER)
    integration_text = read(W23_INTEGRATION)
    w23_verifier_text = read(W23_VERIFIER)
    validation = validate_integration_report(integration_text, w22_text)
    correction = omitted_finding_correction(w22_text, w23_verifier_text)
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "status": "post_hoc_reporting_control",
        "what": (
            "machine traceability control for numbered verifier-finding mappings and exact "
            "focused-pytest command lines in integration reports"
        ),
        "inputs": input_rows(),
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
            "original_wave23_report_edited_in_place": False,
            "original_focused_pytest_commands_backfilled": False,
        },
        "control_contract": {
            "numbered_findings": {
                "rule": "every numbered nonblocking finding in the prior verifier report must appear exactly once in the integration report mapping, in a table that carries an explicit prior-finding/residual column rather than only state prose",
                "unknown_or_duplicate_rows_are_defects": True,
                "machine_does_not_judge_scientific_adequacy_of_a_disposition": True,
                "recommended_dispositions": sorted(DISPOSITIONS),
            },
            "focused_pytest_commands": {
                "rule": "when focused pytest evidence is claimed, preserve the exact executable command lines with test-file or node selection",
                "counts_without_commands_are_insufficient": True,
                "a_red_command_must_be_reported_as_red_not_omitted": True,
                "if_no_focused_tests_were_run_the_report_must_say_no_commands_exist": True,
            },
        },
        "original_wave23_integration_validation": validation,
        "wave23_retrospective_correction": {
            "omitted_finding_11": correction,
            "rows_already_present_are_not_re_adjudicated": True,
            "focused_pytest_commands": {
                "original_exact_commands_present_in_integration_report": bool(validation["exact_pytest_commands"]),
                "no_backfill": True,
                "wave23_verifier_evidence_sentence": focused_log_sentence(w23_verifier_text),
                "disposition": (
                    "the original exact command lines are not recoverable from the evidence copies "
                    "used here; they are not reconstructed or invented"
                ),
            },
        },
        "control_self_test": control_self_test(),
        "privacy_shape_scan": privacy_shape_scan(),
        "limits": [
            "the validator checks traceability completeness and command preservation, not whether a mapping is substantively correct",
            "the wave-23 correction is an addendum in this repository; the external integration report is not edited in place",
            "normalized report copies are evidence inputs for reporting control, not fresh validation evidence",
            "the original exact focused-pytest commands remain absent because no evidence copy contains them",
        ],
    }
    h["guards"] = {
        "report": guard_report(h),
        "route": "a failed guard requires a dated decision entry and regeneration, not silent prose repair",
    }
    return h


def md_escape(text: str) -> str:
    return text.replace("|", "\\|")


def addendum_md(h: dict) -> str:
    validation = h["original_wave23_integration_validation"]
    focused = h["wave23_retrospective_correction"]["focused_pytest_commands"]
    lines = [
        "# Wave-23 integration report traceability addendum",
        "",
        ("Generated by `scripts/integration_report_traceability.py` from the privacy-normalized "
         "report copies named in `results/integration_report_traceability/TRACEABILITY.json`. "
         "This is post hoc reporting discipline, not validation evidence and not an edit of the "
         "external wave-23 integration report in place."),
        "",
        "## 1. Machine-reproduced defects",
        "",
        (f"The original integration-report mapping is missing numbered wave-22 findings "
         f"`{validation['missing_finding_numbers']}`. It has "
         f"{len(validation['exact_pytest_commands'])} exact pytest command lines while claiming "
         "focused pytest evidence. The validator records these problems as "
         f"`{validation['problems']}`."),
        "",
        ("The correction below supplies the omitted eleventh row from the committed normalized "
         "wave-22 and wave-23 verifier report parses. Rows already present in the integration "
         "report are not re-adjudicated by this machine control:"),
        "",
        "| # | wave-22 finding | wave-23 state independently verified | wave-23 verifier reading |",
        "|---:|---|---|---|",
    ]
    row = h["wave23_retrospective_correction"]["omitted_finding_11"]
    lines.append(
        f"| {row['finding_number']} | {md_escape(row['wave22_finding_exact_text'])} | "
        f"{md_escape(row['wave23_state_independently_verified'])} | "
        f"{md_escape(row['wave23_verifier_reading'])} |"
    )
    lines += [
        "",
        "## 2. Exact focused-pytest command lines are not backfilled",
        "",
        ("The original command lines are absent. The authoritative evidence sentence preserved "
         "in the normalized wave-23 verifier copy is:"),
        "",
        f"> {focused['wave23_verifier_evidence_sentence']}",
        "",
        ("Because neither the integration report nor that harvested evidence contains the exact "
         "invocations, this addendum does not reconstruct them. Counts are not command lines, and "
         "inventing a plausible command would be false provenance. Future integration reports "
         "claiming focused pytest evidence must preserve exact invocations such as a code-block "
         "line beginning `uv run pytest tests/...` or an exact `python -m pytest tests/...` "
         "invocation, including failing selections when a selection failed."),
        "",
        "## 3. Future machine control",
        "",
        "- every numbered nonblocking finding in the prior verifier report must appear exactly once in the integration-report mapping;",
        "- the mapping must carry an explicit prior-finding/residual column; state prose alone is not traceability;",
        "- unknown, duplicate, malformed or missing numbered rows are defects;",
        "- focused-pytest counts without exact test-selecting command lines are defects;",
        "- if no focused tests were run, the report must say so rather than imply count evidence;",
        "- the machine checks completeness and preservation only; a person still judges whether each disposition is substantively correct.",
        "",
        "## 4. Boundary",
        "",
        ("This addendum does not make the wave-23 tree green, does not repair either blocking "
         "test failure named by the wave-23 verifier, does not validate a later head, and does "
         "not edit frozen files or sealed inputs. The privacy-normalized source copies replace "
         "machine home paths and e-mail-shaped strings only; the guard artifact scans them for "
         "those shapes."),
    ]
    return "\n".join(lines) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = build()
    if guarded:
        bad = [row["id"] for row in h["guards"]["report"] if not row["holds"]]
        if bad:
            raise SystemExit("integration-report traceability guard failure: " + ", ".join(bad))
    return {RECORD: _json(h), ADDENDUM: addendum_md(h)}


def validate_cli(report: Path, verifier: Path) -> int:
    result = validate_integration_report(read(report), read(verifier))
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["holds"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command")
    val = sub.add_parser("validate", help="lint one integration report against one prior verifier report")
    val.add_argument("--integration-report", type=Path, required=True)
    val.add_argument("--verifier-report", type=Path, required=True)
    ap.add_argument("--check", action="store_true", help="write nothing; fail if a committed output differs")
    args = ap.parse_args(argv)
    if args.command == "validate":
        return validate_cli(args.integration_report, args.verifier_report)
    outs = outputs()
    if args.check:
        stale = [rel(path) for path, text in outs.items() if not path.exists() or path.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("integration-report traceability: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
