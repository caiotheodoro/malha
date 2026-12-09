"""Wave-27 worker-branch repro negative evidence and successor-report cascade (D365).

    uv run python scripts/w27_worker_repro_failure_cascade.py ingest-sources \
        --integration-report PATH --verifier-report PATH
    uv run python scripts/w27_worker_repro_failure_cascade.py collect
    uv run python scripts/w27_worker_repro_failure_cascade.py write
    uv run python scripts/w27_worker_repro_failure_cascade.py check
    uv run python scripts/w27_worker_repro_failure_cascade.py validate-doc --document PATH

`collect` is the only network/download command. It records GitHub Actions run, job
and artifact metadata for the ten `hillclimb/w27/*` worker branches, downloads only
the small public validation-receipt artifacts, verifies their zip digests, extracts
`validation_receipt.json`, and refuses key-shaped bytes. The run/job observation is
made once and is not refreshed in place. `write`, `check` and `validate-doc` are
offline.

This is worker-branch negative/incomplete hosted evidence only. It is not evidence
about the wave-27 integrated head's green run, not a retroactive validation of any
worker branch, and not wave closure, release, container, third-party, owner,
adjudication, publication or upload evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import sys
import urllib.parse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D365"
LANE = "workerrepro10failures-ledger-reportcascade"
REPO = "caiotheodoro/malha"
WORKFLOW_ID = 435945060
WORKFLOW_NAME = "repro"
WORKFLOW_PATH = ".github/workflows/repro.yml"
INTEGRATED_HEAD = "758b382ee96fedc8392300fed3824c673b568267"
BRANCHES = [
    "hillclimb/w27/malha-HEAVY_ALLOWED-container-exactw26-fullpool-reproduction",
    "hillclimb/w27/malha-adversarial-w26-needsfix-verifier-integration-audit",
    "hillclimb/w27/malha-auditcascade-red8-generatedstaleness-repair",
    "hillclimb/w27/malha-extendedtier-micromamba-http500-resilience-endgame",
    "hillclimb/w27/malha-focusedcommand348-manifest-control-repair",
    "hillclimb/w27/malha-hfexactfinalhead-arxivpreflight-residual-endgame",
    "hillclimb/w27/malha-owner-fp-externaldecision-evidence-endgame",
    "hillclimb/w27/malha-releaseci-receiptlayer-staleopen-endgame",
    "hillclimb/w27/malha-terminalred-48109241008-harvest-reportcascade",
    "hillclimb/w27/malha-wave17-closure-lawful-endgame",
]
EXPECTED_RUN_IDS = {
    "hillclimb/w27/malha-HEAVY_ALLOWED-container-exactw26-fullpool-reproduction": 48129881256,
    "hillclimb/w27/malha-adversarial-w26-needsfix-verifier-integration-audit": 48141298585,
    "hillclimb/w27/malha-auditcascade-red8-generatedstaleness-repair": 48132619974,
    "hillclimb/w27/malha-extendedtier-micromamba-http500-resilience-endgame": 48140645425,
    "hillclimb/w27/malha-focusedcommand348-manifest-control-repair": 48135459577,
    "hillclimb/w27/malha-hfexactfinalhead-arxivpreflight-residual-endgame": 48137680451,
    "hillclimb/w27/malha-owner-fp-externaldecision-evidence-endgame": 48134520347,
    "hillclimb/w27/malha-releaseci-receiptlayer-staleopen-endgame": 48134035185,
    "hillclimb/w27/malha-terminalred-48109241008-harvest-reportcascade": 48141269374,
    "hillclimb/w27/malha-wave17-closure-lawful-endgame": 48134353998,
}
CONTAINER_BRANCH = BRANCHES[0]
CANCELLED_RUN_ID = 48129881256
OUT_DIR = ROOT / "results" / "repro" / "w27_worker_repro_failures"
SOURCE_DIR = OUT_DIR / "sources"
RECEIPT_DIR = SOURCE_DIR / "receipts"
OBSERVATION = OUT_DIR / "W27_WORKER_REPRO_OBSERVATION.json"
LEDGER = OUT_DIR / "WORKER_REPRO_FAILURE_LEDGER.json"
CONTROL = OUT_DIR / "WORKER_REPRO_FAILURE_REPORT_CASCADE.json"
README = OUT_DIR / "README.md"
DOC = ROOT / "docs" / "W27_WORKER_REPRO_FAILURE_CASCADE.md"
INTEGRATION_SOURCE = SOURCE_DIR / "w27_integration.normalized.md"
VERIFIER_SOURCE = SOURCE_DIR / "w27_verifier.normalized.md"
OBS_REPO_PATH = "results/repro/w27_worker_repro_failures/W27_WORKER_REPRO_OBSERVATION.json"
LEDGER_REPO_PATH = "results/repro/w27_worker_repro_failures/WORKER_REPRO_FAILURE_LEDGER.json"
CONTROL_REPO_PATH = "results/repro/w27_worker_repro_failures/WORKER_REPRO_FAILURE_REPORT_CASCADE.json"
OBS_SCHEMA = "malha-w27-worker-repro-actions-observation/1"
LEDGER_SCHEMA = "malha-w27-worker-repro-failure-ledger/1"
CONTROL_SCHEMA = "malha-w27-worker-repro-failure-report-cascade/1"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME_PATH_RE = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\?Users\\?)[A-Za-z0-9._\-]+")
SECRET_RE = re.compile(
    rb"(ghp_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|ghs_[A-Za-z0-9_]{20,}|"
    rb"gho_[A-Za-z0-9_]{20,}|ghu_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,}|"
    rb"sk-[A-Za-z0-9_-]{20,}|BEGIN [A-Z ]*PRIVATE KEY)"
)
EXTENDED_VALIDATION_STEP = (
    "lint, tests, privacy, provenance, frozen gate, rebuild byte-identity, pool sample, "
    "export/realism/missing-cells checks"
)
FULL_VALIDATION_STEP = "every step of the extended tier, then arxiv-check and paper-preflight-check"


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


def run_command(args: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, check=False)


def gh_api(path: str):
    r = run_command(["gh", "api", path], cwd=ROOT)
    if r.returncode:
        raise RuntimeError("gh api failed for " + path + ": " + r.stderr.decode(errors="replace"))
    return json.loads(r.stdout.decode())


def gh_download_artifact(artifact_id: int) -> bytes:
    endpoint = f"repos/{REPO}/actions/artifacts/{artifact_id}/zip"
    r = run_command(["gh", "api", endpoint], cwd=ROOT)
    if r.returncode:
        raise RuntimeError(f"artifact download failed for {artifact_id}: " + r.stderr.decode(errors="replace"))
    return r.stdout


def normalize_report_text(text: str) -> str:
    text = HOME_PATH_RE.sub("<normalized-home>", text)
    return EMAIL_RE.sub("[email-redacted]", text)


def git_branch_tip(branch: str) -> str | None:
    r = run_command(["git", "ls-remote", "origin", f"refs/heads/{branch}"], cwd=ROOT)
    if r.returncode or not r.stdout.strip():
        return None
    return r.stdout.decode().split()[0]


def git_commit_message(commit: str | None) -> str:
    if not commit:
        return ""
    r = run_command(["git", "show", "-s", "--format=%B", commit], cwd=ROOT)
    return r.stdout.decode(errors="replace") if r.returncode == 0 else ""


def skip_ci_commit(message: str) -> bool:
    lower = message.lower()
    return "[skip ci]" in lower or "[ci skip]" in lower


def receipt_output_name(run_id: int, artifact_id: int, tier: str) -> str:
    return f"run{run_id}_artifact{artifact_id}_{tier}.validation_receipt.json"


def test_step(receipt: dict) -> dict:
    return next((s for s in receipt.get("steps", []) if s.get("step") == "test"), {})


def receipt_facts(receipt: dict) -> dict:
    step = test_step(receipt)
    tests = step.get("tests") or {}
    skipped = tests.get("skipped", 0)
    skipped_count = len(skipped) if isinstance(skipped, list) else skipped
    return {
        "tier": receipt.get("tier"),
        "commit": receipt.get("commit"),
        "content_tree_sha256": receipt.get("content_tree_sha256"),
        "test_step_status": step.get("status"),
        "test_step_exit_code": step.get("exit_code"),
        "tests_collected": tests.get("collected"),
        "tests_passed": tests.get("passed"),
        "tests_failed_count": len(tests.get("failed") or []),
        "tests_error_count": len(tests.get("errors") or []),
        "tests_skipped_count": skipped_count,
        "failed_tests": tests.get("failed") or [],
        "error_tests": tests.get("errors") or [],
    }


def extract_receipt(run_id: int, artifact: dict, zip_bytes: bytes) -> tuple[dict, bytes]:
    artifact_id = artifact.get("id")
    digest = str(artifact.get("digest") or "").removeprefix("sha256:")
    zip_sha = sha256(zip_bytes)
    if digest and digest != zip_sha:
        raise RuntimeError(f"artifact {artifact_id} digest mismatch: api {digest}, zip {zip_sha}")
    if SECRET_RE.search(zip_bytes):
        raise RuntimeError(f"artifact {artifact_id} has a key-shaped byte string; refusing to store it")
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        receipt_bytes = zf.read("validation_receipt.json")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise RuntimeError(f"artifact {artifact_id} has no readable validation_receipt.json") from exc
    if SECRET_RE.search(receipt_bytes):
        raise RuntimeError(f"artifact {artifact_id} receipt has a key-shaped byte string; refusing")
    receipt = json.loads(receipt_bytes.decode())
    facts = receipt_facts(receipt)
    tier = str(facts.get("tier") or "unknown")
    name = receipt_output_name(run_id, artifact_id, tier)
    path = RECEIPT_DIR / name
    path.write_bytes(receipt_bytes)
    row = {
        "path": rel(path),
        "sha256": sha256(receipt_bytes),
        "bytes": len(receipt_bytes),
        "zip_sha256": zip_sha,
        "artifact_digest_matches_zip_bytes": bool(digest and digest == zip_sha),
        **facts,
    }
    return row, receipt_bytes


def collect_observation() -> dict:
    if OBSERVATION.exists():
        raise RuntimeError(f"{rel(OBSERVATION)} already exists; observations are not refreshed in place")
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    observed_at = utcnow()
    rows = []
    for branch in BRANCHES:
        tip = git_branch_tip(branch)
        tip_message = git_commit_message(tip)
        encoded = urllib.parse.quote(branch, safe="")
        endpoint = f"repos/{REPO}/actions/workflows/{WORKFLOW_ID}/runs?branch={encoded}&per_page=100"
        run_list = gh_api(endpoint).get("workflow_runs") or []
        run_rows = []
        for run in run_list:
            run_id = run.get("id")
            jobs = gh_api(f"repos/{REPO}/actions/runs/{run_id}/jobs").get("jobs") or []
            artifacts = gh_api(f"repos/{REPO}/actions/runs/{run_id}/artifacts").get("artifacts") or []
            artifact_rows = []
            for artifact in sorted(artifacts, key=lambda x: x.get("id") or 0):
                row = {
                    "id": artifact.get("id"),
                    "name": artifact.get("name"),
                    "expired": artifact.get("expired"),
                    "size_in_bytes": artifact.get("size_in_bytes"),
                    "digest": artifact.get("digest"),
                    "created_at": artifact.get("created_at"),
                    "receipt": None,
                }
                if str(artifact.get("name") or "").startswith("validation-receipt") and not artifact.get("expired"):
                    zip_bytes = gh_download_artifact(artifact.get("id"))
                    row["zip_sha256"] = sha256(zip_bytes)
                    row["artifact_digest_matches_zip_bytes"] = (
                        str(artifact.get("digest") or "").removeprefix("sha256:") == row["zip_sha256"]
                    )
                    try:
                        receipt_row, _ = extract_receipt(run_id, artifact, zip_bytes)
                        row["receipt"] = receipt_row
                    except RuntimeError as exc:
                        if "no readable validation_receipt.json" not in str(exc):
                            raise
                        row["receipt_error"] = str(exc)
                        row["receipt"] = None
                artifact_rows.append(row)
            run_rows.append({
                "id": run_id,
                "name": run.get("name"),
                "html_url": run.get("html_url"),
                "event": run.get("event"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "created_at": run.get("created_at"),
                "updated_at": run.get("updated_at"),
                "run_number": run.get("run_number"),
                "run_attempt": run.get("run_attempt"),
                "head_branch": run.get("head_branch"),
                "head_sha": run.get("head_sha"),
                "actor": (run.get("actor") or {}).get("login"),
                "triggering_actor": (run.get("triggering_actor") or {}).get("login"),
                "jobs": [{
                    "id": job.get("id"),
                    "name": job.get("name"),
                    "status": job.get("status"),
                    "conclusion": job.get("conclusion"),
                    "started_at": job.get("started_at"),
                    "completed_at": job.get("completed_at"),
                    "steps": [{
                        "number": step.get("number"),
                        "name": step.get("name"),
                        "status": step.get("status"),
                        "conclusion": step.get("conclusion"),
                    } for step in job.get("steps", [])],
                } for job in sorted(jobs, key=lambda x: x.get("id") or 0)],
                "artifacts": artifact_rows,
            })
        rows.append({
            "branch": branch,
            "tip_sha_observed": tip,
            "tip_commit_subject": tip_message.splitlines()[0] if tip_message else None,
            "tip_commit_skip_ci_marker": skip_ci_commit(tip_message),
            "workflow_run_count_returned": len(run_rows),
            "runs": run_rows,
        })
    observation = {
        "schema": OBS_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "observed_at_utc": observed_at,
        "repo": REPO,
        "workflow": {"id": WORKFLOW_ID, "name": WORKFLOW_NAME, "path": WORKFLOW_PATH},
        "collection_method": (
            "one immutable GitHub API harvest: branch-scoped workflow-run lists, job metadata, "
            "artifact metadata, digest-verified validation_receipt.json bytes only"
        ),
        "branches": rows,
        "collection_boundary": {
            "raw_zip_or_job_log_stored": False,
            "validation_receipt_bytes_stored": True,
            "artifact_zip_sha256_verified_against_api_digest": True,
            "secret_shaped_bytes_refused": True,
            "run_or_job_facts_are_github_control_plane_observations": True,
            "not_a_scientific_validation_of_the_integrated_head": True,
        },
    }
    OBSERVATION.write_text(json_text(observation))
    return observation


def first_run(branch_row: dict) -> dict:
    runs = branch_row.get("runs") or []
    return runs[0] if runs else {}


def job_tier(job_name: str) -> str:
    if job_name == "fresh-clone":
        return "extended"
    if job_name == "fresh-clone-tex":
        return "full"
    return "unknown"


def validation_step_name(job_name: str) -> str:
    return EXTENDED_VALIDATION_STEP if job_name == "fresh-clone" else FULL_VALIDATION_STEP


def classify_job(job: dict) -> dict:
    steps = job.get("steps") or []
    bootstrap = next((s for s in steps if str(s.get("name", "")).startswith("Bootstrap")), {})
    validation_name = validation_step_name(str(job.get("name")))
    validation = next((s for s in steps if s.get("name") == validation_name), {})
    if validation.get("conclusion") == "failure" and bootstrap.get("conclusion") == "success":
        step_class = "validation_step_failed_after_successful_bootstrap"
    elif job.get("conclusion") == "cancelled" and validation.get("conclusion") == "skipped":
        step_class = "cancelled_before_validation_step"
    elif validation.get("conclusion") == "failure":
        step_class = "validation_step_failed"
    elif job.get("conclusion") == "cancelled":
        step_class = "cancelled_other"
    elif job.get("conclusion") == "success":
        step_class = "job_success"
    else:
        step_class = "unclassified"
    return {
        "job_id": job.get("id"),
        "job_name": job.get("name"),
        "tier": job_tier(str(job.get("name"))),
        "status": job.get("status"),
        "conclusion": job.get("conclusion"),
        "bootstrap_step_conclusion": bootstrap.get("conclusion"),
        "validation_step_conclusion": validation.get("conclusion"),
        "validation_step_name": validation.get("name"),
        "classification": step_class,
    }


def cause_labels(failed_tests: list[str], error_tests: list[str]) -> list[str]:
    labels = set()
    all_names = failed_tests + error_tests
    blob = "\n".join(all_names).lower()
    if "test_frozen_base" in blob:
        labels.add("frozen_base_record_stale")
    if "pdffonts" in blob or "figure_5_pdf_has_embedded_truetype" in blob:
        labels.add("missing_poppler_binary_machine_failure")
    cascade_terms = (
        "adversarial_audit", "verifier_integration_audit", "owner_decision",
        "external_evidence", "fp_endgame", "execution_barrier", "revenue_field",
        "thirdparty_execution", "external_replication", "cascade", "endgame",
    )
    if any(term in blob for term in cascade_terms):
        labels.add("generated_cascade_or_audit_staleness_lexical_match")
    if all_names and not labels:
        labels.add("other_project_test_failure")
    return sorted(labels)


def receipt_row_from_artifact(artifact: dict) -> dict | None:
    row = artifact.get("receipt")
    if not row:
        return None
    tests = row.get("failed_tests") or []
    errors = row.get("error_tests") or []
    return {
        **row,
        "artifact_id": artifact.get("id"),
        "artifact_name": artifact.get("name"),
        "artifact_digest": artifact.get("digest"),
        "artifact_expired_at_observation": artifact.get("expired"),
        "lexical_failure_cause_labels": cause_labels(tests, errors),
    }


def build_ledger() -> dict:
    obs = load_json(OBSERVATION)
    rows = []
    conclusion_counts: dict[str, int] = {}
    exact_tip_failure_count = 0
    missing_exact_tip_count = 0
    receipt_count = 0
    artifact_count = 0
    artifact_receipt_error_count = 0
    for branch_row in obs.get("branches") or []:
        branch = branch_row.get("branch")
        run = first_run(branch_row)
        conclusion = run.get("conclusion")
        conclusion_counts[conclusion] = conclusion_counts.get(conclusion, 0) + 1
        jobs = [classify_job(job) for job in run.get("jobs") or []]
        receipts = []
        receipt_errors = []
        for artifact in run.get("artifacts") or []:
            receipt = receipt_row_from_artifact(artifact)
            if receipt:
                receipts.append({**receipt, "job_tier": receipt.get("tier")})
            if artifact.get("receipt_error"):
                receipt_errors.append({
                    "artifact_id": artifact.get("id"),
                    "artifact_name": artifact.get("name"),
                    "error": artifact.get("receipt_error"),
                    "zip_sha256": artifact.get("zip_sha256"),
                    "artifact_digest_matches_zip_bytes": artifact.get("artifact_digest_matches_zip_bytes"),
                })
        receipt_count += len(receipts)
        artifact_count += len(run.get("artifacts") or [])
        artifact_receipt_error_count += len(receipt_errors)
        exact_tip_matches = bool(run) and run.get("head_sha") == branch_row.get("tip_sha_observed")
        if exact_tip_matches and conclusion == "failure":
            exact_tip_failure_count += 1
        if not exact_tip_matches:
            missing_exact_tip_count += 1
        failed_validation_jobs = [j for j in jobs if j["validation_step_conclusion"] == "failure"]
        cancelled_jobs = [j for j in jobs if j["conclusion"] == "cancelled"]
        if conclusion == "cancelled" and not receipts:
            negative_state = "completed_cancelled_before_validation_with_no_receipt"
        elif conclusion == "failure" and len(failed_validation_jobs) == len(jobs) and jobs:
            negative_state = "completed_failure_validation_failed_in_both_jobs"
        elif conclusion == "failure" and failed_validation_jobs and cancelled_jobs:
            negative_state = "completed_failure_validation_failed_with_cancelled_sibling_job"
        elif conclusion == "failure" and failed_validation_jobs:
            negative_state = "completed_failure_validation_failed"
        elif conclusion == "success":
            negative_state = "success_not_negative_evidence"
        else:
            negative_state = "unclassified_non_success_or_incomplete"
        tip_relation = "exact_tip_validated_by_this_run" if exact_tip_matches else "run_is_for_earlier_head_not_tip"
        if not exact_tip_matches and branch_row.get("tip_commit_skip_ci_marker"):
            tip_relation = "tip_commit_has_skip_ci_and_has_no_exact_tip_repro_run_in_harvest"
        failed_tests = sorted({t for r in receipts for t in (r.get("failed_tests") or [])})
        labels = sorted({x for r in receipts for x in (r.get("lexical_failure_cause_labels") or [])})
        rows.append({
            "branch": branch,
            "tip_sha_observed": branch_row.get("tip_sha_observed"),
            "tip_commit_subject": branch_row.get("tip_commit_subject"),
            "tip_commit_skip_ci_marker": branch_row.get("tip_commit_skip_ci_marker"),
            "run": {
                "id": run.get("id"),
                "html_url": run.get("html_url"),
                "head_sha": run.get("head_sha"),
                "event": run.get("event"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "created_at": run.get("created_at"),
                "updated_at": run.get("updated_at"),
                "run_attempt": run.get("run_attempt"),
                "workflow_run_count_returned_for_branch": branch_row.get("workflow_run_count_returned"),
            },
            "exact_tip_matches_run_head": exact_tip_matches,
            "tip_relation": tip_relation,
            "negative_evidence_classification": negative_state,
            "jobs": jobs,
            "receipts": sorted(receipts, key=lambda x: (x.get("tier") or "", x.get("artifact_id") or 0)),
            "receipt_count": len(receipts),
            "artifact_receipt_errors": receipt_errors,
            "artifact_count": len(run.get("artifacts") or []),
            "failed_test_union": failed_tests,
            "lexical_failure_cause_label_union": labels,
        })
    summary = {
        "worker_branch_count": len(rows),
        "worker_run_count": sum(1 for row in rows if row["run"].get("id")),
        "conclusion_counts": dict(sorted(conclusion_counts.items())),
        "completed_failure_count": conclusion_counts.get("failure", 0),
        "completed_cancelled_count": conclusion_counts.get("cancelled", 0),
        "success_count": conclusion_counts.get("success", 0),
        "non_success_count": sum(v for k, v in conclusion_counts.items() if k != "success"),
        "exact_tip_failure_count": exact_tip_failure_count,
        "branch_tips_without_exact_tip_repro_run_in_harvest": missing_exact_tip_count,
        "validation_receipt_files_stored": receipt_count,
        "validation_artifact_count": artifact_count,
        "validation_artifacts_without_receipt_file": artifact_receipt_error_count,
        "worker_branch_green_repro_evidence_present": conclusion_counts.get("success", 0) > 0,
    }
    return {
        "schema": LEDGER_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": "scripts/w27_worker_repro_failure_cascade.py",
        "what": (
            "offline classification of the harvested wave-27 worker-branch repro run conclusions; "
            "negative/incomplete worker evidence is preserved without reclassifying it as integrated-head evidence"
        ),
        "observation": {
            "path": OBS_REPO_PATH,
            "sha256": sha256_file(OBSERVATION),
            "observed_at_utc": obs.get("observed_at_utc"),
        },
        "integrated_head_boundary": {
            "wave27_integrated_head": INTEGRATED_HEAD,
            "these_are_worker_branch_runs_not_integrated_head_runs": True,
            "integrated_head_green_run_not_invalidated_by_worker_failures": True,
            "worker_failures_do_not_validate_the_integrated_head": True,
        },
        "summary": summary,
        "branches": rows,
        "counts_as": {
            "negative_or_incomplete_worker_branch_hosted_evidence": summary["non_success_count"] == len(rows),
            "green_worker_branch_validation_evidence": False,
            "integrated_head_validation_evidence": False,
            "wave27_closure_evidence": False,
            "release_or_receipt_slot_evidence": False,
            "container_or_third_party_reproduction_evidence": False,
            "owner_or_adjudication_evidence": False,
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


def source_row(path: Path) -> dict:
    return {"path": rel(path), "sha256": sha256_file(path), "lines": len(path.read_text().splitlines())}


def conclusion_count_text(ledger: dict) -> str:
    s = ledger["summary"]
    return (
        f"{s['completed_failure_count']} completed with conclusion failure and "
        f"{s['completed_cancelled_count']} completed with conclusion cancelled"
    )


def render_doc(ledger: dict) -> str:
    s = ledger["summary"]
    lines = [
        "# Wave-27 worker repro negative-evidence cascade",
        "",
        "Generated by `scripts/w27_worker_repro_failure_cascade.py`; do not edit by hand.",
        "",
        "## Harvested worker-run state",
        "",
        (
            f"Across {s['worker_branch_count']} wave-27 worker branches, the immutable harvest contains "
            f"{s['worker_run_count']} `repro` workflow runs: {conclusion_count_text(ledger)}. "
            "No worker-branch run is green. The machine-readable ledger is "
            f"`{LEDGER_REPO_PATH}` and the successor-report control is `{CONTROL_REPO_PATH}`."
        ),
        "",
        (
            "The exact GitHub conclusion count refines verifier nonblocking finding 4 rather than erasing it: "
            "the verifier correctly exposed an omission of non-green worker evidence, while the harvested API "
            "facts distinguish nine failure conclusions from one cancellation. A cancellation is not a pass, "
            "not green validation, and not complete validation evidence."
        ),
        "",
        "| branch | run | conclusion | exact tip? | negative state | stored receipts |",
        "|---|---:|---|---|---|---:|",
    ]
    for row in ledger["branches"]:
        run = row["run"]
        lines.append(
            f"| `{row['branch']}` | `{run['id']}` | {run['conclusion']} | "
            f"{row['exact_tip_matches_run_head']} | {row['negative_evidence_classification']} | "
            f"{row['receipt_count']} |"
        )
    container = next(row for row in ledger["branches"] if row["branch"] == CONTAINER_BRANCH)
    lines += [
        "",
        "## Cancellation and exact-tip boundary",
        "",
        (
            f"Run `{CANCELLED_RUN_ID}` for `{CONTAINER_BRANCH}` completed with conclusion cancelled "
            "before either validation step ran, so no validation receipt exists for that run. "
            f"The observed branch tip is `{container['tip_sha_observed']}`, while the cancelled run head is "
            f"`{container['run']['head_sha']}`. The tip commit subject is `{container['tip_commit_subject']}`; "
            "its skip-CI marker is machine-visible. The harvest therefore contains no exact-tip `repro` run "
            "for that worker branch tip. This absence is not success evidence."
        ),
        "",
        "## Relation to the wave-27 integration report",
        "",
        (
            "The normalized copy of the external wave-27 integration report is machine-checked not to name "
            "the ten worker-branch `repro` run ids. That omission is the reporting defect addressed here. "
            "The worker failures do not invalidate the separately observed green run of integrated head "
            f"`{INTEGRATED_HEAD}`, and the green integrated run does not erase or rewrite worker-branch "
            "failure/cancellation evidence. They are different commits and different evidence rows."
        ),
        "",
        "## Mandatory successor-document contract",
        "",
        f"- cite `{LEDGER_REPO_PATH}`;",
        "- state the exact harvested count: nine failure conclusions and one cancellation;",
        f"- name cancelled run `{CANCELLED_RUN_ID}` when stating that correction;",
        "- state that no worker-branch repro run is green validation evidence;",
        "- do not repeat 'all ten concluded failure' as an exact API fact without the cancellation correction;",
        "- do not claim the worker runs validate or invalidate the integrated head's separate green run;",
        "- do not claim wave closure, release closure, container reproduction, third-party execution, owner adjudication, publication or upload from this ledger.",
        "",
        "Lint a successor document before relying on this state:",
        "",
        "```sh",
        "uv run python scripts/w27_worker_repro_failure_cascade.py validate-doc --document PATH",
        "```",
        "",
        "The lint is a narrow reporting tripwire, not a substantive scientific adjudicator.",
        "",
        "## Boundary",
        "",
        (
            "This is negative/incomplete hosted evidence about worker branches only. It is not green validation, "
            "integrated-head validation, wave closure, release closure, container reproduction, third-party or "
            "independent-operator evidence, owner adjudication, publication, tag or upload evidence. The external "
            "verifier and integration reports are preserved only as normalized evidence inputs and were not edited."
        ),
    ]
    return "\n".join(lines) + "\n"


def render_readme(ledger: dict) -> str:
    s = ledger["summary"]
    lines = [
        "# Wave-27 worker repro failure/cancellation evidence",
        "",
        "Generated by `scripts/w27_worker_repro_failure_cascade.py`; do not edit by hand.",
        "",
        "Negative/incomplete worker-branch hosted evidence only; not integrated-head validation or closure evidence.",
        "",
        "| field | value |",
        "|---|---|",
        f"| worker branches | `{s['worker_branch_count']}` |",
        f"| harvested repro runs | `{s['worker_run_count']}` |",
        f"| failure conclusions | `{s['completed_failure_count']}` |",
        f"| cancelled conclusions | `{s['completed_cancelled_count']}` |",
        f"| green/success conclusions | `{s['success_count']}` |",
        f"| exact-tip failure count | `{s['exact_tip_failure_count']}` |",
        f"| branch tips without exact-tip repro run in harvest | `{s['branch_tips_without_exact_tip_repro_run_in_harvest']}` |",
        f"| validation receipt files stored | `{s['validation_receipt_files_stored']}` |",
        f"| validation artifacts observed | `{s['validation_artifact_count']}` |",
        f"| validation artifacts without receipt file | `{s['validation_artifacts_without_receipt_file']}` |",
        f"| ledger | `{LEDGER_REPO_PATH}` |",
        f"| report cascade | `{CONTROL_REPO_PATH}` |",
        "",
    ]
    return "\n".join(lines)


def markdown_lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def has_count_facts(text: str) -> bool:
    lower = text.lower()
    nine = bool(re.search(r"\b(?:nine|9)\b[^.\n]{0,80}\bfailure\b", lower))
    one = bool(re.search(r"\b(?:one|1)\b[^.\n]{0,80}\bcancel(?:led|lation)\b", lower))
    return nine and one


def overclaim_lines(text: str) -> list[dict]:
    rows = []
    patterns = [
        ("worker_runs_validate_integrated_head", re.compile(
            r"\bworker(?:-branch)?\s+(?:repro\s+)?runs?\s+(?:validate|validated|green[- ]validate)\s+"
            r"(?:the\s+)?(?:integrated|integration)\s+head\b", re.IGNORECASE)),
        ("worker_failures_invalidate_integrated_green_overclaim", re.compile(
            r"\bworker(?:-branch)?\s+(?:repro\s+)?(?:failures?|red\s+runs?)\s+"
            r"(?:invalidate|refute|overturn|erase|rewrite)s?\s+(?:the\s+)?(?:integrated|integration)\s+"
            r"(?:head\s+)?(?:green|validation)\b", re.IGNORECASE)),
        ("worker_green_overclaim", re.compile(
            r"\b(?:all\s+)?worker(?:-branch)?\s+(?:repro\s+)?runs?\s+(?:are|were|passed|pass)\s+"
            r"(?:green|success(?:ful)?|passed)\b", re.IGNORECASE)),
        ("worker_evidence_erasure", re.compile(
            r"\bno\s+worker(?:-branch)?\s+repro\s+(?:failures?|negative\s+evidence)\b", re.IGNORECASE)),
        ("wave27_closure_overclaim", re.compile(
            r"\b(?:closes?|closed)\s+wave[-\s]+27\b|\bwave[-\s]+27\s+is\s+closed\b", re.IGNORECASE)),
        ("third_party_overclaim", re.compile(
            r"\bthird[- ]party\s+(?:validation|execution|replication)\s+(?:evidence\s+)?(?:exists|is\s+established)\b",
            re.IGNORECASE)),
    ]
    for line in markdown_lines(text):
        for label, pattern in patterns:
            m = pattern.search(line)
            if m and not re.search(r"\b(?:no|not|never|does\s+not|did\s+not|without)\b", line[:m.start()].lower()):
                rows.append({"problem": label, "line": line})
    exact_failure_claim = re.compile(r"\ball\s+ten\b[^.\n]{0,100}\bconcluded\s+failure\b", re.IGNORECASE)
    if exact_failure_claim.search(text) and not has_count_facts(text):
        for line in markdown_lines(text):
            if exact_failure_claim.search(line):
                rows.append({"problem": "all_ten_failure_exact_conclusion_error", "line": line})
    return rows


def validate_successor_document(text: str) -> dict:
    problems = []
    lower = text.lower()
    if LEDGER_REPO_PATH not in text:
        problems.append("worker_repro_failure_ledger_not_cited")
    if not re.search(r"\b(?:ten|10)\b[^.\n]{0,80}\bworker", lower):
        problems.append("worker_branch_count_missing")
    if not has_count_facts(text):
        problems.append("exact_failure_and_cancellation_counts_missing")
    if str(CANCELLED_RUN_ID) not in text:
        problems.append("cancelled_run_id_missing")
    negative_state = (
        ("no worker" in lower and "green" in lower)
        or "not green validation" in lower
        or "non-green worker" in lower
    )
    if not negative_state:
        problems.append("worker_non_green_negative_state_missing")
    boundary = "integrated head" in lower and (
        "different commit" in lower or "does not invalidate" in lower or "not invalidate" in lower
    )
    if not boundary:
        problems.append("integrated_head_boundary_missing")
    overclaims = overclaim_lines(text)
    problems += sorted({row["problem"] for row in overclaims})
    return {
        "schema": "malha-w27-worker-repro-successor-doc-lint/1",
        "subject": {
            "ledger": LEDGER_REPO_PATH,
            "cancelled_run_id": CANCELLED_RUN_ID,
            "worker_branch_count": len(BRANCHES),
        },
        "overclaim_lines": overclaims,
        "problems": sorted(set(problems)),
        "holds": not problems,
    }


def synthetic_successor_document() -> str:
    return (
        f"Successor note: ten wave-27 worker branches have non-green worker repro evidence in "
        f"`{LEDGER_REPO_PATH}`. The exact harvest records nine failure conclusions and one cancelled "
        f"conclusion; the cancelled run is `{CANCELLED_RUN_ID}`. No worker-branch repro run is green "
        "validation evidence. These worker rows are different commits from the integrated head and do "
        "not invalidate its separate green validation row.\n"
    )


def negative_controls() -> dict:
    minimal = synthetic_successor_document()
    missing_citation = minimal.replace(LEDGER_REPO_PATH, "results/repro/w27_worker_repro_failures/ABSENT.json")
    missing_counts = minimal.replace(
        "nine failure conclusions and one cancelled conclusion", "worker run conclusions"
    )
    missing_cancel_id = minimal.replace(f"`{CANCELLED_RUN_ID}`", "`0`")
    all_ten_failure = minimal.replace(
        "nine failure conclusions and one cancelled conclusion", "all ten concluded failure"
    )
    invalidate = minimal + "\nThe worker repro failures invalidate the integrated head green validation.\n"
    green = minimal + "\nAll worker repro runs passed green.\n"
    closure = minimal + "\nThis closes wave 27.\n"
    rows = {
        "missing_citation_is_refused": validate_successor_document(missing_citation),
        "missing_exact_counts_is_refused": validate_successor_document(missing_counts),
        "missing_cancelled_run_id_is_refused": validate_successor_document(missing_cancel_id),
        "unqualified_all_ten_failure_claim_is_refused": validate_successor_document(all_ten_failure),
        "integrated_green_invalidation_overclaim_is_refused": validate_successor_document(invalidate),
        "worker_green_overclaim_is_refused": validate_successor_document(green),
        "wave27_closure_overclaim_is_refused": validate_successor_document(closure),
    }
    return {
        "rows": rows,
        "holds": (
            "worker_repro_failure_ledger_not_cited" in rows["missing_citation_is_refused"]["problems"]
            and "exact_failure_and_cancellation_counts_missing" in rows["missing_exact_counts_is_refused"]["problems"]
            and "cancelled_run_id_missing" in rows["missing_cancelled_run_id_is_refused"]["problems"]
            and "all_ten_failure_exact_conclusion_error" in rows["unqualified_all_ten_failure_claim_is_refused"]["problems"]
            and "worker_failures_invalidate_integrated_green_overclaim" in rows[
                "integrated_green_invalidation_overclaim_is_refused"]["problems"]
            and "worker_green_overclaim" in rows["worker_green_overclaim_is_refused"]["problems"]
            and "wave27_closure_overclaim" in rows["wave27_closure_overclaim_is_refused"]["problems"]
        ),
    }


def build_control(ledger: dict, doc_text: str) -> dict:
    integration = INTEGRATION_SOURCE.read_text()
    verifier = VERIFIER_SOURCE.read_text()
    nonblocking = parse_numbered_findings(verifier, "## Nonblocking findings")
    run_ids = [str(row["run"]["id"]) for row in ledger["branches"]]
    branch_names = [row["branch"] for row in ledger["branches"]]
    positive = validate_successor_document(doc_text)
    control = {
        "schema": CONTROL_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": "scripts/w27_worker_repro_failure_cascade.py",
        "status": "post_hoc_worker_negative_evidence_reporting_control",
        "inputs": {
            "wave27_integration_report_normalized_copy": source_row(INTEGRATION_SOURCE),
            "wave27_verifier_report_normalized_copy": source_row(VERIFIER_SOURCE),
            "actions_observation": {"path": OBS_REPO_PATH, "sha256": sha256_file(OBSERVATION)},
            "worker_failure_ledger": {"path": LEDGER_REPO_PATH, "sha256": sha256(json_text(ledger).encode())},
        },
        "verifier_reading": {
            "nonblocking_finding_4_exact_text": nonblocking.get(4),
            "finding_4_reports_all_ten_as_failure": "all ten" in (nonblocking.get(4) or "").lower()
                and "concluded failure" in (nonblocking.get(4) or "").lower(),
            "finding_4_reports_finisher_omission": "does not mention them" in (nonblocking.get(4) or ""),
            "harvest_exact_conclusion_counts": ledger["summary"]["conclusion_counts"],
            "exact_count_refinement": (
                "the harvested conclusions are nine failure and one cancelled; the cancellation remains "
                "non-green incomplete evidence and preserves the omission finding"
            ),
        },
        "integration_report_reading": {
            "worker_run_ids_present": sorted(x for x in run_ids if x in integration),
            "worker_branch_names_present": sorted(x for x in branch_names if x in integration),
            "omits_worker_run_ids": not any(x in integration for x in run_ids),
            "edited_in_place": False,
        },
        "successor_document_contract": {
            "validator": "scripts/w27_worker_repro_failure_cascade.py validate-doc --document PATH",
            "required_citation": LEDGER_REPO_PATH,
            "required_exact_counts": {"failure": 9, "cancelled": 1},
            "required_cancelled_run_id": CANCELLED_RUN_ID,
            "unqualified_all_ten_failure_exact_claim_refused": True,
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
            "external_reports_edited_in_place": False,
            "owner_decision_made": False,
            "wave27_closed": False,
            "release_tag_upload_publication_or_pull_request": False,
        },
        "limits": [
            "GitHub Actions run and job facts are control-plane observations, not independent execution evidence",
            "the cancelled container-worker run has no validation receipt and the branch tip has no exact-tip repro run in the harvest",
            "lexical failure-cause labels group exact failing-test names; they are not root-cause adjudication",
            "worker negative evidence neither validates nor invalidates the separate integrated-head green run",
        ],
    }
    guards = [
        ("ten_worker_branches_and_ten_runs_are_present",
         ledger["summary"]["worker_branch_count"] == 10 and ledger["summary"]["worker_run_count"] == 10,
         "every wave-27 worker branch contributes exactly one harvested repro run row"),
        ("exact_conclusion_refinement_is_pinned",
         ledger["summary"]["completed_failure_count"] == 9
         and ledger["summary"]["completed_cancelled_count"] == 1
         and ledger["summary"]["success_count"] == 0,
         "nine failure conclusions and one cancellation are explicit; no worker run is green"),
        ("container_cancellation_and_missing_exact_tip_state_is_preserved",
         any(row["run"]["id"] == CANCELLED_RUN_ID
             and row["run"]["conclusion"] == "cancelled"
             and row["exact_tip_matches_run_head"] is False
             and row["tip_commit_skip_ci_marker"] is True
             for row in ledger["branches"]),
         "the sole cancellation is not flattened into failure or success and the skip-CI tip boundary is visible"),
        ("cancelled_sibling_job_artifact_receipt_absence_is_machine_visible",
         ledger["summary"]["validation_artifact_count"] == 18
         and ledger["summary"]["validation_receipt_files_stored"] == 17
         and ledger["summary"]["validation_artifacts_without_receipt_file"] == 1
         and any(row["run"]["id"] == 48141298585 and row["artifact_receipt_errors"] for row in ledger["branches"]),
         "the adversarial lane's cancelled sibling job has an artifact without validation_receipt.json, kept distinct from a stored red receipt"),
        ("integration_report_omission_is_machine_visible",
         control["integration_report_reading"]["omits_worker_run_ids"] is True,
         "the normalized integration report names none of the ten worker run ids"),
        ("generated_addendum_passes_the_successor_document_lint",
         positive["holds"] is True,
         "the generated cascade itself cites the ledger, exact counts, cancellation and integrated-head boundary"),
        ("negative_controls_refuse_erasure_wrong_counts_and_overclaims",
         control["negative_controls"]["holds"] is True,
         "missing citation/count/cancellation, unqualified all-ten-failure wording, greenwashing and closure overclaims fail"),
    ]
    control["guards"] = {
        "report": [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards],
        "route": "a failed guard requires a dated decision entry and regeneration, not silent prose repair",
    }
    return control


def write_outputs() -> None:
    ledger = build_ledger()
    doc = render_doc(ledger)
    control = build_control(ledger, doc)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json_text(ledger))
    CONTROL.write_text(json_text(control))
    README.write_text(render_readme(ledger))
    DOC.write_text(doc)


def receipt_file_problems() -> list[str]:
    bad = []
    obs = load_json(OBSERVATION)
    seen = set()
    for branch in obs.get("branches") or []:
        for run in branch.get("runs") or []:
            for artifact in run.get("artifacts") or []:
                receipt = artifact.get("receipt")
                if not receipt:
                    continue
                path = ROOT / receipt["path"]
                seen.add(receipt["path"])
                if not path.is_file():
                    bad.append(f"missing stored receipt {receipt['path']}")
                    continue
                data = path.read_bytes()
                if sha256(data) != receipt.get("sha256"):
                    bad.append(f"stored receipt hash mismatch {receipt['path']}")
                if len(data) != receipt.get("bytes"):
                    bad.append(f"stored receipt byte count mismatch {receipt['path']}")
                if SECRET_RE.search(data):
                    bad.append(f"stored receipt has key-shaped bytes {receipt['path']}")
    extra = sorted(str(p.relative_to(ROOT)) for p in RECEIPT_DIR.glob("*.json") if str(p.relative_to(ROOT)) not in seen)
    if extra:
        bad.append("unpinned receipt files present: " + ", ".join(extra))
    return bad


def artifact_problems() -> list[str]:
    bad = []
    if not OBSERVATION.is_file():
        return ["missing harvested observation"]
    if not INTEGRATION_SOURCE.is_file() or not VERIFIER_SOURCE.is_file():
        bad.append("missing normalized integration or verifier source")
        return bad
    try:
        ledger = build_ledger()
        doc = render_doc(ledger)
        control = build_control(ledger, doc)
    except (OSError, KeyError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return [f"offline rebuild failed: {exc}"]
    if not LEDGER.is_file():
        bad.append("committed worker ledger is missing")
    elif load_json(LEDGER) != ledger:
        bad.append("committed worker ledger is stale")
    if not CONTROL.is_file():
        bad.append("committed worker report cascade is missing")
    elif load_json(CONTROL) != control:
        bad.append("committed worker report cascade is stale")
    if not DOC.is_file():
        bad.append("committed worker cascade document is missing")
    elif DOC.read_text() != doc:
        bad.append("committed worker cascade document is stale")
    if not README.is_file():
        bad.append("committed worker README is missing")
    elif README.read_text() != render_readme(ledger):
        bad.append("committed worker README is stale")
    bad += receipt_file_problems()
    if not all(row["holds"] for row in control["guards"]["report"]):
        bad.append("one or more cascade guards fail")
    return bad


def semantic_problems() -> list[str]:
    bad = []
    if not OBSERVATION.is_file():
        return ["missing harvested observation"]
    obs = load_json(OBSERVATION)
    branches = obs.get("branches") or []
    if [row.get("branch") for row in branches] != BRANCHES:
        bad.append("harvested branches differ from the pinned ten-branch wave-27 worker set")
    by_branch = {row.get("branch"): row for row in branches}
    for branch, run_id in EXPECTED_RUN_IDS.items():
        row = by_branch.get(branch) or {}
        runs = row.get("runs") or []
        if len(runs) != 1:
            bad.append(f"{branch} does not have exactly one harvested repro run")
            continue
        if runs[0].get("id") != run_id:
            bad.append(f"{branch} run id differs from the immutable harvest pin")
    conclusions = [((by_branch.get(b) or {}).get("runs") or [{}])[0].get("conclusion") for b in BRANCHES]
    if conclusions.count("failure") != 9 or conclusions.count("cancelled") != 1:
        bad.append("harvest does not contain exactly nine failure conclusions and one cancellation")
    if conclusions.count("success") != 0:
        bad.append("a worker branch run is success; this artifact would no longer be negative-only evidence")
    container = by_branch.get(CONTAINER_BRANCH) or {}
    crun = (container.get("runs") or [{}])[0]
    if crun.get("id") != CANCELLED_RUN_ID or crun.get("conclusion") != "cancelled":
        bad.append("container worker cancellation is absent or reclassified")
    if crun.get("head_sha") == container.get("tip_sha_observed"):
        bad.append("container cancelled run is incorrectly represented as exact-tip evidence")
    if container.get("tip_commit_skip_ci_marker") is not True:
        bad.append("container tip skip-CI marker is not machine-visible")
    if any((row.get("workflow_run_count_returned") or 0) != 1 for row in branches):
        bad.append("branch-scoped harvest did not return exactly one run for every branch")
    return bad


def ingest_sources(integration_report: str, verifier_report: str) -> None:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    INTEGRATION_SOURCE.write_text(normalize_report_text(Path(integration_report).read_text()))
    VERIFIER_SOURCE.write_text(normalize_report_text(Path(verifier_report).read_text()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    ing = sub.add_parser("ingest-sources")
    ing.add_argument("--integration-report", required=True)
    ing.add_argument("--verifier-report", required=True)
    sub.add_parser("collect")
    sub.add_parser("write")
    sub.add_parser("check")
    val = sub.add_parser("validate-doc")
    val.add_argument("--document", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "ingest-sources":
        ingest_sources(args.integration_report, args.verifier_report)
        return 0
    if args.cmd == "collect":
        obs = collect_observation()
        print(json.dumps({
            "observed_at_utc": obs["observed_at_utc"],
            "branches": len(obs["branches"]),
            "runs": sum(len(b["runs"]) for b in obs["branches"]),
        }, indent=1))
        return 0
    if args.cmd == "write":
        write_outputs()
        return 0
    if args.cmd == "check":
        problems = semantic_problems() + artifact_problems()
        for problem in problems:
            print("PROBLEM:", problem)
        return 1 if problems else 0
    if args.cmd == "validate-doc":
        result = validate_successor_document(Path(args.document).read_text())
        print(json_text(result), end="")
        return 0 if result["holds"] else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
