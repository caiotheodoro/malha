"""Durable focused-command manifests and verifier-finding traceability controls (D332, post hoc).

    uv run python scripts/focused_command_manifest.py          # artifact + addendum
    uv run python scripts/focused_command_manifest.py --check  # write nothing; fail if stale
    uv run python scripts/focused_command_manifest.py validate \
        --integration-report REPORT.md --verifier-report VERIFIER.md
    uv run python scripts/focused_command_manifest.py normalize --input IN.md --output OUT.md
    uv run python scripts/focused_command_manifest.py record --output MANIFEST.json \
        --label LABEL -- python -m pytest -q tests/test_x.py
    uv run python scripts/focused_command_manifest.py snippet --manifest MANIFEST.json \
        --output FOCUSED_EVIDENCE.md
    uv run python scripts/focused_command_manifest.py mapping-template \
        --verifier-report VERIFIER.md --output MAPPING.md

The wave-24 verifier found that the wave-24 integration report's numbered mapping was
misaligned with the wave-23 verifier's findings. The same reporting surface showed why
exact commands need machine handling: the focused pytest command was present, but split
over shell continuation lines, so a line-oriented control could not reliably treat it as
one executable selection.

This script makes the durable contract explicit. A report claiming focused pytest evidence
must either preserve exact pytest invocations (continuations reconstructed as shell logical
lines) or cite a schema-conformant machine-generated command manifest. A numbered-finding
mapping must cover the prior verifier's findings exactly once, must not invent unknown row
numbers, and must carry an exact source excerpt from the finding it claims to map. Token
overlap is also reported as a mechanical misalignment tripwire; it is not a scientific
adjudication.

The external wave-24 reports are not edited. Privacy-normalized evidence copies are committed
under `results/focused_command_manifest/sources/`; normalization replaces machine home paths
and e-mail-shaped strings only. The wave-23 verifier input is the existing normalized copy
committed for D324. No frozen file, sealed result input, episode, model, provider, owner
decision, upload, publication, tag or pull request is part of this control.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D332"
LANE = "focusedcommand-manifest-traceability-closure"
SCRIPT = "scripts/focused_command_manifest.py"
SCHEMA = "malha-focused-command-traceability-control/1"
MANIFEST_SCHEMA = "malha-focused-command-manifest/1"
OUT_DIR = ROOT / "results" / "focused_command_manifest"
SOURCE_DIR = OUT_DIR / "sources"
RECORD = OUT_DIR / "CONTROL.json"
WORKER_RUN = OUT_DIR / "WORKER_FOCUSED_RUN.json"
ADDENDUM = ROOT / "docs" / "W24_FOCUSED_COMMAND_MANIFEST_ADDENDUM.md"
W24_INTEGRATION = SOURCE_DIR / "w24_integration.normalized.md"
W24_VERIFIER = SOURCE_DIR / "w24_verifier.normalized.md"
W23_VERIFIER = ROOT / "results" / "integration_report_traceability" / "sources" / "w23_verifier.normalized.md"
SOURCES = {
    "wave24_integration_report_normalized_copy": W24_INTEGRATION,
    "wave24_verifier_normalized_copy": W24_VERIFIER,
    "wave23_verifier_normalized_copy_d324": W23_VERIFIER,
}
OVERLAP_THRESHOLD = 0.15

EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-/])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")
HOME_PREFIX = re.compile(r"(?<![A-Za-z0-9$])/(?:home|Users)/[A-Za-z0-9._\-]+")
MACHINE_HOME = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\?Users\\?)[A-Za-z0-9._\-]+")
STOPWORDS = {
    "the", "and", "for", "are", "not", "with", "this", "that", "remains", "remain",
    "still", "wave", "report", "integration", "verifier", "evidence", "exact", "head",
    "because", "does", "did", "has", "have", "was", "were", "from", "into", "only",
    "its", "their", "they", "them", "but", "out", "now", "all", "one", "two", "ten",
    "yet", "than", "then", "there", "here", "these", "those", "when", "while", "which",
}


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def read(path: Path) -> str:
    return path.read_text()


def normalize_report_text(text: str) -> str:
    """Privacy-normalize a report copy without changing findings, tables or command structure."""
    text = EMAIL.sub("[email-redacted]", text)
    return HOME_PREFIX.sub("$HOME", text)


def normalize_cli(input_path: Path, output_path: Path) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(normalize_report_text(read(input_path)))
    print(f"wrote {output_path}")
    return 0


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


def parse_integration_mapping(integration_text: str) -> list[dict]:
    section = heading_section(integration_text, "verifier numbered nonblocking findings")
    if not section:
        section = heading_section(integration_text, "verifier nonblocking findings")
    rows = []
    for cells in markdown_table_rows(section):
        rows.append({
            "number": int(cells[0]),
            "cells": cells[1:],
            "body": " ".join(cells[1:]),
            "cell_count": len(cells),
        })
    return rows


def whitespace_normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def content_tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9]{3,}", text.lower())
        if token not in STOPWORDS
    }


def overlap(expected: str, mapped: str) -> dict:
    source = content_tokens(expected)
    row = content_tokens(mapped)
    shared = sorted(source & row)
    return {
        "score": round(len(shared) / len(source), 3) if source else 0.0,
        "shared_tokens": shared,
        "source_token_count": len(source),
    }


def shell_tokens(line: str) -> list[str]:
    try:
        return shlex.split(line, posix=True)
    except ValueError:
        return []


def pytest_invocation(tokens: list[str]) -> str | None:
    """Return the executable kind for a pytest invocation, else None."""
    while tokens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S+$", tokens[0]):
        tokens = tokens[1:]
    if len(tokens) >= 2 and tokens[:2] == ["uv", "run"]:
        tokens = tokens[2:]
    if tokens and tokens[0] == "pytest":
        return "pytest"
    if len(tokens) >= 3 and Path(tokens[0]).name.startswith("python") and tokens[1:3] == ["-m", "pytest"]:
        return "python -m pytest"
    return None


def fenced_logical_commands(text: str) -> list[dict]:
    """Shell logical lines inside fenced blocks, joining backslash continuations."""
    lines = text.splitlines()
    in_fence = [False] * len(lines)
    state = False
    for i, line in enumerate(lines):
        if line.strip().startswith("```"):
            state = not state
            continue
        in_fence[i] = state

    out = []
    buf = ""
    start_line = 0

    def flush(end_line: int) -> None:
        nonlocal buf, start_line
        command = whitespace_normalized(buf)
        if command:
            reported_exit = None
            for lookahead in lines[end_line + 1:end_line + 5]:
                m = re.match(r"\s*#\s*exit\s+(\d+)\b", lookahead)
                if m:
                    reported_exit = int(m.group(1))
                    break
                if lookahead.strip() and not lookahead.strip().startswith("#"):
                    break
            out.append({"command": command, "line": start_line + 1, "reported_exit": reported_exit})
        buf = ""
        start_line = 0

    for i, line in enumerate(lines):
        if not in_fence[i]:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            flush(i - 1)
            continue
        continuation = stripped.endswith("\\")
        piece = stripped[:-1].strip() if continuation else stripped
        if not buf:
            start_line = i
            buf = piece
        else:
            buf += " " + piece
        if not continuation:
            flush(i)
    if buf:
        flush(len(lines) - 1)
    return out


def command_record(command: str, line: int = 0, reported_exit: int | None = None) -> dict | None:
    tokens = shell_tokens(command.strip().removeprefix("$ ").strip())
    executable = pytest_invocation(tokens)
    if executable is None:
        return None
    # Remove environment assignments and the uv launcher before identifying pytest arguments.
    stripped = list(tokens)
    while stripped and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S+$", stripped[0]):
        stripped = stripped[1:]
    if len(stripped) >= 2 and stripped[:2] == ["uv", "run"]:
        stripped = stripped[2:]
    try:
        pytest_at = stripped.index("pytest")
    except ValueError:
        return None
    pytest_args = stripped[pytest_at + 1:]
    selectors = [arg for arg in pytest_args if arg.startswith("tests/") or "::" in arg]
    normalized_command = whitespace_normalized(command.strip().removeprefix("$ ").strip())
    return {
        "command": normalized_command,
        "command_sha256": sha256_text(normalized_command),
        "argv": tokens,
        "pytest_executable_argv": stripped,
        "executable": executable,
        "pytest_args": pytest_args,
        "test_selectors": selectors,
        "test_selection_sha256": sha256_text("\n".join(selectors)),
        "source_line": line,
        "reported_exit": reported_exit,
    }


def extract_exact_pytest_commands(text: str) -> list[dict]:
    """Exact pytest invocations in fenced blocks or inline code spans.

    Fenced backslash continuations are reconstructed before tokenization. Inline commands
    are one line by markdown construction and need no continuation repair.
    """
    records = []
    seen = set()
    for row in fenced_logical_commands(text):
        rec = command_record(row["command"], row["line"], row["reported_exit"])
        if rec and rec["command_sha256"] not in seen:
            seen.add(rec["command_sha256"])
            records.append(rec)
    for match in re.finditer(r"`([^`\n]+)`", text):
        candidate = match.group(1).strip()
        line = text.count("\n", 0, match.start()) + 1
        rec = command_record(candidate, line, None)
        if rec and rec["command_sha256"] not in seen:
            seen.add(rec["command_sha256"])
            records.append(rec)
    return records


def heading_path_at_line(text: str, line_number: int) -> list[str]:
    """Markdown heading path active at a one-based line number."""
    if line_number <= 0:
        return []
    active: dict[int, str] = {}
    lines = text.splitlines()
    for line in lines[:line_number]:
        if not line.startswith("#"):
            continue
        level = len(line) - len(line.lstrip("#"))
        title = line[level:].strip()
        active[level] = title
        for deeper in [depth for depth in active if depth > level]:
            del active[deeper]
    return [active[level] for level in sorted(active)]


def pytest_command_is_focused_context(text: str, command: dict) -> bool:
    """Classify whether one exact pytest command is presented as focused evidence.

    A broad/unfiltered command in a broad-validation section is not a malformed focused
    command merely because it has no test selectors. A command is focused when its nearest
    heading path or own text presents it as focused. Ambiguous prose that names both broad
    and focused evidence remains the human reviewer's problem; this function only prevents
    the mechanical control from conflating the ordinary broad suite with the focused battery.
    """
    line_number = int(command.get("source_line") or 0)
    lines = text.splitlines()
    own_line = lines[line_number - 1].lower() if 0 < line_number <= len(lines) else ""
    headings = [heading.lower() for heading in heading_path_at_line(text, line_number)]
    nearest = headings[-1] if headings else ""
    broad_marked = bool(re.search(r"\b(?:broad|unfiltered|full[- ]tier|full\s+suite)\b", nearest))
    if broad_marked and "focused" not in nearest:
        return False
    if "focused" in nearest:
        return True
    line_is_broad = bool(re.search(r"\b(?:broad|unfiltered|full[- ]tier|full\s+suite)\b", own_line))
    if line_is_broad and "focused" not in own_line:
        return False
    return "focused" in own_line or any("focused" in heading for heading in headings)


def focused_claim_lines(text: str) -> list[dict]:
    """Line-local focused pytest/test count or exit claims in a report.

    The wave-26 defect used the phrase “focused wave-26 affected-surface pytest battery”;
    the original control only recognized the narrower phrases “focused evidence” and
    “focused tests”. Matching is deliberately line-local so a distant use of the word
    focused elsewhere in a long report does not become a claim.
    """
    rows = []
    for line_number, line in enumerate(text.splitlines(), 1):
        lower = line.lower()
        if "focused" not in lower:
            continue
        has_test_surface = "pytest" in lower or re.search(r"\btests?\b", lower) is not None
        has_claim_shape = re.search(r"\b(?:battery|evidence|collected|passed|failed|exit)\b", lower) is not None
        if not (has_test_surface and has_claim_shape):
            continue
        count = re.search(r"(\d[\d,]*)\s+tests?\s+collected\b", lower)
        exit_match = re.search(r"\bexit\s+(\d+)\b", lower)
        rows.append({
            "line": line_number,
            "text": line.strip(),
            "claimed_tests_collected": int(count.group(1).replace(",", "")) if count else None,
            "claimed_exit": int(exit_match.group(1)) if exit_match else None,
        })
    return rows


def manifest_from_commands(commands: list[dict], *, source_path: str, source_sha256: str) -> dict:
    rows = []
    for i, command in enumerate(commands, 1):
        rows.append({
            "id": f"focused-pytest-{i:02d}",
            **command,
        })
    return {
        "schema": MANIFEST_SCHEMA,
        "machine_generated": True,
        "generated_by": SCRIPT,
        "source_report": {"path": source_path, "sha256": source_sha256},
        "normalization": (
            "machine home paths in the evidence copy are replaced by `$HOME`; command spelling, "
            "pytest arguments and test selectors are otherwise machine-parsed from shell logical lines"
        ),
        "commands": rows,
    }


def portable_home_token(token: str) -> str:
    """Normalize one argv token's machine home prefix while preserving the executable suffix."""
    return HOME_PREFIX.sub("$HOME", token)


