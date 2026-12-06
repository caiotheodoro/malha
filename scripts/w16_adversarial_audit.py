"""The wave-16 integrated head read hostilely against its verifier's report (D233, post hoc).

    GITHUB_TOKEN=... uv run python scripts/w16_adversarial_audit.py observe   # network, once
    uv run python scripts/w16_adversarial_audit.py build --write              # record + rendering
    uv run python scripts/w16_adversarial_audit.py check                      # write nothing

The verifier found wave 16 ready and no blocking finding. This audit asks what that verdict does
not by itself close:

1. the local fresh-clone full-tier receipt is of the receipt commit, with the final head equal
   only outside ``results/ci/``;
2. the committed branch observation predates the final hosted run, so the final run's own detailed
   API evidence is not in the wave-16 tree;
3. no exact-head local pytest row of wave 16 is tracked or carried by a final-head transport ref;
4. the closure fixed point does not close over mutable transport refs or later host state;
5. most lane-check targets remain worker-only, container evidence is sample/local/earlier-commit,
   release metadata still carries directional wording of an unresolved H5 contrast at the audited
   head, and every owner package remains undecided.

The small corrections made here are evidence continuity and wording correction, not
reinterpretation: one detailed API observation of the final hosted run is committed, and the
release-metadata/submission-field wording of the unresolved contrast is made direction-neutral.
Neither proves that a run took place, and neither moves a registered reading.

Nothing here edits frozen text or a sealed result input, decides an owner question, runs an agent,
rebuilds a heavy artifact, tags, uploads, submits or opens a pull request.
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D233"
LANE = "adversarial-w16-closure-evidence-audit"
AUDITED_HEAD = "b881778410975b6e172cf2c6d17b8ab668ac1cb4"
RECEIPT_COMMIT = "0d78a2977afaf09c48485dce5662f7580710f746"
BRANCH = "hillclimb/w16-integrated-malha"
REPOSITORY = "caiotheodoro/malha"
RUN_ID = 47587083626
OUT_DIR = "results/audit/w16_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
HOSTED_DIR = f"{OUT_DIR}/hosted"
SCHEMA = "malha-w16-adversarial-audit/1"
OBS_SCHEMA = "malha-w16-final-hosted-observation/1"
CI = "results/ci"
WAVE = "w16"
LEDGER = f"{CI}/walks/{WAVE}.jsonl"
OUTCOME = f"{CI}/W16_CLOSING_OUTCOME.md"
CLOSING = f"{CI}/W16_CLOSING.md"
OBSERVATION = f"{CI}/github_observation.json"
VALIDATION_RECEIPT = f"{CI}/validation_receipt.json"
FRESH_CLONE_RUN = f"{CI}/fresh_clone_run.json"
TRANSPORT_OBS_DIR = f"{CI}/final_head_transport/observations"
TRANSPORT_SCOPE = f"{CI}/final_head_transport/CLOSURE_SCOPE.md"
FINAL_HEAD_STORE_FOR_AUDITED_HEAD = f"{CI}/final_head_local/{AUDITED_HEAD}"
H5_SPLIT = "results/v22/h5_decomposition.json"
CONTAINER_RECEIPT = "results/repro/pool_env/container_receipt_w16.json"
LANE_TIER_SCRIPT = "scripts/lane_check_tier.py"
PREREG_CERTIFICATE = "results/provenance/prereg_v3_execution_certificate.json"
REVENUE_EXECUTION = "results/revenue_field_execution/execution.json"
FP_MISSING = "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json"
SEED521_CONSEQUENCE = "results/v3x_seed521/decision_consequence/REPORT.json"
HF_UPLOAD_PLAN = "release/hf-v2.2/UPLOAD_PLAN.json"
ARXIV_MANIFEST = "paper/arxiv/MANIFEST.json"
WORDING_SURFACES = (
    "README.md",
    "llms.txt",
    "paper/blog.md",
    "paper/malha.tex",
    "CITATION.cff",
    ".zenodo.json",
    "paper/arxiv/ABSTRACT_FIELD.txt",
)
METADATA_SURFACES = ("CITATION.cff", ".zenodo.json", "paper/arxiv/ABSTRACT_FIELD.txt")
DIRECTIONAL_UNRESOLVED = ("not cheaper", "not dearer")
RUN_KEYS = ("id", "event", "status", "conclusion", "head_branch", "head_sha", "run_attempt",
            "path", "created_at", "updated_at", "run_started_at")
JOB_KEYS = ("id", "name", "status", "conclusion", "run_attempt", "started_at", "completed_at")
STEP_KEYS = ("number", "name", "status", "conclusion")
ART_KEYS = ("id", "name", "expired", "created_at", "digest")
FINISHED = ("success", "skipped")
RED_CONCLUSIONS = ("failure", "timed_out", "startup_failure")


def git(*args: str, root: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=check)


def git_text(*args: str, root: Path = ROOT) -> str:
    return git(*args, root=root).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def flat(text: str) -> str:
    return " ".join(text.split())


def blob_bytes(commit: str, rel: str, root: Path = ROOT) -> bytes | None:
    p = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def text_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> str:
    data = blob_bytes(commit, rel, root)
    if data is None:
        raise FileNotFoundError(f"{rel} at {commit}")
    return data.decode()


def json_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> dict:
    return json.loads(text_at(rel, commit, root))


def load_json(rel: str, root: Path = ROOT) -> dict:
    return json.loads((root / rel).read_text())


def tree_paths(commit: str, prefix: str, root: Path = ROOT) -> list[str]:
    p = git("ls-tree", "-r", "--name-only", commit, "--", prefix, root=root, check=False)
    if p.returncode:
        return []
    return [x for x in p.stdout.splitlines() if x]


def diff_names(a: str, b: str, *pathspec: str, root: Path = ROOT) -> list[str]:
    out = git_text("diff", "--name-only", a, b, "--", *pathspec, root=root)
    return [x for x in out.splitlines() if x]


def content_tree_sha256(ref: str, root: Path = ROOT) -> str:
    """The ci_validate content rule: tracked tree without results/ci/, as git ls-tree gives it."""
    raw = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=root, capture_output=True,
                         check=True).stdout
    keep = [e for e in raw.split(b"\0")
            if e and not e.split(b"\t", 1)[1].startswith(CI.encode() + b"/")]
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


# --- one detailed observation of the final hosted run --------------------------------------------

def obs_path(commit: str) -> str:
    return f"{HOSTED_DIR}/{commit}.json"


def _jobs(listing: dict) -> list[dict]:
    return [
        {
            **{k: j.get(k) for k in JOB_KEYS},
            "steps": [{k: s.get(k) for k in STEP_KEYS} for s in j.get("steps", [])],
        }
        for j in listing.get("jobs", [])
    ]


def junit_summary(data: bytes) -> dict:
    root = ET.fromstring(data)
    counts = Counter()
    for case in root.iter("testcase"):
        kinds = {child.tag for child in case}
        outcome = ("failed" if "failure" in kinds else "error" if "error" in kinds
                   else "skipped" if "skipped" in kinds else "passed")
        counts[outcome] += 1
    return {"sha256": sha256(data), "bytes": len(data), "cases": sum(counts.values()),
            "passed": counts["passed"], "failed": counts["failed"],
            "errors": counts["error"], "skipped": counts["skipped"]}


def transport_advertisement(root: Path = ROOT, remote: str = "origin") -> dict:
    """One `git ls-remote` reading of final-head transport refs; it writes nothing in the clone."""
    p = git("ls-remote", remote, "refs/malha/final-head-local/*", root=root, check=False)
    rows = []
    if p.returncode == 0:
        for line in p.stdout.splitlines():
            obj, sep, ref = line.partition("\t")
            rows.append({"object": obj, "ref": ref if sep else line})
    return {
        "remote": remote,
        "pattern": "refs/malha/final-head-local/*",
        "exit_code": p.returncode,
        "error": p.stderr.strip() if p.returncode else None,
        "refs": sorted(rows, key=lambda r: r["ref"]),
        "what": "one mutable advertisement read by git ls-remote; no object is fetched and no ref moves",
    }


def collect(api, download, now: str, transport: dict, commit: str = AUDITED_HEAD,
            run_id: int = RUN_ID) -> dict:
    """One workflow run as the REST API returns it: attempts, jobs and artifact receipt summaries."""
    base = f"/repos/{REPOSITORY}/actions/runs/{run_id}"
    run = api(base)
    if run.get("head_sha") != commit:
        raise ValueError(f"run {run_id} is of {run.get('head_sha')}, not of {commit}")
    attempts = []
    for n in range(1, int(run.get("run_attempt") or 1) + 1):
        a = api(f"{base}/attempts/{n}")
        attempts.append({**{k: a.get(k) for k in RUN_KEYS},
                         "jobs": _jobs(api(f"{base}/attempts/{n}/jobs?per_page=100"))})
    arts = []
    for a in api(f"{base}/artifacts?per_page=100").get("artifacts", []):
        row = {k: a.get(k) for k in ART_KEYS}
        if not a.get("expired"):
            data = download(a["id"])
            row["zip_sha256"] = sha256(data)
            row["digest_is_the_zip_downloaded"] = a.get("digest") == "sha256:" + row["zip_sha256"]
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                row["members"] = sorted(z.namelist())
                receipt_name = next((m for m in row["members"] if m.endswith("validation_receipt.json")),
                                    None)
                row["receipt"] = None
                if receipt_name:
                    raw = z.read(receipt_name)
                    r = json.loads(raw)
                    steps = r.get("steps", [])
                    row["receipt"] = {
                        "sha256": sha256(raw), "bytes": len(raw), "tier": r.get("tier"),
                        "commit": r.get("commit"), "content_tree_sha256": r.get("content_tree_sha256"),
                        "platform": r.get("platform"), "steps": len(steps),
                        "steps_passed": sum(s.get("status") == "passed" for s in steps),
                        "all_steps_passed": r.get("all_steps_passed"),
                        "failing_tests": len(r.get("failing_tests", [])),
                        "skipped_tests": len(r.get("skipped_tests", [])),
                    }
                junit_name = next((m for m in row["members"] if m.endswith("logs/junit.xml")), None)
                row["junit"] = junit_summary(z.read(junit_name)) if junit_name else None
        arts.append(row)
    tags = api(f"/repos/{REPOSITORY}/git/refs/tags?per_page=100")
    pulls = api(f"/repos/{REPOSITORY}/pulls?state=open&per_page=100")
    return {
        "schema": OBS_SCHEMA,
        "what": "one workflow run as the GitHub REST API returned it: every attempt, the jobs of "
                "each attempt, the jobs the default listing gives, every artifact with the names in "
                "its zip, validation-receipt digests, and counts of the JUnit cases inside it; plus "
                "the tag refs, open pull requests and final-head transport advertisement visible in "
                "the same observation. No zip is stored",
        "decision": DECISION, "repository": REPOSITORY, "branch": BRANCH, "commit": commit,
        "run_id": run_id, "observed_at_utc": now,
        "run": {k: run.get(k) for k in RUN_KEYS},
        "attempts": attempts,
        "jobs_default_listing": _jobs(api(f"{base}/jobs?per_page=100")),
        "artifacts": sorted(arts, key=lambda a: a["id"]),
        "remote_read_in_the_same_observation": {
            "tag_refs": sorted(x.get("ref") for x in tags),
            "prereg_v3_tag_visible": any(x.get("ref") == "refs/tags/prereg-v3" for x in tags),
            "open_pull_requests": len(pulls),
            "final_head_transport": transport,
        },
    }


def hosted_section(obs: dict) -> dict:
    unfinished = [
        {"job": j["name"], "job_conclusion": j["conclusion"], "step": s["number"],
         "status": s["status"], "conclusion": s["conclusion"]}
        for j in obs["jobs_default_listing"] for s in j["steps"]
        if s["conclusion"] not in FINISHED
    ]
    artifacts = []
    for a in obs["artifacts"]:
        r = a.get("receipt") or {}
        artifacts.append({
            "id": a["id"], "name": a["name"], "expired": a["expired"],
            "digest_is_the_zip_downloaded": a.get("digest_is_the_zip_downloaded"),
            "tier": r.get("tier"), "receipt_commit": r.get("commit"),
            "content_tree_sha256": r.get("content_tree_sha256"),
            "all_steps_passed": r.get("all_steps_passed"), "steps": r.get("steps"),
            "steps_passed": r.get("steps_passed"), "receipt_sha256": r.get("sha256"),
            "junit": a.get("junit"),
        })
    full = next((a["junit"] for a in artifacts if a.get("tier") == "full" and a.get("junit")), None)
    extended = next((a["junit"] for a in artifacts if a.get("tier") == "extended" and a.get("junit")), None)
    return {
        "observation": obs_path(obs["commit"]), "observed_at_utc": obs["observed_at_utc"],
        "commit": obs["commit"], "run_id": obs["run_id"],
        "run_as_listed": {k: obs["run"][k] for k in ("status", "conclusion", "run_attempt")},
        "attempt_count_stored": len(obs["attempts"]),
        "jobs": [{"name": j["name"], "conclusion": j["conclusion"], "steps": len(j["steps"])}
                 for j in obs["jobs_default_listing"]],
        "steps_listed_unfinished_in_a_job_that_concluded": unfinished,
        "artifacts": artifacts,
        "artifact_tiers": sorted(a["tier"] for a in artifacts if a.get("tier")),
        "every_unexpired_artifact_digest_matches_the_downloaded_zip": all(
            a["digest_is_the_zip_downloaded"] for a in artifacts if not a["expired"]),
        "every_receipt_is_of_the_audited_head": all(
            a["receipt_commit"] == AUDITED_HEAD for a in artifacts if a.get("tier")),
        "every_receipt_is_green": all(
            a["all_steps_passed"] is True and a["steps"] == a["steps_passed"]
            for a in artifacts if a.get("tier")),
        "full_artifact_junit": full,
        "extended_artifact_junit": extended,
        "full_junit_is_all_passed_without_skips": bool(
            full and full["cases"] == full["passed"] and not full["failed"]
            and not full["errors"] and not full["skipped"]),
        "remote_read_in_the_same_observation": obs["remote_read_in_the_same_observation"],
        "boundary": ("the artifact zips are not stored; this is a committed reading of hosted evidence, "
                     "not an independent re-execution and not proof that the run took place"),
    }


# --- fresh-clone receipt identity and final-head row continuity ------------------------------------

def fresh_clone_identity_section(root: Path = ROOT) -> dict:
    receipt = json_at(VALIDATION_RECEIPT, root=root)
    fresh = json_at(FRESH_CLONE_RUN, root=root)
    outside = diff_names(RECEIPT_COMMIT, AUDITED_HEAD, ".", ":(exclude)results/ci/", root=root)
    ci_diff = diff_names(RECEIPT_COMMIT, AUDITED_HEAD, "results/ci/", root=root)
    audited_content = content_tree_sha256(AUDITED_HEAD, root)
    return {
        "fresh_clone_run": FRESH_CLONE_RUN, "validation_receipt": VALIDATION_RECEIPT,
        "receipt_commit": receipt.get("commit"), "fresh_clone_commit": fresh.get("commit"),
        "audited_head": AUDITED_HEAD,
        "receipt_is_of_the_audited_head": receipt.get("commit") == AUDITED_HEAD,
        "content_tree_sha256": receipt.get("content_tree_sha256"),
        "audited_head_content_tree_sha256": audited_content,
        "audited_head_has_same_content_tree_hash": receipt.get("content_tree_sha256") == audited_content,
        "diff_receipt_commit_to_audited_head_excluding_results_ci": outside,
        "results_ci_paths_changed_after_the_receipt": ci_diff,
        "receipt_steps": len(receipt.get("steps", [])),
        "receipt_steps_passed": sum(s.get("status") == "passed" for s in receipt.get("steps", [])),
        "receipt_tests": (fresh.get("receipt_tests") or {}),
        "identity_boundary": ("the receipt run is a run of the receipt commit; the final head is "
                              "content-identical only when results/ci/ is excluded, and tests in "
                              "this repository can read results/ci/"),
        "mitigating_exact_head_evidence": [
            "the exact-head hosted fresh-clone workflow observed in this audit",
        ],
        "not_mitigating_here": ("the exact-head local pytest row is not tracked in the wave-16 tree; "
                                "nothing about its clone-local contents is reconstructed here"),
    }


def final_head_row_continuity_section(obs: dict, root: Path = ROOT) -> dict:
    stored = tree_paths(AUDITED_HEAD, FINAL_HEAD_STORE_FOR_AUDITED_HEAD, root)
    transport = ((obs.get("remote_read_in_the_same_observation") or {}).get("final_head_transport") or {})
    refs = transport.get("refs") or []
    wave16_refs = [r for r in refs if f"/{AUDITED_HEAD}/" in r.get("ref", "")]
    return {
        "tracked_store_prefix_at_the_audited_head": FINAL_HEAD_STORE_FOR_AUDITED_HEAD,
        "tracked_bundles_of_the_audited_head_at_the_audited_head": stored,
        "tracked_bundle_count": len(stored),
        "transport_advertisement_in_the_committed_observation": transport,
        "transport_refs_of_the_audited_head_in_that_reading": wave16_refs,
        "transport_ref_count": len(wave16_refs),
        "reading": ("at the audited head and in this later remote reading, no final-head export of the "
                    "wave-16 head is tracked or advertised; the verifier's clone-local row is therefore "
                    "not independently re-readable as a local row. This audit does not invent or reconstruct it"),
        "not_a_claim": "that no clone ever held such a row; only that the row is not tracked or transported here",
    }


# --- closure, fixed point, transport immutability ----------------------------------------------------

def ledger_rows(root: Path = ROOT) -> list[dict]:
    return [json.loads(x) for x in text_at(LEDGER, root=root).splitlines() if x.strip()]


def closure_section(root: Path = ROOT) -> dict:
    rows = ledger_rows(root)
    events = Counter(r["event"] for r in rows)
    outcome = text_at(OUTCOME, root=root)
    fx_text = text_at(f"{CI}/closure_fixedpoint.py", root=root)
    scope = text_at(TRANSPORT_SCOPE, root=root)
    failed = []
    for r in rows:
        if r["event"] != "step_failed":
            continue
        failed.append({
            "walk": r["walk"], "step": r["step"], "exit_code": r["exit_code"],
            "head": r["head"], "content_tree_sha256": r.get("content_tree_sha256"),
            "completion_evidence": r.get("completion_evidence"),
            "evidence_entries": len(r.get("evidence", [])),
            "hosted_run_ids": [h.get("id") for h in r.get("hosted_runs", [])],
        })
    stopped = [r for r in rows if r["event"] == "call_stopped"]
    return {
        "ledger": LEDGER, "outcome": OUTCOME, "rows": len(rows),
        "walks": max(r["walk"] for r in rows), "events": dict(sorted(events.items())),
        "last_event": rows[-1]["event"], "last_content_tree_sha256": rows[-1].get("content_tree_sha256"),
        "step_failed_rows": failed,
        "every_step_failed_row_has_typed_completion_evidence": all(
            r.get("completion_evidence") for r in failed),
        "call_stopped_rows": [{"walk": r["walk"], "step": r.get("step"), "kind": r.get("kind")}
                              for r in stopped],
        "call_stopped_kinds": dict(sorted(Counter(r.get("kind") for r in stopped).items())),
        "outcome_distinguishes_completed_red_from_stopped": (
            "completion evidence" in outcome and "## Stopped calls" in outcome),
        "fixedpoint_program_mentions_final_head_exports_or_transport":
            "final-head-local" in fx_text or "final_head_export" in fx_text or "final_head_transport" in fx_text,
        "scope_file_states_transport_is_outside_the_fixed_point":
            "mutable transport refs under `refs/malha/final-head-local/`" in scope
            and "not read by `closure-fixedpoint-check`" in scope,
        "fixedpoint_scope_limit": ("the fixed point reads ledger, slot, pushed branch and outcome; "
                                   "final-head export refs, rows in one clone's git directory, detailed "
                                   "final-run API observations and later host state are outside that relation"),
        "correction_here_not_ledger_rewrite": ("the rows are tabulated in this audit; the append-only "
                                               "wave-16 ledger is not rewritten"),
    }


def transport_immutability_section(obs: dict, root: Path = ROOT) -> dict:
    pinned_files = tree_paths(AUDITED_HEAD, TRANSPORT_OBS_DIR, root)
    pinned_rows = []
    for rel in pinned_files:
        ob = json_at(rel, root=root)
        for row in ob.get("refs", []):
            pinned_rows.append({"observation_file": rel, "observed_utc": ob.get("observed_utc"), **row})
    live = ((obs.get("remote_read_in_the_same_observation") or {}).get("final_head_transport") or {})
    live_by_ref = {r.get("ref"): r.get("object") for r in live.get("refs", [])}
    comparisons = []
    for r in pinned_rows:
        live_obj = live_by_ref.get(r.get("ref"))
        comparisons.append({
            "ref": r.get("ref"), "pinned_object": r.get("object"),
            "object_in_the_detailed_observation": live_obj,
            "still_advertised_in_that_reading": live_obj is not None,
            "same_object_in_that_reading": live_obj == r.get("object"),
            "pinned_verification_state": r.get("verification_state"),
            "pinned_verdict": r.get("verdict"),
            "archived_in_tree": r.get("archived_in_tree"),
        })
    moved = [c for c in comparisons if c["still_advertised_in_that_reading"]
             and not c["same_object_in_that_reading"]]
    missing = [c for c in comparisons if not c["still_advertised_in_that_reading"]]
    return {
        "pinned_observation_files_at_the_audited_head": pinned_files,
        "pinned_ref_rows": len(pinned_rows),
        "comparison_to_the_transport_reading_committed_here": comparisons,
        "refs_moved_between_the_pin_and_that_reading": moved,
        "refs_no_longer_advertised_in_that_reading": missing,
        "no_movement_detected": not moved and not missing,
        "one_sided_limit": ("a difference would prove movement or disappearance; equality cannot prove "
                            "that a host never moved a ref and later restored the same object"),
        "audited_head_has_no_transport_ref_in_that_reading": not any(
            f"/{AUDITED_HEAD}/" in r.get("ref", "") for r in live.get("refs", [])),
    }


# --- hosted-run accounting -----------------------------------------------------------------------------

def run_accounting_section(root: Path = ROOT) -> dict:
    obs = json_at(OBSERVATION, root=root)
    rows = ledger_rows(root)
    outcome = text_at(OUTCOME, root=root)
    ledger_text = text_at(LEDGER, root=root)
    branch_runs = [r for r in obs.get("runs", []) if r.get("head_branch") == BRANCH]
    table = []
    for r in sorted(branch_runs, key=lambda x: x["created_at"]):
        rid = str(r["id"])
        table.append({
            "id": r["id"], "head_sha": r["head_sha"], "status": r["status"],
            "conclusion": r["conclusion"], "run_attempt": r["run_attempt"],
            "created_at": r["created_at"], "in_the_ledger_text": rid in ledger_text,
            "in_the_outcome_text": rid in outcome,
            "in_a_step_failed_hosted_runs_field": any(
                h.get("id") == r["id"] for row in rows if row["event"] == "step_failed"
                for h in row.get("hosted_runs", [])),
        })
    return {
        "observation": OBSERVATION, "observed_at_utc": obs.get("observed_at_utc"),
        "runs_listed_in_observation": obs.get("runs_listed"),
        "runs_of_the_integrated_branch_listed": len(table), "runs": table,
        "red_runs": [r for r in table if r["conclusion"] in RED_CONCLUSIONS],
        "cancelled_runs": [r for r in table if r["conclusion"] == "cancelled"],
        "final_run_id": RUN_ID,
        "final_run_is_in_this_committed_observation": any(r["id"] == RUN_ID for r in table),
        "what_the_observation_is": ("the newest 100 runs of the repository at one read before the "
                                    "final head existed; complete for that page, not evidence about "
                                    "the later final run"),
    }


# --- container evidence -------------------------------------------------------------------------------

def container_section(root: Path = ROOT) -> dict:
    r = json_at(CONTAINER_RECEIPT, root=root)
    inner = r.get("inner_receipt") or {}
    report = ((inner.get("pool_check") or {}).get("report") or {})
    commit = r.get("git_commit")
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", commit, AUDITED_HEAD], cwd=root,
                              capture_output=True, check=False).returncode == 0
    changed = diff_names(commit, AUDITED_HEAD, root=root) if ancestor else []
    interesting = [f for f in changed if f in ("scripts/repro_pool_env.py", "scripts/repro_pool_container.py",
                                               "tools/repro-pool.Dockerfile", "tools/tesseract5-linux-64.lock")
                   or f.startswith("src/malha/")]
    claim = r.get("claim") or {}
    slices = report.get("slices", {})
    return {
        "receipt": CONTAINER_RECEIPT, "outcome": r.get("outcome"), "commit": commit,
        "is_the_audited_head": commit == AUDITED_HEAD,
        "in_the_history_of_the_audited_head": ancestor,
        "claim": claim, "pool_scope": r.get("pool_scope"),
        "runner_kind": (r.get("runner") or {}).get("kind"), "network": (r.get("run") or {}).get("network"),
        "image_id": (r.get("image") or {}).get("id"),
        "worlds_regenerated": report.get("worlds_regenerated"),
        "worlds_matching": report.get("worlds_matching"),
        "covers_all_selected_slices_in_full": report.get("covers_all_selected_slices_in_full"),
        "slices": {k: {"worlds_in_committed_manifest": v.get("worlds_in_committed_manifest"),
                       "worlds_regenerated": v.get("worlds_regenerated"),
                       "covers_whole_slice": v.get("covers_whole_slice")}
                   for k, v in sorted(slices.items())},
        "programs_or_generator_inputs_changed_up_to_the_audited_head": interesting,
        "not_evidence_of": ["the final head", "the whole pool", "a hosted runner",
                            "a reproduction after the files listed here changed"],
        "reading": ("the exact image is of the wave-15 integrated head and the sample inputs did not "
                    "change before the wave-16 head; that sharpens input staleness but does not make "
                    "it exact-final-head, full-pool, hosted or third-party evidence"),
    }


# --- lane-check coverage -------------------------------------------------------------------------------

def _const(node, names):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _const(node.left, names) + _const(node.right, names)
    raise ValueError(f"not a static table value: {ast.dump(node)}")


def lane_table_at_audited_head(root: Path = ROOT) -> list[dict]:
    source = text_at(LANE_TIER_SCRIPT, root=root)
    tree = ast.parse(source, LANE_TIER_SCRIPT)
    names = {"RECEIPT": "receipt_tier", "CLOSED": "closed_head_tier", "EXISTING": "existing_gate",
             "SUITE": "suite", "WORKER": "worker_only", "CHECK": "check", "OWNER_GATE": "owner_gate",
             "BUILDER": "builder", "TOOL": "tool"}
    assign = next(n for n in tree.body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "TABLE" for t in n.targets))
    rows = []
    for call in assign.value.elts:
        if not isinstance(call, ast.Call) or len(call.args) < 4:
            continue
        why = _const(call.args[4], names) if len(call.args) > 4 else ""
        test_kw = next((k for k in call.keywords if k.arg == "test"), None)
        rows.append({"target": _const(call.args[0], names), "decision": _const(call.args[1], names),
                     "role": _const(call.args[2], names), "placement": _const(call.args[3], names),
                     "why": why, "test": _const(test_kw.value, names) if test_kw else None})
    return rows


def lane_coverage_section(root: Path = ROOT) -> dict:
    rows = lane_table_at_audited_head(root)
    placements = Counter(r["placement"] for r in rows)
    checks = [r for r in rows if r["role"] in ("check", "owner_gate")]
    check_placements = Counter(r["placement"] for r in checks)
    worker_checks = sorted(r["target"] for r in checks if r["placement"] == "worker_only")
    suite_covered_worker_checks = sorted(
        r["target"] for r in checks
        if r["placement"] == "worker_only" and (r.get("test") or "tests/test_" in (r.get("why") or "")))
    return {
        "script_at_audited_head": LANE_TIER_SCRIPT,
        "targets": len(rows), "placements": dict(sorted(placements.items())),
        "checks_and_owner_gates": len(checks),
        "check_placements": dict(sorted(check_placements.items())),
        "worker_only_targets": sorted(r["target"] for r in rows if r["placement"] == "worker_only"),
        "worker_only_checks": worker_checks,
        "worker_only_checks_with_a_suite_test_named_in_the_row": suite_covered_worker_checks,
        "reading": ("the tier wiring is explicit, but most targets added since the wave-12 base were "
                    "still not members of an aggregate tier at the audited head; the raw worker-only "
                    "count is not itself a count of checks never executed, because some rows name an "
                    "equivalent suite test and most worker-only rows are builders or tools"),
    }


# --- wording and owner packages -------------------------------------------------------------------------

def scan_wording(read_text) -> dict:
    files = {}
    for rel in WORDING_SURFACES:
        text = flat(read_text(rel))
        files[rel] = {p: len(re.findall(rf"\b{re.escape(p)}\b", text, flags=re.IGNORECASE))
                      for p in DIRECTIONAL_UNRESOLVED}
    return files


def wording_section(root: Path = ROOT) -> dict:
    split = json_at(H5_SPLIT, root=root)
    c = split["contrasts"]["without_surface_form_class"]
    audited = scan_wording(lambda rel: text_at(rel, root=root))
    current = scan_wording(lambda rel: (root / rel).read_text())
    def holders(files, names=None):
        return sorted(f for f, n in files.items() if (names is None or f in names) and sum(n.values()))
    return {
        "source": H5_SPLIT, "decision": c["decision"],
        "interval_includes_zero": c["ci95"][0] <= 0 <= c["ci95"][1],
        "point_is_below_zero_against_the_agent": c["point"] < 0,
        "phrases_counted": list(DIRECTIONAL_UNRESOLVED),
        "counts_by_file_at_the_audited_head": audited,
        "files_holding_a_directional_phrase_at_the_audited_head": holders(audited),
        "metadata_or_submission_field_holds_the_phrase_at_the_audited_head":
            bool(holders(audited, METADATA_SURFACES)),
        "counts_by_file_in_this_tree": current,
        "metadata_or_submission_field_holds_the_phrase_in_this_tree":
            bool(holders(current, METADATA_SURFACES)),
        "paper_and_blog_hold_the_phrase_at_the_audited_head":
            bool(holders(audited, ("paper/blog.md", "paper/malha.tex"))),
        "correction_in_this_tree": ("CITATION.cff, .zenodo.json and the generated copy-ready abstract "
                                    "field say the post-hoc contrast is not resolved in either direction; "
                                    "the abstract field remains generated from CITATION.cff"),
        "gate_added_here": ("this audit's check refuses a return of `not cheaper` or `not dearer` to "
                            "those three metadata/submission surfaces in the current tree"),
        "gap_at_the_audited_head": ("the paper and blog had been repaired, but release metadata and the "
                                    "copy-ready submission abstract still said `not cheaper` of the same "
                                    "unresolved contrast"),
    }


def owner_section(root: Path = ROOT) -> dict:
    cert = json_at(PREREG_CERTIFICATE, root=root)
    revenue = json_at(REVENUE_EXECUTION, root=root)
    fp = json_at(FP_MISSING, root=root)
    seed = json_at(SEED521_CONSEQUENCE, root=root)
    hf = json_at(HF_UPLOAD_PLAN, root=root)
    arxiv = json_at(ARXIV_MANIFEST, root=root)
    remote_states = [x.get("state") for s in cert.get("sections", [])
                     for x in s.get("remote_readings", []) if isinstance(x, dict)]
    return {
        "prereg_certificate": PREREG_CERTIFICATE, "prereg_verdict": cert.get("verdict"),
        "owner_decision_input_present": bool((cert.get("inputs") or {}).get(
            "results/provenance/prereg_v3_owner_decision.json")),
        "remote_states_recorded": sorted(set(remote_states)),
        "hf_upload_plan": HF_UPLOAD_PLAN, "hf_uploaded": hf.get("uploaded"),
        "hf_upload_blockers": len(hf.get("blockers") or []),
        "arxiv_manifest": ARXIV_MANIFEST,
        "arxiv_manifest_says_nothing_submitted": "nothing was submitted" in (arxiv.get("note") or ""),
        "revenue_execution": REVENUE_EXECUTION,
        "revenue_decided": revenue.get("decided"),
        "revenue_applied_to_this_tree": revenue.get("applied_to_this_tree"),
        "fp_missing_data_audit": FP_MISSING,
        "fp_preflight_verdict": fp.get("preflight_verdict"),
        "fp_missing_required_now": fp.get("missing_required_now"),
        "fp_owner_decision_present": (fp.get("owner_decision") or {}).get("present"),
        "seed521_consequence": SEED521_CONSEQUENCE,
        "seed521_no_adoption_decision": (seed.get("verdict") or {}).get("no_adoption_decision"),
        "seed521_negative_result_preserved": (seed.get("verdict") or {}).get("negative_result_preserved"),
        "reading": ("the packages prepare owner choices; none of them is a decision, and this audit "
                    "makes none"),
    }


def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w16 audit: {AUDITED_HEAD[:12]} is not in this clone")
    p = root / obs_path(AUDITED_HEAD)
    if not p.is_file():
        raise SystemExit(f"w16 audit: {obs_path(AUDITED_HEAD)} is absent; `observe` stores it")
    obs_raw = p.read_bytes()
    obs = json.loads(obs_raw)
    rec = {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "audited_head": AUDITED_HEAD, "audited_branch": BRANCH, "receipt_commit": RECEIPT_COMMIT,
        "hosted_run_of_the_final_head": {**hosted_section(obs),
                                         "observation_sha256": sha256(obs_raw)},
        "fresh_clone_receipt_identity": fresh_clone_identity_section(root),
        "final_head_row_continuity": final_head_row_continuity_section(obs, root),
        "fixed_point_closure": closure_section(root),
        "final_head_transport_immutability": transport_immutability_section(obs, root),
        "hosted_run_accounting_at_the_receipt_commit": run_accounting_section(root),
        "container_evidence": container_section(root),
        "lane_check_coverage": lane_coverage_section(root),
        "wording_gaps": wording_section(root),
        "owner_packages": owner_section(root),
    }
    rec["accepted_checkpoint_loopholes"] = loopholes(rec)
    return rec


def loopholes(rec: dict) -> list[dict]:
    hosted = rec["hosted_run_of_the_final_head"]
    return [
        {"id": "final_hosted_run_not_in_committed_branch_observation", "severity": "evidence_continuity",
         "state": "corrected_here_by_one_detailed_committed_api_observation",
         "closed": hosted["run_as_listed"]["conclusion"] == "success" and hosted["every_receipt_is_green"]},
        {"id": "exact_head_local_rows_clone_local_not_tracked", "severity": "evidence_continuity",
         "state": "surfaced; no row is reconstructed or invented by this audit", "closed": False},
        {"id": "fresh_clone_receipt_identity_excludes_results_ci", "severity": "evidence_scope",
         "state": "surfaced; exact-head hosted evidence mitigates but does not rewrite the local receipt",
         "closed": True},
        {"id": "fixed_point_does_not_close_transport_or_later_host_state", "severity": "evidence_scope",
         "state": "surfaced; the scope rendering already says the boundary and no rule is weakened",
         "closed": False},
        {"id": "lane_checks_mostly_worker_only", "severity": "aggregation_coverage",
         "state": "surfaced; no target is retiered by this audit", "closed": False},
        {"id": "container_sample_local_earlier_commit", "severity": "overreading_risk",
         "state": "surfaced; full-pool/final-head/hosted reproduction remains open", "closed": False},
        {"id": "release_metadata_directional_wording", "severity": "public_wording",
         "state": "corrected in this tree and held by this audit's current-tree wording gate",
         "closed": not rec["wording_gaps"]["metadata_or_submission_field_holds_the_phrase_in_this_tree"]},
        {"id": "owner_packages_still_open", "severity": "owner_decision",
         "state": "intentionally open; no owner decision is made here", "closed": False},
    ]


def _yn(v) -> str:
    return "yes" if v else "no"


def _codes(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def render(rec: dict) -> str:
    h = rec["hosted_run_of_the_final_head"]
    fc = rec["fresh_clone_receipt_identity"]
    rows = rec["final_head_row_continuity"]
    c = rec["fixed_point_closure"]
    tr = rec["final_head_transport_immutability"]
    runs = rec["hosted_run_accounting_at_the_receipt_commit"]
    cont = rec["container_evidence"]
    lane = rec["lane_check_coverage"]
    w = rec["wording_gaps"]
    owner = rec["owner_packages"]
    full = h["full_artifact_junit"] or {}
    ext = h["extended_artifact_junit"] or {}
    lines = [
        f"# The wave-16 integrated head: adversarial audit ({rec['decision']}, post hoc)", "",
        (f"Generated by `scripts/w16_adversarial_audit.py` from git, committed artifacts, and one "
         f"committed API observation. Audited head: `{rec['audited_head']}`. Nothing here is a "
         f"registered reading."), "",
        "## 1. Exact-head hosted test evidence", "",
        (f"Run {h['run_id']} as listed: {h['run_as_listed']['status']}, {h['run_as_listed']['conclusion']}, "
         f"attempt {h['run_as_listed']['run_attempt']}; attempts stored: {h['attempt_count_stored']}. "
         f"Artifact tiers: {_codes(h['artifact_tiers'])}. Every artifact digest matches the zip downloaded: "
         f"{_yn(h['every_unexpired_artifact_digest_matches_the_downloaded_zip'])}; every receipt is of the "
         f"audited head: {_yn(h['every_receipt_is_of_the_audited_head'])}; every receipt is green: "
         f"{_yn(h['every_receipt_is_green'])}. Unfinished steps listed in concluded jobs: "
         f"{len(h['steps_listed_unfinished_in_a_job_that_concluded'])}."), "",
        (f"The full artifact's JUnit summary is {full.get('cases')} cases, {full.get('passed')} passed, "
         f"{full.get('failed')} failed, {full.get('errors')} errors, {full.get('skipped')} skipped; "
         f"the extended artifact's is {ext.get('cases')} cases, {ext.get('passed')} passed and "
         f"{ext.get('skipped')} skipped. Boundary: {h['boundary']}"), "",
        "## 2. Fresh-clone receipt identity and local-row continuity", "",
        (f"`{fc['validation_receipt']}` is of `{fc['receipt_commit']}`, not the audited head. "
         f"Diffs outside `results/ci/` up to the audited head: {len(fc['diff_receipt_commit_to_audited_head_excluding_results_ci'])}; "
         f"paths changed under `results/ci/`: {len(fc['results_ci_paths_changed_after_the_receipt'])}. "
         f"Same content-tree hash: {_yn(fc['audited_head_has_same_content_tree_hash'])}. "
         f"The boundary is: {fc['identity_boundary']}"), "",
        (f"Tracked final-head bundles of the audited head at the audited head: {rows['tracked_bundle_count']}; "
         f"transport refs of it in the committed later reading: {rows['transport_ref_count']}. "
         f"{rows['reading']}"), "",
        "## 3. Closure fixed point and transport immutability", "",
        (f"`{c['ledger']}` has {c['rows']} rows over {c['walks']} walks. Failed-step rows with typed "
         f"completion evidence: {sum(bool(r['completion_evidence']) for r in c['step_failed_rows'])} of "
         f"{len(c['step_failed_rows'])}; stopped-call kinds: "
         + ", ".join(f"`{k}`={v}" for k, v in c["call_stopped_kinds"].items())
         + f". The outcome distinguishes completed red evidence from stopped calls: {_yn(c['outcome_distinguishes_completed_red_from_stopped'])}. "
         f"The fixed-point program mentions final-head exports or transport: {_yn(c['fixedpoint_program_mentions_final_head_exports_or_transport'])}; "
         f"the scope file states transport is outside it: {_yn(c['scope_file_states_transport_is_outside_the_fixed_point'])}."), "",
        (f"Pinned transport rows at the audited head: {tr['pinned_ref_rows']}. Movement or disappearance "
         f"between those pins and the transport reading committed here detected: "
         f"{_yn(not tr['no_movement_detected'])}. Limit: {tr['one_sided_limit']}"), "",
        "## 4. Hosted-run accounting", "",
        (f"The committed branch observation at the receipt commit includes the final run id: "
         f"{_yn(runs['final_run_is_in_this_committed_observation'])}. It lists "
         f"{len(runs['cancelled_runs'])} cancelled branch runs and {len(runs['red_runs'])} red branch runs "
         f"in its page. The detailed observation committed here is the correction for the final-run gap."), "",
        "## 5. Lane-check coverage and container evidence", "",
        (f"Lane-check targets at the audited head: {lane['targets']}; placements "
         + ", ".join(f"`{k}`={v}" for k, v in lane["placements"].items())
         + f". Worker-only checks/owner gates: {len(lane['worker_only_checks'])}; rows naming an equivalent "
         + f"suite test: {_codes(lane['worker_only_checks_with_a_suite_test_named_in_the_row'])}. "
         + "The raw worker-only count is therefore a tier-coverage count, not a count of checks never run."), "",
        (f"`{cont['receipt']}` is outcome `{cont['outcome']}` at `{cont['commit'][:12]}`, not the audited "
         f"head. Scope `{cont['pool_scope']}`; claim full-pool `{cont['claim'].get('full_pool_reproduction')}`, "
         f"hosted `{cont['claim'].get('hosted_run')}`, extends to later commits "
         f"`{cont['claim'].get('extends_to_later_commits')}`. Programs or generator inputs changed up to "
         f"the audited head: {_codes(cont['programs_or_generator_inputs_changed_up_to_the_audited_head'])}. "
         f"{cont['reading']}"), "",
        "## 6. Wording and owner packages", "",
        (f"`{w['source']}` has decision `{w['decision']}` without the date-format class. At the audited head, "
         f"files holding `not cheaper` or `not dearer`: {_codes(w['files_holding_a_directional_phrase_at_the_audited_head'])}. "
         f"In this tree the metadata/submission surfaces hold such a phrase: "
         f"{_yn(w['metadata_or_submission_field_holds_the_phrase_in_this_tree'])}. {w['correction_in_this_tree']}"), "",
        (f"Owner packages: prereg certificate `{owner['prereg_verdict']}`, HF uploaded `{owner['hf_uploaded']}`, "
         f"revenue decided `{owner['revenue_decided']}` and applied `{owner['revenue_applied_to_this_tree']}`, "
         f"false-positive preflight `{owner['fp_preflight_verdict']}`, seed-521 no-adoption "
         f"`{owner['seed521_no_adoption_decision']}`. {owner['reading']}"), "",
        "## 7. Accepted-checkpoint loopholes", "",
        "| loophole | state | closed here |", "|---|---|---|",
    ]
    for x in rec["accepted_checkpoint_loopholes"]:
        lines.append(f"| `{x['id']}` | {x['state']} | {_yn(x['closed'])} |")
    return "\n".join(lines) + "\n"


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def check(root: Path = ROOT) -> tuple[list[str], list[str]]:
    bad: list[str] = []
    rp, dp = root / RECORD, root / DOC
    if not rp.is_file() or not dp.is_file():
        return [f"{RECORD} or {DOC} is absent"], []
    rec = json.loads(rp.read_text())
    now = build(root)
    if rec != now:
        keys = sorted(k for k in now if rec.get(k) != now[k])
        bad.append(f"{RECORD} is not what the script builds now (sections: {', '.join(keys)})")
    if dp.read_text() != render(rec):
        bad.append(f"{DOC} is not the rendering of {RECORD}")
    obs = load_json(obs_path(AUDITED_HEAD), root)
    if obs.get("commit") != AUDITED_HEAD or obs.get("run_id") != RUN_ID or obs.get("schema") != OBS_SCHEMA:
        bad.append(f"{obs_path(AUDITED_HEAD)} is not an observation of run {RUN_ID} of the audited head")
    h = now["hosted_run_of_the_final_head"]
    if h["run_as_listed"] != {"status": "completed", "conclusion": "success", "run_attempt": 1}:
        bad.append("the final hosted run is not listed completed/success on attempt 1")
    if h["steps_listed_unfinished_in_a_job_that_concluded"]:
        bad.append("the final hosted run has a step the API does not list as finished")
    if h["artifact_tiers"] != ["extended", "full"]:
        bad.append("the final hosted run does not have exactly the extended and full artifact tiers")
    if not h["every_unexpired_artifact_digest_matches_the_downloaded_zip"]:
        bad.append("an artifact digest is not the SHA-256 of the zip downloaded")
    if not h["every_receipt_is_of_the_audited_head"] or not h["every_receipt_is_green"]:
        bad.append("an artifact receipt is not green evidence of the audited head")
    if not h["full_junit_is_all_passed_without_skips"]:
        bad.append("the full artifact's JUnit summary is not all-passed with no skips")
    if now["hosted_run_accounting_at_the_receipt_commit"]["final_run_is_in_this_committed_observation"]:
        bad.append("the receipt-commit branch observation changed; rebuild the audit and say why")
    fc = now["fresh_clone_receipt_identity"]
    if fc["receipt_is_of_the_audited_head"] or not fc["audited_head_has_same_content_tree_hash"]:
        bad.append("the fresh-clone receipt identity boundary no longer reads as recorded")
    c = now["fixed_point_closure"]
    if not c["every_step_failed_row_has_typed_completion_evidence"]:
        bad.append("a wave-16 step_failed row lacks typed completion evidence")
    if not c["scope_file_states_transport_is_outside_the_fixed_point"]:
        bad.append("the transport scope file no longer states the fixed-point boundary")
    tr = now["final_head_transport_immutability"]
    if not tr["no_movement_detected"]:
        bad.append("a pinned transport ref moved or disappeared before the committed later reading")
    w = now["wording_gaps"]
    if not w["metadata_or_submission_field_holds_the_phrase_at_the_audited_head"]:
        bad.append("the audited-head metadata wording finding no longer reads as recorded")
    if w["metadata_or_submission_field_holds_the_phrase_in_this_tree"]:
        bad.append("release metadata or the copy-ready abstract again carries directional wording "
                   "of the unresolved H5 contrast")
    owner = now["owner_packages"]
    if owner["owner_decision_input_present"] or owner["revenue_decided"] or owner["fp_owner_decision_present"]:
        bad.append("an owner decision appeared; this audit must be rebuilt rather than silently current")
    return bad, []


def observe(root: Path = ROOT) -> int:
    dest = root / obs_path(AUDITED_HEAD)
    if dest.exists():
        print(f"w16 adversarial audit: {obs_path(AUDITED_HEAD)} exists; an observation is made once",
              file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("w16 adversarial audit: GITHUB_TOKEN is not set; nothing read, nothing written", file=sys.stderr)
        return 2

    def get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                                   "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=120) as f:
            return f.read()

    def api(path: str):
        return json.loads(get("https://api.github.com" + path))

    class _Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):      # the token is not sent to the storage host
            return None

    def download(aid: int) -> bytes:
        url = f"https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{aid}/zip"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.build_opener(_Stay).open(req, timeout=120) as f:
                return f.read()
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307) or not e.headers.get("Location"):
                raise
            with urllib.request.urlopen(e.headers["Location"], timeout=300) as f:
                return f.read()

    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    obs = collect(api, download, now, transport_advertisement(root))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(obs, indent=1, ensure_ascii=False) + "\n")
    print(f"w16 adversarial audit: wrote {obs_path(AUDITED_HEAD)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("observe")
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "observe":
        return observe()
    if a.cmd == "build":
        rec = build()
        if a.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / RECORD).write_text(dumps(rec))
            (ROOT / DOC).write_text(render(rec))
            print(f"w16 adversarial audit: wrote {RECORD} and {DOC}")
        else:
            print(dumps(rec), end="")
        return 0
    bad, _ = check()
    for x in bad:
        print(f"w16 adversarial audit: FAIL ({x})", file=sys.stderr)
    if bad:
        return 1
    print("w16 adversarial audit: ok (record current, rendering current, hosted evidence consistent, wording correction held)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
