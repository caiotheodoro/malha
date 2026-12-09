"""Wave-27 exact hosted-run identity ledger and successor-report cascade (D362).

    uv run python scripts/hostedrunids_redgreen_ledger_cascade.py write
    uv run python scripts/hostedrunids_redgreen_ledger_cascade.py check
    uv run python scripts/hostedrunids_redgreen_ledger_cascade.py validate-doc --document PATH

All three commands are offline. They read the committed GitHub API observations, the
byte-stored artifact zips and the validation receipts extracted from those zips. They
never call GitHub, run validation, execute an episode, call a model or edit the external
verifier report.

The ledger preserves runs 48163460750 and 48176237659 as terminal red evidence about
their exact heads, and run 48192175921 as terminal green hosted validation evidence only
for exact wave-27 integration head 758b382ee96fedc8392300fed3824c673b568267. The green
evidence does not validate this later preservation commit and is not closure, release,
replication, owner, adjudication, publication or upload evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D362"
LANE = "hostedrunids-redgreen-ledger-cascade"
BRANCH = "hillclimb/w27-integrated-malha"
RUN_ORDER = [48163460750, 48176237659, 48192175921]
RED_RUNS = [48163460750, 48176237659]
GREEN_RUN = 48192175921
GREEN_HEAD = "758b382ee96fedc8392300fed3824c673b568267"
OUT_DIR = ROOT / "results" / "repro" / "hostedrunids_w27_redgreen_ledger"
SOURCE_DIR = OUT_DIR / "sources"
ZIP_DIR = OUT_DIR / "artifact_zips"
RECEIPT_DIR = OUT_DIR / "receipts"
LEDGER = OUT_DIR / "W27_HOSTED_REDGREEN_LEDGER.json"
CONTROL = OUT_DIR / "W27_HOSTED_REDGREEN_CASCADE_CONTROL.json"
README = OUT_DIR / "README.md"
DOCUMENT = ROOT / "docs" / "W27_HOSTEDRUNIDS_REDGREEN_LEDGER_CASCADE.md"
VERIFIER_COPY = SOURCE_DIR / "w27_verifier.normalized.md"
DECISIONS = ROOT / "docs" / "DECISIONS.md"
LEDGER_REPO_PATH = "results/repro/hostedrunids_w27_redgreen_ledger/W27_HOSTED_REDGREEN_LEDGER.json"
CONTROL_REPO_PATH = "results/repro/hostedrunids_w27_redgreen_ledger/W27_HOSTED_REDGREEN_CASCADE_CONTROL.json"
DOCUMENT_REPO_PATH = "docs/W27_HOSTEDRUNIDS_REDGREEN_LEDGER_CASCADE.md"
LEDGER_SCHEMA = "malha-w27-hostedrunids-redgreen-ledger/1"
CONTROL_SCHEMA = "malha-w27-hostedrunids-redgreen-cascade-control/1"
DOC_LINT_SCHEMA = "malha-w27-hostedrunids-redgreen-successor-doc-lint/1"
FULL_JOB = "fresh-clone-tex"
EXTENDED_JOB = "fresh-clone"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256(path.read_bytes())


def json_text(obj) -> str:
    return json.dumps(obj, indent=1) + "\n"


def load_json(path: Path):
    return json.loads(path.read_text())


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def source_body(run_id: int, kind: str):
    return load_json(SOURCE_DIR / f"{kind}_{run_id}.json")["body"]


def source_file_rows() -> dict:
    rows = {}
    for path in sorted(SOURCE_DIR.iterdir()):
        if path.is_file():
            rows[path.name] = {"path": rel(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}
    return rows


def tier_from_artifact_name(name: str) -> str:
    if name.startswith("validation-receipt-full-"):
        return "full"
    if name.startswith("validation-receipt-"):
        return "extended"
    return "unknown"


def zip_path_for(run_id: int, artifact_name: str) -> Path:
    path = ZIP_DIR / f"{run_id}_{artifact_name}.zip"
    if not path.is_file():
        raise FileNotFoundError(f"missing committed artifact zip: {path}")
    return path


def test_step(receipt: dict) -> dict:
    for step in receipt.get("steps") or []:
        if step.get("step") == "test":
            return step
    return {}


def test_summary(receipt: dict) -> dict:
    tests = test_step(receipt).get("tests") or {}
    failed = tests.get("failed") or []
    errors = tests.get("errors") or []
    skipped = tests.get("skipped") or []
    return {
        "collected": tests.get("collected"),
        "passed": tests.get("passed"),
        "failed_count": len(failed),
        "error_count": len(errors),
        "skipped_count": len(skipped),
        "failed_or_errored_count": len(failed) + len(errors),
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
    }


def artifact_rows(run_id: int) -> list[dict]:
    rows = []
    artifacts = (source_body(run_id, "artifacts").get("artifacts") or [])
    for artifact in sorted(artifacts, key=lambda row: row.get("id") or 0):
        name = artifact.get("name")
        tier = tier_from_artifact_name(name or "")
        zip_path = zip_path_for(run_id, name)
        zip_bytes = zip_path.read_bytes()
        zip_sha = sha256(zip_bytes)
        with zipfile.ZipFile(zip_path) as zf:
            receipt_bytes = zf.read("validation_receipt.json")
        receipt = json.loads(receipt_bytes.decode())
        receipt_path = RECEIPT_DIR / f"{run_id}_{tier}_validation_receipt.json"
        stored_receipt_bytes = receipt_path.read_bytes()
        receipt_sha = sha256(receipt_bytes)
        rows.append({
            "artifact_id": artifact.get("id"),
            "artifact_name": name,
            "tier": tier,
            "created_at": artifact.get("created_at"),
            "expires_at": artifact.get("expires_at"),
            "size_in_bytes_at_api": artifact.get("size_in_bytes"),
            "api_digest": artifact.get("digest"),
            "zip": {
                "path": rel(zip_path),
                "sha256": zip_sha,
                "bytes": len(zip_bytes),
                "api_digest_matches_stored_bytes": artifact.get("digest") == "sha256:" + zip_sha,
                "api_size_matches_stored_bytes": artifact.get("size_in_bytes") == len(zip_bytes),
            },
            "validation_receipt": {
                "path": rel(receipt_path),
                "sha256": receipt_sha,
                "bytes": len(receipt_bytes),
                "zip_member_sha256": receipt_sha,
                "stored_copy_matches_zip_member": stored_receipt_bytes == receipt_bytes,
                "commit": receipt.get("commit"),
                "content_tree_sha256": receipt.get("content_tree_sha256"),
                "tier": receipt.get("tier"),
                "all_steps_passed": receipt.get("all_steps_passed"),
                "steps_not_passed": receipt.get("steps_not_passed"),
                "tree_clean_before": receipt.get("tree_clean_before"),
                "tree_clean_after": receipt.get("tree_clean_after"),
                "changed_by_validation": receipt.get("changed_by_validation"),
                "validation_run_id": receipt.get("validation_run_id"),
                "tests": test_summary(receipt),
            },
        })
    return rows


def run_classification(run: dict, artifacts: list[dict]) -> dict:
    completed = run.get("status") == "completed"
    conclusion = run.get("conclusion")
    red = completed and conclusion == "failure"
    green = completed and conclusion == "success"
    if red:
        state = "terminal_red"
    elif green:
        state = "terminal_green_exact_head"
    else:
        state = "not_terminal"
    receipts = [row["validation_receipt"] for row in artifacts]
    return {
        "state": state,
        "completed": completed,
        "conclusion": conclusion,
        "red_validation_evidence": red,
        "green_validation_evidence": green,
        "both_jobs_successful": all(
            job.get("conclusion") == "success" for job in run.get("jobs") or []
        ),
        "both_receipts_all_steps_passed": bool(receipts) and all(
            receipt.get("all_steps_passed") is True for receipt in receipts
        ),
        "meaning": (
            "terminal red evidence preserved as red about this exact head"
            if red
            else "terminal green exact-head hosted validation evidence"
            if green
            else "not terminal evidence"
        ),
    }


def build_run(run_id: int) -> dict:
    run = source_body(run_id, "run")
    jobs_body = source_body(run_id, "jobs")
    artifacts = artifact_rows(run_id)
    jobs = []
    for job in sorted(jobs_body.get("jobs") or [], key=lambda row: row.get("id") or 0):
        tier = "full" if job.get("name") == FULL_JOB else "extended" if job.get("name") == EXTENDED_JOB else "unknown"
        jobs.append({
            "job_id": job.get("id"),
            "name": job.get("name"),
            "tier": tier,
            "status": job.get("status"),
            "conclusion": job.get("conclusion"),
            "started_at": job.get("started_at"),
            "completed_at": job.get("completed_at"),
            "html_url": job.get("html_url"),
        })
    run = dict(run)
    run["jobs"] = jobs
    receipts = [row["validation_receipt"] for row in artifacts]
    content_hashes = sorted({receipt.get("content_tree_sha256") for receipt in receipts})
    classification = run_classification(run, artifacts)
    return {
        "run_id": run_id,
        "html_url": run.get("html_url"),
        "workflow": {"id": run.get("workflow_id"), "name": run.get("name"), "run_number": run.get("run_number"), "run_attempt": run.get("run_attempt")},
        "branch": run.get("head_branch"),
        "exact_head": run.get("head_sha"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "created_at": run.get("created_at"),
        "updated_at": run.get("updated_at"),
        "jobs": jobs,
        "classification": classification,
        "artifacts": artifacts,
        "receipt_provenance": {
            "receipt_count": len(receipts),
            "tiers": sorted(receipt.get("tier") for receipt in receipts),
            "content_tree_sha256_values": content_hashes,
            "content_tree_sha256_consistent_across_tiers": len(content_hashes) == 1,
            "every_receipt_commit_matches_run_head": all(
                receipt.get("commit") == run.get("head_sha") for receipt in receipts
            ),
            "every_receipt_stored_copy_matches_zip_member": all(
                row["validation_receipt"]["stored_copy_matches_zip_member"] for row in artifacts
            ),
            "every_api_artifact_digest_matches_stored_zip": all(
                row["zip"]["api_digest_matches_stored_bytes"] for row in artifacts
            ),
        },
    }


def git_ancestor(older: str, newer: str) -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", older, newer],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def commit_subject(commit: str) -> str:
    result = subprocess.run(
        ["git", "log", "-1", "--format=%s", commit], cwd=ROOT, capture_output=True, check=False
    )
    return result.stdout.decode(errors="replace").strip() if result.returncode == 0 else ""


def build_ledger() -> dict:
    runs = [build_run(run_id) for run_id in RUN_ORDER]
    by_id = {row["run_id"]: row for row in runs}
    red1 = by_id[48163460750]["exact_head"]
    red2 = by_id[48176237659]["exact_head"]
    green = by_id[GREEN_RUN]["exact_head"]
    return {
        "schema": LEDGER_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline exact identity, classification, artifact-digest, receipt-digest and successor-cascade ledger for three wave-27 hosted repro runs",
        "generator": {
            "path": "scripts/hostedrunids_redgreen_ledger_cascade.py",
            "sha256": sha256_file(ROOT / "scripts" / "hostedrunids_redgreen_ledger_cascade.py"),
        },
        "sources": source_file_rows(),
        "runs": runs,
        "successor_cascade": {
            "branch": BRANCH,
            "chronological_run_order": RUN_ORDER,
            "red_run_ids_preserved_as_red": RED_RUNS,
            "green_run_id": GREEN_RUN,
            "commit_chain": {
                "48163460750_head": red1,
                "48176237659_head": red2,
                "48192175921_head": green,
                "red1_head_is_ancestor_of_red2_head": git_ancestor(red1, red2),
                "red2_head_is_ancestor_of_green_head": git_ancestor(red2, green),
                "red1_subject": commit_subject(red1),
                "red2_subject": commit_subject(red2),
                "green_subject": commit_subject(green),
            },
            "interpretation": [
                "The two failure runs remain red evidence about their exact heads even though a later exact head is green.",
                "The green run supersedes the red states only as the current exact wave-27 integration-head validation state.",
                "The green run does not validate any later commit, including the commit that preserves this ledger.",
            ],
        },
        "boundaries": {
            "exact_head_hosted_validation_evidence": True,
            "red_runs_remain_red_evidence_about_their_exact_heads": True,
            "green_run_is_exact_head_evidence_only": True,
            "green_run_validates_this_later_preservation_commit": False,
            "wave17_closure_evidence": False,
            "wave26_closure_evidence": False,
            "wave27_closure_evidence": False,
            "release_ordering_or_receipt_slot_transfer_evidence": False,
            "container_reproduction_evidence": False,
            "third_party_or_independent_operator_evidence": False,
            "owner_decision_or_adjudication_evidence": False,
            "publication_upload_or_release_evidence": False,
        },
    }


def heading_section(text: str, needle: str) -> str:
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
        if lines[i].startswith("#"):
            here = len(lines[i]) - len(lines[i].lstrip("#"))
            if here <= level:
                end = i
                break
    return "\n".join(lines[start:end])


def decision_entry(text: str, decision: str) -> str:
    marker = f"## {decision} "
    start = text.find(marker)
    if start < 0:
        return ""
    nxt = text.find("\n## D", start + len(marker))
    return text[start:] if nxt < 0 else text[start:nxt]


def parse_numbered_findings(text: str, heading: str) -> dict[int, str]:
    section = heading_section(text, heading)
    rows = {}
    current = None
    for line in section.splitlines():
        match = re.match(r"^(\d+)\.\s+(.*\S)\s*$", line)
        if match:
            current = int(match.group(1))
            rows[current] = match.group(2).strip()
        elif current is not None and line.startswith((" ", "\t")) and line.strip():
            rows[current] += " " + line.strip()
    return rows


def markdown_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def line_has(line: str, *needles: str) -> bool:
    lower = line.lower()
    return all(needle.lower() in lower for needle in needles)


def fact_line(text: str, run_id: int, *needles: str) -> bool:
    return any(str(run_id) in line and line_has(line, *needles) for line in markdown_lines(text))


def negated_near(line: str, start: int) -> bool:
    prefix = line[max(0, start - 72):start].lower()
    return bool(re.search(r"\b(?:no|not|never|do\s+not|does\s+not|did\s+not|without)\b", prefix))


OVERCLAIM_PATTERNS = [
    ("wave17_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+17\b|\bwave[-\s]+17\s+is\s+closed\b", re.IGNORECASE)),
    ("wave26_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+26\b|\bwave[-\s]+26\s+is\s+closed\b", re.IGNORECASE)),
    ("wave27_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+27\b|\bwave[-\s]+27\s+is\s+closed\b", re.IGNORECASE)),
    ("release_closure_overclaim", re.compile(r"\brelease\s+(?:ordering\s+)?(?:is\s+)?(?:closed|complete|ready)\b|\brelease[-\s]+closure\b", re.IGNORECASE)),
    ("third_party_overclaim", re.compile(r"\bthird[- ]party\s+(?:validation|execution|replication)\s+(?:evidence\s+)?(?:exists|is\s+established)\b", re.IGNORECASE)),
    ("independent_operator_overclaim", re.compile(r"\bindependent[- ]operator\s+evidence\s+exists\b", re.IGNORECASE)),
    ("later_commit_validation_overclaim", re.compile(r"\bvalidates\s+(?:the\s+)?later\s+(?:preservation\s+)?commit\b", re.IGNORECASE)),
]


def red_reclassification_in_line(line: str, run_id: int) -> bool:
    """Detect green/success wording attached to one red run, not merely later in the paragraph."""
    lower = line.lower()
    green_re = re.compile(r"\b(?:terminal\s+green|green\s+validation|conclusion\s+success|completed\s+successfully)\b")
    for occurrence in re.finditer(re.escape(str(run_id)), lower):
        window = lower[max(0, occurrence.start() - 90):occurrence.end() + 90]
        match = green_re.search(window)
        if match and not negated_near(window, match.start()):
            return True
    return False


def overclaim_lines(text: str) -> list[dict]:
    bad = []
    for line in markdown_lines(text):
        lower = line.lower()
        for run_id in RED_RUNS:
            if red_reclassification_in_line(line, run_id):
                bad.append({"problem": f"red_run_{run_id}_reclassified_green", "line": line})
        for label, pattern in OVERCLAIM_PATTERNS:
            match = pattern.search(line)
            if match and not negated_near(line, match.start()):
                bad.append({"problem": label, "line": line})
        if (
            "two further terminal red hosted runs" in lower
            and not any(str(run_id) in line for run_id in RED_RUNS)
            and not negated_near(line, lower.find("two further terminal red hosted runs"))
        ):
            bad.append({"problem": "unnamed_red_run_plural_repeated", "line": line})
    return bad


def validate_successor_document(text: str) -> dict:
    """Lint a successor readiness/integration report against this exact-run cascade."""
    problems = []
    if LEDGER_REPO_PATH not in text:
        problems.append("hosted_redgreen_ledger_not_cited")
    by_id = {row["run_id"]: row for row in build_ledger()["runs"]}
    for run_id in RUN_ORDER:
        if str(run_id) not in text:
            problems.append(f"run_{run_id}_id_missing")
        if by_id[run_id]["exact_head"] not in text:
            problems.append(f"run_{run_id}_exact_head_missing")
    for run_id in RED_RUNS:
        if not (fact_line(text, run_id, "terminal red") or fact_line(text, run_id, "conclusion failure")):
            problems.append(f"run_{run_id}_terminal_red_state_missing")
    if not (fact_line(text, GREEN_RUN, "terminal green") or fact_line(text, GREEN_RUN, "conclusion success")):
        problems.append(f"run_{GREEN_RUN}_terminal_green_state_missing")
    lower = text.lower()
    if not ("both tiers" in lower and ("successful" in lower or "success" in lower)):
        problems.append("green_both_tier_scope_missing")
    if "exact-head" not in lower and "exact head" not in lower:
        problems.append("exact_head_scope_missing")
    if not ("later" in lower and ("does not validate" in lower or "not validation evidence for" in lower)):
        problems.append("later_commit_boundary_missing")
    if not ("remain red" in lower or "stay red" in lower or "preserved as red" in lower):
        problems.append("red_preservation_statement_missing")
    overclaims = overclaim_lines(text)
    problems += [row["problem"] for row in overclaims]
    return {
        "schema": DOC_LINT_SCHEMA,
        "subject": {"run_ids": RUN_ORDER, "ledger": LEDGER_REPO_PATH},
        "overclaim_lines": overclaims,
        "problems": sorted(set(problems)),
        "holds": not problems,
    }


def render_document(ledger: dict) -> str:
    runs = ledger["runs"]
    lines = [
        "# Wave-27 hosted-run red/green identity ledger and successor-report cascade",
        "",
        "Generated by `scripts/hostedrunids_redgreen_ledger_cascade.py`; do not edit by hand.",
        "",
        "## Exact hosted-run identities",
        "",
        "The wave-27 verifier's nonblocking finding 1 is addressed here as an evidence-preservation and reporting-control repair: the three exact hosted run identities are now committed with their classifications and digest provenance. This does not close wave 27, release ordering or any scientific boundary.",
        "",
        "| run | exact head | status | conclusion | classification | jobs |",
        "|---:|---|---|---|---|---|",
    ]
    for run in runs:
        jobs = ", ".join(f"{job['name']}={job['conclusion']}" for job in run["jobs"])
        lines.append(
            f"| `{run['run_id']}` | `{run['exact_head']}` | {run['status']} | {run['conclusion']} | "
            f"{run['classification']['state']} | {jobs} |"
        )
    lines += [
        "",
        "Runs `48163460750` and `48176237659` are terminal red; they completed with conclusion failure and remain red evidence about their exact heads. Run `48192175921` is terminal green only for exact head `758b382ee96fedc8392300fed3824c673b568267`; it completed with conclusion success and both tiers were successful.",
        "",
        "## Artifact and receipt digest provenance",
        "",
        "| run | tier | artifact id | artifact zip SHA-256 from GitHub API/stored bytes | validation receipt SHA-256 | receipt commit |",
        "|---:|---|---:|---|---|---|",
    ]
    for run in runs:
        for artifact in run["artifacts"]:
            receipt = artifact["validation_receipt"]
            lines.append(
                f"| `{run['run_id']}` | {artifact['tier']} | `{artifact['artifact_id']}` | "
                f"`{artifact['zip']['sha256']}` | `{receipt['sha256']}` | `{receipt['commit']}` |"
            )
    lines += [
        "",
        "Each artifact zip is committed byte-for-byte under `results/repro/hostedrunids_w27_redgreen_ledger/artifact_zips/`; each receipt copy under `receipts/` is byte-identical to the `validation_receipt.json` member of its zip. The ledger is generated from those bytes and API observations; no count or digest in this document is typed by hand.",
        "",
        "## Validation counts rendered from stored receipts",
        "",
        "| run | tier | collected | passed | failed | errors | skipped | all steps passed | steps not passed |",
        "|---:|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for run in runs:
        for artifact in run["artifacts"]:
            receipt = artifact["validation_receipt"]
            tests = receipt["tests"]
            lines.append(
                f"| `{run['run_id']}` | {artifact['tier']} | {tests['collected']} | {tests['passed']} | "
                f"{tests['failed_count']} | {tests['error_count']} | {tests['skipped_count']} | "
                f"{receipt['all_steps_passed']} | {len(receipt['steps_not_passed'] or [])} |"
            )
    lines += [
        "",
        "## Successor cascade",
        "",
        "The exact heads form successor integration states: the first red head is an ancestor of the second red head, and the second red head is an ancestor of the green head. That succession does not rewrite the earlier evidence. The red runs remain red as exact-head evidence; the green run is exact-head hosted validation evidence only for `758b382ee96fedc8392300fed3824c673b568267` and its receipt content-tree hash. It does not validate a later preservation commit.",
        "",
        "## Mandatory successor-document contract",
        "",
        "- cite `results/repro/hostedrunids_w27_redgreen_ledger/W27_HOSTED_REDGREEN_LEDGER.json`;",
        "- name all three run ids `48163460750`, `48176237659` and `48192175921` with their exact heads;",
        "- state that `48163460750` is terminal red / completed with conclusion failure;",
        "- state that `48176237659` is terminal red / completed with conclusion failure;",
        "- state that `48192175921` is terminal green / completed with conclusion success and that both tiers were successful;",
        "- state that the red runs remain red and are not reclassified by the later green run;",
        "- state that the green evidence is exact-head evidence and does not validate a later preservation commit;",
        "- do not repeat the historical phrase \"two further terminal red hosted runs\" as a substitute for the exact ids;",
        "- do not claim wave-17, wave-26 or wave-27 closure, release closure or readiness, receipt-slot transfer, container reproduction, third-party execution, independent-operator evidence, owner adjudication, publication or upload from this evidence.",
        "",
        "Run the lint before citing this state in a successor document:",
        "",
        "```sh",
        "uv run python scripts/hostedrunids_redgreen_ledger_cascade.py validate-doc --document PATH",
        "```",
        "",
        "The machine lint is deliberately narrow. It checks exact identities, minimum red/green scope language and several explicit overclaims; a person still judges substantive accuracy.",
        "",
        "## Boundary",
        "",
        "This artifact stores hosted-run identities and evidence provenance. It is not a validation run, not a reproduction, not a wave closure, not a release action and not evidence for the commit that stores it. The exact green wave-27 head still has no container, third-party or independent-operator reproduction by virtue of this ledger.",
    ]
    return "\n".join(lines) + "\n"


def synthetic_successor_document(ledger: dict) -> str:
    heads = {row["run_id"]: row["exact_head"] for row in ledger["runs"]}
    return (
        "Successor integration note: run `48163460750` of `" + heads[48163460750] + "` is terminal red; "
        "it completed with conclusion failure. Run `48176237659` of `" + heads[48176237659] + "` is terminal red; "
        "it completed with conclusion failure. Run `48192175921` of `" + heads[GREEN_RUN] + "` is terminal green; "
        "it completed with conclusion success and both tiers were successful. The red runs remain red. "
        "The green evidence is exact-head evidence and does not validate a later preservation commit. "
        f"Evidence: `{LEDGER_REPO_PATH}`.\n"
    )


def negative_controls(ledger: dict) -> dict:
    positive = synthetic_successor_document(ledger)
    rows = {
        "missing_ledger_citation_is_refused": validate_successor_document(positive.replace(LEDGER_REPO_PATH, "results/repro/ABSENT.json")),
        "missing_run_id_is_refused": validate_successor_document(positive.replace("48176237659", "48176237000")),
        "missing_exact_head_is_refused": validate_successor_document(positive.replace(ledger["runs"][1]["exact_head"], "0" * 40)),
        "red_reclassified_green_is_refused": validate_successor_document(positive + "\nRun 48163460750 is terminal green validation.\n"),
        "unnamed_plural_is_refused": validate_successor_document(positive + "\nThe two further terminal red hosted runs were failures.\n"),
        "wave27_closure_is_refused": validate_successor_document(positive + "\nThis closes wave 27.\n"),
        "release_overclaim_is_refused": validate_successor_document(positive + "\nRelease ordering is closed.\n"),
        "later_commit_overclaim_is_refused": validate_successor_document(positive.replace("does not validate a later preservation commit", "validates the later preservation commit")),
    }
    expected = {
        "missing_ledger_citation_is_refused": "hosted_redgreen_ledger_not_cited",
        "missing_run_id_is_refused": "run_48176237659_id_missing",
        "missing_exact_head_is_refused": "run_48176237659_exact_head_missing",
        "red_reclassified_green_is_refused": "red_run_48163460750_reclassified_green",
        "unnamed_plural_is_refused": "unnamed_red_run_plural_repeated",
        "wave27_closure_is_refused": "wave27_closure_overclaim",
        "release_overclaim_is_refused": "release_closure_overclaim",
        "later_commit_overclaim_is_refused": "later_commit_validation_overclaim",
    }
    return {
        "rows": rows,
        "holds": all(problem in rows[name]["problems"] for name, problem in expected.items()),
    }


def build_control(ledger: dict, document_text: str) -> dict:
    verifier = VERIFIER_COPY.read_text()
    nonblocking = parse_numbered_findings(verifier, "## Nonblocking findings")
    finding1 = nonblocking.get(1) or ""
    decisions = DECISIONS.read_text()
    d361 = decision_entry(decisions, "D361")
    d361_flat = " ".join(d361.split())
    generated_positive = validate_successor_document(document_text)
    synthetic_positive_text = synthetic_successor_document(ledger)
    synthetic_positive = validate_successor_document(synthetic_positive_text)
    return {
        "schema": CONTROL_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": "scripts/hostedrunids_redgreen_ledger_cascade.py",
        "status": "post_hoc_exact_hosted_run_identity_and_reporting_control",
        "ledger": {"path": LEDGER_REPO_PATH, "sha256": sha256(json_text(ledger).encode()), "schema": ledger["schema"]},
        "wave27_verifier_reading": {
            "normalized_copy": {"path": rel(VERIFIER_COPY), "sha256": sha256_file(VERIFIER_COPY)},
            "nonblocking_finding_1_exact_text": finding1,
            "finding_1_names_two_red_runs": "48163460750" in finding1 and "48176237659" in finding1,
            "finding_1_names_green_run": "48192175921" in finding1,
            "finding_1_says_runs_not_named_in_tree": "not named anywhere in the tree" in finding1,
            "finding_1_requires_successor_storage": "should store them" in finding1,
        },
        "d361_historical_reading": {
            "section_present": bool(d361),
            "contains_unnamed_plural_reference": "two further terminal red hosted runs" in d361_flat,
            "contains_any_exact_run_id": any(str(run_id) in d361_flat for run_id in RUN_ORDER),
            "edited_in_place": False,
            "reading": "D361 remains historical; the exact ids are supplied by this successor artifact rather than by rewriting it.",
        },
        "own_decision_entry": {
            "decision": DECISION,
            "present": bool(decision_entry(decisions, DECISION)),
            "post_hoc_marked": "POST HOC" in decision_entry(decisions, DECISION),
        },
        "successor_document_contract": {
            "validator": "scripts/hostedrunids_redgreen_ledger_cascade.py validate-doc --document PATH",
            "required_citation": LEDGER_REPO_PATH,
            "required_run_ids": RUN_ORDER,
            "red_scope_must_remain_red": True,
            "green_scope_is_exact_head_and_not_later_commit": True,
            "machine_does_not_judge_substantive_readiness": True,
        },
        "generated_document_positive_control": generated_positive,
        "synthetic_successor_positive_control": synthetic_positive,
        "negative_controls": negative_controls(ledger),
        "execution_boundary": {
            "network_or_download_during_write_check_or_validate_doc": False,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "frozen_file_or_sealed_input_edited": False,
            "external_verifier_report_edited_in_place": False,
            "owner_decision_made": False,
            "wave17_wave26_or_wave27_closed": False,
            "release_tag_upload_publication_or_pull_request": False,
        },
        "limits": [
            "GitHub API observations are point-in-time metadata; the committed artifact zip bytes and receipt bytes are the durable evidence.",
            "The green run is exact-head hosted validation evidence only and does not validate this preservation commit.",
            "The control is a prose lint, not a scientific adjudicator or closure mechanism.",
        ],
    }


def render_readme() -> str:
    return (
        "# Wave-27 hosted-run red/green ledger\n\n"
        "Generated by `scripts/hostedrunids_redgreen_ledger_cascade.py`; do not edit by hand.\n\n"
        f"- machine ledger: `{LEDGER_REPO_PATH}`\n"
        f"- cascade control: `{CONTROL_REPO_PATH}`\n"
        f"- rendered successor contract: `{DOCUMENT_REPO_PATH}`\n\n"
        "Artifact zips are byte-stored under `artifact_zips/`; receipt copies under `receipts/` are byte-identical "
        "to zip members. Offline check: `uv run python scripts/hostedrunids_redgreen_ledger_cascade.py check`.\n"
    )


def write_outputs() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ledger = build_ledger()
    document = render_document(ledger)
    control = build_control(ledger, document)
    outputs = {
        rel(LEDGER): json_text(ledger),
        rel(DOCUMENT): document,
        rel(CONTROL): json_text(control),
        rel(README): render_readme(),
    }
    for name, text in outputs.items():
        (ROOT / name).write_text(text)
    return outputs


def check_outputs() -> list[str]:
    ledger = build_ledger()
    document = render_document(ledger)
    control = build_control(ledger, document)
    expected = {
        rel(LEDGER): json_text(ledger),
        rel(DOCUMENT): document,
        rel(CONTROL): json_text(control),
        rel(README): render_readme(),
    }
    stale = []
    for name, text in expected.items():
        path = ROOT / name
        if not path.is_file() or path.read_text() != text:
            stale.append(name)
    return stale


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("write")
    sub.add_parser("check")
    validate = sub.add_parser("validate-doc")
    validate.add_argument("--document", required=True)
    args = parser.parse_args(argv)
    if args.command == "write":
        write_outputs()
        return 0
    if args.command == "check":
        stale = check_outputs()
        if stale:
            print("stale generated hosted-run ledger outputs: " + ", ".join(stale), file=sys.stderr)
            return 1
        print("hosted-run red/green ledger outputs current")
        return 0
    if args.command == "validate-doc":
        result = validate_successor_document((ROOT / args.document).read_text())
        print(json_text(result), end="")
        return 0 if result["holds"] else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