def execution_manifest(argv: list[str], *, label: str) -> dict:
    """Execute one pytest argv and return a hash-only machine-generated manifest.

    stdout/stderr are not copied into the manifest: retaining their hashes and byte counts
    preserves tamper evidence without copying provider-shaped strings or machine paths into
    a committed artifact. A nonzero exit is recorded, not hidden.
    """
    portable_argv = [portable_home_token(token) for token in argv]
    command = " ".join(
        token if token.startswith("$HOME/") else shlex.quote(token)
        for token in portable_argv
    )
    base = command_record(command, 0, None)
    if base is None:
        raise ValueError("record accepts only an exact pytest invocation")
    started = datetime.now(UTC)
    try:
        proc = subprocess.run(
            argv,
            cwd=ROOT,
            capture_output=True,
            timeout=300,
            check=False,
        )
        ended = datetime.now(UTC)
        exit_code = proc.returncode
        stdout = proc.stdout
        stderr = proc.stderr
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        ended = datetime.now(UTC)
        exit_code = 124
        stdout = exc.stdout or b""
        stderr = exc.stderr or b""
        timed_out = True
    base.pop("reported_exit", None)
    base.pop("source_line", None)
    row = {
        "id": "focused-pytest-01",
        **base,
        "observed_exit": exit_code,
        "timed_out": timed_out,
        "started_at": started.isoformat().replace("+00:00", "Z"),
        "ended_at": ended.isoformat().replace("+00:00", "Z"),
        "duration_seconds": round((ended - started).total_seconds(), 3),
        "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
        "stdout_bytes": len(stdout),
        "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
        "stderr_bytes": len(stderr),
    }
    return {
        "schema": MANIFEST_SCHEMA,
        "machine_generated": True,
        "generated_by": SCRIPT,
        "capture": {
            "kind": "direct_execution",
            "label": label,
            "cwd": ".",
            "argv_normalization": "machine home path prefixes in argv are replaced by `$HOME`",
            "output_retention": "stdout/stderr bytes are represented only by SHA-256 and byte counts",
        },
        "commands": [row],
    }


