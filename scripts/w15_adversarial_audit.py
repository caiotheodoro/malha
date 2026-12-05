"""The wave-15 integrated head read hostilely against its verifier's report (D231, post hoc).

    GITHUB_TOKEN=... uv run python scripts/w15_adversarial_audit.py observe   # network, once
    uv run python scripts/w15_adversarial_audit.py build --write              # record + rendering
    uv run python scripts/w15_adversarial_audit.py check                      # write nothing

The verifier found wave 15 ready and no blocking finding. This audit asks what that verdict does
not by itself close:

1. the local fresh-clone full-tier receipt is of the receipt commit, with the final head equal
   only outside ``results/ci/``;
2. the committed branch observation predates the final hosted run, so the final run's own API
   evidence is not in the tree;
3. the exact-head final-head export was carried only by a mutable remote ref and in one clone's
   git directory;
4. the two ``step_failed`` ledger rows do not themselves say whether the runs completed red or
   were stopped once failure was certain;
5. most lane checks remain worker-only, the container evidence is sample/local/earlier-commit,
   release metadata still carries directional wording of an unresolved H5 contrast, and every
   owner package remains undecided.

The small corrections made here are evidence continuity, not reinterpretation: the export blob is
committed byte for byte, and one detailed API observation of the final hosted run is committed
beside it. A bundle or observation still does not prove by itself that a run took place.

Nothing here edits frozen text or a sealed result input, decides an owner question, runs an agent,
rebuilds a heavy artifact, tags, uploads, submits or opens a pull request.
"""
from __future__ import annotations

import argparse
import ast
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
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D231"
LANE = "adversarial-w15-closure-receipts-audit"
AUDITED_HEAD = "00df87dc626cf1664900e883d12614b96ff67a0e"
RECEIPT_COMMIT = "57c2f6fb82a3c56dffca7fe673281702362a4f3f"
BRANCH = "hillclimb/w15-integrated-malha"
REPOSITORY = "caiotheodoro/malha"
RUN_ID = 47538429336
OUT_DIR = "results/audit/w15_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
HOSTED_DIR = f"{OUT_DIR}/hosted"
EXPORT_DIR = f"{OUT_DIR}/final_head_exports"
SCHEMA = "malha-w15-adversarial-audit/1"
OBS_SCHEMA = "malha-w15-final-hosted-observation/1"
CI = "results/ci"
WAVE = "w15"
LEDGER = f"{CI}/walks/{WAVE}.jsonl"
OUTCOME = f"{CI}/W15_CLOSING_OUTCOME.md"
CLOSING = f"{CI}/W15_CLOSING.md"
OBSERVATION = f"{CI}/github_observation.json"
VALIDATION_RECEIPT = f"{CI}/validation_receipt.json"
FRESH_CLONE_RUN = f"{CI}/fresh_clone_run.json"
H5_SPLIT = "results/v22/h5_decomposition.json"
CONTAINER_RECEIPT = "results/repro/pool_env/container_receipt_w15.json"
LANE_TIER_SCRIPT = "scripts/lane_check_tier.py"
PREREG_CERTIFICATE = "results/provenance/prereg_v3_execution_certificate.json"
REVENUE_EXECUTION = "results/revenue_field_execution/execution.json"
FP_MISSING = "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json"

EXPORT_REFS = {
    AUDITED_HEAD: {
        "ref": "refs/malha/final-head-local/00df87dc626cf1664900e883d12614b96ff67a0e/8bf72dd8a7e7a874",
        "object": "2ef337bacf2619ed24882b4bf72c61c42b665edb",
        "expected_verdict": "green",
    },
}
WORDING_SURFACES = (
    "README.md",
    "llms.txt",
    "paper/blog.md",
    "paper/malha.tex",
    "CITATION.cff",
    ".zenodo.json",
    "paper/arxiv/ABSTRACT_FIELD.txt",
)
DIRECTIONAL_UNRESOLVED = ("not cheaper", "not dearer")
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
    key = "_w15_audit_" + re.sub(r"\W", "_", rel)
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, root / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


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


