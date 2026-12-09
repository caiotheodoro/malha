"""Wave-28 integration-branch hosted-run ledger: one green, two red, two cancelled (D373).

    uv run python scripts/hostedruns_w28_integration_ledger.py write
    uv run python scripts/hostedruns_w28_integration_ledger.py check
    uv run python scripts/hostedruns_w28_integration_ledger.py validate-doc --document PATH

All three commands are offline. They read the committed GitHub API observations and the
byte-stored artifact zips. They never call GitHub, run validation, execute an episode,
call a model or edit the external verifier report.

The class of each run is derived from the stored API observation, never from a list in
this file: `completed`/`success` is terminal green for its exact head only,
`completed`/`failure` is terminal red about its exact head, and `completed`/`cancelled`
is cancelled, which is incomplete evidence: neither red nor green. A cancelled run's
uploaded partial logs are stored and hashed but no test count is read from them. Nothing
here validates the commit that stores it, and nothing here is closure, release,
receipt-slot, replication, owner, adjudication, publication or upload evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D373"
LANE = "hostedruns-five-integration-ledger"
BRANCH = "hillclimb/w28-integrated-malha"
# Identity only. Order and class are derived from the stored observations.
RUN_IDS = [48234984319, 48240811599, 48244666374, 48255326583, 48270023031]
OUT_REPO_DIR = "results/repro/hostedruns_w28_integration_ledger"
OUT_DIR = ROOT / OUT_REPO_DIR
SOURCE_DIR = OUT_DIR / "sources"
ZIP_DIR = OUT_DIR / "artifact_zips"
RECEIPT_DIR = OUT_DIR / "receipts"
LEDGER_REPO_PATH = OUT_REPO_DIR + "/W28_INTEGRATION_HOSTED_RUN_LEDGER.json"
CONTROL_REPO_PATH = OUT_REPO_DIR + "/W28_INTEGRATION_HOSTED_RUN_CONTROL.json"
README_REPO_PATH = OUT_REPO_DIR + "/README.md"
DOCUMENT_REPO_PATH = "docs/W28_HOSTEDRUNS_FIVE_INTEGRATION_LEDGER.md"
SCRIPT_REPO_PATH = "scripts/hostedruns_w28_integration_ledger.py"
LEDGER = ROOT / LEDGER_REPO_PATH
CONTROL = ROOT / CONTROL_REPO_PATH
README = ROOT / README_REPO_PATH
DOCUMENT = ROOT / DOCUMENT_REPO_PATH
VERIFIER_COPY = SOURCE_DIR / "w28_verifier.normalized.md"
DECISIONS = ROOT / "docs" / "DECISIONS.md"
LEDGER_SCHEMA = "malha-w28-integration-hosted-run-ledger/1"
CONTROL_SCHEMA = "malha-w28-integration-hosted-run-control/1"
DOC_LINT_SCHEMA = "malha-w28-integration-hosted-run-successor-doc-lint/1"
FULL_JOB = "fresh-clone-tex"
EXTENDED_JOB = "fresh-clone"
RECEIPT_MEMBER = "validation_receipt.json"
REDACTED_EMAIL = "[redacted-email]"
HOME_MARKER = "/home/<user>"
MACHINE_HOME = "/home/" + "ubuntu"  # split so this file does not match itself
GREEN = "terminal_green_exact_head"
RED = "terminal_red"
CANCELLED = "cancelled_incomplete"
OTHER = "not_classified"
CLASS_WORDS = {GREEN: "terminal green", RED: "terminal red", CANCELLED: "cancelled"}
CLASS_MEANING = {
    GREEN: "terminal green hosted validation evidence for this exact head only",
    RED: "terminal red evidence preserved as red about this exact head",
    CANCELLED: "cancelled before validation finished: incomplete evidence, neither red nor green",
    OTHER: "not classified; no evidence reading is made",
}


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


def unredacted_email_fields(obj, trail: str = "") -> list[str]:
    found = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{trail}.{key}" if trail else key
            if key == "email" and value not in (REDACTED_EMAIL, None):
                found.append(here)
            found += unredacted_email_fields(value, here)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            found += unredacted_email_fields(value, f"{trail}[{i}]")
    return found


def classify(status, conclusion) -> str:
    if status != "completed":
        return OTHER
    return {"success": GREEN, "failure": RED, "cancelled": CANCELLED}.get(conclusion, OTHER)


def tier_from_artifact_name(name: str) -> str:
    if name.startswith("validation-receipt-full-"):
        return "full"
    if name.startswith("validation-receipt-"):
        return "extended"
    return "unknown"


def tier_from_job_name(name: str) -> str:
    return "full" if name == FULL_JOB else "extended" if name == EXTENDED_JOB else "unknown"


def test_summary(receipt: dict) -> dict:
    tests = {}
    for step in receipt.get("steps") or []:
        if step.get("step") == "test":
            tests = step.get("tests") or {}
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


def receipt_row(run_id: int, tier: str, receipt_bytes: bytes) -> dict:
    receipt = json.loads(receipt_bytes.decode())
    receipt_path = RECEIPT_DIR / f"{run_id}_{tier}_validation_receipt.json"
    stored = receipt_path.read_bytes() if receipt_path.is_file() else None
    steps = receipt.get("steps") or []
    return {
        "path": rel(receipt_path),
        "sha256": sha256(receipt_bytes),
        "bytes": len(receipt_bytes),
        "stored_copy_matches_zip_member": stored == receipt_bytes,
        "commit": receipt.get("commit"),
        "content_tree_sha256": receipt.get("content_tree_sha256"),
        "tier": receipt.get("tier"),
        "step_count": len(steps),
        "all_steps_passed": receipt.get("all_steps_passed"),
        "steps_not_passed": receipt.get("steps_not_passed"),
        "tree_clean_before": receipt.get("tree_clean_before"),
        "tree_clean_after": receipt.get("tree_clean_after"),
        "changed_by_validation": receipt.get("changed_by_validation"),
        "validation_run_id": receipt.get("validation_run_id"),
        "tests": test_summary(receipt),
    }


def artifact_rows(run_id: int) -> list[dict]:
    rows = []
    artifacts = source_body(run_id, "artifacts").get("artifacts") or []
    for artifact in sorted(artifacts, key=lambda row: row.get("id") or 0):
        name = artifact.get("name") or ""
        tier = tier_from_artifact_name(name)
        zip_path = ZIP_DIR / f"{run_id}_{name}.zip"
        if not zip_path.is_file():
            raise FileNotFoundError(f"missing committed artifact zip: {zip_path}")
        zip_bytes = zip_path.read_bytes()
        zip_sha = sha256(zip_bytes)
        with zipfile.ZipFile(zip_path) as zf:
            members = sorted(zf.namelist())
            member_rows = [
                {"name": member, "sha256": sha256(zf.read(member)), "bytes": zf.getinfo(member).file_size}
                for member in members
            ]
            receipt_bytes = zf.read(RECEIPT_MEMBER) if RECEIPT_MEMBER in members else None
        rows.append({
            "artifact_id": artifact.get("id"),
            "artifact_name": name,
            "tier": tier,
            "created_at": artifact.get("created_at"),
            "expires_at": artifact.get("expires_at"),
            "size_in_bytes_at_api": artifact.get("size_in_bytes"),
            "api_digest": artifact.get("digest"),
            "api_head_sha": (artifact.get("workflow_run") or {}).get("head_sha"),
            "zip": {
                "path": rel(zip_path),
                "sha256": zip_sha,
                "bytes": len(zip_bytes),
                "api_digest_matches_stored_bytes": artifact.get("digest") == "sha256:" + zip_sha,
                "api_size_matches_stored_bytes": artifact.get("size_in_bytes") == len(zip_bytes),
                "members": member_rows,
            },
            "validation_receipt_present": receipt_bytes is not None,
            "validation_receipt": receipt_row(run_id, tier, receipt_bytes) if receipt_bytes is not None else None,
            "test_counts_read_from_this_artifact": receipt_bytes is not None,
        })
    return rows


def job_rows(run_id: int) -> list[dict]:
    rows = []
    jobs = source_body(run_id, "jobs").get("jobs") or []
    for job in sorted(jobs, key=lambda row: row.get("id") or 0):
        steps = job.get("steps") or []
        rows.append({
            "job_id": job.get("id"),
            "name": job.get("name"),
            "tier": tier_from_job_name(job.get("name") or ""),
            "status": job.get("status"),
            "conclusion": job.get("conclusion"),
            "head_sha": job.get("head_sha"),
            "run_attempt": job.get("run_attempt"),
            "started_at": job.get("started_at"),
            "completed_at": job.get("completed_at"),
            "html_url": job.get("html_url"),
            "step_count_at_api": len(steps),
            "steps_not_success_or_skipped": [
                {"number": step.get("number"), "name": step.get("name"), "status": step.get("status"), "conclusion": step.get("conclusion")}
                for step in steps
                if step.get("conclusion") not in ("success", "skipped")
            ],
        })
    return rows


def build_run(run_id: int) -> dict:
    run = source_body(run_id, "run")
    jobs = job_rows(run_id)
    artifacts = artifact_rows(run_id)
    state = classify(run.get("status"), run.get("conclusion"))
    receipts = [row["validation_receipt"] for row in artifacts if row["validation_receipt"]]
    content_hashes = sorted({str(receipt.get("content_tree_sha256")) for receipt in receipts})
    head = run.get("head_sha")
    job_conclusions = sorted({str(job.get("conclusion")) for job in jobs})
    return {
        "run_id": run_id,
        "api_id_matches": run.get("id") == run_id,
        "html_url": run.get("html_url"),
        "workflow": {"id": run.get("workflow_id"), "name": run.get("name"), "path": run.get("path"), "run_number": run.get("run_number"), "run_attempt": run.get("run_attempt")},
        "event": run.get("event"),
        "branch": run.get("head_branch"),
        "exact_head": head,
        "head_commit_subject": ((run.get("head_commit") or {}).get("message") or "").splitlines()[0] if (run.get("head_commit") or {}).get("message") else "",
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "created_at": run.get("created_at"),
        "run_started_at": run.get("run_started_at"),
        "updated_at": run.get("updated_at"),
        "jobs": jobs,
        "classification": {
            "state": state,
            "words": CLASS_WORDS.get(state),
            "meaning": CLASS_MEANING[state],
            "derived_from": "status and conclusion of the stored run observation",
            "green_validation_evidence": state == GREEN,
            "red_validation_evidence": state == RED,
            "incomplete_neither_red_nor_green": state == CANCELLED,
            "job_conclusions": job_conclusions,
            "every_job_conclusion_equals_run_conclusion": job_conclusions == [str(run.get("conclusion"))],
            "receipt_count": len(receipts),
            "every_receipt_all_steps_passed": bool(receipts) and all(r.get("all_steps_passed") is True for r in receipts),
            "any_receipt_all_steps_passed": any(r.get("all_steps_passed") is True for r in receipts),
        },
        "artifacts": artifacts,
        "receipt_provenance": {
            "artifact_count": len(artifacts),
            "receipt_count": len(receipts),
            "tiers_with_receipt": sorted(str(receipt.get("tier")) for receipt in receipts),
            "content_tree_sha256_values": content_hashes,
            "content_tree_sha256_consistent_across_tiers": len(content_hashes) == 1 if receipts else None,
            "every_receipt_commit_matches_run_head": all(r.get("commit") == head for r in receipts) if receipts else None,
            "every_receipt_stored_copy_matches_zip_member": all(r["stored_copy_matches_zip_member"] for r in receipts) if receipts else None,
            "every_api_artifact_digest_matches_stored_zip": all(row["zip"]["api_digest_matches_stored_bytes"] for row in artifacts),
            "every_api_artifact_head_matches_run_head": all(row["api_head_sha"] == head for row in artifacts),
        },
    }


def git_ancestor(older: str, newer: str):
    result = subprocess.run(["git", "merge-base", "--is-ancestor", older, newer], cwd=ROOT, capture_output=True, check=False)
    if result.returncode in (0, 1):
        return result.returncode == 0
    return None


def supersession_rows(runs: list[dict]) -> list[dict]:
    """Timestamps and ancestry between consecutive runs; the cause of a cancellation is not asserted."""
    rows = []
    for earlier, later in itertools.pairwise(runs):
        rows.append({
            "earlier_run_id": earlier["run_id"],
            "earlier_class": earlier["classification"]["state"],
            "earlier_updated_at": earlier["updated_at"],
            "later_run_id": later["run_id"],
            "later_created_at": later["created_at"],
            "later_run_created_before_earlier_run_last_update": later["created_at"] <= earlier["updated_at"],
            "earlier_head_is_ancestor_of_later_head": git_ancestor(earlier["exact_head"], later["exact_head"]),
        })
    return rows


def build_ledger() -> dict:
    runs = sorted((build_run(run_id) for run_id in RUN_IDS), key=lambda row: (row["created_at"] or "", row["run_id"]))
    by_class: dict[str, list[int]] = {GREEN: [], RED: [], CANCELLED: [], OTHER: []}
    for row in runs:
        by_class[row["classification"]["state"]].append(row["run_id"])
    emails = {}
    for path in sorted(SOURCE_DIR.glob("*.json")):
        emails[path.name] = unredacted_email_fields(load_json(path))
    last = runs[-1]
    return {
        "schema": LEDGER_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline exact identity, class, artifact-digest and receipt-digest ledger for the five wave-28 integration-branch hosted repro runs",
        "generator": {"path": SCRIPT_REPO_PATH, "sha256": sha256_file(ROOT / SCRIPT_REPO_PATH)},
        "branch": BRANCH,
        "sources": source_file_rows(),
        "source_redaction": {
            "rule": "every JSON field named `email` in a stored API observation holds the redaction marker; no other field was changed",
            "marker": REDACTED_EMAIL,
            "unredacted_email_fields": emails,
            "holds": not any(emails.values()),
        },
        "runs": runs,
        "classes": {
            "chronological_run_order": [row["run_id"] for row in runs],
            "terminal_green_exact_head": by_class[GREEN],
            "terminal_red": by_class[RED],
            "cancelled_incomplete": by_class[CANCELLED],
            "not_classified": by_class[OTHER],
            "every_run_on_integration_branch": all(row["branch"] == BRANCH for row in runs),
            "every_run_push_triggered_attempt_1": all(row["event"] == "push" and row["workflow"]["run_attempt"] == 1 for row in runs),
            "last_run_id": last["run_id"],
            "last_run_class": last["classification"]["state"],
            "last_run_exact_head": last["exact_head"],
        },
        "consecutive_runs": supersession_rows(runs),
        "interpretation": [
            "A failure run remains red evidence about its exact head even though a later exact head is green.",
            "A cancelled run is incomplete: it is neither red nor green, and its partial logs are stored without any count being read from them.",
            "The success run is hosted validation evidence for its exact head only; it validates no later commit, including the commit that stores this ledger.",
            "Why a run was cancelled is not recorded by the stored observations; only the timestamps and ancestry of consecutive runs are.",
        ],
        "boundaries": {
            "red_runs_remain_red_evidence_about_their_exact_heads": True,
            "cancelled_runs_are_incomplete_neither_red_nor_green": True,
            "green_run_is_exact_head_evidence_only": True,
            "green_run_validates_this_later_preservation_commit": False,
            "test_counts_read_from_cancelled_run_artifacts": False,
            "wave17_closure_evidence": False,
            "wave28_closure_evidence": False,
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
    for i, line in enumerate(lines):
        if line.startswith("#") and needle.lower() in line.lower():
            start = i + 1
            level = len(line) - len(line.lstrip("#"))
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("#") and len(lines[i]) - len(lines[i].lstrip("#")) <= level:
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
    rows: dict[int, str] = {}
    current = None
    for line in heading_section(text, heading).splitlines():
        match = re.match(r"^(\d+)\.\s+(.*\S)\s*$", line)
        if match:
            current = int(match.group(1))
            rows[current] = match.group(2).strip()
        elif current is not None and line.startswith((" ", "\t")) and line.strip():
            rows[current] += " " + line.strip()
    return rows


def markdown_lines(text: str) -> list[str]:
    """Logical lines: a hard-wrapped paragraph or list item is read as one line."""
    out: list[str] = []
    open_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            open_block = False
            continue
        starts_block = bool(re.match(r"(?:[-*+]\s|\d+\.\s|#|\||```)", line))
        if open_block and not starts_block:
            out[-1] += " " + line
        else:
            out.append(line)
        open_block = not line.startswith(("#", "|", "```"))
    return out


def negated_near(line: str, start: int) -> bool:
    prefix = re.split(r"[.;]\s+", line[max(0, start - 72):start].lower())[-1]
    return bool(re.search(r"\b(?:no|not|never|neither|nor|do\s+not|does\s+not|did\s+not|without)\b", prefix))


GREEN_WORDS = re.compile(r"\b(?:terminal\s+green|green\s+validation|conclusion\s+success|completed\s+successfully)\b")
RED_WORDS = re.compile(r"\b(?:terminal\s+red|conclusion\s+failure|red\s+validation)\b")
CANCELLED_WORDS = re.compile(r"\bcancell?ed\b")
OVERCLAIM_PATTERNS = [
    ("wave17_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+17\b|\bwave[-\s]+17\s+is\s+closed\b", re.IGNORECASE)),
    ("wave28_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+28\b|\bwave[-\s]+28\s+is\s+closed\b", re.IGNORECASE)),
    ("release_closure_overclaim", re.compile(r"\brelease\s+(?:ordering\s+)?(?:is\s+)?(?:closed|complete|ready)\b|\brelease[-\s]+closure\b", re.IGNORECASE)),
    ("receipt_slot_transfer_overclaim", re.compile(r"\b(?:transfers?|transferred)\s+(?:into\s+)?(?:the\s+)?(?:active\s+)?receipt\s+slot", re.IGNORECASE)),
    ("third_party_overclaim", re.compile(r"\bthird[- ]party\s+(?:validation|execution|replication)\s+(?:evidence\s+)?(?:exists|is\s+established)\b", re.IGNORECASE)),
    ("independent_operator_overclaim", re.compile(r"\bindependent[- ]operator\s+evidence\s+exists\b", re.IGNORECASE)),
    ("later_commit_validation_overclaim", re.compile(r"\bvalidates\s+(?:the\s+|a\s+)?later\s+(?:preservation\s+)?commit\b", re.IGNORECASE)),
]


def words_near_run(line: str, run_id: int, pattern: re.Pattern) -> bool:
    """True when un-negated class words sit in the sentence that names the run."""
    lower = line.lower()
    for sentence in re.split(r"(?<=[.;])\s+", lower):
        if str(run_id) not in sentence:
            continue
        for match in pattern.finditer(sentence):
            if not negated_near(sentence, match.start()):
                return True
    return False


def class_stated(text: str, run_id: int, state: str) -> bool:
    pattern = {GREEN: GREEN_WORDS, RED: RED_WORDS, CANCELLED: CANCELLED_WORDS}[state]
    return any(words_near_run(line, run_id, pattern) for line in markdown_lines(text))


def overclaim_lines(text: str, classes: dict[int, str]) -> list[dict]:
    bad = []
    for line in markdown_lines(text):
        for run_id, state in classes.items():
            if state != GREEN and words_near_run(line, run_id, GREEN_WORDS):
                bad.append({"problem": f"run_{run_id}_reclassified_green", "line": line})
            if state == CANCELLED and words_near_run(line, run_id, RED_WORDS):
                bad.append({"problem": f"cancelled_run_{run_id}_reclassified_red", "line": line})
            if state == RED and words_near_run(line, run_id, CANCELLED_WORDS):
                bad.append({"problem": f"red_run_{run_id}_reclassified_cancelled", "line": line})
        for label, pattern in OVERCLAIM_PATTERNS:
            match = pattern.search(line)
            if match and not negated_near(line, match.start()):
                bad.append({"problem": label, "line": line})
    return bad


def validate_successor_document(text: str, ledger: dict | None = None) -> dict:
    """Lint a successor readiness/integration report against the five exact runs."""
    ledger = ledger or build_ledger()
    problems = []
    if LEDGER_REPO_PATH not in text:
        problems.append("hosted_run_ledger_not_cited")
    classes = {row["run_id"]: row["classification"]["state"] for row in ledger["runs"]}
    for row in ledger["runs"]:
        run_id = row["run_id"]
        if str(run_id) not in text:
            problems.append(f"run_{run_id}_id_missing")
        if str(row["exact_head"]) not in text:
            problems.append(f"run_{run_id}_exact_head_missing")
        state = classes[run_id]
        if state in CLASS_WORDS and not class_stated(text, run_id, state):
            problems.append(f"run_{run_id}_{state}_state_missing")
    lower = " ".join(text.lower().split())
    if not ("both tiers" in lower and "success" in lower):
        problems.append("green_both_tier_scope_missing")
    if "exact-head" not in lower and "exact head" not in lower:
        problems.append("exact_head_scope_missing")
    if not ("later" in lower and ("does not validate" in lower or "not validation evidence for" in lower)):
        problems.append("later_commit_boundary_missing")
    if not ("remain red" in lower or "stay red" in lower or "preserved as red" in lower):
        problems.append("red_preservation_statement_missing")
    if "neither red nor green" not in lower:
        problems.append("cancelled_neither_red_nor_green_statement_missing")
    overclaims = overclaim_lines(text, classes)
    problems += [row["problem"] for row in overclaims]
    return {
        "schema": DOC_LINT_SCHEMA,
        "subject": {"run_ids": [row["run_id"] for row in ledger["runs"]], "ledger": LEDGER_REPO_PATH},
        "overclaim_lines": overclaims,
        "problems": sorted(set(problems)),
        "holds": not problems,
    }


def class_sentence(run: dict) -> str:
    state = run["classification"]["state"]
    head = f"Run `{run['run_id']}` of `{run['exact_head']}`"
    if state == GREEN:
        return head + " is terminal green for that exact head only; it completed with conclusion success."
    if state == RED:
        return head + " is terminal red; it completed with conclusion failure."
    if state == CANCELLED:
        return head + " was cancelled; it is incomplete."
    return head + " is not classified."


def summary_sentences(ledger: dict) -> str:
    parts = [class_sentence(run) for run in ledger["runs"]]
    greens = [run for run in ledger["runs"] if run["classification"]["state"] == GREEN]
    if greens and all(run["classification"]["every_job_conclusion_equals_run_conclusion"] for run in greens):
        parts.append("On the green run both tiers concluded success.")
    parts.append("The red runs remain red about their exact heads and are not reclassified by the later green run.")
    parts.append("The cancelled runs are incomplete, neither red nor green.")
    parts.append("The green evidence is exact-head evidence and does not validate a later preservation commit.")
    return " ".join(parts)


def render_document(ledger: dict) -> str:
    runs = ledger["runs"]
    lines = [
        "# Wave-28 integration-branch hosted runs: one green, two red, two cancelled",
        "",
        f"Generated by `{SCRIPT_REPO_PATH}`; do not edit by hand.",
        "",
        "## Exact hosted-run identities and classes",
        "",
        f"The wave-28 independent verifier's nonblocking finding 2 observed that none of the five hosted `repro` runs on `{BRANCH}` was stored in the tree. They are stored here with their exact heads, classes and digest provenance, in order of creation. The class of each run is derived from the status and conclusion of its stored GitHub API observation.",
        "",
        "| run | exact head | status | conclusion | class | jobs | created | last update |",
        "|---:|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        jobs = ", ".join(f"{job['name']}={job['conclusion']}" for job in run["jobs"])
        lines.append(
            f"| `{run['run_id']}` | `{run['exact_head']}` | {run['status']} | {run['conclusion']} | "
            f"{run['classification']['state']} | {jobs} | {run['created_at']} | {run['updated_at']} |"
        )
    lines += [
        "",
        summary_sentences(ledger),
        "",
        "## Artifact digest provenance",
        "",
        "| run | tier | artifact id | zip SHA-256 (GitHub API digest = stored bytes) | zip bytes | members | receipt in zip |",
        "|---:|---|---:|---|---:|---:|---|",
    ]
    for run in runs:
        for artifact in run["artifacts"]:
            lines.append(
                f"| `{run['run_id']}` | {artifact['tier']} | `{artifact['artifact_id']}` | `{artifact['zip']['sha256']}` | "
                f"{artifact['zip']['bytes']} | {len(artifact['zip']['members'])} | {'yes' if artifact['validation_receipt_present'] else 'no'} |"
            )
    lines += [
        "",
        f"Each artifact zip is committed byte-for-byte under `{OUT_REPO_DIR}/artifact_zips/`. Where a zip holds `{RECEIPT_MEMBER}`, the copy under `receipts/` is byte-identical to that member. The zips of the cancelled runs hold partial step logs and no receipt; they are stored and hashed, and nothing is counted from them.",
        "",
        "## Validation counts rendered from stored receipts",
        "",
        "Only runs that wrote a receipt appear. No row exists for a cancelled run, because a cancelled run has no receipt.",
        "",
        "| run | tier | receipt SHA-256 | receipt commit | steps | collected | passed | failed | errors | skipped | all steps passed | steps not passed |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for run in runs:
        for artifact in run["artifacts"]:
            receipt = artifact["validation_receipt"]
            if not receipt:
                continue
            tests = receipt["tests"]
            lines.append(
                f"| `{run['run_id']}` | {artifact['tier']} | `{receipt['sha256']}` | `{receipt['commit']}` | {receipt['step_count']} | "
                f"{tests['collected']} | {tests['passed']} | {tests['failed_count']} | {tests['error_count']} | {tests['skipped_count']} | "
                f"{receipt['all_steps_passed']} | {', '.join(receipt['steps_not_passed'] or []) or '-'} |"
            )
    lines += [
        "",
        "## Consecutive runs",
        "",
        "The stored observations give timestamps and ancestry, not the reason a run was cancelled. The verifier report attributes the two cancellations to a later push in the same concurrency group; that attribution is the verifier's and is kept in the stored copy of its report.",
        "",
        "| earlier run | class | earlier last update | later run | later created | later created before earlier last update | earlier head is ancestor of later head |",
        "|---:|---|---|---:|---|---|---|",
    ]
    for row in ledger["consecutive_runs"]:
        lines.append(
            f"| `{row['earlier_run_id']}` | {row['earlier_class']} | {row['earlier_updated_at']} | `{row['later_run_id']}` | "
            f"{row['later_created_at']} | {row['later_run_created_before_earlier_run_last_update']} | {row['earlier_head_is_ancestor_of_later_head']} |"
        )
    lines += [
        "",
        "## Successor-document contract",
        "",
        f"- cite `{LEDGER_REPO_PATH}`;",
        "- name all five run ids with their exact heads;",
        "- state each run's class in the sentence that names it: terminal green / conclusion success, terminal red / conclusion failure, or cancelled;",
        "- state that both tiers of the green run concluded success, and that the green evidence is exact-head evidence that does not validate a later commit;",
        "- state that the red runs remain red;",
        "- state that the cancelled runs are neither red nor green;",
        "- do not claim wave-17 or wave-28 closure, release closure or readiness, receipt-slot transfer, third-party execution, independent-operator evidence or later-commit validation from this evidence.",
        "",
        "```sh",
        f"uv run python {SCRIPT_REPO_PATH} validate-doc --document PATH",
        "```",
        "",
        "The lint is deliberately narrow: exact identities, minimum class language and several explicit overclaims. A person still judges substantive accuracy.",
        "",
        "## Boundary",
        "",
        "This artifact stores hosted-run identities and evidence provenance. It is not a validation run, not a reproduction, not a wave closure, not a release action and not evidence for the commit that stores it. Release ordering and the active receipt slots are untouched; green evidence here moves no slot.",
    ]
    return "\n".join(lines) + "\n"


def synthetic_successor_document(ledger: dict) -> str:
    return "Successor integration note. " + summary_sentences(ledger) + f" Evidence: `{LEDGER_REPO_PATH}`.\n"


def first_of(ledger: dict, state: str) -> dict:
    return next(row for row in ledger["runs"] if row["classification"]["state"] == state)


def negative_controls(ledger: dict) -> dict:
    positive = synthetic_successor_document(ledger)
    green, red, cancelled = (first_of(ledger, state) for state in (GREEN, RED, CANCELLED))

    def lint(text: str) -> dict:
        return validate_successor_document(text, ledger)

    cases = {
        "missing_ledger_citation_is_refused": (positive.replace(LEDGER_REPO_PATH, "results/repro/ABSENT.json"), "hosted_run_ledger_not_cited"),
        "missing_red_run_id_is_refused": (positive.replace(str(red["run_id"]), "1"), f"run_{red['run_id']}_id_missing"),
        "missing_cancelled_run_id_is_refused": (positive.replace(str(cancelled["run_id"]), "1"), f"run_{cancelled['run_id']}_id_missing"),
        "missing_exact_head_is_refused": (positive.replace(red["exact_head"], "0" * 40), f"run_{red['run_id']}_exact_head_missing"),
        "red_reclassified_green_is_refused": (positive + f"\nRun {red['run_id']} is terminal green validation.\n", f"run_{red['run_id']}_reclassified_green"),
        "cancelled_reclassified_green_is_refused": (positive + f"\nRun {cancelled['run_id']} completed with conclusion success.\n", f"run_{cancelled['run_id']}_reclassified_green"),
        "cancelled_reclassified_red_is_refused": (positive + f"\nRun {cancelled['run_id']} is terminal red.\n", f"cancelled_run_{cancelled['run_id']}_reclassified_red"),
        "red_hidden_as_cancelled_is_refused": (positive + f"\nRun {red['run_id']} was cancelled.\n", f"red_run_{red['run_id']}_reclassified_cancelled"),
        "cancelled_class_omitted_is_refused": (positive.replace(class_sentence(cancelled), f"Run `{cancelled['run_id']}` of `{cancelled['exact_head']}` ran."), f"run_{cancelled['run_id']}_{CANCELLED}_state_missing"),
        "red_class_omitted_is_refused": (positive.replace(class_sentence(red), f"Run `{red['run_id']}` of `{red['exact_head']}` ran."), f"run_{red['run_id']}_{RED}_state_missing"),
        "neither_red_nor_green_omitted_is_refused": (positive.replace("neither red nor green", "not finished"), "cancelled_neither_red_nor_green_statement_missing"),
        "wave28_closure_is_refused": (positive + "\nThis closes wave 28.\n", "wave28_closure_overclaim"),
        "release_overclaim_is_refused": (positive + "\nRelease ordering is closed.\n", "release_closure_overclaim"),
        "receipt_slot_overclaim_is_refused": (positive + f"\nRun {green['run_id']} transfers into the active receipt slot.\n", "receipt_slot_transfer_overclaim"),
        "later_commit_overclaim_is_refused": (positive.replace("does not validate a later preservation commit", "validates the later preservation commit"), "later_commit_validation_overclaim"),
    }
    rows = {}
    for name, (text, expected) in cases.items():
        result = lint(text)
        rows[name] = {"expected_problem": expected, "problems": result["problems"], "refused_for_expected_reason": expected in result["problems"]}
    return {"rows": rows, "holds": all(row["refused_for_expected_reason"] for row in rows.values())}


def build_control(ledger: dict, document_text: str) -> dict:
    verifier = VERIFIER_COPY.read_text()
    finding2 = parse_numbered_findings(verifier, "## Nonblocking findings").get(2) or ""
    decisions = DECISIONS.read_text()
    earlier = decisions[: decisions.find(f"## {DECISION} ")] if f"## {DECISION} " in decisions else decisions
    own = decision_entry(decisions, DECISION)
    run_ids = [row["run_id"] for row in ledger["runs"]]
    return {
        "schema": CONTROL_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT_REPO_PATH,
        "status": "post_hoc_exact_hosted_run_identity_and_reporting_control",
        "ledger": {"path": LEDGER_REPO_PATH, "sha256": sha256(json_text(ledger).encode()), "schema": ledger["schema"]},
        "wave28_verifier_reading": {
            "normalized_copy": {"path": rel(VERIFIER_COPY), "sha256": sha256_file(VERIFIER_COPY)},
            "normalization": {
                "rule": "the operator home path of the verifier machine is replaced by the marker; no other byte of the report was changed",
                "marker": HOME_MARKER,
                "marker_occurrences": verifier.count(HOME_MARKER),
                "machine_home_path_occurrences": verifier.count(MACHINE_HOME),
            },
            "nonblocking_finding_2_exact_text": finding2,
            "run_ids_named_in_finding_2": [run_id for run_id in run_ids if str(run_id) in finding2],
            "run_ids_named_anywhere_in_report": [run_id for run_id in run_ids if str(run_id) in verifier],
            "finding_2_says_runs_not_stored_in_tree": "stored in the tree" in finding2,
            "finding_2_asks_successor_to_ledger": "should ledger them" in finding2,
        },
        "earlier_decisions_reading": {
            "run_ids_named_in_decisions_before_this_entry": [run_id for run_id in run_ids if str(run_id) in earlier],
            "edited_in_place": False,
            "reading": "Earlier entries stay as written; the ids are supplied by this successor artifact.",
        },
        "own_decision_entry": {
            "decision": DECISION,
            "present": bool(own),
            "post_hoc_marked": "POST HOC" in own,
            "names_every_run_id": all(str(run_id) in own for run_id in run_ids),
        },
        "successor_document_contract": {
            "validator": f"{SCRIPT_REPO_PATH} validate-doc --document PATH",
            "required_citation": LEDGER_REPO_PATH,
            "required_run_ids": run_ids,
            "red_scope_must_remain_red": True,
            "cancelled_scope_is_neither_red_nor_green": True,
            "green_scope_is_exact_head_and_not_later_commit": True,
            "machine_does_not_judge_substantive_readiness": True,
        },
        "generated_document_positive_control": validate_successor_document(document_text, ledger),
        "synthetic_successor_positive_control": validate_successor_document(synthetic_successor_document(ledger), ledger),
        "negative_controls": negative_controls(ledger),
        "execution_boundary": {
            "network_or_download_during_write_check_or_validate_doc": False,
            "hosted_run_triggered_rerun_or_cancelled": False,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "frozen_file_or_sealed_input_edited": False,
            "receipt_slot_or_release_ordering_file_edited": False,
            "external_verifier_report_edited_in_place": False,
            "owner_decision_made": False,
            "wave_closed": False,
            "release_tag_upload_publication_or_pull_request": False,
        },
        "limits": [
            "GitHub API observations are point-in-time metadata; the committed artifact zip bytes and receipt bytes are the durable evidence.",
            "The green run is exact-head hosted validation evidence only and does not validate this preservation commit.",
            "A cancelled run's partial logs are stored but not interpreted; no pass or fail is read from them.",
            "The control is a prose lint, not a scientific adjudicator or closure mechanism.",
        ],
    }


def render_readme() -> str:
    return (
        "# Wave-28 integration-branch hosted-run ledger\n\n"
        f"Generated by `{SCRIPT_REPO_PATH}`; do not edit by hand.\n\n"
        f"- machine ledger: `{LEDGER_REPO_PATH}`\n"
        f"- control: `{CONTROL_REPO_PATH}`\n"
        f"- rendered document and successor contract: `{DOCUMENT_REPO_PATH}`\n\n"
        "`sources/` holds the GitHub REST observations of each run, its jobs and its artifacts (fields named `email` "
        "redacted) and a copy of the wave-28 verifier report (operator home path replaced by a marker). `artifact_zips/` holds every artifact zip byte-for-byte, "
        "including the partial-log zips of the cancelled runs. `receipts/` holds a byte-identical copy of the receipt of "
        "each zip that has one; cancelled runs have none.\n\n"
        f"Offline check: `uv run python {SCRIPT_REPO_PATH} check`.\n"
    )


def expected_outputs() -> dict:
    ledger = build_ledger()
    document = render_document(ledger)
    return {
        LEDGER_REPO_PATH: json_text(ledger),
        DOCUMENT_REPO_PATH: document,
        CONTROL_REPO_PATH: json_text(build_control(ledger, document)),
        README_REPO_PATH: render_readme(),
    }


def write_outputs() -> dict:
    outputs = expected_outputs()
    for name, text in outputs.items():
        (ROOT / name).write_text(text)
    return outputs


def check_outputs() -> list[str]:
    stale = []
    for name, text in expected_outputs().items():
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
        print("wave-28 integration hosted-run ledger outputs current")
        return 0
    result = validate_successor_document((ROOT / args.document).read_text())
    print(json_text(result), end="")
    return 0 if result["holds"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