def record_cli(output: Path, label: str, argv: list[str]) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        print("record needs an exact pytest command after --")
        return 2
    try:
        manifest = execution_manifest(argv, label=label)
    except ValueError as exc:
        print(f"focused-command manifest: {exc}")
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(f"wrote {output}")
    row = manifest["commands"][0]
    print(
        "focused-command manifest: "
        f"exit {row['observed_exit']}; stdout sha256 {row['stdout_sha256']}; "
        f"stderr sha256 {row['stderr_sha256']}"
    )
    return int(row["observed_exit"])


def focused_evidence_snippet(manifest: dict, *, reference: str, manifest_sha256: str) -> str:
    """Machine-generated markdown snippet a successor report can embed or cite.

    The snippet exposes the exact command and selector set while still naming the
    schema-conformant manifest. It never upgrades a report-derived exit into a fresh
    execution result: observed and reported exits are labelled distinctly.
    """
    lines = [
        "### Focused pytest evidence machine manifest",
        "",
        ("Focused pytest evidence is pinned by machine-generated pytest command manifest "
         f"`{reference}` (SHA-256 `{manifest_sha256}`). The exact command rows and test "
         "selections are machine-readable there and are repeated here for review:"),
        "",
    ]
    for row in manifest["commands"]:
        if "observed_exit" in row:
            exit_wording = f"observed exit `{row['observed_exit']}` from direct execution"
        elif row.get("reported_exit") is not None:
            exit_wording = f"reported exit `{row['reported_exit']}` preserved from the source report"
        else:
            exit_wording = "no exit status recorded"
        lines.append(f"- `{row['id']}`: exact command `{row['command']}`; {exit_wording}.")
        lines.append("  Exact test selectors:")
        for selector in row["test_selectors"]:
            lines.append(f"  - `{selector}`")
    lines += [
        "",
        ("A direct-execution manifest's observed exit and output hashes are the execution evidence "
         "it records. A report-derived manifest preserves command structure only; its reported exit "
         "is not newly generated execution evidence."),
        "",
    ]
    return "\n".join(lines)