def collect(api, download, now: str, commit: str = AUDITED_HEAD, run_id: int = RUN_ID) -> dict:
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
                "the tag refs and open pull requests visible in the same read. No zip is stored",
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
        "full_artifact_junit": next((a["junit"] for a in artifacts
                                     if a.get("tier") == "full" and a.get("junit")), None),
        "remote_read_in_the_same_observation": obs["remote_read_in_the_same_observation"],
    }


# --- final-head export blob -----------------------------------------------------------------------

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
            "git_blob_id": git_blob_id(data),
            "git_blob_id_matches_ref_object": git_blob_id(data) == meta["object"],
            "schema": bundle.get("schema"), "content_tree_sha256": bundle.get("content_tree_sha256"),
            "verify_state": res["state"], "verify_verdict": res["verdict"],
            "expected_verdict": meta["expected_verdict"],
            "verify_problems": len(res["problems"]), "verify_notes": len(res["notes"]),
            "row_count": len(parsed),
            "row_summaries": [{"source": r.get("source"), "verdict": r.get("verdict"),
                               "exit_code": r.get("exit_code"), "run_id": r.get("run_id"),
                               "collected": (r.get("tests") or {}).get("collected"),
                               "passed": (r.get("tests") or {}).get("passed"),
                               "failed": len((r.get("tests") or {}).get("failed") or []),
                               "skipped": (r.get("tests") or {}).get("skipped")}
                              for r in parsed],
            "sources_in_rows": sorted({r.get("source") for r in parsed}),
            "junit_cases": len((bundle.get("junit") or {}).get("cases") or []),
            "what_verify_does_not_show": "that the run took place; consistency with git is recomputed",
        })
    return rows


# --- fresh-clone receipt identity -----------------------------------------------------------------

def diff_names(a: str, b: str, *pathspec: str, root: Path = ROOT) -> list[str]:
    out = git("diff", "--name-only", a, b, "--", *pathspec, root=root)
    return [x for x in out.splitlines() if x]


def fresh_clone_identity_section(export_row: dict, root: Path = ROOT) -> dict:
    receipt = json_at(VALIDATION_RECEIPT, root=root)
    fresh = json_at(FRESH_CLONE_RUN, root=root)
    outside = diff_names(RECEIPT_COMMIT, AUDITED_HEAD, ".", ":(exclude)results/ci/", root=root)
    ci_diff = diff_names(RECEIPT_COMMIT, AUDITED_HEAD, "results/ci/", root=root)
    tests = (fresh.get("receipt_tests") or {})
    return {
        "fresh_clone_run": FRESH_CLONE_RUN, "validation_receipt": VALIDATION_RECEIPT,
        "receipt_commit": receipt.get("commit"), "fresh_clone_commit": fresh.get("commit"),
        "audited_head": AUDITED_HEAD,
        "receipt_is_of_the_audited_head": receipt.get("commit") == AUDITED_HEAD,
        "content_tree_sha256": receipt.get("content_tree_sha256"),
        "audited_head_has_same_content_tree_hash":
            receipt.get("content_tree_sha256") == export_row.get("content_tree_sha256"),
        "diff_receipt_commit_to_audited_head_excluding_results_ci": outside,
        "results_ci_paths_changed_after_the_receipt": ci_diff,
        "receipt_steps": len(receipt.get("steps", [])),
        "receipt_steps_passed": sum(s.get("status") == "passed" for s in receipt.get("steps", [])),
        "receipt_tests": tests,
        "identity_boundary": ("the receipt run is a run of the receipt commit; the final head is "
                              "content-identical only when results/ci/ is excluded, and tests in "
                              "this repository can read results/ci/"),
        "mitigating_exact_head_evidence": [
            "the exported exact-head local pytest row",
            "the exact-head hosted fresh-clone workflow observed in this audit",
        ],
    }


# --- closure, hosted-run accounting ----------------------------------------------------------------

def ledger_rows(root: Path = ROOT) -> list[dict]:
    return [json.loads(x) for x in text_at(LEDGER, root=root).splitlines() if x.strip()]


