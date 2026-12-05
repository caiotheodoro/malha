"""The wave-14 integrated head read against its verifier's report (D221, post hoc).

    GITHUB_TOKEN=... uv run python scripts/w14_adversarial_audit.py observe   # network, once
    uv run python scripts/w14_adversarial_audit.py build --write              # the record and rendering
    uv run python scripts/w14_adversarial_audit.py check                      # write nothing

The verifier's verdict on AUDITED_HEAD is `ready`, with no blocking finding. This audit asks
what that verdict does not by itself show:

1. whether the fixed point is evidence-complete: the fixed-point ledger and its outcome are
   read beside the final-head export bundles, which the fixed point does not store in the tree;
2. whether red intermediate evidence is surfaced: the hosted observation of the closing branch
   is compared with the ledger and outcome, run id by run id;
3. what the container receipt is evidence of (a local sample at an earlier commit), not what a
   reader could mistake it for;
4. whether three generated decision-support artifacts are current by cheap input/census reads,
   without rerunning their heavy builders here;
5. whether the H5 wording gates refuse directional wording of a `not_resolved` contrast outside
   README.md and llms.txt;
6. which accepted-checkpoint loopholes this lane corrects, surfaces, or leaves open.

Two final-head export bundles are committed beside this audit, byte for byte as the blobs the
remote refs named when the lane ran. That is the small evidence-continuity correction: the rows
are no longer held only under mutable remote refs or in one clone's git directory. A bundle is
still a statement that a run took place; verification recomputes consistency, not the run.

Nothing here edits frozen text or a sealed result input, decides an owner question, runs an
agent, rebuilds a heavy artifact, tags, uploads, submits or pushes. Counts in the rendering are
computed from the committed files named in the record.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D221"            # the lane's number; the integration may renumber
LANE = "adversarial-w14-closure-receipts-audit"
AUDITED_HEAD = "fb33f4917dcae57e57dde80903ae62dcb063365a"
BRANCH = "hillclimb/w14-integrated-malha"
REPOSITORY = "caiotheodoro/malha"
RUN_ID = 47319382552         # the hosted run of AUDITED_HEAD named by the verifier
OUT_DIR = "results/audit/w14_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
HOSTED_DIR = f"{OUT_DIR}/hosted"
EXPORT_DIR = f"{OUT_DIR}/final_head_exports"
SCHEMA = "malha-w14-adversarial-audit/1"
OBS_SCHEMA = "malha-hosted-run-attempts/1"
CI = "results/ci"
WAVE = "w14"
LEDGER = f"{CI}/walks/{WAVE}.jsonl"
OUTCOME = f"{CI}/W14_CLOSING_OUTCOME.md"
CLOSING = f"{CI}/W14_CLOSING.md"
OBSERVATION = f"{CI}/github_observation.json"
H5_SPLIT = "results/v22/h5_decomposition.json"
CONTAINER_RECEIPT = "results/repro/pool_env/container_receipt.json"
LINEAGE = "results/revenue_field_lineage/lineage.json"
REHEARSAL = "results/revenue_field_rehearsal/rehearsal.json"
SEED_REPORT = "results/v3x_seed521/owner_readiness/REPORT.json"
SEED_PROTOCOL = "results/v3x_seed521/owner_readiness/PROTOCOL.json"

# ref -> object id observed at the start of the lane. The object id is a git blob id, so the
# committed copy is self-certifying; the ref itself is mutable and is not evidence of later state.
EXPORT_REFS = {
    "bed9eee6739e15a77d45b280147f4d1a6108af48": {
        "ref": "refs/malha/final-head-local/bed9eee6739e15a77d45b280147f4d1a6108af48/19e1bb8347a9bebb",
        "object": "ccd41b8d57f872bd5af83d9b57a46d9b4ba8bcd5",
        "expected_verdict": "red",
    },
    AUDITED_HEAD: {
        "ref": "refs/malha/final-head-local/fb33f4917dcae57e57dde80903ae62dcb063365a/711052ca793f8435",
        "object": "f12150da6baf47108f8e3a52d47defce2298acdc",
        "expected_verdict": "green",
    },
}
WORDING_SURFACES = ("README.md", "llms.txt", "paper/blog.md", "paper/malha.tex",
                    "CITATION.cff", ".zenodo.json")
DIRECTIONAL_UNRESOLVED = ("not cheaper", "not dearer")
STRONG_CHECKS = {
    "revenue-field-lineage-check": {
        "artifact": LINEAGE,
        "kind": "generated census/input closure",
    },
    "revenue-field-rehearsal-check": {
        "artifact": REHEARSAL,
        "kind": "scratch-clone rehearsal",
    },
    "seed521-owner-readiness-build-check": {
        "artifact": SEED_REPORT,
        "kind": "scratch-clone owner-option walk",
    },
}
RUN_KEYS = ("id", "event", "status", "conclusion", "head_branch", "head_sha", "run_attempt",
            "path", "created_at", "updated_at", "run_started_at")
JOB_KEYS = ("id", "name", "status", "conclusion", "run_attempt", "started_at", "completed_at")
STEP_KEYS = ("number", "name", "status", "conclusion")
ART_KEYS = ("id", "name", "expired", "created_at", "digest")
FINISHED = ("success", "skipped")
RED_CONCLUSIONS = ("failure", "timed_out", "startup_failure")


def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def load_script(rel: str, root: Path = ROOT):
    key = "_w14_audit_" + re.sub(r"\W", "_", rel)
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, root / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def load_json(rel: str, root: Path = ROOT) -> dict:
    return json.loads((root / rel).read_text())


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


def blob_id_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> str | None:
    p = subprocess.run(["git", "rev-parse", f"{commit}:{rel}"], cwd=root, capture_output=True,
                       text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else None


# --- hosted observation -------------------------------------------------------------------------

def obs_path(commit: str) -> str:
    return f"{HOSTED_DIR}/{commit}.json"


def _jobs(listing: dict) -> list[dict]:
    return [{**{k: j.get(k) for k in JOB_KEYS},
             "steps": [{k: s.get(k) for k in STEP_KEYS} for s in j.get("steps", [])]}
            for j in listing.get("jobs", [])]


def collect(api, download, now: str, commit: str = AUDITED_HEAD, run_id: int = RUN_ID) -> dict:
    """One workflow run as the REST API returns it: every attempt, job and artifact receipt."""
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
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                row["members"] = sorted(z.namelist())
                name = next((m for m in row["members"] if m.endswith("validation_receipt.json")), None)
                row["receipt"] = None
                if name:
                    raw = z.read(name)
                    r = json.loads(raw)
                    steps = r.get("steps", [])
                    row["receipt"] = {
                        "sha256": sha256(raw), "bytes": len(raw), "tier": r.get("tier"),
                        "commit": r.get("commit"), "content_tree_sha256": r.get("content_tree_sha256"),
                        "platform": r.get("platform"), "steps": len(steps),
                        "steps_passed": sum(s.get("status") == "passed" for s in steps),
                        "all_steps_passed": r.get("all_steps_passed"),
                        "failing_tests": len(r.get("failing_tests", [])),
                        "skipped_tests": len(r.get("skipped_tests", []))}
        arts.append(row)
    return {"schema": OBS_SCHEMA,
            "what": "one workflow run as the GitHub REST API returned it: every attempt, the jobs "
                    "of each attempt, the jobs the default listing gives, and every artifact with "
                    "the names in its zip; trimmed to the keys read here. No artifact zip is stored",
            "decision": DECISION, "repository": REPOSITORY, "branch": BRANCH, "commit": commit,
            "run_id": run_id, "observed_at_utc": now,
            "run": {k: run.get(k) for k in RUN_KEYS},
            "attempts": attempts,
            "jobs_default_listing": _jobs(api(f"{base}/jobs?per_page=100")),
            "artifacts": sorted(arts, key=lambda a: a["id"])}


def hosted_section(obs: dict, exports: dict) -> dict:
    unfinished = [{"job": j["name"], "job_conclusion": j["conclusion"], "step": s["number"],
                   "status": s["status"], "conclusion": s["conclusion"]}
                  for j in obs["jobs_default_listing"] for s in j["steps"]
                  if s["conclusion"] not in FINISHED]
    by_name: dict[str, list[dict]] = {}
    for a in obs["artifacts"]:
        if a.get("expired"):
            continue
        r = a.get("receipt")
        by_name.setdefault(a["name"], []).append({
            "id": a["id"], "created_at": a["created_at"],
            "digest_is_the_zip_downloaded": a["digest"] == "sha256:" + a.get("zip_sha256"),
            "holds_a_receipt": r is not None,
            **({"receipt_sha256": r["sha256"], "tier": r["tier"], "receipt_commit": r["commit"],
                "steps": r["steps"], "steps_passed": r["steps_passed"],
                "all_steps_passed": r["all_steps_passed"], "failing_tests": r["failing_tests"],
                "skipped_tests": r["skipped_tests"], "platform": r["platform"]} if r else {})})
    hosted_row = None
    final_export = exports["by_commit"].get(AUDITED_HEAD, {})
    for row in final_export.get("rows", []):
        if row.get("source") == "hosted" and row.get("run_id") == RUN_ID:
            hosted_row = row
    artifact_receipts = {a.get("tier"): a.get("receipt_sha256")
                         for arts in by_name.values() for a in arts if a.get("holds_a_receipt")}
    export_receipts = {t.get("tier"): t.get("sha256")
                       for t in ((hosted_row or {}).get("hosted") or {}).get("tiers", [])}
    return {
        "observation": obs_path(obs["commit"]), "observed_at_utc": obs["observed_at_utc"],
        "commit": obs["commit"], "run_id": obs["run_id"],
        "run_as_listed": {k: obs["run"][k] for k in ("status", "conclusion", "run_attempt")},
        "attempt_count_stored": len(obs["attempts"]),
        "jobs": [{"name": j["name"], "conclusion": j["conclusion"], "steps": len(j["steps"])}
                 for j in obs["jobs_default_listing"]],
        "steps_listed_unfinished_in_a_job_that_concluded": unfinished,
        "artifacts_by_name": dict(sorted(by_name.items())),
        "names_held_by_more_than_one_artifact": sorted(n for n, v in by_name.items() if len(v) > 1),
        "artifact_receipt_sha256_by_tier": artifact_receipts,
        "final_export_hosted_receipt_sha256_by_tier": export_receipts,
        "artifact_receipts_match_the_final_export_row": artifact_receipts == export_receipts,
        "run_id_is_the_final_export_hosted_row": bool(hosted_row),
    }


# --- final-head export bundles ------------------------------------------------------------------

def export_rows(root: Path = ROOT) -> list[dict]:
    fx = load_script(f"{CI}/final_head_export.py", root)
    rows = []
    for commit, meta in sorted(EXPORT_REFS.items()):
        rel = f"{EXPORT_DIR}/{meta['object']}.json"
        p = root / rel
        if not p.is_file():
            rows.append({"commit": commit, "ref": meta["ref"], "object": meta["object"],
                         "file": rel, "present": False})
            continue
        data = p.read_bytes()
        res = fx.verify(data, root)
        bundle = json.loads(data)
        parsed = fx.parse_rows(bundle["rows_file"]["text"])
        rows.append({
            "commit": commit, "ref": meta["ref"], "object": meta["object"], "file": rel,
            "present": True, "bytes": len(data), "sha256": sha256(data),
            "sha256_prefix_in_ref": meta["ref"].rsplit("/", 1)[-1],
            "sha256_prefix_matches_file": sha256(data).startswith(meta["ref"].rsplit("/", 1)[-1]),
            "git_blob_id": git_blob_id(data), "git_blob_id_matches_ref_object": git_blob_id(data) == meta["object"],
            "schema": bundle.get("schema"), "content_tree_sha256": bundle.get("content_tree_sha256"),
            "verify_state": res["state"], "verify_verdict": res["verdict"],
            "expected_verdict": meta["expected_verdict"],
            "verify_problems": len(res["problems"]), "verify_notes": len(res["notes"]),
            "rows": parsed,
            "row_summaries": [{"source": r.get("source"), "verdict": r.get("verdict"),
                               "exit_code": r.get("exit_code"), "run_id": r.get("run_id"),
                               "collected": (r.get("tests") or {}).get("collected"),
                               "failed": len((r.get("tests") or {}).get("failed") or [])}
                              for r in parsed],
            "junit_cases": len((bundle.get("junit") or {}).get("cases") or []),
            "what_verify_does_not_show": "that the run took place; consistency with git is recomputed",
        })
    return rows


def exports_index(rows: list[dict]) -> dict:
    return {"by_commit": {r["commit"]: r for r in rows if r.get("present")}, "rows": rows}


# --- closure, red accounting --------------------------------------------------------------------

def ledger_rows(root: Path = ROOT) -> list[dict]:
    return [json.loads(x) for x in text_at(LEDGER, root=root).splitlines() if x.strip()]


def closure_section(root: Path = ROOT, export_rows_now: list[dict] | None = None) -> dict:
    rows = ledger_rows(root)
    events = Counter(r["event"] for r in rows)
    outcome = text_at(OUTCOME, root=root)
    closing = text_at(CLOSING, root=root)
    fx_text = text_at(f"{CI}/closure_fixedpoint.py", root=root)
    final_refs_mentioned = ("final-head-local" in fx_text or "final_head_export" in fx_text)
    if export_rows_now is None:
        export_rows_now = export_rows(root)
    red_export = next((r for r in export_rows_now if r.get("verify_verdict") == "red"), None)
    return {
        "ledger": LEDGER, "outcome": OUTCOME, "rows": len(rows), "walks": max(r["walk"] for r in rows),
        "events": dict(sorted(events.items())),
        "last_event": rows[-1]["event"], "last_content_tree_sha256": rows[-1].get("content_tree_sha256"),
        "step_failed_rows": [{"walk": r["walk"], "step": r["step"], "exit_code": r["exit_code"],
                              "head": r["head"], "hosted_runs": r.get("hosted_runs", [])}
                             for r in rows if r["event"] == "step_failed"],
        "hosted_run_ids_in_step_failed_rows": sorted({h.get("id") for r in rows if r["event"] == "step_failed"
                                                      for h in r.get("hosted_runs", [])} - {None}),
        "fixedpoint_program_mentions_final_head_exports": final_refs_mentioned,
        "fixedpoint_is_not_evidence_continuity": (
            "the fixed-point check reads the ledger, slot, pushed branch and outcome; final-head "
            "export refs are outside that closure relation"),
        "red_final_head_export_in_tracked_audit_evidence": bool(red_export),
        "red_final_head_export_file": red_export.get("file") if red_export else None,
        "outcome_mentions_hosted_run_id": any(str(h.get("id")) in outcome
                                              for r in rows if r["event"] == "step_failed"
                                              for h in r.get("hosted_runs", [])),
        "closing_record_summarizes_only_the_green_run_at_the_receipt_commit":
            "## Hosted run" in closing and "green_at_head" in closing,
    }


def red_accounting_section(root: Path = ROOT) -> dict:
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
            "created_at": r["created_at"],
            "in_the_ledger_text": rid in ledger_text,
            "in_the_outcome_text": rid in outcome,
            "in_a_step_failed_hosted_runs_field": any(
                h.get("id") == r["id"] for row in rows if row["event"] == "step_failed"
                for h in row.get("hosted_runs", [])),
        })
    red = [r for r in table if r["conclusion"] in RED_CONCLUSIONS]
    cancelled = [r for r in table if r["conclusion"] == "cancelled"]
    return {
        "observation": OBSERVATION, "observed_at_utc": obs.get("observed_at_utc"),
        "runs_listed_in_observation": obs.get("runs_listed"),
        "runs_of_the_integrated_branch_listed": len(table),
        "runs": table,
        "red_runs": red,
        "cancelled_runs": cancelled,
        "red_run_ids_absent_from_the_ledger_and_outcome": [
            r["id"] for r in red if not r["in_the_ledger_text"] and not r["in_the_outcome_text"]],
        "what_the_observation_is": ("the newest 100 runs of the repository at one read; complete for "
                                    "the branch in that page, not a promise about runs outside the page"),
    }


# --- container evidence -------------------------------------------------------------------------

def container_section(root: Path = ROOT) -> dict:
    r = json_at(CONTAINER_RECEIPT, root=root)
    inner = r.get("inner_receipt") or {}
    report = ((inner.get("pool_check") or {}).get("report") or {})
    commit = r.get("git_commit")
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", commit, AUDITED_HEAD], cwd=root,
                              capture_output=True, check=False).returncode == 0
    changed = git("diff", "--name-only", commit, AUDITED_HEAD, root=root).splitlines() if ancestor else []
    interesting = [f for f in changed if f in ("scripts/repro_pool_env.py", "scripts/repro_pool_container.py",
                                               "tools/repro-pool.Dockerfile", "tools/tesseract5-linux-64.lock")
                   or f.startswith("src/malha/")]
    slices = report.get("slices", {})
    return {
        "receipt": CONTAINER_RECEIPT, "outcome": r.get("outcome"),
        "commit": commit, "is_the_audited_head": commit == AUDITED_HEAD,
        "in_the_history_of_the_audited_head": ancestor,
        "runner_kind": (r.get("runner") or {}).get("kind"), "network": (r.get("run") or {}).get("network"),
        "worlds_regenerated": report.get("worlds_regenerated"), "worlds_matching": report.get("worlds_matching"),
        "covers_all_selected_slices_in_full": report.get("covers_all_selected_slices_in_full"),
        "slices": {k: {"worlds_in_committed_manifest": v.get("worlds_in_committed_manifest"),
                       "worlds_regenerated": v.get("worlds_regenerated"),
                       "covers_whole_slice": v.get("covers_whole_slice")}
                   for k, v in sorted(slices.items())},
        "tesseract_version": report.get("tesseract_version"),
        "programs_or_generator_inputs_changed_up_to_the_audited_head": interesting,
        "reading_is_exactly": r.get("reading"),
        "not_evidence_of": ["the final head", "the whole pool", "a hosted runner", "a reproduction after "
                            "the files listed here changed"],
    }


# --- generated-artifact staleness, by cheap reads ------------------------------------------------

def current_row_files(root: Path = ROOT) -> list[str]:
    """The census candidates at the audited head, so a later lane does not stale this audit."""
    skip = ("results/v22/pool/", "results/generated/", "results/ci/", "results/revenue_field_lineage/")
    listing = git("ls-tree", "-r", "--name-only", AUDITED_HEAD, "--", "results", root=root)
    return [f for f in listing.splitlines()
            if f.endswith((".jsonl", ".json")) and not f.startswith(skip)]


def staleness_section(root: Path = ROOT) -> dict:
    lin = json_at(LINEAGE, root=root)
    reh = json_at(REHEARSAL, root=root)
    prot = json_at(SEED_PROTOCOL, root=root)
    row_files = current_row_files(root)
    input_diffs = {}
    for artifact in (LINEAGE, REHEARSAL):
        x = json_at(artifact, root=root)
        input_diffs[artifact] = [
            {"file": rel, "pinned": want, "now": blob_id_at(rel, root=root)}
            for rel, want in x.get("inputs_git_blob", {}).items() if blob_id_at(rel, root=root) != want]
    seed_diffs = []
    for rel, want in prot.get("sha256", {}).items():
        data = blob_bytes(AUDITED_HEAD, rel, root)
        now = sha256(data) if data is not None else None
        if now != want:
            seed_diffs.append({"file": rel, "pinned": want, "now": now})
    pattern = json_at("results/provenance/frozen_bases.json", root=root).get("integrated_ref_pattern")
    integratedish = bool(pattern and re.fullmatch(re.escape(pattern).replace(re.escape("{wave}"), r"\d+"), BRANCH))
    return {
        "method": ("cheap reads only: declared input pins, the census file count, and the branch-name "
                   "mechanism disclosed in D211. The three strong builders were not rerun in this lane"),
        "checks": {
            "revenue-field-lineage-check": {
                "artifact": LINEAGE,
                "declared_input_blob_mismatches": input_diffs[LINEAGE],
                "census_files_read_recorded": (lin.get("census") or {}).get("files_read"),
                "candidate_files_now": len(row_files),
                "candidate_file_count_moved": (lin.get("census") or {}).get("files_read") != len(row_files),
            },
            "revenue-field-rehearsal-check": {
                "artifact": REHEARSAL,
                "declared_input_blob_mismatches": input_diffs[REHEARSAL],
                "carries_lineage_census_totals": bool((reh.get("carried") or {}).get("census")),
                "staleness_inherited_when_lineage_census_moves":
                    (lin.get("census") or {}).get("files_read") != len(row_files),
            },
            "seed521-owner-readiness-build-check": {
                "artifact": SEED_REPORT,
                "protocol_hashed_file_mismatches_now": seed_diffs,
                "audited_branch": BRANCH,
                "frozen_base_integrated_ref_pattern": pattern,
                "audited_branch_matches_the_integrated_ref_pattern": integratedish,
                "branch dependent_rebuild_hazard": (
                    "the scratch clone inherits refs; a branch named like a later integrated head is "
                    "read by frozen_base as one the frozen-bases record does not list"),
            },
        },
        "not_shown_here": "the exact exit of any strong rebuild check on this lane's machine",
    }


# --- wording gates -------------------------------------------------------------------------------

def wording_section(root: Path = ROOT) -> dict:
    split = json_at(H5_SPLIT, root=root)
    c = split["contrasts"]["without_surface_form_class"]
    files = {}
    for rel in WORDING_SURFACES:
        text = flat(text_at(rel, root=root))
        files[rel] = {p: len(re.findall(rf"\b{re.escape(p)}\b", text)) for p in DIRECTIONAL_UNRESOLVED}
    return {
        "source": H5_SPLIT,
        "decision": c["decision"], "interval_includes_zero": c["ci95"][0] <= 0 <= c["ci95"][1],
        "point_is_below_zero_against_the_agent": c["point"] < 0,
        "phrases_counted": list(DIRECTIONAL_UNRESOLVED),
        "counts_by_file": files,
        "files_holding_a_directional_phrase": sorted(f for f, n in files.items() if sum(n.values())),
        "gate_boundary_at_the_audited_head": {
            "hard_gated_files": ["README.md", "llms.txt"],
            "counted_but_not_refused_files": ["paper/malha.tex", "paper/blog.md"],
            "outside_the_count": ["CITATION.cff", ".zenodo.json"],
        },
        "loophole": ("when the field is not_resolved, the first-read gate refuses the phrases only in "
                     "README.md and llms.txt; paper/blog/metadata occurrences are counted in a record "
                     "or left outside it, and counting is not a refusal"),
    }


# --- record, rendering, check ---------------------------------------------------------------------

def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w14 audit: {AUDITED_HEAD[:12]} is not in this clone")
    p = root / obs_path(AUDITED_HEAD)
    if not p.is_file():
        raise SystemExit(f"w14 audit: {obs_path(AUDITED_HEAD)} is absent; `observe` stores it")
    obs_raw = p.read_bytes()
    obs = json.loads(obs_raw)
    ex_rows = export_rows(root)
    ex = exports_index(ex_rows)
    closure = closure_section(root, ex_rows)
    rec = {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "audited_head": AUDITED_HEAD, "audited_branch": BRANCH,
        "hosted_run_of_the_final_head": {**hosted_section(obs, ex),
                                         "observation_sha256": sha256(obs_raw)},
        "final_head_exports": {"refs_observed": EXPORT_REFS, "rows": ex_rows},
        "fixed_point_closure": closure,
        "red_intermediate_accounting": red_accounting_section(root),
        "container_evidence": container_section(root),
        "stale_generated_artifacts": staleness_section(root),
        "wording_gates": wording_section(root),
    }
    rec["accepted_checkpoint_loopholes"] = loopholes(rec)
    return rec


def loopholes(rec: dict) -> list[dict]:
    red_missing = rec["red_intermediate_accounting"]["red_run_ids_absent_from_the_ledger_and_outcome"]
    wording_files = rec["wording_gates"]["files_holding_a_directional_phrase"]
    ex_ok = all(r.get("git_blob_id_matches_ref_object") and r.get("verify_state") == "consistent"
                for r in rec["final_head_exports"]["rows"])
    census_moved = rec["stale_generated_artifacts"]["checks"]["revenue-field-lineage-check"]["candidate_file_count_moved"]
    return [
        {"id": "final_head_rows_only_in_refs", "severity": "evidence_continuity",
         "state": "corrected_here_for_the_two_exported_rows",
         "correction": "both bundles are committed byte for byte under " + EXPORT_DIR,
         "closed": ex_ok},
        {"id": "red_intermediate_runs_not_surfaced", "severity": "accounting_visibility",
         "state": "surfaced_here_not_written_into_the_frozen_ledger",
         "red_run_ids_absent_from_the_ledger_and_outcome": red_missing,
         "correction": "this audit tabulates every run of the branch in the committed observation",
         "closed": True},
        {"id": "container_is_sample_local_earlier_commit", "severity": "overreading_risk",
         "state": "surfaced_here; the receipt itself already carries the caveat", "closed": True},
        {"id": "strong_generated_artifacts_stale", "severity": "reproducibility_debt",
         "state": "left_open; no heavy builder rerun in this lane",
         "cheap_evidence": {"lineage_census_file_count_moved": census_moved}, "closed": False},
        {"id": "wording_gate_counts_without_refusing", "severity": "public_wording",
         "state": "surfaced_here; the directional phrases are not corrected by this audit alone",
         "files_holding_a_directional_phrase": wording_files, "closed": not wording_files},
        {"id": "fixed_point_not_export_ref_closure", "severity": "closure_scope",
         "state": "surfaced_here; export consistency is checked by this audit, not added to the fixed point",
         "closed": True},
    ]


def _yn(v) -> str:
    return "yes" if v else "no"


def _codes(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def render(rec: dict) -> str:
    h = rec["hosted_run_of_the_final_head"]
    c = rec["fixed_point_closure"]
    red = rec["red_intermediate_accounting"]
    cont = rec["container_evidence"]
    st = rec["stale_generated_artifacts"]["checks"]
    w = rec["wording_gates"]
    L = [f"# The wave-14 integrated head: adversarial audit ({rec['decision']}, post hoc)", "",
         (f"Generated by `scripts/w14_adversarial_audit.py` from git and committed artifacts. Audited head: "
          f"`{rec['audited_head']}`. Nothing here is a registered reading."), "",
         "## 1. Fixed-point closure and evidence continuity", "",
         (f"`{c['ledger']}` has {c['rows']} rows over {c['walks']} walks; events: "
          + ", ".join(f"`{k}`={v}" for k, v in c["events"].items())
          + f". Last event `{c['last_event']}`. The fixed-point program mentions final-head exports: "
          f"{_yn(c['fixedpoint_program_mentions_final_head_exports'])}; {c['fixedpoint_is_not_evidence_continuity']}."), "",
         "| exported bundle | verdict | rows | JUnit cases | git object id is the ref object | verify |",
         "|---|---|---|---|---|---|"]
    for r in rec["final_head_exports"]["rows"]:
        L.append(f"| `{r['commit'][:12]}` | {r.get('verify_verdict')} | {len(r.get('rows', []))} | "
                 f"{r.get('junit_cases')} | {_yn(r.get('git_blob_id_matches_ref_object'))} | "
                 f"{r.get('verify_state')} ({r.get('verify_problems')} problems) |")
    L += ["", "The committed copies are evidence continuity, not proof that the runs took place.", "",
          "## 2. Red intermediate accounting", "",
          (f"`{red['observation']}` lists {red['runs_of_the_integrated_branch_listed']} runs of "
           f"`{rec['audited_branch']}` in its page. Red run ids absent from both the ledger and the outcome: "
           f"{_codes(red['red_run_ids_absent_from_the_ledger_and_outcome'])}."), "",
          "| run | head | conclusion | in ledger | in outcome | in a `hosted_runs` field |",
          "|---|---|---|---|---|---|"]
    for r in red["runs"]:
        L.append(f"| {r['id']} | `{r['head_sha'][:12]}` | {r['conclusion']} | {_yn(r['in_the_ledger_text'])} | "
                 f"{_yn(r['in_the_outcome_text'])} | {_yn(r['in_a_step_failed_hosted_runs_field'])} |")
    L += ["", f"The observation is {red['what_the_observation_is']}.", "",
          "## 3. The hosted run of the final head", "",
          (f"Run {h['run_id']} as listed: {h['run_as_listed']['status']}, {h['run_as_listed']['conclusion']}, "
           f"attempt {h['run_as_listed']['run_attempt']}; attempts stored: {h['attempt_count_stored']}. "
           f"Artifact receipts match the hosted row of the final export: "
           f"{_yn(h['artifact_receipts_match_the_final_export_row'])}. Steps listed unfinished: "
           f"{len(h['steps_listed_unfinished_in_a_job_that_concluded'])}. Duplicate artifact names: "
           f"{_codes(h['names_held_by_more_than_one_artifact'])}."), "",
          "## 4. Container evidence", "",
          (f"`{cont['receipt']}` is outcome `{cont['outcome']}` at `{cont['commit'][:12]}`, not the audited "
           f"head. It regenerated {cont['worlds_matching']} of {cont['worlds_regenerated']} selected worlds; "
           f"covers every selected slice in full: {_yn(cont['covers_all_selected_slices_in_full'])}. "
           f"Runner `{cont['runner_kind']}`, network `{cont['network']}`, Tesseract "
           f"`{cont['tesseract_version']}`. Programs or generator inputs changed up to the audited head: "
           f"{_codes(cont['programs_or_generator_inputs_changed_up_to_the_audited_head'])}."), "",
          "## 5. Generated-artifact staleness", "",
          "| check | cheap evidence here |",
          "|---|---|",
          (f"| `revenue-field-lineage-check` | census files read recorded "
           f"{st['revenue-field-lineage-check']['census_files_read_recorded']}, candidate files now "
           f"{st['revenue-field-lineage-check']['candidate_files_now']} |"),
          (f"| `revenue-field-rehearsal-check` | inherits the lineage census: "
           f"{_yn(st['revenue-field-rehearsal-check']['staleness_inherited_when_lineage_census_moves'])} |"),
          (f"| `seed521-owner-readiness-build-check` | protocol hashed-file mismatches now "
           f"{len(st['seed521-owner-readiness-build-check']['protocol_hashed_file_mismatches_now'])}; audited "
           f"branch matches the integrated-ref pattern: "
           f"{_yn(st['seed521-owner-readiness-build-check']['audited_branch_matches_the_integrated_ref_pattern'])} |"),
          "", "The heavy builders were not rerun here; this section does not type their exit codes.", "",
          "## 6. Wording gates", "",
          (f"`{w['source']}` has decision `{w['decision']}` for the slice without the date-format class. "
           f"Files holding `not cheaper` or `not dearer`: {_codes(w['files_holding_a_directional_phrase'])}. "
           f"The hard gate covers {_codes(w['gate_boundary_at_the_audited_head']['hard_gated_files'])}; the loophole is: "
           f"{w['loophole']}"), "",
          "## 7. Accepted-checkpoint loopholes", "",
          "| loophole | state | closed here |", "|---|---|---|"]
    for x in rec["accepted_checkpoint_loopholes"]:
        L.append(f"| `{x['id']}` | {x['state']} | {_yn(x['closed'])} |")
    return "\n".join(L) + "\n"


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
    for r in now["final_head_exports"]["rows"]:
        if not r.get("present"):
            bad.append(f"final-head export bundle {r['file']} is absent")
        elif not r["git_blob_id_matches_ref_object"]:
            bad.append(f"{r['file']} is not the blob its remote ref named")
        elif r["verify_state"] != "consistent" or r["verify_verdict"] != r["expected_verdict"]:
            bad.append(f"{r['file']} verifies as {r['verify_state']}/{r['verify_verdict']}, not "
                       f"consistent/{r['expected_verdict']}")
    h = now["hosted_run_of_the_final_head"]
    if not h["run_id_is_the_final_export_hosted_row"]:
        bad.append("the green final-head export has no hosted row of the observed run")
    if not h["artifact_receipts_match_the_final_export_row"]:
        bad.append("the artifact receipt hashes of the observed run are not those of the final export row")
    if h["steps_listed_unfinished_in_a_job_that_concluded"]:
        bad.append("the final hosted run has a step the API does not list as finished")
    # the audit's own correction may not regress: both red failures of the observation are surfaced here
    if len(now["red_intermediate_accounting"]["red_run_ids_absent_from_the_ledger_and_outcome"]) != 2:
        bad.append("the red-run accounting changed; rebuild the audit and say why")
    return bad, []


def observe(root: Path = ROOT) -> int:
    dest = root / obs_path(AUDITED_HEAD)
    if dest.exists():
        print(f"w14 adversarial audit: {obs_path(AUDITED_HEAD)} exists; an observation is made once",
              file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("w14 adversarial audit: GITHUB_TOKEN is not set; nothing read, nothing written", file=sys.stderr)
        return 2

    def get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                                   "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=120) as f:
            return f.read()

    def api(path: str) -> dict:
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
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    obs = collect(api, download, now)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(obs, indent=1, ensure_ascii=False) + "\n")
    print(f"w14 adversarial audit: wrote {obs_path(AUDITED_HEAD)}")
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
            print(f"w14 adversarial audit: wrote {RECORD}, {DOC}")
        else:
            print(render(rec), end="")
        return 0
    bad, notes = check()
    for n in notes:
        print(f"w14 adversarial audit: note: {n}")
    for x in bad:
        print(f"w14 adversarial audit: {x}", file=sys.stderr)
    if bad:
        return 1
    print(f"w14 adversarial audit ({DECISION}): ok: the record is current, both final-head exports are "
          "consistent, the final hosted observation fits the green row, and red intermediate runs are surfaced")
    return 0


if __name__ == "__main__":
    sys.exit(main())