def snippet_cli(manifest_path: Path, output: Path | None, reference: str | None) -> int:
    try:
        manifest = json.loads(manifest_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"focused-command snippet: manifest is not readable JSON: {exc}")
        return 2
    problems = validate_command_manifest(manifest)
    if problems:
        print("focused-command snippet: invalid manifest: " + ", ".join(problems))
        return 2
    if reference is None:
        try:
            reference = rel(manifest_path.resolve())
        except ValueError:
            print("focused-command snippet: --reference is required for a manifest outside the repository")
            return 2
    reference = reference.removeprefix("./")
    ref_path = Path(reference)
    if ref_path.is_absolute() or ".." in ref_path.parts:
        print("focused-command snippet: manifest reference must be repository-relative and safe")
        return 2
    text = focused_evidence_snippet(
        manifest,
        reference=reference,
        manifest_sha256=sha256_file(manifest_path),
    )
    if output is None:
        print(text)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text)
        print(f"wrote {output}")
    return 0


def validate_command_manifest(manifest: dict) -> list[str]:
    problems = []
    if manifest.get("schema") != MANIFEST_SCHEMA:
        problems.append("wrong_manifest_schema")
    if manifest.get("machine_generated") is not True:
        problems.append("manifest_not_machine_generated")
    commands = manifest.get("commands")
    if not isinstance(commands, list) or not commands:
        problems.append("manifest_has_no_commands")
        return problems
    for i, command in enumerate(commands, 1):
        if command.get("id") != f"focused-pytest-{i:02d}":
            problems.append(f"command_{i}_id_not_canonical")
        text = command.get("command", "")
        if sha256_text(text) != command.get("command_sha256"):
            problems.append(f"command_{i}_hash_mismatch")
        selectors = command.get("test_selectors")
        if not isinstance(selectors, list) or not selectors:
            problems.append(f"command_{i}_lacks_test_selection")
        elif sha256_text("\n".join(selectors)) != command.get("test_selection_sha256"):
            problems.append(f"command_{i}_selection_hash_mismatch")
        if "observed_exit" in command:
            for field in (
                "started_at", "ended_at", "duration_seconds",
                "stdout_sha256", "stdout_bytes", "stderr_sha256", "stderr_bytes",
            ):
                if field not in command:
                    problems.append(f"command_{i}_execution_manifest_missing_{field}")
            for field in ("stdout_sha256", "stderr_sha256"):
                if len(str(command.get(field, ""))) != 64:
                    problems.append(f"command_{i}_{field}_malformed")
    return problems


def manifest_references(text: str) -> list[str]:
    refs = []
    for line in text.splitlines():
        lower = line.lower()
        if "manifest" not in lower or ("command" not in lower and "pytest" not in lower):
            continue
        refs.extend(re.findall(r"`([^`\n]+\.json)`", line))
        refs.extend(re.findall(r"\(([^)\n]+\.json)\)", line))
    return list(dict.fromkeys(ref.strip() for ref in refs))