def closure_section(root: Path = ROOT) -> dict:
    rows = ledger_rows(root)
    events = Counter(r["event"] for r in rows)
    outcome = text_at(OUTCOME, root=root)
    fx_text = text_at(f"{CI}/closure_fixedpoint.py", root=root)
    failed = []
    for r in rows:
        if r["event"] != "step_failed":
            continue
        row_text = json.dumps(r, sort_keys=True)
        failed.append({
            "walk": r["walk"], "step": r["step"], "exit_code": r["exit_code"],
            "head": r["head"], "content_tree_sha256": r.get("content_tree_sha256"),
            "evidence_entries": len(r.get("evidence", [])),
            "hosted_run_ids": [h.get("id") for h in r.get("hosted_runs", [])],
            "row_says_stopped_early": "stopped" in row_text.lower(),
            "row_says_whether_the_command_completed": "completed" in row_text.lower(),
        })
    failed_lines = [x for x in outcome.splitlines() if x.startswith("- walk ") and "exited 2" in x]
    return {
        "ledger": LEDGER, "outcome": OUTCOME, "rows": len(rows),
        "walks": max(r["walk"] for r in rows), "events": dict(sorted(events.items())),
        "last_event": rows[-1]["event"], "last_content_tree_sha256": rows[-1].get("content_tree_sha256"),
        "step_failed_rows": failed,
        "outcome_failed_step_lines": failed_lines,
        "outcome_failed_step_lines_carry_stopped_early_nuance": any(
            "stopped" in x.lower() or "partial" in x.lower() for x in failed_lines),
        "fixedpoint_program_mentions_final_head_exports":
            "final-head-local" in fx_text or "final_head_export" in fx_text,
        "fixedpoint_scope_limit": ("the fixed point reads ledger, slot, pushed branch and outcome; "
                                   "final-head export refs and detailed final-run API observations "
                                   "are outside that relation"),
        "correction_here_not_ledger_rewrite": ("the rows are tabulated in this audit; the append-only "
                                               "wave-15 ledger is not rewritten"),
    }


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


# --- container evidence ----------------------------------------------------------------------------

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
    }


# --- lane-check coverage ----------------------------------------------------------------------------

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
                    "equivalent suite test"),
    }


# --- wording and owner packages ---------------------------------------------------------------------

def wording_section(root: Path = ROOT) -> dict:
    split = json_at(H5_SPLIT, root=root)
    c = split["contrasts"]["without_surface_form_class"]
    files = {}
    for rel in WORDING_SURFACES:
        text = flat(text_at(rel, root=root))
        files[rel] = {p: len(re.findall(rf"\b{re.escape(p)}\b", text, flags=re.IGNORECASE))
                      for p in DIRECTIONAL_UNRESOLVED}
    return {
        "source": H5_SPLIT, "decision": c["decision"],
        "interval_includes_zero": c["ci95"][0] <= 0 <= c["ci95"][1],
        "point_is_below_zero_against_the_agent": c["point"] < 0,
        "phrases_counted": list(DIRECTIONAL_UNRESOLVED), "counts_by_file": files,
        "files_holding_a_directional_phrase": sorted(f for f, n in files.items() if sum(n.values())),
        "paper_and_blog_hold_the_phrase": any(sum(files[f].values()) for f in ("paper/blog.md", "paper/malha.tex")),
        "metadata_or_submission_field_holds_the_phrase": any(
            sum(files[f].values()) for f in ("CITATION.cff", ".zenodo.json", "paper/arxiv/ABSTRACT_FIELD.txt")),
        "gate_boundary_at_the_audited_head": {
            "hard_gated_files": ["README.md", "llms.txt", "paper/malha.tex", "paper/blog.md"],
            "outside_the_refusal": ["CITATION.cff", ".zenodo.json", "paper/arxiv/ABSTRACT_FIELD.txt"],
        },
        "gap": ("the paper and blog were repaired in wave 15, but the release metadata and the "
                "copy-ready submission abstract still say `not cheaper` of the same unresolved contrast"),
    }


