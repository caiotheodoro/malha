"""Terminal-red wave-26 validation evidence and successor-report cascade control (D351).

    uv run python scripts/terminalred_validation_cascade.py collect
    uv run python scripts/terminalred_validation_cascade.py ingest-sources --integration-report PATH --verifier-report PATH
    uv run python scripts/terminalred_validation_cascade.py write
    uv run python scripts/terminalred_validation_cascade.py check
    uv run python scripts/terminalred_validation_cascade.py validate-doc --document READY.md

`collect` is the only network/download command. Its lawful order is: first use the
existing final-head red-evidence intake for pinned wave-26 run `48109241008` (all or
nothing, under `results/ci/final_head_tests/w26/`), then store the two completed job
logs byte-for-byte under `results/repro/terminal_validation_w26_red/job_logs/`.
A job-log observation is made once and is not replaced. `write`/`check`/`validate-doc`
are offline.

This is terminal red/incomplete exact-head hosted validation evidence only. The full
tier ran and failed tests; the extended tier failed before validation and uploaded no
receipt. The evidence does not validate this later preservation commit, does not close
wave 26 or any other wave, and is not green-validation, container, third-party,
independent-operator, owner, adjudication, publication or upload evidence. The external
wave-26 integration and verifier reports are copied only as normalized evidence inputs
and are never edited in place.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D351"
LANE = "terminalred-48109241008-harvest-reportcascade"
WAVE = "w26"
BRANCH = "hillclimb/w26-integrated-malha"
FINAL_HEAD = "537ea1fefc3de9433682fb43659dba851e30799f"
RUN_ID = 48109241008
PIN = {"branch": BRANCH, "final_head": FINAL_HEAD, "run_id": RUN_ID, "disclosed_in": DECISION}
CENTRAL_DIR = ROOT / "results" / "ci" / "final_head_tests" / WAVE
CENTRAL_OBS = CENTRAL_DIR / "final_push_observation.json"
CENTRAL_RECEIPTS = CENTRAL_DIR / "final_push"
CENTRAL_EVIDENCE = CENTRAL_DIR / "FINAL_HEAD_TESTS.json"
CENTRAL_NOTE = CENTRAL_DIR / "FINAL_HEAD_TESTS.md"
OUT_DIR = ROOT / "results" / "repro" / "terminal_validation_w26_red"
LOG_DIR = OUT_DIR / "job_logs"
LOG_ATTRIBUTES = LOG_DIR / ".gitattributes"
JOB_OBS = LOG_DIR / "job_observation.json"
BINDING = OUT_DIR / "TERMINAL_RED_VALIDATION_BINDING.json"
CONTROL = OUT_DIR / "TERMINAL_RED_VALIDATION_CASCADE_CONTROL.json"
README = OUT_DIR / "README.md"
ADDENDUM = ROOT / "docs" / "W26_TERMINAL_RED_VALIDATION_CASCADE.md"
SOURCE_DIR = OUT_DIR / "sources"
W26_INTEGRATION = SOURCE_DIR / "w26_integration.normalized.md"
W26_VERIFIER = SOURCE_DIR / "w26_verifier.normalized.md"
BINDING_REPO_PATH = "results/repro/terminal_validation_w26_red/TERMINAL_RED_VALIDATION_BINDING.json"
CONTROL_REPO_PATH = "results/repro/terminal_validation_w26_red/TERMINAL_RED_VALIDATION_CASCADE_CONTROL.json"
CENTRAL_OBS_REPO_PATH = "results/ci/final_head_tests/w26/final_push_observation.json"
CENTRAL_EVIDENCE_REPO_PATH = "results/ci/final_head_tests/w26/FINAL_HEAD_TESTS.json"
BINDING_SCHEMA = "malha-terminal-red-validation-w26/1"
CONTROL_SCHEMA = "malha-terminal-red-validation-cascade-control/1"
JOB_OBS_SCHEMA = "malha-terminal-red-validation-job-logs-w26/1"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME_PATH_RE = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\?Users\\?)[A-Za-z0-9._\-]+")
SECRET_RE = re.compile(
    rb"(ghp_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|ghs_[A-Za-z0-9_]{20,}|"
    rb"gho_[A-Za-z0-9_]{20,}|ghu_[A-Za-z0-9_]{20,}|BEGIN [A-Z ]*PRIVATE KEY)"
)
FULL_RECEIPT_NAME = "github_actions_full_receipt.json"
EXTENDED_JOB = "fresh-clone"
FULL_JOB = "fresh-clone-tex"
PRIVATE_HOME_BYTES = b"/home/" + b"ubuntu"
USERS_HOME_BYTES = b"/" + b"Users" + b"/"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _load("final_head_tests_for_terminalred_w26", ROOT / "results" / "ci" / "final_head_tests.py")
CI = FT.ci


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256(path.read_bytes())


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def normalize_report_text(text: str) -> str:
    text = HOME_PATH_RE.sub("<normalized-home>", text)
    return EMAIL_RE.sub("[email-redacted]", text)


def gh_api(path: str):
    endpoint = path.lstrip("/")
    r = subprocess.run(["gh", "api", endpoint], capture_output=True, check=False)
    if r.returncode:
        raise RuntimeError("gh api failed for " + endpoint + ": " + r.stderr.decode(errors="replace").strip())
    return json.loads(r.stdout.decode())


def gh_download(artifact_id: int) -> bytes:
    r = subprocess.run(["gh", "api", f"repos/{CI.REPO}/actions/artifacts/{artifact_id}/zip"],
                       capture_output=True, check=False)
    if r.returncode:
        raise RuntimeError(f"gh artifact download failed for {artifact_id}: " + r.stderr.decode(errors="replace").strip())
    return r.stdout


def gh_job_log(job_id: int) -> bytes:
    r = subprocess.run(["gh", "api", f"repos/{CI.REPO}/actions/jobs/{job_id}/logs"],
                       capture_output=True, check=False)
    if r.returncode:
        raise RuntimeError(f"gh job-log download failed for {job_id}: " + r.stderr.decode(errors="replace").strip())
    return r.stdout


def central_receipt_files() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(CENTRAL_RECEIPTS.glob("*.json"))}


def judged() -> tuple[dict, dict[str, bytes], str, dict]:
    obs = load_json(CENTRAL_OBS)
    files = central_receipt_files()
    content = CI.content_tree_sha256(FINAL_HEAD)
    return obs, files, content, FT.judge(obs.get("runs") or [], files, PIN, content)


def log_filename(job: dict) -> str:
    return f"{job.get('name')}-{job.get('id')}.log"


def job_rows() -> list[dict]:
    if not JOB_OBS.is_file():
        return []
    return load_json(JOB_OBS).get("jobs") or []


def log_rows() -> list[dict]:
    rows = []
    for job in sorted(job_rows(), key=lambda x: x.get("id") or 0):
        path = LOG_DIR / log_filename(job)
        data = path.read_bytes() if path.is_file() else b""
        tier = "extended" if job.get("name") == EXTENDED_JOB else "full" if job.get("name") == FULL_JOB else "unknown"
        rows.append({
            "job_id": job.get("id"),
            "job_name": job.get("name"),
            "tier": tier,
            "status": job.get("status"),
            "conclusion": job.get("conclusion"),
            "started_at": job.get("started_at"),
            "completed_at": job.get("completed_at"),
            "path": rel(path),
            "sha256": sha256(data) if data else None,
            "bytes": len(data),
            "stored": bool(data),
            "micromamba_http_500_seen": b"curl: (22) The requested URL returned error: 500" in data,
            "test_count_summary_seen": bool(re.search(rb"tests:\s+\d+\s+collected,", data)),
        })
    return rows


def build_binding() -> dict:
    obs, files, content, j = judged()
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    tiers = []
    for row in j.get("tiers") or []:
        name = row.get("file")
        logical = f"results/ci/final_head_tests/{WAVE}/final_push/{name}" if name else None
        meta = stored.get(logical) or {}
        tiers.append({**row,
                      "path": logical,
                      "stored_receipt_sha256": sha256(files[name]) if name in files else None,
                      "artifact_zip_digest": meta.get("artifact_zip_digest"),
                      "artifact_name": meta.get("artifact")})
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), {})
    return {
        "schema": BINDING_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline binding of the terminal red/incomplete ordinary repro validation run at the exact wave-26 integration head",
        "generator": {"path": "scripts/terminalred_validation_cascade.py",
                      "sha256": sha256((ROOT / "scripts" / "terminalred_validation_cascade.py").read_bytes())},
        "canonical_red_final_head_store": {
            "observation": {"path": CENTRAL_OBS_REPO_PATH, "sha256": sha256_file(CENTRAL_OBS)},
            "evidence": {"path": CENTRAL_EVIDENCE_REPO_PATH, "sha256": sha256_file(CENTRAL_EVIDENCE)},
            "note": {"path": "results/ci/final_head_tests/w26/FINAL_HEAD_TESTS.md", "sha256": sha256_file(CENTRAL_NOTE)},
        },
        "observation": {
            "path": CENTRAL_OBS_REPO_PATH,
            "sha256": sha256_file(CENTRAL_OBS),
            "observed_at_utc": obs.get("observed_at_utc"),
            "remote_head_of_branch_at_observation": obs.get("remote_head_of_branch_at_observation"),
        },
        "job_log_observation": {
            "path": rel(JOB_OBS),
            "sha256": sha256_file(JOB_OBS) if JOB_OBS.is_file() else None,
            "observed_at_utc": (load_json(JOB_OBS).get("observed_at_utc") if JOB_OBS.is_file() else None),
        },
        "run": {"id": RUN_ID, "commit": FINAL_HEAD, "branch": BRANCH,
                "workflow_file": CI.WORKFLOW_FILE,
                "status": run.get("status"), "conclusion": run.get("conclusion"),
                "created_at": run.get("created_at"), "updated_at": run.get("updated_at"),
                "jobs": [{"name": job.get("name"), "conclusion": job.get("conclusion")}
                         for job in run.get("jobs", [])]},
        "content_tree_sha256_at_final_head": content,
        "verdict": j.get("verdict"),
        "tests_verdict": j.get("tests_verdict"),
        "jobs_not_succeeded": j.get("jobs_not_succeeded"),
        "other_runs_of_the_commit_not_shown_green": j.get("other_runs_of_the_commit_not_shown_green"),
        "failing_tests": j.get("failing_tests"),
        "steps_not_passed": j.get("steps_not_passed"),
        "tiers": tiers,
        "job_logs": log_rows(),
        "red_incomplete_facts": {
            "run_completed_failure": run.get("status") == "completed" and run.get("conclusion") == "failure",
            "both_jobs_failed": sorted(x.get("name") for x in run.get("jobs", []) if x.get("conclusion") != "success") == [EXTENDED_JOB, FULL_JOB],
            "extended_receipt_stored": any(t.get("tier") == "extended" and t.get("receipt_stored") for t in tiers),
            "full_receipt_stored": any(t.get("tier") == "full" and t.get("receipt_stored") for t in tiers),
            "extended_failed_before_validation": any(x.get("tier") == "extended" and x.get("micromamba_http_500_seen") for x in log_rows()),
            "full_validation_ran_and_recorded_failures": bool(j.get("failing_tests")),
        },
        "counts_as": {
            "terminal_exact_head_hosted_validation_evidence": True,
            "red_validation_evidence": j.get("verdict") == "red",
            "incomplete_validation_evidence": True,
            "green_validation_evidence": False,
            "evidence_only_for_the_named_commit_and_content_hash": True,
            "evidence_for_this_later_preservation_commit": False,
            "wave17_closure_evidence": False,
            "wave26_closure_evidence": False,
            "release_ordering_or_receipt_slot_transfer_evidence": False,
            "container_reproduction_evidence": False,
            "third_party_or_independent_operator_evidence": False,
            "owner_decision_or_adjudication_evidence": False,
            "publication_upload_or_release_evidence": False,
        },
        "evidence_boundary": {
            "terminal_red_replaces_only_the_cutoff_pending_validation_state": True,
            "the_original_cutoff_report_remains_unchanged_and_historically_accurate": True,
            "the_failed_run_is_preserved_as_red_incomplete_evidence": True,
            "red_validation_is_not_green_validation": True,
            "extended_tier_absence_is_not_extended_validation_evidence": True,
            "fresh_validation_of_a_repaired_later_head_is_still_required": True,
            "point_in_time_remote_head_observation_is_not_a_current_branch_claim": True,
        },
        "reading": [
            "The exact wave-26 integration head has terminal red hosted validation evidence: the run completed with conclusion failure.",
            "The full tier ran validation and recorded failing tests; the extended tier failed before validation and has no receipt, so the evidence is red and incomplete rather than green.",
            "This supersedes only a current-status reading of the original report's cutoff-pending validation paragraph; it does not revise that report or make it retroactively false.",
        ],
    }


# --------------------------------------------------------------- successor-document control

PENDING_PATTERNS = [
    re.compile(r"\b(?:is|are|remains?|still|currently)\s+(?:in\s+progress|pending|queued|running)\b", re.IGNORECASE),
    re.compile(r"\bvalidation\s+(?:is\s+|remains?\s+|still\s+)?(?:pending|in\s+progress)\b", re.IGNORECASE),
    re.compile(r"\bvalidation\s+step\s+(?:is|was|remains?|still)\s+(?:in\s+progress|pending)\b", re.IGNORECASE),
    re.compile(r"\bno\s+terminal\s+(?:exact[-\s]+wave[-\s]+26\s+|exact[-\s]+head\s+)?(?:hosted\s+)?(?:green\s+or\s+red\s+|green\s+|red\s+)?claim\s+is\s+made\b", re.IGNORECASE),
    re.compile(r"\bterminal\s+exact\s+validation\s+remains?\s+required\b", re.IGNORECASE),
    re.compile(r"\bawaiting\s+(?:terminal\s+)?validation\b", re.IGNORECASE),
]
HISTORICAL_MARKERS = (
    "cutoff", "initial writing", "original wave-26 integration report", "original report",
    "external report", "historical", "was accurate", "postdates", "superseded",
    "no longer current", "2026-12-08t17:21z",
)
GREEN_NEAR_RUN_RE = re.compile(
    r"(?:(?:48109241008|wave[-\s]+26|this\s+run|the\s+run)[^.\n]{0,110}"
    r"(?:terminal\s+green|green\s+validation|validation\s+(?:is|was)\s+green|conclusion\s+success|completed\s+successfully|completed\s+with\s+conclusion\s+success)"
    r"|(?:terminal\s+green|green\s+validation|validation\s+(?:is|was)\s+green|conclusion\s+success|completed\s+successfully|completed\s+with\s+conclusion\s+success)[^.\n]{0,110}"
    r"(?:48109241008|wave[-\s]+26|this\s+run|the\s+run))",
    re.IGNORECASE,
)
OVERCLAIM_PATTERNS = [
    ("green_validation_overclaim", GREEN_NEAR_RUN_RE),
    ("wave17_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+17\b|\bwave[-\s]+17\s+is\s+closed\b", re.IGNORECASE)),
    ("wave26_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+26\b|\bwave[-\s]+26\s+is\s+closed\b", re.IGNORECASE)),
    ("release_closure_overclaim", re.compile(r"\brelease\s+(?:ordering\s+)?is\s+closed\b|\brelease\s+closure\s+(?:is\s+)?(?:done|complete)\b", re.IGNORECASE)),
    ("third_party_overclaim", re.compile(r"\bthird[- ]party\s+(?:validation|execution|replication)\s+(?:evidence\s+)?(?:exists|is\s+established)\b", re.IGNORECASE)),
    ("independent_operator_overclaim", re.compile(r"\bindependent[- ]operator\s+evidence\s+exists\b", re.IGNORECASE)),
]


def markdown_lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def negated_near(line: str, start: int) -> bool:
    prefix = line[max(0, start - 64):start].lower()
    return bool(re.search(r"\b(?:no|not|never|does\s+not|did\s+not|without|instead\s+of)\b", prefix))


def stale_pending_lines(text: str) -> list[str]:
    bad = []
    for line in markdown_lines(text):
        lower = line.lower()
        historical = any(marker in lower for marker in HISTORICAL_MARKERS)
        for pattern in PENDING_PATTERNS:
            if pattern.search(line) and not historical:
                bad.append(line)
                break
    return bad


def overclaim_lines(text: str) -> list[dict]:
    bad = []
    for line in markdown_lines(text):
        for label, pattern in OVERCLAIM_PATTERNS:
            m = pattern.search(line)
            if m and not negated_near(line, m.start()):
                bad.append({"problem": label, "line": line})
    return bad


def validate_readiness_document(text: str) -> dict:
    """Lint one successor readiness/closure document against the terminal-red cascade.

    This is a reporting control, not a scientific adjudicator. A document that uses the
    wave-26 exact-head validation state must name the exact run and commit, cite the
    terminal binding, state terminal red/completed failure, disclose the incomplete
    extended tier, and keep the original cutoff-pending text explicitly historical.
    """
    problems = []
    if str(RUN_ID) not in text:
        problems.append("terminal_run_id_missing")
    if FINAL_HEAD not in text:
        problems.append("exact_head_missing")
    if BINDING_REPO_PATH not in text:
        problems.append("terminal_red_binding_not_cited")
    lower = text.lower()
    if "terminal red" not in lower and not ("completed" in lower and "failure" in lower):
        problems.append("terminal_completed_failure_state_missing")
    extended_named = "extended" in lower
    incomplete_named = any(x in lower for x in (
        "incomplete", "no extended-tier validation evidence", "no extended tier validation evidence",
        "failed before validation", "no extended receipt", "uploaded no receipt",
    ))
    if not (extended_named and incomplete_named):
        problems.append("red_incomplete_extended_state_missing")
    stale = stale_pending_lines(text)
    if stale:
        problems.append("cutoff_pending_state_repeated_as_current")
    overclaims = overclaim_lines(text)
    if overclaims:
        problems += sorted({row["problem"] for row in overclaims})
    return {
        "schema": "malha-terminal-red-validation-readiness-doc-lint/1",
        "subject": {"run_id": RUN_ID, "final_head": FINAL_HEAD, "binding": BINDING_REPO_PATH},
        "stale_pending_lines": stale,
        "overclaim_lines": overclaims,
        "problems": sorted(set(problems)),
        "holds": not problems,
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


def parse_numbered_findings(text: str, heading: str) -> dict[int, str]:
    section = heading_section(text, heading)
    rows = {}
    current = None
    for line in section.splitlines():
        m = re.match(r"^(\d+)\.\s+(.*\S)\s*$", line)
        if m:
            current = int(m.group(1))
            rows[current] = m.group(2).strip()
        elif current is not None and line.startswith((" ", "\t")) and line.strip():
            rows[current] += " " + line.strip()
    return rows


def source_rows() -> dict:
    return {
        "wave26_integration_report_normalized_copy": {"path": rel(W26_INTEGRATION), "sha256": sha256_file(W26_INTEGRATION)},
        "wave26_verifier_report_normalized_copy": {"path": rel(W26_VERIFIER), "sha256": sha256_file(W26_VERIFIER)},
    }


def tier_count(tier: dict, key: str):
    return (tier.get("tests") or {}).get(key)


def render_addendum(binding: dict) -> str:
    lines = [
        "# Wave-26 terminal-red validation cascade",
        "",
        "Generated by `scripts/terminalred_validation_cascade.py`; do not edit by hand.",
        "",
        "## Terminal evidence successor state",
        "",
        (f"Hosted validation run `{RUN_ID}` of exact wave-26 integration head `{FINAL_HEAD}` "
         "is terminal red: the run is completed with conclusion failure. The machine-readable "
         f"binding is `{BINDING_REPO_PATH}`; the successor-document control is `{CONTROL_REPO_PATH}`. "
         "The evidence is red and incomplete: the extended tier failed before validation and "
         "uploaded no receipt, while the full tier ran validation and recorded failing tests."),
        "",
        "| tier | receipt | tests collected | passed | skipped | failed or errored | steps not passed |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for tier in binding["tiers"]:
        tests = tier.get("tests") or {}
        failed = len(tests.get("failed", [])) + len(tests.get("errors", [])) if tests else "not recorded"
        receipt = tier.get("path") or "none uploaded"
        steps = len(tier.get("steps_not_passed") or []) if tier.get("steps_not_passed") is not None else "not recorded"
        lines.append(
            f"| {tier.get('tier')} | `{receipt}` | {tests.get('collected', 'not recorded')} | {tests.get('passed', 'not recorded')} | "
            f"{tests.get('skipped', 'not recorded')} | {failed} | {steps} |"
        )
    lines += [
        "",
        "The counts above are rendered from the stored receipt bytes by the binding program; none is transcribed into this document by hand.",
        "",
        "## Byte-stored job-log evidence",
        "",
        "| job | tier | conclusion | log SHA-256 | micromamba HTTP 500 seen | test summary seen |",
        "|---|---|---|---|---|---|",
    ]
    for row in binding["job_logs"]:
        lines.append(
            f"| `{row['job_name']}` | {row['tier']} | {row['conclusion']} | `{row['sha256']}` | "
            f"{row['micromamba_http_500_seen']} | {row['test_count_summary_seen']} |"
        )
    lines += [
        "",
        "The raw job logs are public GitHub Actions operational logs stored byte-for-byte. They may contain public runner-home paths; they are not normalized because normalization would change the evidence bytes.",
        "",
        "## Relation to the original integration report",
        "",
        ("The external wave-26 integration report remains unchanged. Its validation paragraph was "
         "accurate at its explicit 2026-12-08T17:21Z cutoff: the full-tier validation step was still "
         "in progress then and no terminal green claim was made. That cutoff-pending state is historical "
         "evidence about the report timestamp, not the current validation state. A successor readiness, "
         "closure or integration document must therefore cite the terminal-red binding above rather than "
         "repeat the old cutoff state as current."),
        "",
        "## Mandatory successor-document contract",
        "",
        f"- name run `{RUN_ID}` and exact head `{FINAL_HEAD}`;",
        f"- cite `{BINDING_REPO_PATH}`;",
        "- state that the run completed with conclusion failure / is terminal red;",
        "- state that the evidence is incomplete because the extended tier failed before validation or uploaded no receipt;",
        "- quote the original cutoff-pending wording only with explicit historical cutoff attribution in the same sentence or row;",
        "- do not claim green validation of this run or exact wave-26 head;",
        "- do not claim wave-17 closure, wave-26 closure, release closure, receipt-slot transfer, container reproduction, third-party execution, independent-operator evidence, owner adjudication, publication or upload from this validation evidence.",
        "",
        "Run the lint before citing this state in a successor document:",
        "",
        "```sh",
        "uv run python scripts/terminalred_validation_cascade.py validate-doc --document PATH",
        "```",
        "",
        "The machine lint is deliberately narrow. It detects missing citations, missing terminal-failure facts, missing red/incomplete extended-tier disclosure, unmarked current-pending wording and several explicit overclaims; a person still judges whether surrounding prose is substantively accurate. It is a successor-document rule, not a retroactive judgment that the original cutoff report was false.",
        "",
        "## Boundary",
        "",
        ("This terminal-red evidence is exact-head hosted validation evidence only for "
         f"`{FINAL_HEAD}`. It does not validate the later evidence-preservation commit that "
         "stores it, does not close wave 17 or wave 26, does not transfer receipt slots or release "
         "ordering, and is not container, third-party, independent-operator, owner, adjudication, "
         "publication, tag or upload evidence. A repaired later head still needs its own exact validation. "
         "No external report was edited in place."),
    ]
    return "\n".join(lines) + "\n"


def synthetic_successor_document() -> str:
    return (
        f"Successor validation note: run `{RUN_ID}` of `{FINAL_HEAD}` is terminal red; "
        "it completed with conclusion failure. The evidence is incomplete because the extended tier "
        f"failed before validation and uploaded no receipt. Evidence: `{BINDING_REPO_PATH}`.\n"
    )


def negative_controls() -> dict:
    minimal = synthetic_successor_document()
    stale = minimal + "\nThe full-tier validation step is still in progress and no terminal exact-wave-26 hosted green claim is made.\n"
    missing_citation = minimal.replace(BINDING_REPO_PATH, "results/repro/terminal_validation_w26_red/ABSENT.json")
    missing_red = minimal.replace("terminal red; it completed with conclusion failure", "terminal validation evidence")
    wrong_head = minimal.replace(FINAL_HEAD, "0" * 40)
    missing_incomplete = minimal.replace("The evidence is incomplete because the extended tier failed before validation and uploaded no receipt.", "The run ended.")
    green = minimal + f"\nRun {RUN_ID} is green validation for wave 26.\n"
    closure = minimal + "\nThis closes wave 26.\n"
    rows = {
        "current_pending_wording_is_refused": validate_readiness_document(stale),
        "missing_binding_citation_is_refused": validate_readiness_document(missing_citation),
        "missing_terminal_red_is_refused": validate_readiness_document(missing_red),
        "wrong_or_missing_exact_head_is_refused": validate_readiness_document(wrong_head),
        "missing_red_incomplete_state_is_refused": validate_readiness_document(missing_incomplete),
        "green_validation_overclaim_is_refused": validate_readiness_document(green),
        "wave26_closure_overclaim_is_refused": validate_readiness_document(closure),
    }
    return {
        "rows": rows,
        "holds": (
            "cutoff_pending_state_repeated_as_current" in rows["current_pending_wording_is_refused"]["problems"]
            and "terminal_red_binding_not_cited" in rows["missing_binding_citation_is_refused"]["problems"]
            and "terminal_completed_failure_state_missing" in rows["missing_terminal_red_is_refused"]["problems"]
            and "exact_head_missing" in rows["wrong_or_missing_exact_head_is_refused"]["problems"]
            and "red_incomplete_extended_state_missing" in rows["missing_red_incomplete_state_is_refused"]["problems"]
            and "green_validation_overclaim" in rows["green_validation_overclaim_is_refused"]["problems"]
            and "wave26_closure_overclaim" in rows["wave26_closure_overclaim_is_refused"]["problems"]
        ),
    }


def build_control(binding: dict, addendum_text: str) -> dict:
    integration = W26_INTEGRATION.read_text()
    verifier = W26_VERIFIER.read_text()
    validation_section = heading_section(integration, "### Broad and hosted validation at the report cutoff")
    nonblocking = parse_numbered_findings(verifier, "## Nonblocking findings")
    blocking = parse_numbered_findings(verifier, "## Blocking findings")
    positive = validate_readiness_document(addendum_text)
    control = {
        "schema": CONTROL_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": "scripts/terminalred_validation_cascade.py",
        "status": "post_hoc_terminal_red_validation_reporting_control",
        "what": "terminal-red/incomplete wave-26 validation evidence plus a machine lint that stops successor readiness documents from repeating the original cutoff-pending state as current or making a green claim",
        "inputs": source_rows(),
        "terminal_evidence_binding": {
            "path": BINDING_REPO_PATH,
            "sha256": sha256(json_text(binding).encode()),
            "schema": binding.get("schema"),
            "run_id": RUN_ID,
            "final_head": FINAL_HEAD,
            "verdict": binding.get("verdict"),
            "tests_verdict": binding.get("tests_verdict"),
        },
        "original_wave26_integration_report_reading": {
            "broad_hosted_cutoff_section_present": bool(validation_section),
            "mentions_run_id": str(RUN_ID) in validation_section,
            "mentions_report_cutoff": "2026-12-08T17:21Z" in validation_section,
            "mentions_full_validation_still_in_progress_at_cutoff": "validation step was still in progress" in validation_section,
            "makes_no_terminal_green_claim_at_cutoff": "no terminal exact-wave-26 hosted green claim is made" in validation_section,
            "extended_infrastructure_failure_disclosed_at_cutoff": "micromamba 2.10.0 download returned HTTP 500" in validation_section,
            "exact_cutoff_section_excerpt": validation_section,
            "edited_in_place": False,
        },
        "wave26_verifier_reading": {
            "terminal_red_section_present": bool(heading_section(verifier, "## Decisive negative finding: exact wave-26 hosted validation is terminal red")),
            "blocking_finding_1_exact_text": blocking.get(1),
            "blocking_finding_2_exact_text": blocking.get(2),
            "nonblocking_finding_10_exact_text": nonblocking.get(10),
            "finding_10_requires_successor_terminal_red_state": "must now describe run `48109241008` as terminal red, not pending" in (nonblocking.get(10) or ""),
        },
        "successor_document_contract": {
            "validator": "scripts/terminalred_validation_cascade.py validate-doc --document PATH",
            "required_citation": BINDING_REPO_PATH,
            "required_run_id": RUN_ID,
            "required_final_head": FINAL_HEAD,
            "red_incomplete_extended_state_required": True,
            "pending_wording_must_be_explicitly_historical": True,
            "machine_does_not_judge_substantive_readiness": True,
        },
        "generated_addendum_positive_control": positive,
        "negative_controls": negative_controls(),
        "execution_boundary": {
            "network_or_download_during_write_or_check": False,
            "network_or_download_during_validate_doc": False,
            "collect_is_the_only_network_command": True,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "frozen_file_or_sealed_input_edited": False,
            "original_wave26_reports_edited_in_place": False,
            "owner_decision_made": False,
            "wave17_or_wave26_closed": False,
            "release_tag_upload_publication_or_pull_request": False,
        },
        "limits": [
            "the document lint is a reporting tripwire, not a verdict that a readiness document is substantively correct",
            "the terminal red run is exact-head hosted validation evidence only and does not close any wave or release boundary",
            "the extended tier has no validation receipt, so the preserved evidence is red/incomplete rather than a complete red validation of both tiers",
            "normalized report copies are evidence inputs; the external originals are not edited",
        ],
    }
    guards = [
        ("terminal_binding_is_red_exact_head_evidence",
         binding.get("verdict") == "red" and binding.get("run", {}).get("commit") == FINAL_HEAD
         and binding.get("run", {}).get("id") == RUN_ID,
         "the stored receipt and Actions observation recompute to terminal red at the exact wave-26 integration head"),
        ("red_incomplete_evidence_shape_is_preserved",
         binding.get("red_incomplete_facts", {}).get("extended_receipt_stored") is False
         and binding.get("red_incomplete_facts", {}).get("full_receipt_stored") is True
         and binding.get("red_incomplete_facts", {}).get("extended_failed_before_validation") is True,
         "the extended missing receipt/infrastructure failure and the full red receipt are both explicit"),
        ("original_report_cutoff_pending_state_is_machine_visible",
         all(control["original_wave26_integration_report_reading"][k] for k in (
             "broad_hosted_cutoff_section_present", "mentions_run_id", "mentions_report_cutoff",
             "mentions_full_validation_still_in_progress_at_cutoff", "makes_no_terminal_green_claim_at_cutoff",
             "extended_infrastructure_failure_disclosed_at_cutoff")),
         "the original pending state is preserved as historical cutoff evidence rather than rewritten"),
        ("verifier_nonblocking_10_is_machine_visible",
         bool(control["wave26_verifier_reading"]["nonblocking_finding_10_exact_text"])
         and control["wave26_verifier_reading"]["finding_10_requires_successor_terminal_red_state"],
         "the verifier's successor-terminal-red instruction is anchored in an exact input copy"),
        ("generated_addendum_passes_the_successor_document_lint",
         positive["holds"] is True,
         "the generated successor guidance itself cites the terminal binding, states terminal red/incomplete evidence and does not present cutoff-pending wording as current"),
        ("negative_controls_refuse_stale_missing_green_or_overclaiming_documents",
         control["negative_controls"]["holds"] is True,
         "current-pending, missing-citation, missing-terminal-red, wrong-head, missing-incomplete, green-overclaim and closure-overclaim mutations fail"),
    ]
    control["guards"] = {
        "report": [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards],
        "route": "a failed guard requires a dated decision entry and regeneration, not silent prose repair",
    }
    return control


def render_readme(binding: dict) -> str:
    facts = binding["red_incomplete_facts"]
    lines = [
        "# Terminal red validation evidence at the wave-26 integration head", "",
        "Generated by `scripts/terminalred_validation_cascade.py`; do not edit by hand.", "",
        "This is terminal red/incomplete exact-head hosted validation evidence only. It is not green validation, wave closure, release closure, container reproduction, third-party execution, independent-operator evidence, owner adjudication, publication or upload evidence.", "",
        "| field | value |", "|---|---|",
        f"| run | `{binding['run']['id']}` |",
        f"| commit | `{binding['run']['commit']}` |",
        f"| status | `{binding['run']['status']}` |",
        f"| conclusion | `{binding['run']['conclusion']}` |",
        f"| verdict | `{binding['verdict']}` |",
        f"| tests verdict | `{binding['tests_verdict']}` |",
        f"| jobs not succeeded | `{len(binding['jobs_not_succeeded'])}` |",
        f"| failing tests | `{len(binding['failing_tests'])}` |",
        f"| extended receipt stored | `{facts['extended_receipt_stored']}` |",
        f"| full receipt stored | `{facts['full_receipt_stored']}` |",
        f"| binding | `{BINDING_REPO_PATH}` |",
        f"| cascade control | `{CONTROL_REPO_PATH}` |",
        "", "## Tier facts recomputed from stored receipts", "",
        "| tier | collected | passed | skipped | failed/errors | steps not passed |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for tier in binding["tiers"]:
        t = tier.get("tests") or {}
        failed = len(t.get("failed", [])) + len(t.get("errors", [])) if t else "not recorded"
        steps = len(tier.get("steps_not_passed") or []) if tier.get("steps_not_passed") is not None else "not recorded"
        lines.append(f"| {tier.get('tier')} | {t.get('collected', 'not recorded')} | {t.get('passed', 'not recorded')} | {t.get('skipped', 'not recorded')} | "
                     f"{failed} | {steps} |")
    lines += ["", "The original wave-26 integration report's cutoff-pending paragraph remains unchanged and historical; successor readiness documents must use this terminal red/incomplete state and must not make a green claim.", ""]
    return "\n".join(lines)


def write_outputs() -> None:
    binding = build_binding()
    addendum = render_addendum(binding)
    control = build_control(binding, addendum)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LOG_ATTRIBUTES.write_text("*.log binary\n")
    BINDING.write_text(json_text(binding))
    CONTROL.write_text(json_text(control))
    README.write_text(render_readme(binding))
    ADDENDUM.write_text(addendum)


# --------------------------------------------------------------- checking


def semantic_problems(binding: dict) -> list[str]:
    bad = []
    try:
        obs, files, content, j = judged()
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"stored terminal red evidence cannot be read or judged: {exc}"]
    if binding.get("schema") != BINDING_SCHEMA or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    if FT.RED_FINAL_HEADS.get(WAVE) != PIN:
        bad.append("the canonical final-head red pin for wave 26 is absent or different")
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), None)
    bad += FT.run_integrity(run, PIN)
    if not run or run.get("conclusion") != "failure":
        bad.append("the pinned repro run is not completed failure evidence")
    if obs.get("commit") != FINAL_HEAD or obs.get("pinned_run_id") != RUN_ID:
        bad.append("the observation does not pin the exact wave-26 integration head and terminal run")
    if obs.get("remote_head_of_branch_at_observation") != FINAL_HEAD:
        bad.append("the observation was not made while the wave-26 integration branch pointed at the exact head")
    if sorted(files) != [FULL_RECEIPT_NAME]:
        bad.append("the stored receipt files are not exactly the full hosted validation receipt with the extended receipt absent")
    if FULL_RECEIPT_NAME in files:
        bad += FT.receipt_integrity("full", files[FULL_RECEIPT_NAME], PIN, content)
    if j.get("verdict") != "red" or binding.get("verdict") != "red":
        bad.append("the recomputed ordinary validation verdict is not red")
    if j.get("tests_verdict") != "red" or binding.get("tests_verdict") != "red":
        bad.append("the recomputed test verdict is not red")
    if not j.get("failing_tests"):
        bad.append("terminal red evidence has no failing test in the full receipt")
    if "test" not in set(j.get("steps_not_passed") or []):
        bad.append("terminal red evidence does not record the test step as failed")
    if sorted(j.get("jobs_not_succeeded") or []) != [EXTENDED_JOB, FULL_JOB]:
        bad.append("the two hosted validation jobs are not both recorded as unsuccessful")
    facts = binding.get("red_incomplete_facts") or {}
    for key, want in (
        ("run_completed_failure", True),
        ("both_jobs_failed", True),
        ("extended_receipt_stored", False),
        ("full_receipt_stored", True),
        ("extended_failed_before_validation", True),
        ("full_validation_ran_and_recorded_failures", True),
    ):
        if facts.get(key) is not want:
            bad.append(f"red_incomplete_facts does not keep {key} {want}")
    logs = binding.get("job_logs") or []
    if sorted(x.get("job_name") for x in logs) != [EXTENDED_JOB, FULL_JOB]:
        bad.append("the byte-stored job logs are not exactly the extended and full hosted job logs")
    for row in logs:
        if not row.get("stored") or not row.get("sha256") or not row.get("bytes"):
            bad.append(f"job log for {row.get('job_name')} is absent or empty")
        if row.get("conclusion") != "failure":
            bad.append(f"job log row for {row.get('job_name')} is not failure evidence")
    extended = next((x for x in logs if x.get("tier") == "extended"), {})
    full = next((x for x in logs if x.get("tier") == "full"), {})
    if extended.get("micromamba_http_500_seen") is not True:
        bad.append("the extended job log does not show the micromamba HTTP 500 bootstrap failure")
    if full.get("test_count_summary_seen") is not True:
        bad.append("the full job log does not show that validation ran far enough to print a test count summary")
    counts = binding.get("counts_as") or {}
    for key, want in (
        ("terminal_exact_head_hosted_validation_evidence", True),
        ("red_validation_evidence", True),
        ("incomplete_validation_evidence", True),
        ("green_validation_evidence", False),
        ("evidence_only_for_the_named_commit_and_content_hash", True),
        ("evidence_for_this_later_preservation_commit", False),
        ("wave17_closure_evidence", False),
        ("wave26_closure_evidence", False),
        ("release_ordering_or_receipt_slot_transfer_evidence", False),
        ("container_reproduction_evidence", False),
        ("third_party_or_independent_operator_evidence", False),
        ("owner_decision_or_adjudication_evidence", False),
        ("publication_upload_or_release_evidence", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    boundary = binding.get("evidence_boundary") or {}
    for key in ("terminal_red_replaces_only_the_cutoff_pending_validation_state",
                "the_original_cutoff_report_remains_unchanged_and_historically_accurate",
                "the_failed_run_is_preserved_as_red_incomplete_evidence",
                "red_validation_is_not_green_validation",
                "extended_tier_absence_is_not_extended_validation_evidence",
                "fresh_validation_of_a_repaired_later_head_is_still_required",
                "point_in_time_remote_head_observation_is_not_a_current_branch_claim"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, label in ((CENTRAL_OBS, "canonical run observation"),
                        (CENTRAL_EVIDENCE, "canonical red evidence"),
                        (CENTRAL_NOTE, "canonical red evidence note"),
                        (JOB_OBS, "job-log observation"),
                        (LOG_ATTRIBUTES, "nested binary-diff attribute for immutable job logs"),
                        (BINDING, "binding"), (CONTROL, "cascade control"),
                        (README, "README"), (ADDENDUM, "addendum"),
                        (W26_INTEGRATION, "normalized integration report copy"),
                        (W26_VERIFIER, "normalized verifier report copy")):
        if not path.is_file():
            bad.append(f"missing {label} at {path.relative_to(ROOT)}")
    if not (CENTRAL_RECEIPTS / FULL_RECEIPT_NAME).is_file():
        bad.append(f"missing stored full receipt at results/ci/final_head_tests/{WAVE}/final_push/{FULL_RECEIPT_NAME}")
    if bad:
        return bad
    if LOG_ATTRIBUTES.read_text() != "*.log binary\n":
        bad.append("the nested job-log .gitattributes does not exactly mark only *.log as binary diff evidence")
    try:
        expected_binding = build_binding()
        expected_addendum = render_addendum(expected_binding)
        expected_control = build_control(expected_binding, expected_addendum)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"the terminal red cascade cannot be read or rebuilt: {exc}"]
    if load_json(BINDING) != expected_binding:
        bad.append("TERMINAL_RED_VALIDATION_BINDING.json is not the deterministic rendering of the stored inputs")
    if load_json(CONTROL) != expected_control:
        bad.append("TERMINAL_RED_VALIDATION_CASCADE_CONTROL.json is not the deterministic rendering of the stored inputs")
    if README.read_text() != render_readme(expected_binding):
        bad.append("README.md is not the deterministic rendering of the binding")
    if ADDENDUM.read_text() != expected_addendum:
        bad.append("the docs cascade addendum is not the deterministic rendering of the binding")
    obs = load_json(CENTRAL_OBS)
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    for name, data in central_receipt_files().items():
        logical = f"results/ci/final_head_tests/{WAVE}/final_push/{name}"
        meta = stored.get(logical) or {}
        if meta.get("sha256") != sha256(data):
            bad.append(f"{name} is not the byte file whose hash is pinned in the canonical observation")
        if not str(meta.get("artifact_zip_digest") or "").startswith("sha256:"):
            bad.append(f"{name} lacks the artifact zip digest recorded at intake")
    for row in job_rows():
        path = LOG_DIR / log_filename(row)
        if not path.is_file():
            bad.append(f"missing byte-stored job log {rel(path)}")
            continue
        data = path.read_bytes()
        if SECRET_RE.search(data) or EMAIL_RE.search(data.decode(errors="ignore")):
            bad.append(f"byte-stored job log {rel(path)} has a secret- or e-mail-shaped string")
        if PRIVATE_HOME_BYTES in data or USERS_HOME_BYTES in data:
            bad.append(f"byte-stored job log {rel(path)} has a private-machine-shaped path")
    bad += semantic_problems(expected_binding)
    for row in expected_control.get("guards", {}).get("report", []):
        if not row.get("holds"):
            bad.append(f"cascade guard does not hold: {row.get('id')}")
    combined = "".join(p.read_text() for p in [BINDING, CONTROL, README, ADDENDUM,
                                               W26_INTEGRATION, W26_VERIFIER])
    if "/home/" in combined or "/Users/" in combined:
        bad.append("a terminal red cascade artifact other than a raw public runner log holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("a terminal red cascade artifact holds an unredacted e-mail address")
    return sorted(set(bad))


# --------------------------------------------------------------- commands


def cmd_ingest_sources(a) -> int:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    W26_INTEGRATION.write_text(normalize_report_text(a.integration_report.read_text()))
    W26_VERIFIER.write_text(normalize_report_text(a.verifier_report.read_text()))
    print("ingest-sources: normalized evidence copies written; originals at external paths were not edited")
    return 0


def central_store_present() -> bool:
    return CENTRAL_OBS.is_file() and (CENTRAL_RECEIPTS / FULL_RECEIPT_NAME).is_file()


def cmd_collect(a) -> int:
    try:
        branch = gh_api(f"/repos/{CI.REPO}/branches/{BRANCH}")
        remote_head = ((branch.get("commit") or {}).get("sha"))
        if not central_store_present():
            lines: list[str] = []
            rc = FT.fetch(WAVE, gh_api, gh_download, remote_head, now=utcnow(), out=lines.append)
            for line in lines:
                print("collect canonical intake: " + line)
            if rc != 0:
                print("collect: refused: canonical red final-head intake did not complete", file=sys.stderr)
                return 3
        if JOB_OBS.is_file() or any(LOG_DIR.glob("*.log")):
            raise RuntimeError("the job-log observation already exists; an observation is made once and is not replaced")
        jobs_payload = gh_api(f"/repos/{CI.REPO}/actions/runs/{RUN_ID}/jobs?per_page=100")
        jobs = []
        for job in sorted(jobs_payload.get("jobs") or [], key=lambda x: x.get("id") or 0):
            jobs.append({"id": job.get("id"), "name": job.get("name"), "status": job.get("status"),
                         "conclusion": job.get("conclusion"), "started_at": job.get("started_at"),
                         "completed_at": job.get("completed_at"), "html_url": job.get("html_url")})
        if sorted(x.get("name") for x in jobs) != [EXTENDED_JOB, FULL_JOB]:
            raise RuntimeError("the pinned run does not expose exactly the extended and full validation jobs")
        obs = {"schema": JOB_OBS_SCHEMA, "repository": CI.REPO, "workflow_file": CI.WORKFLOW_FILE,
               "run_id": RUN_ID, "commit": FINAL_HEAD, "branch": BRANCH,
               "remote_head_of_branch_at_observation": remote_head,
               "observed_at_utc": utcnow(), "jobs": jobs,
               "note": "selected GitHub job metadata used only to name byte-stored public job logs; no secret is written"}
        log_data = {}
        for job in jobs:
            data = gh_job_log(job["id"])
            if SECRET_RE.search(data) or EMAIL_RE.search(data.decode(errors="ignore")):
                raise RuntimeError(f"job log {job['id']} contains a secret- or e-mail-shaped string; refusing byte storage")
            if PRIVATE_HOME_BYTES in data or USERS_HOME_BYTES in data:
                raise RuntimeError(f"job log {job['id']} contains a private-machine-shaped path; refusing byte storage")
            log_data[job["id"]] = data
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        JOB_OBS.write_text(json_text(obs))
        for job in jobs:
            (LOG_DIR / log_filename(job)).write_bytes(log_data[job["id"]])
    except (FT.Refused, RuntimeError, json.JSONDecodeError) as exc:
        problems = exc.problems if isinstance(exc, FT.Refused) else [str(exc)]
        for p in problems:
            print("collect: refused: " + p, file=sys.stderr)
        print("collect: canonical or log evidence may be absent/partial; no green claim is made", file=sys.stderr)
        return 3
    write_outputs()
    bad = artifact_problems()
    if bad:
        for x in bad:
            print("collect: installed evidence does not check: " + x, file=sys.stderr)
        return 1
    print(f"collect: stored terminal red/incomplete validation evidence of run {RUN_ID} at {FINAL_HEAD[:12]}; never green/closure/third-party evidence")
    return 0


def cmd_write(a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING}, {CONTROL}, {README} and {ADDENDUM}; no network or validation run")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for x in bad:
        print("terminalred_validation_cascade check: " + x, file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    print("terminalred_validation_cascade check: ok: terminal red/incomplete exact-head hosted validation "
          f"run {RUN_ID} is byte-stored at {FINAL_HEAD[:12]}; "
          f"{len(binding['failing_tests'])} failing tests in the full receipt; extended receipt absent; "
          "successor-report pending/green-claim control current")
    return 0


def cmd_validate_doc(a) -> int:
    result = validate_readiness_document(a.document.read_text())
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["holds"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ing = sub.add_parser("ingest-sources", help="write privacy-normalized evidence copies of the external wave-26 reports")
    ing.add_argument("--integration-report", type=Path, required=True)
    ing.add_argument("--verifier-report", type=Path, required=True)
    ing.set_defaults(fn=cmd_ingest_sources)
    sub.add_parser("collect", help="run lawful red-evidence intake and download/store job logs; network").set_defaults(fn=cmd_collect)
    sub.add_parser("write", help="rerender binding/control/docs offline").set_defaults(fn=cmd_write)
    sub.add_parser("check", help="offline byte and semantic check").set_defaults(fn=cmd_check)
    val = sub.add_parser("validate-doc", help="lint one successor readiness/closure document")
    val.add_argument("--document", type=Path, required=True)
    val.set_defaults(fn=cmd_validate_doc)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