def validate_integration_report(integration_text: str, verifier_text: str, *, manifest_base: Path = ROOT) -> dict:
    expected = parse_numbered_findings(verifier_text)
    rows = parse_integration_mapping(integration_text)
    numbers = [row["number"] for row in rows]
    missing = sorted(set(expected) - set(numbers))
    unknown = sorted(set(numbers) - set(expected))
    duplicate = sorted({n for n in numbers if numbers.count(n) > 1})
    malformed = [row["number"] for row in rows if row["cell_count"] < 3]

    overlap_rows = []
    rows_without_excerpt = []
    rows_with_template_placeholder = []
    low_overlap = []
    for row in rows:
        number = row["number"]
        finding = expected.get(number, "")
        body = row["body"]
        ov = overlap(finding, body) if finding else {"score": 0.0, "shared_tokens": [], "source_token_count": 0}
        excerpt_ok = False
        if finding and len(row["cells"]) >= 3:
            excerpt = whitespace_normalized(row["cells"][0].strip("`"))
            source = whitespace_normalized(finding)
            excerpt_ok = len(excerpt) >= 32 and len(excerpt.split()) >= 5 and excerpt in source
        if not excerpt_ok and number in expected:
            rows_without_excerpt.append(number)
        if any(re.search(r"\bTODO\b", cell, re.IGNORECASE) for cell in row["cells"][1:]):
            rows_with_template_placeholder.append(number)
        if number in expected and ov["score"] < OVERLAP_THRESHOLD and not excerpt_ok:
            low_overlap.append(number)
        overlap_rows.append({"number": number, **ov, "exact_source_excerpt_present": excerpt_ok})

    commands = extract_exact_pytest_commands(integration_text)
    without_selection = [command["command"] for command in commands if not command["test_selectors"]]
    focused_without_selection = [
        command["command"]
        for command in commands
        if not command["test_selectors"] and pytest_command_is_focused_context(integration_text, command)
    ]
    claims_focused = bool(re.search(
        r"focused\s+(?:pytest\s+)?(?:evidence|tests?)\b",
        integration_text,
        re.IGNORECASE,
    )) or bool(focused_claim_lines(integration_text))
    refs = manifest_references(integration_text)
    manifest_rows = []
    invalid_refs = []
    valid_refs = []
    for ref in refs:
        ref_path = Path(ref)
        unsafe = ref_path.is_absolute() or ".." in ref_path.parts
        path = manifest_base / ref
        row = {"reference": ref, "exists": False if unsafe else path.is_file(), "problems": []}
        if unsafe:
            row["problems"] = ["manifest_reference_path_unsafe"]
        elif path.is_file():
            try:
                row["problems"] = validate_command_manifest(json.loads(path.read_text()))
            except (OSError, json.JSONDecodeError):
                row["problems"] = ["manifest_is_not_valid_json"]
        else:
            row["problems"] = ["manifest_reference_not_found"]
        if row["problems"]:
            invalid_refs.append(ref)
        else:
            valid_refs.append(ref)
        manifest_rows.append(row)

    commands_with_selection = [command for command in commands if command["test_selectors"]]
    problems = []
    if missing:
        problems.append("numbered_nonblocking_findings_missing_from_mapping")
    if unknown:
        problems.append("unknown_numbered_nonblocking_finding_rows")
    if duplicate:
        problems.append("duplicate_numbered_nonblocking_finding_rows")
    if malformed:
        problems.append("malformed_numbered_nonblocking_finding_rows")
    if rows_without_excerpt:
        problems.append("numbered_finding_mapping_lacks_exact_source_excerpt")
    if rows_with_template_placeholder:
        problems.append("numbered_finding_mapping_contains_template_placeholder")
    if low_overlap:
        problems.append("numbered_finding_mapping_overlap_below_threshold")
    if claims_focused and not commands_with_selection and not valid_refs:
        problems.append("focused_pytest_evidence_lacks_exact_commands_or_manifest")
    if focused_without_selection:
        problems.append("focused_pytest_command_lacks_test_selection")
    if invalid_refs:
        problems.append("focused_command_manifest_reference_invalid")

    return {
        "expected_finding_numbers": sorted(expected),
        "mapped_finding_numbers": numbers,
        "missing_finding_numbers": missing,
        "unknown_finding_numbers": unknown,
        "duplicate_finding_numbers": duplicate,
        "malformed_finding_numbers": malformed,
        "rows_without_exact_source_excerpt": rows_without_excerpt,
        "rows_with_template_placeholder": rows_with_template_placeholder,
        "overlap_threshold": OVERLAP_THRESHOLD,
        "overlap_rows": overlap_rows,
        "low_overlap_finding_numbers": low_overlap,
        "focused_pytest_evidence_is_claimed": claims_focused,
        "exact_pytest_commands": commands,
        "exact_pytest_commands_without_test_selection": without_selection,
        "machine_generated_manifest_references": refs,
        "machine_generated_manifest_validation": manifest_rows,
        "problems": problems,
        "holds": not problems,
    }


def privacy_shape_scan() -> dict:
    rows = {}
    for name, path in SOURCES.items():
        text = read(path)
        rows[name] = {
            "email_shape_count": len(EMAIL.findall(text)),
            "machine_home_path_count": len(MACHINE_HOME.findall(text)),
        }
    return rows


def input_rows() -> dict:
    return {
        name: {
            "path": rel(path),
            "sha256": sha256_file(path),
            "privacy_normalization": (
                "existing normalized D324 evidence copy"
                if name == "wave23_verifier_normalized_copy_d324"
                else (
                    "machine home path prefixes are replaced by `$HOME` and e-mail-shaped strings by "
                    "`[email-redacted]`; findings, tables, hashes, validation status and command structure "
                    "are otherwise the report text used here"
                )
            ),
        }
        for name, path in SOURCES.items()
    }


def synthetic_verifier() -> str:
    return (
        "## Nonblocking findings\n\n"
        "1. Release ordering remains OPEN because the CI receipt layer does not hold.\n"
        "2. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open.\n\n"
        "## Bottom line\n"
    )


def synthetic_mapping_good() -> str:
    return (
        "## Wave verifier numbered nonblocking findings\n\n"
        "| # | source excerpt | state | reading |\n|---|---|---|---|\n"
        "| 1 | Release ordering remains OPEN because the CI receipt layer does not hold | Still open. | intentionally preserved |\n"
        "| 2 | Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open | Still open. | no decision exists |\n\n"
        "### Focused tests\n\n```bash\n"
        "uv run pytest -q \\\n  tests/test_one.py \\\n  tests/test_two.py::test_case\n"
        "# exit 0\n```\n"
    )


def exact_source_excerpt(finding: str) -> str:
    """Choose a markdown-table-safe exact excerpt from one numbered finding.

    The validator's mapping surface is a pipe-separated markdown table, so a literal pipe
    cannot be represented inside an exact excerpt without changing the bytes being quoted.
    Prefer the whole finding; if it contains a pipe, choose the first pipe-free segment
    that still satisfies the validator's minimum shape. A finding that cannot supply such
    an excerpt is a hard authoring failure rather than an invitation to paraphrase it.
    """
    source = whitespace_normalized(finding)
    candidates = [source] if "|" not in source else [part.strip() for part in source.split("|")]
    for candidate in (part for part in candidates if part):
        if len(candidate) >= 32 and len(candidate.split()) >= 5:
            return candidate
    raise ValueError("numbered finding has no pipe-free exact excerpt of at least 32 characters and 5 words")