def owner_section(root: Path = ROOT) -> dict:
    cert = json_at(PREREG_CERTIFICATE, root=root)
    revenue = json_at(REVENUE_EXECUTION, root=root)
    fp = json_at(FP_MISSING, root=root)
    remote_states = [x.get("state") for s in cert.get("sections", [])
                     for x in s.get("remote_readings", []) if isinstance(x, dict)]
    return {
        "prereg_certificate": PREREG_CERTIFICATE, "prereg_verdict": cert.get("verdict"),
        "owner_decision_input_present": bool((cert.get("inputs") or {}).get(
            "results/provenance/prereg_v3_owner_decision.json")),
        "remote_states_recorded": sorted(set(remote_states)),
        "revenue_execution": REVENUE_EXECUTION,
        "revenue_decided": revenue.get("decided"),
        "revenue_applied_to_this_tree": revenue.get("applied_to_this_tree"),
        "fp_missing_data_audit": FP_MISSING,
        "fp_preflight_verdict": fp.get("preflight_verdict"),
        "fp_missing_required_now": fp.get("missing_required_now"),
        "fp_owner_decision": fp.get("owner_decision"),
        "reading": ("the packages prepare owner choices; none of them is a decision, and this audit "
                    "makes none"),
    }


def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w15 audit: {AUDITED_HEAD[:12]} is not in this clone")
    p = root / obs_path(AUDITED_HEAD)
    if not p.is_file():
        raise SystemExit(f"w15 audit: {obs_path(AUDITED_HEAD)} is absent; `observe` stores it")
    obs_raw = p.read_bytes()
    obs = json.loads(obs_raw)
    exports = export_rows(root)
    final_export = next((r for r in exports if r.get("commit") == AUDITED_HEAD and r.get("present")), {})
    rec = {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "audited_head": AUDITED_HEAD, "audited_branch": BRANCH, "receipt_commit": RECEIPT_COMMIT,
        "hosted_run_of_the_final_head": {**hosted_section(obs),
                                         "observation_sha256": sha256(obs_raw)},
        "final_head_exports": {"refs_observed": EXPORT_REFS, "rows": exports},
        "fresh_clone_receipt_identity": fresh_clone_identity_section(final_export, root),
        "fixed_point_closure": closure_section(root),
        "hosted_run_accounting_at_the_receipt_commit": run_accounting_section(root),
        "container_evidence": container_section(root),
        "lane_check_coverage": lane_coverage_section(root),
        "wording_gaps": wording_section(root),
        "owner_packages": owner_section(root),
    }
    rec["accepted_checkpoint_loopholes"] = loopholes(rec)
    return rec


