"""Wave-28 worker-branch red/cancelled hosted evidence ledger (D374).

    uv run python scripts/w28_worker_redcancelled_evidence.py collect
    uv run python scripts/w28_worker_redcancelled_evidence.py write
    uv run python scripts/w28_worker_redcancelled_evidence.py check
    uv run python scripts/w28_worker_redcancelled_evidence.py validate-doc --document PATH

`collect` is the only network/download command. It makes one GitHub Actions
control-plane harvest of every workflow run returned for the ten `hillclimb/w28/*`
worker branches (run, job, step and artifact metadata), downloads only the small
public validation-receipt artifacts, verifies each zip against the API digest,
stores only `validation_receipt.json` bytes and refuses key-shaped bytes. It also
records, as a boundary only, the run rows returned for the wave-28 integrated
branch, without downloading anything for them. The observation is made once and
is never refreshed in place. `write`, `check` and `validate-doc` are offline.

Every row is evidence about one worker-branch commit. A completed failure at a
worker tip is red evidence about that worker commit. A cancelled run is
incomplete: neither red nor green. Nothing here is validation of the wave-28
integrated head, whose own hosted rows are a different commit and a different
evidence class, and nothing here is wave closure, release, container,
third-party, owner, adjudication, publication or upload evidence.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import sys
import urllib.parse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = "scripts/w28_worker_redcancelled_evidence.py"


def _load_w27():
    key = "_malha_w27_worker_repro_failure_cascade"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, ROOT / "scripts" / "w27_worker_repro_failure_cascade.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


W27 = _load_w27()
sha256 = W27.sha256
sha256_file = W27.sha256_file
json_text = W27.json_text
load_json = W27.load_json
rel = W27.rel
SECRET_RE = W27.SECRET_RE
EMAIL_RE = W27.EMAIL_RE

DECISION = "D374"
LANE = "workerbranch-redcancelled-evidence-cascade"
REPO = "caiotheodoro/malha"
WORKFLOW_NAME = "repro"
WORKFLOW_PATH = ".github/workflows/repro.yml"
WORKER_BASE = "758b382ee96fedc8392300fed3824c673b568267"
INTEGRATED_BRANCH = "hillclimb/w28-integrated-malha"
INTEGRATED_HEAD = "a7066b25c494e364eba3c0190b08c62b2af612f7"
CONTAINER_BRANCH = "hillclimb/w28/malha-HEAVY_ALLOWED-container-exactw27-fullpool-reproduction"
BRANCHES = [
    CONTAINER_BRANCH,
    "hillclimb/w28/malha-adversarial-w27-ready-verifier-integration-audit",
    "hillclimb/w28/malha-checkoutshape-brittle-tests-repair",
    "hillclimb/w28/malha-ci-fetch-exacthead-receipts-cascade",
    "hillclimb/w28/malha-focusedmanifest-findings110-traceability-repair",
    "hillclimb/w28/malha-hfexacthead-preflight-ancestorlag-endgame",
    "hillclimb/w28/malha-hostedrunids-redgreen-ledger-cascade",
    "hillclimb/w28/malha-owner-fp-adjudication-externaldecision-endgame",
    "hillclimb/w28/malha-releaseordering-staleopen-machine-endgame",
    "hillclimb/w28/malha-workerrepro10failures-ledger-reportcascade",
]
# Pins of the one harvest: the `repro` run ids GitHub returned per worker branch.
EXPECTED_TIP_FAILURE_RUN_IDS = {
    BRANCHES[1]: 48223507399,
    BRANCHES[2]: 48224441044,
    BRANCHES[3]: 48224452057,
    BRANCHES[4]: 48220763277,
    BRANCHES[5]: 48221180721,
    BRANCHES[6]: 48222431958,
    BRANCHES[7]: 48221216946,
    BRANCHES[8]: 48223602667,
    BRANCHES[9]: 48221235740,
}
EXPECTED_CANCELLED_RUN_IDS = {
    BRANCHES[0]: [48219549231],
    BRANCHES[1]: [48222730395],
    BRANCHES[3]: [48222007612, 48222805400, 48223767380],
    BRANCHES[4]: [48220514593],
    BRANCHES[7]: [48220898502],
    BRANCHES[8]: [48221392806],
}
OUT_DIR = ROOT / "results" / "repro" / "w28_worker_redcancelled_evidence"
RECEIPT_DIR = OUT_DIR / "sources" / "receipts"
OBSERVATION = OUT_DIR / "W28_WORKER_ACTIONS_OBSERVATION.json"
LEDGER = OUT_DIR / "WORKER_REDCANCELLED_LEDGER.json"
README = OUT_DIR / "README.md"
DOC = ROOT / "docs" / "W28_WORKER_REDCANCELLED_EVIDENCE.md"
OBS_REPO_PATH = "results/repro/w28_worker_redcancelled_evidence/W28_WORKER_ACTIONS_OBSERVATION.json"
LEDGER_REPO_PATH = "results/repro/w28_worker_redcancelled_evidence/WORKER_REDCANCELLED_LEDGER.json"
OBS_SCHEMA = "malha-w28-worker-actions-observation/1"
LEDGER_SCHEMA = "malha-w28-worker-redcancelled-ledger/1"

RED = "completed_red_worker_head"
INCOMPLETE = "cancelled_incomplete_neither_red_nor_green"
GREEN = "completed_green_worker_head"
OTHER = "unclassified_not_green"


def run_row_min(run: dict) -> dict:
    return {
        "id": run.get("id"),
        "name": run.get("name"),
        "path": run.get("path"),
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
    }


def list_branch_runs(branch: str) -> list[dict]:
    encoded = urllib.parse.quote(branch, safe="")
    runs = W27.gh_api(f"repos/{REPO}/actions/runs?branch={encoded}&per_page=100").get("workflow_runs") or []
    return sorted(runs, key=lambda r: r.get("id") or 0)


def harvest_receipt(run_id: int, artifact: dict, zip_bytes: bytes) -> dict:
    artifact_id = artifact.get("id")
    digest = str(artifact.get("digest") or "").removeprefix("sha256:")
    zip_sha = sha256(zip_bytes)
    if digest and digest != zip_sha:
        raise RuntimeError(f"artifact {artifact_id} digest mismatch: api {digest}, zip {zip_sha}")
    if SECRET_RE.search(zip_bytes):
        raise RuntimeError(f"artifact {artifact_id} has a key-shaped byte string; refusing to store it")
    try:
        receipt_bytes = zipfile.ZipFile(io.BytesIO(zip_bytes)).read("validation_receipt.json")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise LookupError(f"artifact {artifact_id} has no readable validation_receipt.json") from exc
    if SECRET_RE.search(receipt_bytes) or EMAIL_RE.search(receipt_bytes.decode(errors="replace")):
        raise RuntimeError(f"artifact {artifact_id} receipt has key- or e-mail-shaped bytes; refusing")
    facts = W27.receipt_facts(json.loads(receipt_bytes.decode()))
    path = RECEIPT_DIR / W27.receipt_output_name(run_id, artifact_id, str(facts.get("tier") or "unknown"))
    path.write_bytes(receipt_bytes)
    return {
        "path": rel(path),
        "sha256": sha256(receipt_bytes),
        "bytes": len(receipt_bytes),
        "zip_sha256": zip_sha,
        "artifact_digest_matches_zip_bytes": bool(digest and digest == zip_sha),
        **facts,
    }


def collect_observation() -> dict:
    if OBSERVATION.exists():
        raise RuntimeError(f"{rel(OBSERVATION)} already exists; observations are not refreshed in place")
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    observed_at = W27.utcnow()
    rows = []
    for branch in BRANCHES:
        tip = W27.git_branch_tip(branch)
        tip_message = W27.git_commit_message(tip)
        run_rows = []
        for run in list_branch_runs(branch):
            run_id = run.get("id")
            row = run_row_min(run)
            if run.get("name") != WORKFLOW_NAME:
                row["harvest_scope"] = "listed_only_other_workflow"
                run_rows.append(row)
                continue
            row["harvest_scope"] = "repro_jobs_artifacts_and_receipts"
            jobs = W27.gh_api(f"repos/{REPO}/actions/runs/{run_id}/jobs").get("jobs") or []
            artifacts = W27.gh_api(f"repos/{REPO}/actions/runs/{run_id}/artifacts").get("artifacts") or []
            artifact_rows = []
            for artifact in sorted(artifacts, key=lambda x: x.get("id") or 0):
                arow = {
                    "id": artifact.get("id"),
                    "name": artifact.get("name"),
                    "expired": artifact.get("expired"),
                    "size_in_bytes": artifact.get("size_in_bytes"),
                    "digest": artifact.get("digest"),
                    "created_at": artifact.get("created_at"),
                    "receipt": None,
                }
                if str(artifact.get("name") or "").startswith("validation-receipt") and not artifact.get("expired"):
                    zip_bytes = W27.gh_download_artifact(artifact.get("id"))
                    arow["zip_sha256"] = sha256(zip_bytes)
                    try:
                        arow["receipt"] = harvest_receipt(run_id, artifact, zip_bytes)
                    except LookupError as exc:
                        arow["receipt_error"] = str(exc)
                artifact_rows.append(arow)
            row["jobs"] = [{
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
            } for job in sorted(jobs, key=lambda x: x.get("id") or 0)]
            row["artifacts"] = artifact_rows
            run_rows.append(row)
        rows.append({
            "branch": branch,
            "tip_sha_observed": tip,
            "tip_commit_subject": tip_message.splitlines()[0] if tip_message else None,
            "tip_commit_skip_ci_marker": W27.skip_ci_commit(tip_message),
            "workflow_run_count_returned": len(run_rows),
            "runs": run_rows,
        })
    observation = {
        "schema": OBS_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "observed_at_utc": observed_at,
        "repo": REPO,
        "workflow": {"name": WORKFLOW_NAME, "path": WORKFLOW_PATH},
        "collection_method": (
            "one immutable GitHub API harvest: branch-scoped run lists over all workflows, job and step "
            "metadata and artifact metadata for repro runs, digest-verified validation_receipt.json bytes only"
        ),
        "branches": rows,
        "integrated_branch_boundary": {
            "branch": INTEGRATED_BRANCH,
            "tip_sha_observed": W27.git_branch_tip(INTEGRATED_BRANCH),
            "harvest_scope": "run rows listed only; no job, artifact or receipt harvested by this lane",
            "runs": [run_row_min(r) for r in list_branch_runs(INTEGRATED_BRANCH)],
        },
        "collection_boundary": {
            "raw_zip_or_job_log_stored": False,
            "validation_receipt_bytes_stored": True,
            "artifact_zip_sha256_verified_against_api_digest": True,
            "secret_or_email_shaped_bytes_refused": True,
            "run_or_job_facts_are_github_control_plane_observations": True,
            "not_a_validation_of_the_integrated_head": True,
        },
    }
    OBSERVATION.write_text(json_text(observation))
    return observation


def classify_run(run: dict, tip: str | None) -> str:
    if run.get("status") != "completed":
        return OTHER
    if run.get("conclusion") == "cancelled":
        return INCOMPLETE
    if run.get("conclusion") == "failure":
        return RED
    if run.get("conclusion") == "success":
        return GREEN
    return OTHER


def ledger_run_row(run: dict, branch_row: dict, repro_runs: list[dict]) -> dict:
    tip = branch_row.get("tip_sha_observed")
    jobs = [W27.classify_job(job) for job in run.get("jobs") or []]
    receipts = []
    receipt_errors = []
    job_conclusion_by_tier = {j["tier"]: j["conclusion"] for j in jobs}
    for artifact in run.get("artifacts") or []:
        r = artifact.get("receipt")
        if r:
            names = (r.get("failed_tests") or []) + (r.get("error_tests") or [])
            receipts.append({
                **r,
                "artifact_id": artifact.get("id"),
                "artifact_name": artifact.get("name"),
                "artifact_digest": artifact.get("digest"),
                "receipt_commit_equals_run_head": r.get("commit") == run.get("head_sha"),
                "producing_job_conclusion": job_conclusion_by_tier.get(r.get("tier")),
                "receipt_of_a_cancelled_job_is_incomplete":
                    job_conclusion_by_tier.get(r.get("tier")) == "cancelled",
                "lexical_failure_cause_labels": W27.cause_labels(
                    r.get("failed_tests") or [], r.get("error_tests") or []) if names else [],
            })
        if artifact.get("receipt_error"):
            receipt_errors.append({
                "artifact_id": artifact.get("id"),
                "artifact_name": artifact.get("name"),
                "error": artifact.get("receipt_error"),
                "zip_sha256": artifact.get("zip_sha256"),
            })
    later = sorted(r["id"] for r in repro_runs if (r.get("created_at") or "") > (run.get("created_at") or ""))
    return {
        "id": run.get("id"),
        "html_url": run.get("html_url"),
        "head_sha": run.get("head_sha"),
        "event": run.get("event"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "created_at": run.get("created_at"),
        "updated_at": run.get("updated_at"),
        "run_attempt": run.get("run_attempt"),
        "head_is_observed_branch_tip": run.get("head_sha") == tip,
        "classification": classify_run(run, tip),
        "later_repro_run_ids_on_same_branch": later,
        "jobs": jobs,
        "validation_step_reached_in_any_job": any(
            j["validation_step_conclusion"] in ("success", "failure") for j in jobs),
        "artifact_count": len(run.get("artifacts") or []),
        "receipts": sorted(receipts, key=lambda x: (x.get("tier") or "", x.get("artifact_id") or 0)),
        "receipt_count": len(receipts),
        "artifact_receipt_errors": receipt_errors,
        "failed_test_union": sorted({t for r in receipts for t in (r.get("failed_tests") or [])}),
        "error_test_union": sorted({t for r in receipts for t in (r.get("error_tests") or [])}),
    }


def build_ledger() -> dict:
    obs = load_json(OBSERVATION)
    branches = []
    for branch_row in obs.get("branches") or []:
        repro = [r for r in branch_row.get("runs") or [] if r.get("name") == WORKFLOW_NAME]
        other = [r for r in branch_row.get("runs") or [] if r.get("name") != WORKFLOW_NAME]
        runs = [ledger_run_row(r, branch_row, repro) for r in repro]
        tip_runs = [r for r in runs if r["head_is_observed_branch_tip"]]
        if not tip_runs:
            tip_state = "no_repro_run_at_tip"
        elif all(r["classification"] == RED for r in tip_runs):
            tip_state = "tip_repro_completed_red"
        elif any(r["classification"] == GREEN for r in tip_runs):
            tip_state = "tip_repro_has_a_green_row"
        else:
            tip_state = "tip_repro_incomplete_or_unclassified"
        branches.append({
            "branch": branch_row.get("branch"),
            "tip_sha_observed": branch_row.get("tip_sha_observed"),
            "tip_commit_subject": branch_row.get("tip_commit_subject"),
            "tip_commit_skip_ci_marker": branch_row.get("tip_commit_skip_ci_marker"),
            "tip_repro_state": tip_state,
            "worker_head_validated": False,
            "repro_runs": runs,
            "other_workflow_runs_listed_not_classified_here": [{
                "id": r.get("id"), "name": r.get("name"), "head_sha": r.get("head_sha"),
                "status": r.get("status"), "conclusion": r.get("conclusion"),
                "is_repro_validation_of_a_worker_head": False,
            } for r in other],
        })
    all_runs = [r for b in branches for r in b["repro_runs"]]

    def count(cls: str) -> int:
        return sum(1 for r in all_runs if r["classification"] == cls)

    summary = {
        "worker_branch_count": len(branches),
        "worker_repro_run_count": len(all_runs),
        "completed_red_count": count(RED),
        "cancelled_incomplete_count": count(INCOMPLETE),
        "completed_green_count": count(GREEN),
        "unclassified_count": count(OTHER),
        "worker_tips_with_completed_red_repro": sum(
            1 for b in branches if b["tip_repro_state"] == "tip_repro_completed_red"),
        "worker_tips_without_any_repro_run": sum(
            1 for b in branches if b["tip_repro_state"] == "no_repro_run_at_tip"),
        "cancelled_runs_at_a_branch_tip": sum(
            1 for r in all_runs if r["classification"] == INCOMPLETE and r["head_is_observed_branch_tip"]),
        "cancelled_runs_where_a_validation_step_concluded": sum(
            1 for r in all_runs if r["classification"] == INCOMPLETE and r["validation_step_reached_in_any_job"]),
        "cancelled_runs_followed_by_a_later_repro_run_on_the_branch": sum(
            1 for r in all_runs if r["classification"] == INCOMPLETE and r["later_repro_run_ids_on_same_branch"]),
        "validation_receipts_stored_from_cancelled_runs": sum(
            r["receipt_count"] for r in all_runs if r["classification"] == INCOMPLETE),
        "red_runs_with_a_cancelled_sibling_job": sum(
            1 for r in all_runs if r["classification"] == RED
            and any(j["conclusion"] == "cancelled" for j in r["jobs"])),
        "validation_receipt_files_stored": sum(r["receipt_count"] for r in all_runs),
        "stored_receipts_of_a_cancelled_job": sum(
            1 for r in all_runs for x in r["receipts"] if x["receipt_of_a_cancelled_job_is_incomplete"]),
        "repro_artifacts_observed": sum(r["artifact_count"] for r in all_runs),
        "repro_artifacts_without_receipt_file": sum(len(r["artifact_receipt_errors"]) for r in all_runs),
        "other_workflow_runs_listed": sum(
            len(b["other_workflow_runs_listed_not_classified_here"]) for b in branches),
        "worker_heads_validated": 0,
    }
    boundary = obs.get("integrated_branch_boundary") or {}
    worker_heads = {r["head_sha"] for r in all_runs}
    integ_runs = boundary.get("runs") or []
    return {
        "schema": LEDGER_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SELF,
        "what": (
            "offline classification of the harvested wave-28 worker-branch repro runs: completed failure is "
            "red evidence about that worker commit, cancelled is incomplete and neither red nor green; "
            "no row is integrated-head evidence"
        ),
        "observation": {
            "path": OBS_REPO_PATH,
            "sha256": sha256_file(OBSERVATION),
            "observed_at_utc": obs.get("observed_at_utc"),
        },
        "summary": summary,
        "branches": branches,
        "integrated_head_boundary": {
            "worker_base_wave27_integrated_head": WORKER_BASE,
            "wave28_integrated_branch": INTEGRATED_BRANCH,
            "wave28_integrated_head": INTEGRATED_HEAD,
            "integrated_branch_tip_observed": boundary.get("tip_sha_observed"),
            "integrated_branch_run_rows_listed_only": [{
                "id": r.get("id"), "name": r.get("name"), "head_sha": r.get("head_sha"),
                "status": r.get("status"), "conclusion": r.get("conclusion"),
                "head_is_wave28_integrated_head": r.get("head_sha") == INTEGRATED_HEAD,
            } for r in integ_runs],
            "integrated_branch_rows_are_not_harvested_or_ledgered_by_this_lane": True,
            "worker_run_heads_disjoint_from_integrated_branch_run_heads":
                worker_heads.isdisjoint({r.get("head_sha") for r in integ_runs}),
            "no_worker_run_head_is_the_integrated_head": INTEGRATED_HEAD not in worker_heads,
            "worker_rows_do_not_validate_or_invalidate_the_integrated_head": True,
            "integrated_head_rows_do_not_validate_or_erase_worker_rows": True,
        },
        "counts_as": {
            "red_or_incomplete_worker_branch_hosted_evidence": True,
            "green_worker_branch_validation_evidence": False,
            "integrated_head_validation_evidence": False,
            "wave_closure_evidence": False,
            "release_or_receipt_slot_evidence": False,
            "container_or_third_party_reproduction_evidence": False,
            "owner_or_adjudication_evidence": False,
            "publication_upload_or_release_evidence": False,
        },
        "limits": [
            "GitHub Actions run, job and step facts are control-plane observations, not independent execution evidence",
            "why a run was cancelled is not an API fact; only whether a later repro run exists on the branch is recorded",
            "lexical failure-cause labels group exact failing-test names; they are not root-cause adjudication",
            "other-workflow rows are listed so no run on a worker branch is hidden; they are not classified here",
        ],
    }


def render_doc(ledger: dict) -> str:
    s = ledger["summary"]
    b = ledger["integrated_head_boundary"]
    lines = [
        "# Wave-28 worker-branch red and cancelled hosted evidence",
        "",
        f"Generated by `{SELF}`; do not edit by hand.",
        "",
        "## Harvested worker-run state",
        "",
        (
            f"Across {s['worker_branch_count']} wave-28 worker branches the immutable harvest holds "
            f"{s['worker_repro_run_count']} `repro` workflow runs: {s['completed_red_count']} completed with "
            f"conclusion failure (red), {s['cancelled_incomplete_count']} completed with conclusion cancelled "
            f"(incomplete: neither red nor green) and {s['completed_green_count']} with conclusion success. "
            f"{s['worker_tips_with_completed_red_repro']} worker tips carry a completed red `repro` run; "
            f"{s['worker_tips_without_any_repro_run']} worker tip has no `repro` run at all. "
            f"No worker head is validated. The machine-readable ledger is `{LEDGER_REPO_PATH}`."
        ),
        "",
        "| branch | run | run head | at tip? | conclusion | classification | receipts | failed + error tests |",
        "|---|---:|---|---|---|---|---:|---:|",
    ]
    for row in ledger["branches"]:
        for run in row["repro_runs"]:
            lines.append(
                f"| `{row['branch']}` | `{run['id']}` | `{run['head_sha'][:12]}` | "
                f"{'yes' if run['head_is_observed_branch_tip'] else 'no'} | {run['conclusion']} | "
                f"{run['classification']} | {run['receipt_count']} | "
                f"{len(run['failed_test_union']) + len(run['error_test_union'])} |"
            )
    lines += [
        "",
        "## Cancelled rows",
        "",
        (
            f"Cancelled runs: {s['cancelled_incomplete_count']}. Followed by a later `repro` run on the same "
            f"branch: {s['cancelled_runs_followed_by_a_later_repro_run_on_the_branch']}. At a branch tip: "
            f"{s['cancelled_runs_at_a_branch_tip']}. With a validation step that concluded in any job: "
            f"{s['cancelled_runs_where_a_validation_step_concluded']}. Stored validation receipts from them: "
            f"{s['validation_receipts_stored_from_cancelled_runs']}. "
            "The reason for a cancellation is not an API fact and is not asserted. A cancelled run is "
            "incomplete evidence: it is not a failure of the commit and it is not a pass."
        ),
        "",
        (
            f"Red runs in which one of the two jobs was itself cancelled: "
            f"{s['red_runs_with_a_cancelled_sibling_job']}; stored receipts uploaded by a cancelled job: "
            f"{s['stored_receipts_of_a_cancelled_job']}. Such a receipt is kept and marked incomplete at job "
            "level; the run is red because its other job completed with a failed validation step."
        ),
        "",
        "## Other workflows on worker branches",
        "",
    ]
    for row in ledger["branches"]:
        for other in row["other_workflow_runs_listed_not_classified_here"]:
            lines.append(
                f"- `{row['branch']}`: run `{other['id']}` of workflow `{other['name']}` at "
                f"`{other['head_sha'][:12]}`, conclusion {other['conclusion']}; listed so that no run is hidden, "
                "not a `repro` validation of a worker head and not classified by this ledger."
            )
    lines += [
        "",
        "## Worker-head versus integrated-head evidence",
        "",
        (
            f"Every row above names a commit on a `hillclimb/w28/*` worker branch cut from "
            f"`{b['worker_base_wave27_integrated_head']}`. The wave-28 integrated head is "
            f"`{b['wave28_integrated_head']}` on `{b['wave28_integrated_branch']}`; no worker run head equals it "
            "and no worker run head appears among the integrated branch's run heads. The integrated branch's "
            f"{len(b['integrated_branch_run_rows_listed_only'])} run rows are listed in the ledger as a boundary "
            "only: this lane harvested no job, artifact or receipt for them and does not ledger them. Worker "
            "rows neither validate nor invalidate the integrated head, and an integrated-head row neither "
            "validates nor erases a worker row."
        ),
        "",
        "## Successor-document contract",
        "",
        f"- cite `{LEDGER_REPO_PATH}`;",
        (f"- state the exact harvested split: {s['completed_red_count']} failure and "
         f"{s['cancelled_incomplete_count']} cancelled;"),
        "- do not call a cancelled run red, failed or green;",
        "- do not call any worker head validated or green;",
        "- do not present a worker row as evidence about the integrated head, or the reverse.",
        "",
        "```sh",
        f"uv run python {SELF} validate-doc --document PATH",
        "```",
        "",
        "The lint is a narrow reporting tripwire, not a scientific adjudicator.",
        "",
        "## Boundary",
        "",
        (
            "This is red and incomplete hosted evidence about worker branches only. It is not green validation, "
            "integrated-head validation, wave closure, release closure, container reproduction, third-party or "
            "independent-operator evidence, owner adjudication, publication, tag or upload evidence."
        ),
    ]
    return "\n".join(lines) + "\n"


def render_readme(ledger: dict) -> str:
    s = ledger["summary"]
    lines = [
        "# Wave-28 worker-branch red/cancelled hosted evidence",
        "",
        f"Generated by `{SELF}`; do not edit by hand.",
        "",
        "Worker-head evidence only; not integrated-head validation or closure evidence.",
        "",
        "| field | value |",
        "|---|---|",
    ]
    lines += [f"| {k.replace('_', ' ')} | `{v}` |" for k, v in s.items()]
    lines += [f"| ledger | `{LEDGER_REPO_PATH}` |", f"| document | `{rel(DOC)}` |"]
    return "\n".join(lines) + "\n"


def validate_successor_document(text: str) -> dict:
    lower = " ".join(text.lower().split())
    problems = []
    if LEDGER_REPO_PATH not in text:
        problems.append("ledger_citation_missing")
    if not (("9 completed with conclusion failure" in lower or "nine failure" in lower or "9 failure" in lower)
            and ("8 completed with conclusion cancelled" in lower or "eight cancelled" in lower
                 or "8 cancelled" in lower)):
        problems.append("exact_failure_and_cancelled_counts_missing")
    for phrase, problem in (
        ("cancelled runs are red", "cancelled_called_red"),
        ("cancelled runs failed", "cancelled_called_red"),
        ("cancelled runs are green", "cancelled_called_green"),
        ("cancelled runs passed", "cancelled_called_green"),
        ("worker heads are validated", "worker_green_overclaim"),
        ("worker heads are green", "worker_green_overclaim"),
        ("worker runs are green", "worker_green_overclaim"),
        ("worker runs validate the integrated head", "worker_integrated_conflation"),
        ("worker failures invalidate the integrated head", "worker_integrated_conflation"),
        ("integrated head validates the worker", "worker_integrated_conflation"),
        ("wave 28 is closed", "closure_overclaim"),
    ):
        if phrase in lower and problem not in problems:
            problems.append(problem)
    return {"holds": not problems, "problems": problems}


def negative_controls(doc: str) -> dict:
    cases = {
        "missing_citation": (doc.replace(LEDGER_REPO_PATH, "the ledger"), "ledger_citation_missing"),
        "missing_counts": ("See " + LEDGER_REPO_PATH + ". Some runs were not green.",
                           "exact_failure_and_cancelled_counts_missing"),
        "cancelled_as_red": (doc + "\nThe cancelled runs are red.\n", "cancelled_called_red"),
        "cancelled_as_green": (doc + "\nThe cancelled runs passed.\n", "cancelled_called_green"),
        "worker_green": (doc + "\nThe worker heads are validated.\n", "worker_green_overclaim"),
        "conflation": (doc + "\nThe worker failures invalidate the integrated head.\n",
                       "worker_integrated_conflation"),
    }
    rows = {name: problem in validate_successor_document(text)["problems"]
            for name, (text, problem) in cases.items()}
    return {"refused": rows, "holds": all(rows.values())}


def write_outputs() -> None:
    ledger = build_ledger()
    LEDGER.write_text(json_text(ledger))
    README.write_text(render_readme(ledger))
    DOC.write_text(render_doc(ledger))


def receipt_file_problems(obs: dict) -> list[str]:
    bad = []
    seen = set()
    for branch in obs.get("branches") or []:
        for run in branch.get("runs") or []:
            for artifact in run.get("artifacts") or []:
                receipt = artifact.get("receipt")
                if not receipt:
                    continue
                seen.add(receipt["path"])
                path = ROOT / receipt["path"]
                if not path.is_file():
                    bad.append(f"missing stored receipt {receipt['path']}")
                    continue
                data = path.read_bytes()
                if sha256(data) != receipt.get("sha256") or len(data) != receipt.get("bytes"):
                    bad.append(f"stored receipt differs from its harvest pin {receipt['path']}")
                if SECRET_RE.search(data):
                    bad.append(f"stored receipt has key-shaped bytes {receipt['path']}")
                if json.loads(data).get("commit") != run.get("head_sha"):
                    bad.append(f"stored receipt names a commit other than its run head {receipt['path']}")
    extra = sorted(rel(p) for p in RECEIPT_DIR.glob("*") if rel(p) not in seen)
    if extra:
        bad.append("unpinned receipt files present: " + ", ".join(extra))
    return bad


def semantic_problems(obs: dict) -> list[str]:
    bad = []
    rows = obs.get("branches") or []
    if [r.get("branch") for r in rows] != BRANCHES:
        bad.append("harvested branches differ from the pinned ten-branch wave-28 worker set")
    by_branch = {r.get("branch"): r for r in rows}
    for branch in BRANCHES:
        row = by_branch.get(branch) or {}
        repro = [r for r in row.get("runs") or [] if r.get("name") == WORKFLOW_NAME]
        failures = sorted(r["id"] for r in repro if r.get("conclusion") == "failure")
        cancelled = sorted(r["id"] for r in repro if r.get("conclusion") == "cancelled")
        want_fail = [EXPECTED_TIP_FAILURE_RUN_IDS[branch]] if branch in EXPECTED_TIP_FAILURE_RUN_IDS else []
        if failures != want_fail:
            bad.append(f"{branch}: failure run ids differ from the harvest pin")
        if cancelled != EXPECTED_CANCELLED_RUN_IDS.get(branch, []):
            bad.append(f"{branch}: cancelled run ids differ from the harvest pin")
        if len(repro) != len(failures) + len(cancelled):
            bad.append(f"{branch}: a repro run is neither failure nor cancelled")
        for r in repro:
            if r.get("conclusion") == "failure" and r.get("head_sha") != row.get("tip_sha_observed"):
                bad.append(f"{branch}: a failure run is not at the observed tip")
            if r.get("head_sha") == INTEGRATED_HEAD:
                bad.append(f"{branch}: a worker run is at the integrated head")
    container = by_branch.get(CONTAINER_BRANCH) or {}
    if container.get("tip_commit_skip_ci_marker") is not True:
        bad.append("container tip skip-CI marker is not machine-visible")
    if any(r.get("name") == WORKFLOW_NAME and r.get("head_sha") == container.get("tip_sha_observed")
           for r in container.get("runs") or []):
        bad.append("container tip is represented as having a repro run")
    return bad


def check_problems() -> list[str]:
    if not OBSERVATION.is_file():
        return ["missing harvested observation"]
    obs = load_json(OBSERVATION)
    bad = semantic_problems(obs)
    try:
        ledger = build_ledger()
    except (OSError, KeyError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return bad + [f"offline rebuild failed: {exc}"]
    s = ledger["summary"]
    if (s["completed_red_count"], s["cancelled_incomplete_count"], s["completed_green_count"],
            s["unclassified_count"]) != (9, 8, 0, 0):
        bad.append("ledger split is not nine red, eight cancelled, no green, none unclassified")
    b = ledger["integrated_head_boundary"]
    if not (b["worker_run_heads_disjoint_from_integrated_branch_run_heads"]
            and b["no_worker_run_head_is_the_integrated_head"]):
        bad.append("a worker run head coincides with an integrated-branch run head")
    doc = render_doc(ledger)
    for path, want, label in (
        (LEDGER, json_text(ledger), "ledger"),
        (DOC, doc, "document"),
        (README, render_readme(ledger), "README"),
    ):
        if not path.is_file():
            bad.append(f"committed {label} is missing")
        elif path.read_text() != want:
            bad.append(f"committed {label} is stale")
    if not validate_successor_document(doc)["holds"]:
        bad.append("the generated document fails its own successor lint")
    if not negative_controls(doc)["holds"]:
        bad.append("a negative control of the successor lint is not refused")
    return bad + receipt_file_problems(obs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect")
    sub.add_parser("write")
    sub.add_parser("check")
    val = sub.add_parser("validate-doc")
    val.add_argument("--document", required=True)
    args = parser.parse_args(argv)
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
        problems = check_problems()
        for problem in problems:
            print("PROBLEM:", problem)
        return 1 if problems else 0
    result = validate_successor_document(Path(args.document).read_text())
    print(json_text(result), end="")
    return 0 if result["holds"] else 1


if __name__ == "__main__":
    sys.exit(main())