def mapping_template_markdown(
    verifier_text: str,
    *,
    status: str,
    reading: str,
    heading: str = "## Wave verifier numbered nonblocking findings",
) -> str:
    """Machine-generate a complete numbered-finding mapping skeleton.

    The generator copies only exact source excerpts from the prior verifier report. It does
    not infer, close or revalidate any finding; the caller chooses the status and reading
    wording and remains responsible for evidence-backed dispositions in a real report.
    """
    findings = parse_numbered_findings(verifier_text)
    if not findings:
        raise ValueError("verifier report has no numbered nonblocking findings")
    lines = [
        heading,
        "",
        "| # | exact source excerpt | status | reading |",
        "|---:|---|---|---|",
    ]
    for number in sorted(findings):
        excerpt = exact_source_excerpt(findings[number])
        lines.append(f"| {number} | {excerpt} | {status} | {reading} |")
    lines.append("")
    return "\n".join(lines)


def mapping_template_cli(verifier: Path, output: Path | None) -> int:
    try:
        text = mapping_template_markdown(
            read(verifier),
            status="TODO — replace with an evidence-backed disposition",
            reading="TODO — state what this report did or did not do; do not close the finding without evidence",
        )
    except ValueError as exc:
        print(f"focused-command mapping template: {exc}")
        return 2
    if output is None:
        print(text, end="")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text)
        print(f"wrote {output}")
    return 0


def control_self_test() -> dict:
    good = validate_integration_report(synthetic_mapping_good(), synthetic_verifier(), manifest_base=ROOT)
    count_only = synthetic_mapping_good().split("```bash", 1)[0] + "\nFocused tests consisted of: 2 passed.\n"
    count_result = validate_integration_report(count_only, synthetic_verifier(), manifest_base=ROOT)
    misaligned = synthetic_mapping_good().replace(
        "Release ordering remains OPEN because the CI receipt layer does not hold | Still open. | intentionally preserved",
        "Lane aggregation remains incomplete across the check target table | unrelated state | unrelated reading",
    )
    misaligned_result = validate_integration_report(misaligned, synthetic_verifier(), manifest_base=ROOT)
    unresolved_template = mapping_template_markdown(
        synthetic_verifier(),
        status="TODO — replace with an evidence-backed disposition",
        reading="TODO — state what this report did or did not do; do not close the finding without evidence",
    )
    template_result = validate_integration_report(unresolved_template, synthetic_verifier(), manifest_base=ROOT)
    return {
        "complete_mapping_with_exact_multiline_command_passes": good["holds"] is True,
        "count_only_focused_pytest_is_refused":
            "focused_pytest_evidence_lacks_exact_commands_or_manifest" in count_result["problems"],
        "low_overlap_mapping_is_refused":
            "numbered_finding_mapping_overlap_below_threshold" in misaligned_result["problems"],
        "unresolved_mapping_template_placeholders_are_refused":
            "numbered_finding_mapping_contains_template_placeholder" in template_result["problems"],
    }


def build() -> dict:
    integration_text = read(W24_INTEGRATION)
    w24_verifier_text = read(W24_VERIFIER)
    w23_verifier_text = read(W23_VERIFIER)
    validation = validate_integration_report(integration_text, w23_verifier_text, manifest_base=ROOT)
    commands = validation["exact_pytest_commands"]
    manifest = manifest_from_commands(
        commands,
        source_path=rel(W24_INTEGRATION),
        source_sha256=sha256_file(W24_INTEGRATION),
    )
    manifest_problems = validate_command_manifest(manifest)
    assessment = heading_section(w24_verifier_text, "mapping table is itself misaligned")
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "status": "post_hoc_reporting_control",
        "what": (
            "machine control joining exact focused-pytest command reconstruction, machine-generated "
            "command manifests, and exact-excerpt verifier-finding traceability"
        ),
        "inputs": input_rows(),
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
            "external_wave24_reports_edited_in_place": False,
            "missing_original_commands_invented": False,
        },
        "wave24_verifier_misalignment_assessment": {
            "section_sha256": sha256_text(assessment),
            "section_present": bool(assessment),
            "machine_reading": {
                "mentions_misaligned_mapping": "does not actually map those ten findings" in assessment.lower(),
                "mentions_d324_validator_failure": "d324 validator" in assessment.lower() and "exits 1" in assessment.lower(),
            },
        },
        "wave24_integration_validation_against_wave23_verifier": validation,
        "machine_generated_focused_command_manifest": manifest,
        "machine_generated_focused_command_manifest_problems": manifest_problems,
        "worker_focused_execution_manifest_reference": {
            "path": rel(WORKER_RUN),
            "relationship": (
                "standalone direct-execution evidence validated by the owning test file; "
                "not embedded here because a byte-fixed control artifact must not hash the "
                "manifest produced by running that same test file"
            ),
        },
        "control_contract": {
            "focused_pytest_commands": {
                "rule": "a focused pytest claim must carry exact pytest invocations or a valid machine-generated command manifest",
                "shell_backslash_continuations_are_reconstructed_before_validation": True,
                "counts_without_commands_or_manifests_are_insufficient": True,
                "each_command_must_name_a_test_file_or_node_selection": True,
                "direct_execution_manifests_record_exit_and_output_hashes_not_output_text": True,
            },
            "numbered_finding_traceability": {
                "rule": "every prior verifier numbered nonblocking finding must appear exactly once, with no unknown row numbers",
                "each_row_must_carry_an_exact_source_excerpt_of_at_least_32_characters_and_5_words": True,
                "token_overlap_is_a_mechanical_tripwire_not_semantic_adjudication": True,
                "low_overlap_is_refused_when_no_exact_source_excerpt_anchors_the_row": True,
                "unresolved_todo_template_placeholders_are_refused": True,
                "overlap_threshold": OVERLAP_THRESHOLD,
            },
        },
        "control_self_test": control_self_test(),
        "privacy_shape_scan": privacy_shape_scan(),
        "limits": [
            "the control validates traceability and command preservation, not whether a disposition is scientifically adequate",
            "the external wave-24 integration and verifier reports are evidence inputs; neither is edited in place",
            "normalization replaces machine home paths and e-mail-shaped strings only in the committed copies",
            "token overlap is a tripwire that exposed the wave-24 mapping defect; a low score is not by itself a verifier verdict",
            "the manifest is generated from the report copy and does not rerun or validate the commands",
        ],
    }
    h["guards"] = {
        "report": guard_report(h),
        "route": "a failed guard requires a dated decision entry and regeneration, not silent prose repair",
    }
    return h


