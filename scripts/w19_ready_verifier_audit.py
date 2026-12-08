"""The ready wave-19 integrated head read hostilely against its verifier report (D279, post hoc).

    GITHUB_TOKEN=... uv run python scripts/w19_ready_verifier_audit.py observe   # network, once
    uv run python scripts/w19_ready_verifier_audit.py build --write              # record + rendering
    uv run python scripts/w19_ready_verifier_audit.py check                      # write nothing

The verifier's ``ready`` verdict is evidence about the exact pushed integration tree, not a
close of wave 17, release ordering, container reproduction, lane aggregation, or an owner
question. This audit machine-checks that boundary. It also makes two pieces of hosted
evidence portable inside the repository: the green exact-final-head run and the red
intermediate integration run. In both cases the stored bytes are the hosted validation
receipts, while the trimmed API observation records the jobs, attempts, artifact digests
and remote state visible in one read. They are evidence continuity, not a re-execution.

Nothing here edits frozen text or a sealed result input, decides an owner question, runs an
agent, uploads, submits, tags or opens a pull request.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D279"
LANE = "adversarial-w19-ready-verifier-audit"
AUDITED_HEAD = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
AUDITED_TREE = "3cfd68ffbde0eba657252ce6dcd265855bd47359"
WAVE18_HEAD = "911a404e1a251889a5eb555436d31235933eef99"
RED_INTERMEDIATE_HEAD = "369d6d3e2f46b4b85c3a50e164334ea26825918e"
BRANCH = "hillclimb/w19-integrated-malha"
REPOSITORY = "caiotheodoro/malha"
GREEN_RUN_ID = 47668661655
RED_RUN_ID = 47660898323
RELEASE_SOURCE = "8798b700fc193045fe64b394b8b9f308fa6a7103"
OUT_DIR = "results/audit/w19_ready_verifier"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
HOSTED_DIR = f"{OUT_DIR}/hosted"
RECEIPT_DIR = f"{HOSTED_DIR}/receipts"
GREEN_OBS = f"{HOSTED_DIR}/final_green_observation.json"
RED_OBS = f"{HOSTED_DIR}/red_intermediate_observation.json"
SCHEMA = "malha-w19-ready-verifier-audit/1"
OBS_SCHEMA = "malha-w19-hosted-observation/1"
CI = "results/ci"
WORKFLOW = ".github/workflows/repro.yml"
DECISIONS = "docs/DECISIONS.md"
HF_INDEX = "release/hf-v2.2/MANIFEST.json"
GH_INDEX = "release/v22-exploratory/RELEASE.json"
HF_UPLOAD_PLAN = "release/hf-v2.2/UPLOAD_PLAN.json"
ARXIV_MANIFEST = "paper/arxiv/MANIFEST.json"
PREFLIGHT = "paper/arxiv/PREFLIGHT.json"
ARXIV_FIXEDPOINT = "results/arxiv_manifest_fixedpoint/REPORT.json"
HF_CASCADE = "results/release/hf_builder_cascade.json"
HF_OFFLINE = "results/release/hf_offline_proof.json"
LANE_COVERAGE = "results/lane_check_tier/COVERAGE.json"
LANE_READINESS = "results/lane_check_tier/W17_CLOSEDWAVE_READINESS.json"
EXECUTION_PACKETS = "results/repro/pool_env/execution_packet_w18/EXECUTION_PACKETS.json"
CONTAINER_READINESS = "results/repro/pool_env/container_evidence_readiness_w17.json"
W17_ENDGAME = "results/ci/closure_endgame/w17/ENDGAME.json"
W18_REPAIR_ENDGAME = "results/ci/closure_endgame/w18_repair/W18_REPAIR_ENDGAME.json"
RELEASE_CLOSURE = "results/ci/RELEASE_CLOSURE.json"
OWNER_DOSSIER = "results/owner_decision_execution_dossier/DOSSIER.json"
SLOT_RECEIPTS = (
    "results/ci/validation_receipt.json",
    "results/ci/github_actions_receipt.json",
    "results/ci/github_actions_full_receipt.json",
)
FROZEN_PATHSPEC = (
    "src",
    "taxonomy.json",
    "CONTRACTS.md",
    "AGENTS.md",
    ":(glob)PRE-REGISTRATION*.md",
    "results/v2",
    "results/v22",
)
SEALED_INPUTS = (
    "results/v22/prereg_v3_provenance.json",
    "results/v22/prereg_v3_contrasts.json",
    "results/v22/design",
    "results/v22/episodes_v22.jsonl",
    "results/v22/episodes_frontier.jsonl",
    "results/v2/episodes_v21.jsonl",
    "results/v2/episodes_api.jsonl",
)
RUN_KEYS = ("id", "event", "status", "conclusion", "head_branch", "head_sha", "run_attempt",
            "path", "created_at", "updated_at", "run_started_at")
JOB_KEYS = ("id", "name", "status", "conclusion", "run_attempt", "started_at", "completed_at")
STEP_KEYS = ("number", "name", "status", "conclusion", "started_at", "completed_at")
ART_KEYS = ("id", "name", "expired", "created_at", "digest")
FINISHED = ("success", "skipped")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str, root: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=check)


def git_text(*args: str, root: Path = ROOT) -> str:
    return git(*args, root=root).stdout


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


def exists_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> bool:
    return blob_bytes(commit, rel, root) is not None


def diff_names(a: str, b: str, *pathspec: str, root: Path = ROOT) -> list[str]:
    args = ["diff", "--name-only", a, b]
    if pathspec:
        args += ["--", *pathspec]
    return sorted(x for x in git_text(*args, root=root).splitlines() if x)


def commit_count(*args: str, root: Path = ROOT) -> int:
    return int(git_text("rev-list", "--count", *args, root=root).strip() or 0)


def content_tree_sha256(ref: str, root: Path = ROOT) -> str:
    """The ci_validate content rule: tracked tree without results/ci/, as git ls-tree gives it."""
    raw = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=root, capture_output=True,
                         check=True).stdout
    keep = [e for e in raw.split(b"\0")
            if e and not e.split(b"\t", 1)[1].startswith(CI.encode() + b"/")]
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


def test_step(receipt: dict) -> dict:
    return next((s for s in receipt.get("steps", []) if s.get("step") == "test"), {})


def receipt_test_summary(receipt: dict) -> dict:
    t = test_step(receipt).get("tests") or {}
    return {"collected": t.get("collected"), "passed": t.get("passed"),
            "failed": len(t.get("failed") or []), "errors": len(t.get("errors") or []),
            "skipped": len(t.get("skipped") or []),
            "failed_names": sorted(t.get("failed") or []),
            "error_names": sorted(t.get("errors") or [])}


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


def _jobs(listing: dict) -> list[dict]:
    return [
        {**{k: j.get(k) for k in JOB_KEYS},
         "steps": [{k: s.get(k) for k in STEP_KEYS} for s in j.get("steps", [])]}
        for j in listing.get("jobs", [])
    ]


def receipt_file(kind: str, tier: str) -> str:
    return f"{RECEIPT_DIR}/{kind}_{tier}_validation_receipt.json"


def collect_run(api, download, now: str, remote_read: dict, *, kind: str, commit: str,
                run_id: int) -> tuple[dict, dict[str, bytes]]:
    """One workflow run as the REST API returns it, plus validation-receipt bytes."""
    base = f"/repos/{REPOSITORY}/actions/runs/{run_id}"
    run = api(base)
    if run.get("head_sha") != commit:
        raise ValueError(f"run {run_id} is of {run.get('head_sha')}, not of {commit}")
    attempts = []
    for n in range(1, int(run.get("run_attempt") or 1) + 1):
        a = api(f"{base}/attempts/{n}")
        attempts.append({**{k: a.get(k) for k in RUN_KEYS},
                         "jobs": _jobs(api(f"{base}/attempts/{n}/jobs?per_page=100"))})
    artifacts = []
    receipt_bytes: dict[str, bytes] = {}
    for a in api(f"{base}/artifacts?per_page=100").get("artifacts", []):
        row = {k: a.get(k) for k in ART_KEYS}
        if not a.get("expired"):
            data = download(a["id"])
            row["zip_sha256"] = sha256(data)
            row["zip_bytes"] = len(data)
            row["digest_is_the_zip_downloaded"] = a.get("digest") == "sha256:" + row["zip_sha256"]
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                row["members"] = sorted(z.namelist())
                receipt_name = next((m for m in row["members"] if m.endswith("validation_receipt.json")), None)
                row["receipt"] = None
                if receipt_name:
                    raw = z.read(receipt_name)
                    r = json.loads(raw)
                    steps = r.get("steps", [])
                    row["receipt"] = {
                        "member": receipt_name, "sha256": sha256(raw), "bytes": len(raw),
                        "tier": r.get("tier"), "commit": r.get("commit"),
                        "content_tree_sha256": r.get("content_tree_sha256"),
                        "platform": r.get("platform"), "steps": len(steps),
                        "steps_passed": sum(s.get("status") == "passed" for s in steps),
                        "all_steps_passed": r.get("all_steps_passed"),
                        "failing_tests": len(r.get("failing_tests", [])),
                        "skipped_tests": len(r.get("skipped_tests", [])),
                        "tests": receipt_test_summary(r),
                    }
                    if r.get("tier") in receipt_bytes:
                        raise ValueError(f"run {run_id} has two receipts of tier {r.get('tier')}")
                    receipt_bytes[r.get("tier")] = raw
                junit_name = next((m for m in row["members"] if m.endswith("logs/junit.xml")), None)
                row["junit"] = junit_summary(z.read(junit_name)) if junit_name else None
        artifacts.append(row)
    return {
        "schema": OBS_SCHEMA,
        "what": "one workflow run as the GitHub REST API returned it: every attempt, the jobs of "
                "each attempt, the jobs the default listing gives, every artifact with the names in "
                "its zip, validation-receipt digests and counts of the JUnit cases inside it. The "
                "validation-receipt JSON bytes are stored beside this observation; the zips are not. "
                "This is a committed reading of hosted evidence, not proof that the run took place.",
        "kind": kind, "repository": REPOSITORY, "branch": BRANCH, "commit": commit,
        "run_id": run_id, "observed_at_utc": now,
        "run": {k: run.get(k) for k in RUN_KEYS},
        "attempts": attempts,
        "jobs_default_listing": _jobs(api(f"{base}/jobs?per_page=100")),
        "artifacts": sorted(artifacts, key=lambda a: (a.get("name") or "", a.get("id") or 0)),
        "remote_read_in_the_same_observation": remote_read,
    }, receipt_bytes


def workflow_tiers(root: Path = ROOT) -> dict:
    text = text_at(WORKFLOW, root=root)
    out = {}
    for job in ("fresh-clone", "fresh-clone-tex"):
        start = text.index(f"  {job}:")
        following = [text.find("\n  fresh-clone", start + 1)]
        end = min((x for x in following if x != -1), default=len(text))
        block = text[start:end]
        m = re.search(r"--tier\s+(extended|full)", block)
        out[job] = m.group(1) if m else None
    return out


def hosted_run_section(kind: str, obs_rel: str, expected_commit: str, root: Path = ROOT) -> dict:
    p = root / obs_rel
    if not p.is_file():
        raise FileNotFoundError(f"{obs_rel}; run `observe` first")
    raw_obs = p.read_bytes()
    obs = json.loads(raw_obs)
    artifacts = []
    receipt_rows = []
    failure_messages = []
    for a in obs.get("artifacts", []):
        r = a.get("receipt") or {}
        row = {"id": a.get("id"), "name": a.get("name"), "expired": a.get("expired"),
               "zip_sha256": a.get("zip_sha256"),
               "digest_is_the_zip_downloaded": a.get("digest_is_the_zip_downloaded"),
               "tier": r.get("tier"), "receipt_commit": r.get("commit"),
               "content_tree_sha256": r.get("content_tree_sha256"),
               "steps": r.get("steps"), "steps_passed": r.get("steps_passed"),
               "all_steps_passed": r.get("all_steps_passed"),
               "receipt_sha256": r.get("sha256"), "tests": r.get("tests"),
               "junit": a.get("junit")}
        artifacts.append(row)
        if r.get("tier"):
            rel = receipt_file(kind, r["tier"])
            stored = (root / rel).read_bytes() if (root / rel).is_file() else None
            stored_receipt = json.loads(stored) if stored else {}
            receipt_rows.append({
                "tier": r["tier"], "file": rel, "present": stored is not None,
                "stored_sha256": sha256(stored) if stored else None,
                "stored_bytes": len(stored) if stored else None,
                "stored_sha256_is_observed_receipt_sha256": stored is not None and sha256(stored) == r.get("sha256"),
                "stored_receipt_commit": stored_receipt.get("commit"),
                "stored_receipt_tier": stored_receipt.get("tier"),
                "stored_receipt_tests": receipt_test_summary(stored_receipt) if stored else None,
                "stored_all_steps_passed": stored_receipt.get("all_steps_passed"),
                "stored_steps_not_passed": stored_receipt.get("steps_not_passed"),
                "stored_failing_tests": sorted(stored_receipt.get("failing_tests") or []),
            })
            messages = ((test_step(stored_receipt).get("tests") or {}).get("messages") or {}) if stored else {}
            failure_messages.extend({"tier": r["tier"], "test": name, "message": msg}
                                    for name, msg in sorted(messages.items()))
    unfinished = [
        {"job": j.get("name"), "job_conclusion": j.get("conclusion"), "step": s.get("number"),
         "status": s.get("status"), "conclusion": s.get("conclusion")}
        for j in obs.get("jobs_default_listing", []) for s in j.get("steps", [])
        if s.get("conclusion") not in FINISHED
    ]
    content_hash = content_tree_sha256(expected_commit, root)
    tiers = sorted(r["tier"] for r in receipt_rows)
    failed_sets = [tuple(r["stored_failing_tests"]) for r in receipt_rows]
    families = Counter(x.split("::", 1)[0] for x in (failed_sets[0] if failed_sets else ()))
    noisy = [r for r in failure_messages
             if "enospc" in r["message"].lower() or "no space left" in r["message"].lower()]
    return {
        "kind": kind, "observation": obs_rel, "observation_sha256": sha256(raw_obs),
        "observed_at_utc": obs.get("observed_at_utc"), "run_id": obs.get("run_id"),
        "expected_commit": expected_commit,
        "run_as_listed": {k: (obs.get("run") or {}).get(k) for k in
                          ("status", "conclusion", "run_attempt", "created_at", "updated_at")},
        "attempt_count_stored": len(obs.get("attempts") or []),
        "jobs": [{"name": j.get("name"), "status": j.get("status"), "conclusion": j.get("conclusion"),
                  "started_at": j.get("started_at"), "completed_at": j.get("completed_at"),
                  "steps": len(j.get("steps") or [])}
                 for j in obs.get("jobs_default_listing", [])],
        "steps_listed_unfinished_in_a_job_that_concluded": unfinished,
        "artifacts": artifacts,
        "artifact_tiers": tiers,
        "receipt_files": receipt_rows,
        "failing_test_set_is_identical_across_stored_tiers": len(set(failed_sets)) == 1,
        "failure_family_by_module": dict(sorted(families.items())),
        "failure_message_rows": len(failure_messages),
        "failure_messages_with_enospc_or_no_space_left": len(noisy),
        "enospc_or_no_space_rows": noisy,
        "every_unexpired_artifact_digest_matches_the_downloaded_zip": all(
            a["digest_is_the_zip_downloaded"] for a in artifacts if not a["expired"]),
        "every_receipt_is_of_the_expected_commit": all(
            r["stored_receipt_commit"] == expected_commit for r in receipt_rows),
        "every_receipt_content_hash_is_the_expected_content_hash": all(
            (r["stored_receipt_tests"] is not None
             and json.loads((root / r["file"]).read_text()).get("content_tree_sha256") == content_hash)
            for r in receipt_rows),
        "every_observed_receipt_is_stored_byte_for_byte": all(
            r["stored_sha256_is_observed_receipt_sha256"] for r in receipt_rows),
        "content_tree_sha256_of_expected_commit": content_hash,
        "remote_read_in_the_same_observation": obs.get("remote_read_in_the_same_observation"),
        "boundary": ("the committed observation and receipt bytes are hosted evidence copied into the "
                     "repository; they are not an independent re-execution and cannot prove the hosted "
                     "run took place"),
    }


def readiness_scope_section(root: Path = ROOT) -> dict:
    merge_base = git_text("merge-base", WAVE18_HEAD, AUDITED_HEAD, root=root).strip()
    commits = git_text("rev-list", "--count", f"{WAVE18_HEAD}..{AUDITED_HEAD}", root=root).strip()
    merges = git_text("rev-list", "--merges", "--count", f"{WAVE18_HEAD}..{AUDITED_HEAD}", root=root).strip()
    num = git_text("diff", "--numstat", WAVE18_HEAD, AUDITED_HEAD, root=root).splitlines()
    insertions = deletions = 0
    files = set()
    for line in num:
        a, d, path = line.split("\t", 2)
        insertions += int(a) if a.isdigit() else 0
        deletions += int(d) if d.isdigit() else 0
        files.add(path)
    return {
        "audited_head": AUDITED_HEAD, "audited_tree": git_text("rev-parse", f"{AUDITED_HEAD}^{{tree}}", root=root).strip(),
        "audited_tree_is_the_verifier_tree": git_text("rev-parse", f"{AUDITED_HEAD}^{{tree}}", root=root).strip() == AUDITED_TREE,
        "audited_branch": BRANCH, "comparison_base": WAVE18_HEAD,
        "merge_base_with_wave18": merge_base, "wave18_head_is_the_exact_merge_base": merge_base == WAVE18_HEAD,
        "range_commits": int(commits), "range_merge_commits": int(merges),
        "range_files_changed_by_numstat": len(files), "range_insertions": insertions, "range_deletions": deletions,
        "ready_means": "the wave-19 integration at the exact pushed tree is hosted-green and internally consistent",
        "ready_does_not_mean": ["wave 17 is closed", "wave 19 release ordering is closed",
                                 "container reproduction debt is executed", "lane aggregation is complete",
                                 "an owner decision was made", "the fixed-point artifacts are third-party reproduction"],
    }


def frozen_section(root: Path = ROOT) -> dict:
    wave_range = diff_names(WAVE18_HEAD, AUDITED_HEAD, *FROZEN_PATHSPEC, root=root)
    current_range = diff_names(AUDITED_HEAD, "HEAD", *FROZEN_PATHSPEC, root=root)
    sealed = diff_names(WAVE18_HEAD, AUDITED_HEAD, *SEALED_INPUTS, root=root)
    num = git_text("diff", "--numstat", WAVE18_HEAD, AUDITED_HEAD, "--", DECISIONS, root=root).split()
    added, deleted = (int(num[0]), int(num[1])) if len(num) >= 2 else (None, None)
    decisions = text_at(DECISIONS, root=root)
    heads = re.findall(r"^## (D\d{3})\b", decisions, re.MULTILINE)
    current_text = (root / DECISIONS).read_text()
    current_heads = re.findall(r"^## (D\d{3})\b", current_text, re.MULTILINE)
    registered_hashes = {}
    for rel in ("results/v22/registered_analysis.json", "results/v22/analysis.json", "results/v2/analysis.json"):
        a = blob_bytes(WAVE18_HEAD, rel, root)
        b = blob_bytes(AUDITED_HEAD, rel, root)
        registered_hashes[rel] = {"same_bytes": a == b, "wave18_sha256": sha256(a) if a else None,
                                  "audited_sha256": sha256(b) if b else None}
    return {
        "frozen_pathspec": list(FROZEN_PATHSPEC), "sealed_inputs": list(SEALED_INPUTS),
        "frozen_changed_between_wave18_and_wave19_heads": wave_range,
        "frozen_compliant_in_wave19_range": not wave_range,
        "sealed_inputs_changed_in_wave19_range": sealed,
        "sealed_inputs_clean_in_wave19_range": not sealed,
        "frozen_changed_from_audited_head_to_this_head": current_range,
        "frozen_compliant_in_this_lane": not current_range,
        "decision_log_added_lines_in_wave19_range": added,
        "decision_log_deleted_lines_in_wave19_range": deleted,
        "decision_log_append_only_by_numstat": deleted == 0,
        "last_decision_at_audited_head": max(heads, key=lambda x: int(x[1:])) if heads else None,
        "last_decision_in_this_tree": max(current_heads, key=lambda x: int(x[1:])) if current_heads else None,
        "registered_analysis_files": registered_hashes,
        "no_registered_result_moved_in_wave19": all(v["same_bytes"] for v in registered_hashes.values()),
    }


def fixedpoint_section(root: Path = ROOT) -> dict:
    arxiv = json_at(ARXIV_FIXEDPOINT, root=root)
    pf = json_at(PREFLIGHT, root=root)
    cascade = json_at(HF_CASCADE, root=root)
    proof = json_at(HF_OFFLINE, root=root)
    counts = Counter(x.get("status") for x in pf.get("checks", []))
    attacks = (proof.get("attacks") or {}).get("rows") or []
    mutation = arxiv.get("mutation_rehearsal") or {}
    hf_index = json_at(HF_INDEX, root=root)
    gh_index = json_at(GH_INDEX, root=root)
    src = hf_index.get("source", {}).get("commit")
    changed = diff_names(src, AUDITED_HEAD, root=root) if src else []
    layer_prefixes = ("release/", "results/release/")
    layer_files = {PREFLIGHT, "docs/PAPER_PREFLIGHT.md", "docs/HF_CROSS_GZIP.md", "docs/HF_OFFLINE_PROOF.md"}
    non_layer = [p for p in changed if not p.startswith(layer_prefixes) and p not in layer_files]
    paper_changed = [p for p in diff_names(src, AUDITED_HEAD, "paper", root=root) if p != PREFLIGHT]
    return {
        "arxiv_fixedpoint": ARXIV_FIXEDPOINT,
        "arxiv_byte_fixed_point_holds": (arxiv.get("byte_fixed_point") or {}).get("holds"),
        "arxiv_static_check_exit": (arxiv.get("current_state") or {}).get("static_check_exit"),
        "arxiv_mutation_rows": len(mutation.get("rows") or []),
        "arxiv_mutation_rows_all_pass": mutation.get("all_pass"),
        "preflight": PREFLIGHT, "preflight_status_counts": dict(sorted(counts.items())),
        "preflight_failure_count": counts.get("FAIL", 0) + counts.get("fail", 0),
        "hf_builder_cascade": HF_CASCADE,
        "hf_cascade_fixed_point": cascade.get("fixed_point"),
        "hf_manual_hash_edits": cascade.get("manual_hash_edits"),
        "hf_offline_attack_rows": len(attacks),
        "hf_offline_attack_rows_holding": sum(bool(x.get("holds")) for x in attacks),
        "hf_offline_marked_token_rows": sum(bool(x.get("marked_token_in_output_or_files")) for x in attacks),
        "release_source_commit": src,
        "release_indexes_both_name_the_same_source": gh_index.get("source", {}).get("commit") == src,
        "release_source_is_the_audited_head": src == AUDITED_HEAD,
        "release_source_is_an_ancestor_of_the_audited_head": subprocess.run(
            ["git", "merge-base", "--is-ancestor", src, AUDITED_HEAD], cwd=root,
            capture_output=True, check=False).returncode == 0 if src else False,
        "paths_changed_from_release_source_to_audited_head": changed,
        "non_layer_paths_changed_from_release_source_to_audited_head": non_layer,
        "paper_paths_other_than_the_preflight_changed": paper_changed,
        "ancestor_source_distinction_is_machine_visible": bool(src) and src != AUDITED_HEAD and not non_layer,
        "reading": ("the fixed points are internally consistent at the audited head, but they are repository-"
                    "generated consistency evidence and mutation controls, not third-party reproduction. The "
                    "release bundles intentionally name the last source commit, an ancestor of the final head; "
                    "the later commits are layer/evidence rebuild commits, so the ancestor is not stale by itself"),
    }


def closure_debt_section(root: Path = ROOT) -> dict:
    content = content_tree_sha256(AUDITED_HEAD, root)
    slots = []
    for rel in SLOT_RECEIPTS:
        raw = blob_bytes(AUDITED_HEAD, rel, root)
        r = json.loads(raw) if raw else {}
        archived = blob_bytes(AUDITED_HEAD, f"results/ci/w16/{Path(rel).name}", root)
        slots.append({
            "path": rel, "present": raw is not None, "sha256": sha256(raw) if raw else None,
            "tier": r.get("tier"), "commit_named": r.get("commit"),
            "content_tree_sha256_named": r.get("content_tree_sha256"),
            "content_tree_is_audited_head_content": r.get("content_tree_sha256") == content,
            "bytes_equal_wave16_archive_copy_at_the_audited_head": raw == archived if raw and archived else False,
            "all_steps_passed": r.get("all_steps_passed"),
        })
    closure = json_at(RELEASE_CLOSURE, root=root) if exists_at(RELEASE_CLOSURE, root=root) else {}
    endgame = json_at(W17_ENDGAME, root=root)
    repair = json_at(W18_REPAIR_ENDGAME, root=root)
    return {
        "audited_head_content_tree_sha256": content,
        "slot_receipts_at_the_audited_head": slots,
        "slot_receipts_are_stale_moved_wave16_receipts": all(
            s["bytes_equal_wave16_archive_copy_at_the_audited_head"] and not s["content_tree_is_audited_head_content"]
            for s in slots),
        "ci_layer_open_at_the_audited_head": all(not s["content_tree_is_audited_head_content"] for s in slots),
        "release_closure_file": RELEASE_CLOSURE,
        "release_closure_verdict": closure.get("verdict"),
        "release_closure_source_commit": closure.get("source_commit"),
        "release_closure_is_about_the_audited_head_or_release_source": closure.get("source_commit") in {AUDITED_HEAD, RELEASE_SOURCE},
        "release_closure_generic_name_can_be_misread": closure.get("verdict") == "closed" and closure.get("source_commit") not in {AUDITED_HEAD, RELEASE_SOURCE},
        "wave17_endgame": W17_ENDGAME,
        "wave17_endgame_depends_on_head": endgame.get("depends_on_head"),
        "wave17_endgame_non_claims": endgame.get("non_claims") or [],
        "wave18_repair_endgame_non_claims": repair.get("non_claims") or [],
        "wave17_closing_record_present": exists_at("results/ci/W17_CLOSING.md", root=root),
        "wave17_closing_outcome_present": exists_at("results/ci/W17_CLOSING_OUTCOME.md", root=root),
        "reading": ("exact-head hosted green is not wave closure: the slot receipts are stale moved wave-16 "
                    "receipts, the generic RELEASE_CLOSURE.json is about an older source commit, and the "
                    "wave-17 endgame artifacts expressly make no close"),
    }


def container_lane_section(root: Path = ROOT) -> dict:
    packets = json_at(EXECUTION_PACKETS, root=root)
    ready = json_at(CONTAINER_READINESS, root=root)
    coverage = json_at(LANE_COVERAGE, root=root)
    close_ready = json_at(LANE_READINESS, root=root)
    worker = coverage.get("worker_only") or {}
    return {
        "execution_packets": EXECUTION_PACKETS,
        "packet_reference_commit": (packets.get("reference") or {}).get("commit"),
        "packet_reference_is_wave19_head": (packets.get("reference") or {}).get("commit") == AUDITED_HEAD,
        "packet_execution_state": packets.get("execution_state"),
        "packet_count": len(packets.get("packets") or []),
        "packet_evidence_boundary": packets.get("evidence_boundary"),
        "container_readiness": CONTAINER_READINESS,
        "container_reference_commit": (ready.get("reference") or {}).get("commit"),
        "container_status": ready.get("status"),
        "lane_coverage": LANE_COVERAGE,
        "lane_targets": coverage.get("targets"),
        "lane_placements": coverage.get("placements"),
        "worker_only_total": worker.get("total"),
        "worker_only_checks": worker.get("checks"),
        "worker_only_non_checks": worker.get("non_checks"),
        "worker_only_by_kind": worker.get("by_kind"),
        "closedwave_state": (close_ready.get("state_at_pin") or {}).get("kind"),
        "closedwave_awaiting_targets": (close_ready.get("state_at_pin") or {}).get("targets_without_applicable_current_byte_hold_at_pin"),
        "reading": ("at the audited wave-19 head, container evidence remained preparation or "
                    "earlier-head/sample evidence; later evidence does not rewrite that historical scope. "
                    "Lane aggregation is explicit but incomplete. These are machine-disclosed limits, not hidden failures"),
    }


def owner_section(root: Path = ROOT) -> dict:
    dossier = json_at(OWNER_DOSSIER, root=root)
    items = dossier.get("owner_items") or {}
    plan = json_at(HF_UPLOAD_PLAN, root=root)
    manifest = json_at(ARXIV_MANIFEST, root=root)
    decision_files = [rel for rel in (
        "results/provenance/prereg_v3_owner_decision.json",
        "results/v22/fp_audit/execution/OWNER_DECISION.json",
        "migration/revenue_field_draft/OWNER_DECISION.json",
        "migration/seed521_owner/OWNER_DECISION.json",
    ) if exists_at(rel, root=root)]
    return {
        "owner_dossier": OWNER_DOSSIER,
        "owner_dossier_status": dossier.get("status"),
        "owner_dossier_verdict": dossier.get("verdict"),
        "owner_item_count": len(items),
        "owner_items_not_decided": sum(bool((v or {}).get("not_decided")) for v in items.values()),
        "owner_decision_files_present_at_audited_head": decision_files,
        "hf_upload_plan": HF_UPLOAD_PLAN,
        "hf_uploaded": plan.get("uploaded"),
        "hf_upload_blockers": plan.get("blockers"),
        "hf_upload_receipt_present": exists_at("release/hf-v2.2/UPLOAD_RECEIPT.json", root=root),
        "hf_plan_remote_state": plan.get("remote"),
        "hf_upload_plan_remote_state_label": plan.get("remote_state"),
        "arxiv_manifest_note": manifest.get("note"),
        "arxiv_manifest_says_nothing_submitted": "nothing was submitted" in (manifest.get("note") or ""),
        "reading": ("the owner dossier packages choices and every item remains undecided. Repository evidence "
                    "and one remote read show no upload/tag/pull-request evidence; they do not prove an owner "
                    "could not act outside the observed surfaces"),
    }


def remote_evidence_section(green: dict) -> dict:
    remote = green.get("remote_read_in_the_same_observation") or {}
    hf = remote.get("huggingface_dataset") or {}
    plan_hf = json_at(HF_UPLOAD_PLAN).get("remote") or {}
    return {
        "observed_at_utc": green.get("observed_at_utc"),
        "branch_head_in_observation": remote.get("branch_head"),
        "branch_head_is_audited_head": remote.get("branch_head") == AUDITED_HEAD,
        "tag_refs": remote.get("tag_refs"),
        "open_pull_requests": remote.get("open_pull_requests"),
        "huggingface_dataset": hf,
        "hf_sha_unchanged_since_the_upload_plan_reading": hf.get("sha") == plan_hf.get("sha"),
        "hf_v22_exploratory_tag_absent_in_observation": "v2.2-exploratory" not in (hf.get("tags") or []),
        "one_reading_limit": "equality is one later reading, not proof that a remote never moved and returned",
    }


def corrections_section(green: dict, red: dict, root: Path = ROOT) -> dict:
    tiers = workflow_tiers(root)
    return {
        "workflow_job_tier_mapping_at_the_audited_head": tiers,
        "correct_mapping_is_machine_readable": tiers == {"fresh-clone": "extended", "fresh-clone-tex": "full"},
        "green_final_observation_stored": (root / GREEN_OBS).is_file(),
        "red_intermediate_observation_stored": (root / RED_OBS).is_file(),
        "green_receipt_bytes_stored": green["every_observed_receipt_is_stored_byte_for_byte"],
        "red_receipt_bytes_stored": red["every_observed_receipt_is_stored_byte_for_byte"],
        "red_intermediate_is_portable_in_this_tree": red["every_observed_receipt_is_stored_byte_for_byte"] and (root / RED_OBS).is_file(),
        "external_integration_report_not_edited": True,
        "external_report_boundary": ("the verifier report lives outside this repository and is treated as authoritative "
                                     "input to this lane; this artifact corrects the job/tier and timestamp reading in "
                                     "machine-checkable repository evidence rather than editing that external file"),
    }


def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w19 audit: {AUDITED_HEAD[:12]} is not in this clone")
    green = hosted_run_section("green", GREEN_OBS, AUDITED_HEAD, root)
    red = hosted_run_section("red", RED_OBS, RED_INTERMEDIATE_HEAD, root)
    rec = {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "readiness_scope": readiness_scope_section(root),
        "hosted_green_final_head_evidence": green,
        "hosted_red_intermediate_evidence": red,
        "generated_evidence_fixedpoints": fixedpoint_section(root),
        "closure_debt": closure_debt_section(root),
        "container_and_lane_tier_limits": container_lane_section(root),
        "scientific_and_frozen_boundary": frozen_section(root),
        "owner_evidence": owner_section(root),
        "remote_owner_surfaces": remote_evidence_section(green),
    }
    rec["corrections_in_this_lane"] = corrections_section(green, red, root)
    rec["findings"] = findings(rec)
    return rec


def findings(rec: dict) -> list[dict]:
    green = rec["hosted_green_final_head_evidence"]
    fp = rec["generated_evidence_fixedpoints"]
    corr = rec["corrections_in_this_lane"]
    return [
        {"id": "ready_scope_is_integration_not_wave_closure", "severity": "scope",
         "state": "bounded in machine-readable form; the open debts remain open", "closed_here": True},
        {"id": "green_final_head_hosted_evidence_not_previously_portable", "severity": "evidence_continuity",
         "state": "corrected here with a committed observation and byte-identical hosted receipts",
         "closed_here": green["every_observed_receipt_is_stored_byte_for_byte"]},
        {"id": "red_intermediate_wave19_attempt_not_previously_portable", "severity": "evidence_continuity",
         "state": "corrected here; it remains red evidence and is not validation",
         "closed_here": corr["red_intermediate_is_portable_in_this_tree"]},
        {"id": "integration_report_job_tier_and_timestamp_could_be_misread", "severity": "reporting",
         "state": "corrected here by workflow mapping and hosted API timestamps; the external report is not edited",
         "closed_here": corr["correct_mapping_is_machine_readable"]},
        {"id": "release_artifacts_name_ancestor_source_commit", "severity": "overreading_risk",
         "state": "clarified: the ancestor is the last source commit and later commits are evidence layers",
         "closed_here": fp["ancestor_source_distinction_is_machine_visible"]},
        {"id": "wave17_closure_open", "severity": "blocking_wave_closure",
         "state": "intentionally open and expressly not closed by readiness", "closed_here": False},
        {"id": "release_ordering_ci_layer_open", "severity": "blocking_wave_closure",
         "state": "open because slot receipts are stale moved wave-16 receipts", "closed_here": False},
        {"id": "container_reproduction_debt_open", "severity": "reproduction_debt",
         "state": ("at the audited wave-19 head the packets were prepared_not_executed and no "
                   "full-pool/hosted/third-party execution had been tracked there"), "closed_here": False},
        {"id": "lane_aggregation_incomplete", "severity": "aggregation_coverage",
         "state": "worker-only rows remain machine-disclosed; four checks await closed-wave experiments", "closed_here": False},
        {"id": "owner_decisions_open", "severity": "owner_decision",
         "state": "intentionally open; no owner action is taken or inferred", "closed_here": False},
        {"id": "generated_fixedpoints_are_not_third_party_reproduction", "severity": "evidence_scope",
         "state": "bounded; internal fixed-point consistency is not independent reproduction", "closed_here": False},
    ]


def _yn(v) -> str:
    return "yes" if v else "no"


def _codes(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def render(rec: dict) -> str:
    scope = rec["readiness_scope"]
    green = rec["hosted_green_final_head_evidence"]
    red = rec["hosted_red_intermediate_evidence"]
    fp = rec["generated_evidence_fixedpoints"]
    closure = rec["closure_debt"]
    cont = rec["container_and_lane_tier_limits"]
    frozen = rec["scientific_and_frozen_boundary"]
    owner = rec["owner_evidence"]
    remote = rec["remote_owner_surfaces"]
    corr = rec["corrections_in_this_lane"]
    gf = next((r for r in green["receipt_files"] if r["tier"] == "full"), {})
    ge = next((r for r in green["receipt_files"] if r["tier"] == "extended"), {})
    rf = next((r for r in red["receipt_files"] if r["tier"] == "full"), {})
    gft = gf.get("stored_receipt_tests") or {}
    get = ge.get("stored_receipt_tests") or {}
    rft = rf.get("stored_receipt_tests") or {}
    lines = [
        f"# The ready wave-19 integrated head: adversarial audit ({rec['decision']}, post hoc)", "",
        (f"Generated by `scripts/w19_ready_verifier_audit.py` from git, committed artifacts, and committed "
         f"hosted observations. Audited head: `{rec['readiness_scope']['audited_head']}`. Nothing here is a "
         f"registered reading or an owner decision."), "",
        "## 1. Scope of `ready`", "",
        (f"The audited branch is `{scope['audited_branch']}`; the merge base with the wave-18 head is exactly "
         f"that base: {_yn(scope['wave18_head_is_the_exact_merge_base'])}. The range has "
         f"{scope['range_commits']} commits, {scope['range_merge_commits']} merges, "
         f"{scope['range_files_changed_by_numstat']} files changed, {scope['range_insertions']} insertions and "
         f"{scope['range_deletions']} deletions. `ready` means: {scope['ready_means']}. It does not mean: "
         + "; ".join(scope["ready_does_not_mean"]) + "."), "",
        "## 2. Hosted evidence, exact green head and portable red intermediate", "",
        (f"Green run {green['run_id']} is listed `{green['run_as_listed']['status']}`/"
         f"`{green['run_as_listed']['conclusion']}`, updated `{green['run_as_listed']['updated_at']}`. "
         f"Artifact tiers: {_codes(green['artifact_tiers'])}. Every artifact digest matches the zip downloaded: "
         f"{_yn(green['every_unexpired_artifact_digest_matches_the_downloaded_zip'])}; every observed receipt is "
         f"stored byte-for-byte: {_yn(green['every_observed_receipt_is_stored_byte_for_byte'])}. Full tier: "
         f"{gft.get('collected')} collected, {gft.get('passed')} passed, {gft.get('failed')} failed, "
         f"{gft.get('errors')} errors, {gft.get('skipped')} skipped. Extended tier: {get.get('collected')} "
         f"collected, {get.get('passed')} passed, {get.get('skipped')} skipped. Boundary: {green['boundary']}"), "",
        (f"Red intermediate run {red['run_id']} of `{red['expected_commit']}` is listed "
         f"`{red['run_as_listed']['status']}`/`{red['run_as_listed']['conclusion']}`. Its receipts are stored "
         f"byte-for-byte: {_yn(red['every_observed_receipt_is_stored_byte_for_byte'])}; full-tier failing tests: "
         f"{rft.get('failed')} and errors: {rft.get('errors')}. The failing-test set is identical across tiers: "
         f"{_yn(red['failing_test_set_is_identical_across_stored_tiers'])}; ENOSPC/no-space rows: "
         f"{red['failure_messages_with_enospc_or_no_space_left']} of {red['failure_message_rows']}. "
         f"This is portable red evidence, not validation."), "",
        "## 3. Generated fixed points and the release-source ancestor", "",
        (f"The arXiv fixed point holds: {_yn(fp['arxiv_byte_fixed_point_holds'])} with "
         f"{fp['arxiv_mutation_rows']} mutation rows all passing: {_yn(fp['arxiv_mutation_rows_all_pass'])}. "
         f"Preflight statuses: " + ", ".join(f"`{k}`={v}" for k, v in fp["preflight_status_counts"].items())
         + f". The Hugging Face cascade fixed point holds: {_yn(fp['hf_cascade_fixed_point'])}; manual hash edits: "
         f"{fp['hf_manual_hash_edits']}; offline attack rows holding: {fp['hf_offline_attack_rows_holding']} of "
         f"{fp['hf_offline_attack_rows']}. {fp['reading']}"), "",
        (f"The release source commit is `{fp['release_source_commit']}`, not the audited head. It is an ancestor: "
         f"{_yn(fp['release_source_is_an_ancestor_of_the_audited_head'])}; non-layer paths changed from it to the "
         f"audited head: {_codes(fp['non_layer_paths_changed_from_release_source_to_audited_head'])}; paper paths "
         f"other than the preflight changed: {_codes(fp['paper_paths_other_than_the_preflight_changed'])}."), "",
        "## 4. Closure, container and lane-tier debt", "",
        (f"Slot receipts at the audited head are stale moved wave-16 receipts: "
         f"{_yn(closure['slot_receipts_are_stale_moved_wave16_receipts'])}. The generic `RELEASE_CLOSURE.json` "
         f"has verdict `{closure['release_closure_verdict']}` but source commit "
         f"`{closure['release_closure_source_commit']}`, so it is not wave-19 closure evidence. Wave-17 closing "
         f"record present: {_yn(closure['wave17_closing_record_present'])}; outcome present: "
         f"{_yn(closure['wave17_closing_outcome_present'])}. {closure['reading']}"), "",
        (f"Execution packets: {cont['packet_count']} at `{cont['packet_reference_commit']}`, state "
         f"`{cont['packet_execution_state']}`. Lane targets: {cont['lane_targets']}; worker-only total "
         f"{cont['worker_only_total']} ({cont['worker_only_checks']} checks, {cont['worker_only_non_checks']} "
         f"non-checks). Closed-wave state `{cont['closedwave_state']}`; awaiting targets: "
         f"{_codes(cont['closedwave_awaiting_targets'])}. {cont['reading']}"), "",
        "## 5. Frozen inputs, scientific claims and owner evidence", "",
        (f"Frozen paths changed in the wave-19 range: {_codes(frozen['frozen_changed_between_wave18_and_wave19_heads'])}; "
         f"sealed inputs changed: {_codes(frozen['sealed_inputs_changed_in_wave19_range'])}; registered analysis files "
         f"unchanged: {_yn(frozen['no_registered_result_moved_in_wave19'])}. Decision log numstat: "
         f"+{frozen['decision_log_added_lines_in_wave19_range']}/-{frozen['decision_log_deleted_lines_in_wave19_range']}; "
         f"last decision at the audited head `{frozen['last_decision_at_audited_head']}`. Frozen paths changed by this "
         f"lane: {_codes(frozen['frozen_changed_from_audited_head_to_this_head'])}."), "",
        (f"Owner items not decided: {owner['owner_items_not_decided']} of {owner['owner_item_count']}; owner-decision "
         f"files present: {_codes(owner['owner_decision_files_present_at_audited_head'])}; HF uploaded: "
         f"{owner['hf_uploaded']}; upload receipt present: {_yn(owner['hf_upload_receipt_present'])}. In the committed "
         f"remote reading the branch head is the audited head: {_yn(remote['branch_head_is_audited_head'])}; open pull "
         f"requests: {remote['open_pull_requests']}; tags: {_codes(remote['tag_refs'])}. {owner['reading']}"), "",
        "## 6. Corrections made here", "",
        (f"The workflow mapping is `fresh-clone`→`{corr['workflow_job_tier_mapping_at_the_audited_head']['fresh-clone']}` "
         f"and `fresh-clone-tex`→`{corr['workflow_job_tier_mapping_at_the_audited_head']['fresh-clone-tex']}`. "
         f"Green observation stored: {_yn(corr['green_final_observation_stored'])}; red observation stored: "
         f"{_yn(corr['red_intermediate_observation_stored'])}; red receipts portable: "
         f"{_yn(corr['red_intermediate_is_portable_in_this_tree'])}. {corr['external_report_boundary']}"), "",
        "## 7. Findings", "",
        "| finding | severity | state | closed here |", "|---|---|---|---|",
    ]
    for x in rec["findings"]:
        lines.append(f"| `{x['id']}` | `{x['severity']}` | {x['state']} | {_yn(x['closed_here'])} |")
    return "\n".join(lines) + "\n"


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def check(root: Path = ROOT) -> tuple[list[str], dict]:
    bad: list[str] = []
    if not (root / RECORD).is_file() or not (root / DOC).is_file():
        return [f"{RECORD} or {DOC} is absent"], {}
    rec = json.loads((root / RECORD).read_text())
    now = build(root)
    if rec != now:
        keys = sorted(k for k in now if rec.get(k) != now.get(k))
        bad.append(f"{RECORD} is not what the script builds now (sections: {', '.join(keys)})")
    if (root / DOC).read_text() != render(rec):
        bad.append(f"{DOC} is not the rendering of {RECORD}")
    green = now["hosted_green_final_head_evidence"]
    red = now["hosted_red_intermediate_evidence"]
    if green["run_as_listed"]["status"] != "completed" or green["run_as_listed"]["conclusion"] != "success":
        bad.append("the final hosted run is not completed/success in the committed observation")
    if green["artifact_tiers"] != ["extended", "full"]:
        bad.append("the final hosted evidence does not have exactly the extended and full receipt tiers")
    if not green["every_unexpired_artifact_digest_matches_the_downloaded_zip"]:
        bad.append("a green artifact digest is not the SHA-256 of the zip downloaded")
    if not green["every_observed_receipt_is_stored_byte_for_byte"]:
        bad.append("a green hosted validation receipt is not stored byte-for-byte")
    if not green["every_receipt_is_of_the_expected_commit"]:
        bad.append("a green hosted receipt is not of the audited final head")
    if red["run_as_listed"]["conclusion"] != "failure":
        bad.append("the intermediate wave-19 run is not stored as red evidence")
    if not red["every_observed_receipt_is_stored_byte_for_byte"]:
        bad.append("the red intermediate hosted receipts are not portable byte-for-byte")
    fp = now["generated_evidence_fixedpoints"]
    if not fp["arxiv_byte_fixed_point_holds"] or not fp["arxiv_mutation_rows_all_pass"]:
        bad.append("the arXiv fixed point or its mutation controls no longer read as holding at the audited head")
    if not fp["hf_cascade_fixed_point"] or fp["hf_manual_hash_edits"] != 0:
        bad.append("the Hugging Face cascade no longer reads as a manual-edit-free fixed point")
    if not fp["ancestor_source_distinction_is_machine_visible"]:
        bad.append("the release-source ancestor distinction is no longer machine-visible")
    closure = now["closure_debt"]
    if not closure["slot_receipts_are_stale_moved_wave16_receipts"]:
        bad.append("the wave-19 slot receipts no longer read as stale moved wave-16 receipts; rebuild the audit")
    if closure["wave17_closing_record_present"] or closure["wave17_closing_outcome_present"]:
        bad.append("a wave-17 closure artifact appeared at the audited head; rebuild the audit rather than silently current")
    frozen = now["scientific_and_frozen_boundary"]
    if not frozen["frozen_compliant_in_wave19_range"] or not frozen["sealed_inputs_clean_in_wave19_range"]:
        bad.append("the audited wave-19 range moved a frozen file or sealed input")
    if not frozen["frozen_compliant_in_this_lane"]:
        bad.append("this lane changed a frozen file or sealed input")
    owner = now["owner_evidence"]
    if owner["owner_items_not_decided"] != owner["owner_item_count"] or owner["owner_decision_files_present_at_audited_head"]:
        bad.append("an owner decision appeared; this audit must be rebuilt rather than silently current")
    corr = now["corrections_in_this_lane"]
    if not corr["correct_mapping_is_machine_readable"]:
        bad.append("the workflow job/tier mapping no longer refutes the inverted-label reading")
    return bad, now


def observe(root: Path = ROOT) -> int:
    destinations = [root / GREEN_OBS, root / RED_OBS]
    destinations += [root / receipt_file(kind, tier)
                     for kind in ("green", "red") for tier in ("extended", "full")]
    existing = [str(p.relative_to(root)) for p in destinations if p.exists()]
    if existing:
        print(f"w19 audit: observation files exist ({', '.join(existing)}); an observation is made once",
              file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("w19 audit: GITHUB_TOKEN is not set; nothing read, nothing written", file=sys.stderr)
        return 2

    def get(url: str, *, auth: bool = True) -> bytes:
        headers = {"Accept": "application/vnd.github+json"}
        if auth:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, headers=headers)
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

    branch = api(f"/repos/{REPOSITORY}/branches/{urllib.parse.quote(BRANCH, safe='')}")
    tags = api(f"/repos/{REPOSITORY}/git/refs/tags?per_page=100")
    pulls = api(f"/repos/{REPOSITORY}/pulls?state=open&per_page=100")
    hf_raw = json.loads(get("https://huggingface.co/api/datasets/caiotheodoro/malha-benchmark", auth=False))
    hf_tags = sorted((x.get("id") or x.get("name")) if isinstance(x, dict) else str(x)
                     for x in hf_raw.get("tags") or [])
    remote = {
        "branch_head": ((branch.get("commit") or {}).get("sha")),
        "branch_name": branch.get("name"),
        "tag_refs": sorted(x.get("ref") for x in tags),
        "open_pull_requests": len(pulls),
        "open_pull_request_numbers": sorted(x.get("number") for x in pulls),
        "huggingface_dataset": {
            "id": hf_raw.get("id"), "sha": hf_raw.get("sha"),
            "last_modified": hf_raw.get("lastModified"), "private": hf_raw.get("private"),
            "tags": hf_tags, "v22_exploratory_tag_present": "v2.2-exploratory" in hf_tags,
        },
        "arxiv_submission_surface": "not queried; absence of submission evidence in the repository is not proof of absence on arXiv",
    }
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    green, green_receipts = collect_run(api, download, now, remote, kind="green",
                                        commit=AUDITED_HEAD, run_id=GREEN_RUN_ID)
    red, red_receipts = collect_run(api, download, now, remote, kind="red",
                                    commit=RED_INTERMEDIATE_HEAD, run_id=RED_RUN_ID)
    for kind, receipts in (("green", green_receipts), ("red", red_receipts)):
        if sorted(receipts) != ["extended", "full"]:
            raise ValueError(f"{kind} run receipt tiers are {sorted(receipts)}, not extended/full")
    outdir = root / RECEIPT_DIR
    outdir.mkdir(parents=True, exist_ok=True)
    for rel, obj in ((GREEN_OBS, green), (RED_OBS, red)):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
        print("w19 audit: wrote", rel)
    for kind, receipts in (("green", green_receipts), ("red", red_receipts)):
        for tier, raw in sorted(receipts.items()):
            rel = receipt_file(kind, tier)
            (root / rel).write_bytes(raw)
            print("w19 audit: wrote", rel)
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
            print(f"w19 audit: wrote {RECORD} and {DOC}")
        else:
            print(dumps(rec), end="")
        return 0
    bad, _ = check()
    for x in bad:
        print(f"w19 audit: FAIL ({x})", file=sys.stderr)
    if bad:
        return 1
    print("w19 audit: ok (record current, hosted evidence portable, readiness scope and open debts explicit)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