def loopholes(rec: dict) -> list[dict]:
    ex = rec["final_head_exports"]["rows"][0]
    hosted = rec["hosted_run_of_the_final_head"]
    return [
        {"id": "final_head_export_only_in_mutable_ref", "severity": "evidence_continuity",
         "state": "corrected_here_by_a_byte_for_byte_committed_copy",
         "closed": bool(ex.get("git_blob_id_matches_ref_object") and ex.get("verify_state") == "consistent")},
        {"id": "final_hosted_run_not_in_committed_branch_observation", "severity": "evidence_continuity",
         "state": "corrected_here_by_one_detailed_committed_api_observation",
         "closed": hosted["run_as_listed"]["conclusion"] == "success" and hosted["every_receipt_is_green"]},
        {"id": "fresh_clone_receipt_identity_excludes_results_ci", "severity": "evidence_scope",
         "state": "surfaced; exact-head hosted evidence mitigates but does not rewrite the local receipt",
         "closed": True},
        {"id": "step_failed_rows_do_not_say_stopped_early", "severity": "ledger_ergonomics",
         "state": "surfaced here; the append-only wave-15 ledger is not rewritten", "closed": False},
        {"id": "lane_checks_mostly_worker_only", "severity": "aggregation_coverage",
         "state": "surfaced; no target is retiered by this audit", "closed": False},
        {"id": "container_sample_local_earlier_commit", "severity": "overreading_risk",
         "state": "surfaced; full-pool/final-head reproduction remains open", "closed": False},
        {"id": "release_metadata_directional_wording", "severity": "public_wording",
         "state": "surfaced; repairing metadata cascades into release/package artifacts and is not hidden",
         "closed": not rec["wording_gaps"]["metadata_or_submission_field_holds_the_phrase"]},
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
    c = rec["fixed_point_closure"]
    runs = rec["hosted_run_accounting_at_the_receipt_commit"]
    cont = rec["container_evidence"]
    lane = rec["lane_check_coverage"]
    w = rec["wording_gaps"]
    owner = rec["owner_packages"]
    lines = [
        f"# The wave-15 integrated head: adversarial audit ({rec['decision']}, post hoc)", "",
        (f"Generated by `scripts/w15_adversarial_audit.py` from git, committed artifacts, and one "
         f"committed API observation. Audited head: `{rec['audited_head']}`. Nothing here is a "
         f"registered reading."), "",
        "## 1. Fresh-clone receipt identity", "",
        (f"`{fc['validation_receipt']}` is of `{fc['receipt_commit']}`, not the audited head. "
         f"Diffs outside `results/ci/` up to the audited head: {len(fc['diff_receipt_commit_to_audited_head_excluding_results_ci'])}; "
         f"paths changed under `results/ci/`: {len(fc['results_ci_paths_changed_after_the_receipt'])}. "
         f"Same content-tree hash: {_yn(fc['audited_head_has_same_content_tree_hash'])}. "
         f"The boundary is: {fc['identity_boundary']}."), "",
        "## 2. Final-head export continuity", "",
        "| exported bundle | verdict | rows | sources | JUnit cases | git object id is the ref object | verify |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rec["final_head_exports"]["rows"]:
        lines.append(f"| `{r['commit'][:12]}` | {r.get('verify_verdict')} | {r.get('row_count')} | "
                     f"{_codes(r.get('sources_in_rows', []))} | {r.get('junit_cases')} | "
                     f"{_yn(r.get('git_blob_id_matches_ref_object'))} | {r.get('verify_state')} "
                     f"({r.get('verify_problems')} problems) |")
    lines += [
        "", "The committed copy is evidence continuity, not proof that the run took place.", "",
        "## 3. The final hosted run", "",
        (f"Run {h['run_id']} as listed: {h['run_as_listed']['status']}, {h['run_as_listed']['conclusion']}, "
         f"attempt {h['run_as_listed']['run_attempt']}; attempts stored: {h['attempt_count_stored']}. "
         f"Artifact tiers: {_codes(h['artifact_tiers'])}. Every artifact digest matches the zip downloaded: "
         f"{_yn(h['every_unexpired_artifact_digest_matches_the_downloaded_zip'])}; every receipt is of the "
         f"audited head: {_yn(h['every_receipt_is_of_the_audited_head'])}; every receipt is green: "
         f"{_yn(h['every_receipt_is_green'])}. Unfinished steps listed in concluded jobs: "
         f"{len(h['steps_listed_unfinished_in_a_job_that_concluded'])}."), "",
        (f"The committed branch observation at the receipt commit includes the final run id: "
         f"{_yn(runs['final_run_is_in_this_committed_observation'])}. It lists "
         f"{len(runs['cancelled_runs'])} cancelled branch runs and {len(runs['red_runs'])} red branch runs "
         f"in its page. The detailed observation committed here is the correction for the final-run gap."), "",
        "## 4. Fixed-point rows and lane-check coverage", "",
        (f"`{c['ledger']}` has {c['rows']} rows over {c['walks']} walks. Failed-step rows whose row text "
         f"says `stopped`: {sum(r['row_says_stopped_early'] for r in c['step_failed_rows'])} of "
         f"{len(c['step_failed_rows'])}; outcome failed-step lines carry stopped-early nuance: "
         f"{_yn(c['outcome_failed_step_lines_carry_stopped_early_nuance'])}. The fixed-point program mentions "
         f"final-head exports: {_yn(c['fixedpoint_program_mentions_final_head_exports'])}."), "",
        (f"Lane-check targets at the audited head: {lane['targets']}; placements "
         + ", ".join(f"`{k}`={v}" for k, v in lane["placements"].items())
         + f". Worker-only checks/owner gates: {len(lane['worker_only_checks'])}; of these, rows "
         + f"naming an equivalent suite test: {_codes(lane['worker_only_checks_with_a_suite_test_named_in_the_row'])}. "
         + "The raw worker-only count is therefore a tier-coverage count, not a count of checks never run."), "",
        "## 5. Container evidence", "",
        (f"`{cont['receipt']}` is outcome `{cont['outcome']}` at `{cont['commit'][:12]}`, not the audited "
         f"head. Scope `{cont['pool_scope']}`; claim full-pool `{cont['claim'].get('full_pool_reproduction')}`, "
         f"hosted `{cont['claim'].get('hosted_run')}`, extends to later commits "
         f"`{cont['claim'].get('extends_to_later_commits')}`. Programs or generator inputs changed up to "
         f"the audited head: {_codes(cont['programs_or_generator_inputs_changed_up_to_the_audited_head'])}."), "",
        "## 6. Wording and owner packages", "",
        (f"`{w['source']}` has decision `{w['decision']}` without the date-format class. Files holding "
         f"`not cheaper` or `not dearer`: {_codes(w['files_holding_a_directional_phrase'])}. "
         f"The gap is: {w['gap']}"), "",
        (f"Owner packages: prereg certificate `{owner['prereg_verdict']}`, revenue decided "
         f"`{owner['revenue_decided']}` and applied `{owner['revenue_applied_to_this_tree']}`, false-positive "
         f"preflight `{owner['fp_preflight_verdict']}`. {owner['reading']}"), "",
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
    for r in now["final_head_exports"]["rows"]:
        if not r.get("present"):
            bad.append(f"final-head export bundle {r['file']} is absent")
        elif not r["git_blob_id_matches_ref_object"]:
            bad.append(f"{r['file']} is not the blob its remote ref named")
        elif r["verify_state"] != "consistent" or r["verify_verdict"] != r["expected_verdict"]:
            bad.append(f"{r['file']} verifies as {r['verify_state']}/{r['verify_verdict']}, not "
                       f"consistent/{r['expected_verdict']}")
    h = now["hosted_run_of_the_final_head"]
    if h["run_as_listed"] != {"status": "completed", "conclusion": "success", "run_attempt": 1}:
        bad.append("the final hosted run is not listed completed/success on attempt 1")
    if h["steps_listed_unfinished_in_a_job_that_concluded"]:
        bad.append("the final hosted run has a step the API does not list as finished")
    if not h["every_unexpired_artifact_digest_matches_the_downloaded_zip"]:
        bad.append("an artifact digest is not the SHA-256 of the zip downloaded")
    if not h["every_receipt_is_of_the_audited_head"] or not h["every_receipt_is_green"]:
        bad.append("an artifact receipt is not green evidence of the audited head")
    full = h["full_artifact_junit"]
    if not full or full["cases"] != full["passed"] or full["failed"] or full["errors"] or full["skipped"]:
        bad.append("the full artifact's JUnit summary is not all-passed with no skips")
    if now["hosted_run_accounting_at_the_receipt_commit"]["final_run_is_in_this_committed_observation"]:
        bad.append("the receipt-commit branch observation changed; rebuild the audit and say why")
    if not now["wording_gaps"]["metadata_or_submission_field_holds_the_phrase"]:
        bad.append("the audited-head metadata wording finding no longer reads as recorded")
    return bad, []


def observe(root: Path = ROOT) -> int:
    dest = root / obs_path(AUDITED_HEAD)
    if dest.exists():
        print(f"w15 adversarial audit: {obs_path(AUDITED_HEAD)} exists; an observation is made once",
              file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("w15 adversarial audit: GITHUB_TOKEN is not set; nothing read, nothing written", file=sys.stderr)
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
    obs = collect(api, download, now)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(obs, indent=1, ensure_ascii=False) + "\n")
    print(f"w15 adversarial audit: wrote {obs_path(AUDITED_HEAD)}")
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
            print(f"w15 adversarial audit: wrote {RECORD} and {DOC}")
        else:
            print(dumps(rec), end="")
        return 0
    bad, _ = check()
    for x in bad:
        print(f"w15 adversarial audit: FAIL ({x})", file=sys.stderr)
    if bad:
        return 1
    print("w15 adversarial audit: ok (record current, rendering current, export and hosted evidence consistent)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