def guard_report(h: dict) -> list[dict]:
    validation = h["wave24_integration_validation_against_wave23_verifier"]
    manifest = h["machine_generated_focused_command_manifest"]
    first = manifest["commands"][0] if manifest["commands"] else {}
    second = manifest["commands"][1] if len(manifest["commands"]) > 1 else {}
    privacy = h["privacy_shape_scan"]
    guards = [
        ("wave23_verifier_has_ten_contiguous_numbered_findings",
         validation["expected_finding_numbers"] == list(range(1, 11)),
         "the prior verifier input parse sees findings 1 through 10 exactly"),
        ("wave24_mapping_rows_are_recognized_despite_numbered_heading",
         validation["mapped_finding_numbers"] == list(range(1, 12)),
         "the durable parser does not miss the mapping merely because the heading contains the word numbered"),
        ("wave24_unknown_row_11_is_machine_visible",
         validation["unknown_finding_numbers"] == [11],
         "the extra wave-22 omission row is refused as unknown in a mapping of wave-23 findings"),
        ("wave24_low_overlap_rows_match_the_verifier_misalignment",
         validation["low_overlap_finding_numbers"] == [4, 5, 6, 8, 9, 10],
         "the mechanical overlap tripwire exposes the same misaligned row set named by the wave-24 verifier"),
        ("mapping_rows_lack_exact_source_excerpts",
         validation["rows_without_exact_source_excerpt"] == list(range(1, 11)),
         "the wave-24 table predates the exact-excerpt contract and is visibly non-conformant"),
        ("multiline_focused_pytest_commands_are_reconstructed",
         len(manifest["commands"]) == 2
         and len(first.get("test_selectors", [])) == 11
         and second.get("test_selectors") == ["tests/test_lane_check_tier.py"],
         "shell continuations become exact machine-readable test selections rather than ambiguous prose"),
        ("focused_command_reporting_defect_is_not_overclaimed",
         "focused_pytest_evidence_lacks_exact_commands_or_manifest" not in validation["problems"]
         and validation["exact_pytest_commands_without_test_selection"] == [],
         "the wave-24 report did pin test-selecting pytest commands; the defect is mapping traceability and machine manifest absence"),
        ("machine_manifest_schema_and_hashes_hold",
         h["machine_generated_focused_command_manifest_problems"] == [],
         "the example manifest is schema-conformant and its command/selection hashes recompute"),
        ("worker_execution_manifest_is_referenced_without_fixedpoint_circularity",
         h["worker_focused_execution_manifest_reference"]["path"] == rel(WORKER_RUN)
         and "not embedded" in h["worker_focused_execution_manifest_reference"]["relationship"],
         "the direct execution manifest is validated by tests without hashing it into the byte-fixed control artifact"),
        ("wave24_verifier_assessment_is_pinned",
         h["wave24_verifier_misalignment_assessment"]["machine_reading"] == {
             "mentions_misaligned_mapping": True,
             "mentions_d324_validator_failure": True,
         },
         "the artifact is anchored in the independent verifier's own misalignment assessment"),
        ("control_negative_and_positive_self_tests_hold",
         all(h["control_self_test"].values()),
         "the validator accepts a synthetic compliant report and refuses count-only or low-overlap mutations"),
        ("normalized_sources_have_no_email_or_machine_home_shapes",
         all(row["email_shape_count"] == 0 and row["machine_home_path_count"] == 0 for row in privacy.values()),
         "the evidence copies do not reintroduce privacy-shape findings"),
    ]
    return [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards]


def md_escape(text: str) -> str:
    return text.replace("|", "\\|")


def addendum_md(h: dict) -> str:
    validation = h["wave24_integration_validation_against_wave23_verifier"]
    manifest = h["machine_generated_focused_command_manifest"]
    lines = [
        "# Wave-24 focused-command manifest and traceability addendum",
        "",
        ("Generated by `scripts/focused_command_manifest.py` from the privacy-normalized evidence "
         "copies named in `results/focused_command_manifest/CONTROL.json`. This is post hoc reporting "
         "discipline, not validation evidence and not an edit of either external wave-24 report in place."),
        "",
        "## 1. Machine-generated focused-command manifest",
        "",
        ("The wave-24 integration report did contain test-selecting pytest invocations. The durable "
         "control reconstructs shell backslash continuations and writes them as machine-readable rows; "
         "it does not rerun them. Machine home path prefixes are normalized to `$HOME` in the evidence copy."),
        "",
        "| id | reported exit | exact normalized command |",
        "|---|---:|---|",
    ]
    for command in manifest["commands"]:
        lines.append(
            f"| {command['id']} | {command['reported_exit']} | `{md_escape(command['command'])}` |"
        )
    lines += [
        "",
        "The first row's exact test-file selectors are:",
        "",
    ]
    for selector in manifest["commands"][0]["test_selectors"]:
        lines.append(f"- `{selector}`")
    lines += [
        "",
        "### This lane's direct execution manifest",
        "",
        ("The recorder was itself exercised on this lane's focused test file. That separate direct "
         "execution manifest is `results/focused_command_manifest/WORKER_FOCUSED_RUN.json`; it records "
         "the exact normalized argv, observed exit, timing and SHA-256/byte-count rows for stdout and "
         "stderr without copying their text. It is deliberately not embedded in the byte-fixed control "
         "artifact because that artifact is itself compared during the same focused test file. This is "
         "focused worker-phase evidence only, not broad validation."),
        "",
        "## 2. Numbered-finding traceability defect",
        "",
        ("Validated against the wave-23 verifier's ten numbered nonblocking findings, the wave-24 "
         "integration mapping has unknown numbered rows "
         f"`{validation['unknown_finding_numbers']}` and low-overlap rows "
         f"`{validation['low_overlap_finding_numbers']}`. The machine overlap table is:"),
        "",
        "| row | overlap score | exact source excerpt present | shared mechanical tokens |",
        "|---:|---:|---|---|",
    ]
    for row in validation["overlap_rows"]:
        lines.append(
            f"| {row['number']} | {row['score']} | {str(row['exact_source_excerpt_present']).lower()} | "
            f"{md_escape(', '.join(row['shared_tokens']) or '(none)')} |"
        )
    lines += [
        "",
        ("This machine table agrees with the independent wave-24 verifier's misalignment assessment: "
         "rows 4, 5, 6, 8, 9 and 10 are the misaligned substantive rows, while row 11 is unknown in a "
         "mapping of the wave-23 findings. The overlap calculation is a reporting tripwire, not a new "
         "scientific adjudication."),
        "",
        "## 3. Durable future contract",
        "",
        "- a focused pytest claim must carry exact test-selecting invocations or cite a schema-conformant machine-generated manifest;",
        "- shell continuations are reconstructed before the command is judged, so a wrapped command remains one executable selection;",
        "- count-only pytest prose is refused;",
        "- `record` execution manifests preserve exit, timing and stdout/stderr hashes without copying output text;",
        "- every prior verifier numbered nonblocking finding must appear exactly once and no unknown row number may appear;",
        "- each mapping row must carry an exact source excerpt of at least 32 characters and five words from the finding it maps;",
        "- token overlap remains visible as a mechanical misalignment tripwire and is refused when no exact source excerpt anchors the row; a person still judges the adequacy of each disposition;",
        "- unresolved TODO template placeholders in mapping dispositions are refused rather than mistaken for evidence-backed text.",
        "",
        "## 4. Boundary",
        "",
        ("This addendum does not make the wave-24 tree green, does not rerun the wave-24 integration "
         "focused tests, does not edit the external reports, does not validate a later head, and does "
         "not edit frozen files or sealed inputs. The report-derived machine manifest records command "
         "structure from the report copy; it is not execution evidence beyond the exit statuses already "
         "asserted in that report. The lane's separate direct execution manifest is focused worker-phase "
         "evidence only."),
    ]
    return "\n".join(lines) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = build()
    if guarded:
        bad = [row["id"] for row in h["guards"]["report"] if not row["holds"]]
        if bad:
            raise SystemExit("focused-command traceability guard failure: " + ", ".join(bad))
    return {RECORD: _json(h), ADDENDUM: addendum_md(h)}


def validate_cli(report: Path, verifier: Path) -> int:
    result = validate_integration_report(read(report), read(verifier), manifest_base=ROOT)
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["holds"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command")
    val = sub.add_parser("validate", help="lint one integration report against one prior verifier report")
    val.add_argument("--integration-report", type=Path, required=True)
    val.add_argument("--verifier-report", type=Path, required=True)
    norm = sub.add_parser("normalize", help="write a privacy-normalized evidence copy of one report")
    norm.add_argument("--input", type=Path, required=True)
    norm.add_argument("--output", type=Path, required=True)
    rec = sub.add_parser("record", help="execute one exact pytest command and write a hash-only manifest")
    rec.add_argument("--output", type=Path, required=True)
    rec.add_argument("--label", required=True)
    rec.add_argument("pytest_argv", nargs=argparse.REMAINDER)
    snip = sub.add_parser("snippet", help="write a machine-generated focused-evidence markdown snippet for a valid manifest")
    snip.add_argument("--manifest", type=Path, required=True)
    snip.add_argument("--output", type=Path)
    snip.add_argument("--reference", help="repository-relative manifest reference to print in the snippet")
    template = sub.add_parser("mapping-template", help="write a complete exact-excerpt numbered-finding mapping skeleton")
    template.add_argument("--verifier-report", type=Path, required=True)
    template.add_argument("--output", type=Path)
    ap.add_argument("--check", action="store_true", help="write nothing; fail if a committed output differs")
    args = ap.parse_args(argv)
    if args.command == "validate":
        return validate_cli(args.integration_report, args.verifier_report)
    if args.command == "normalize":
        return normalize_cli(args.input, args.output)
    if args.command == "record":
        return record_cli(args.output, args.label, args.pytest_argv)
    if args.command == "snippet":
        return snippet_cli(args.manifest, args.output, args.reference)
    if args.command == "mapping-template":
        return mapping_template_cli(args.verifier_report, args.output)
    outs = outputs()
    if args.check:
        stale = [rel(path) for path, text in outs.items() if not path.exists() or path.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("focused-command traceability: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
