"""Intake for the branch-scoped push-triggered hosted container sample (D321).

    uv run python scripts/hosted_container_push_execution.py collect --run-id ID
    uv run python scripts/hosted_container_push_execution.py write
    uv run python scripts/hosted_container_push_execution.py check

`collect` is the only network/download command. It reads one completed GitHub
Actions run, downloads the exact uploaded artifact, installs the receipt under
its evidence name, and pins selected API observations. `write` and `check` are
offline. The preserved evidence is exact-commit, sample-scope, GitHub-hosted
container evidence only: not full-pool evidence, not third-party execution,
and not evidence for a later commit.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D321"
LANE = "HEAVY_ALLOWED-container-hosted-thirdparty-reproduction"
BRANCH = "hillclimb/w24/malha-HEAVY_ALLOWED-container-hosted-thirdparty-reproduction"
REF = f"refs/heads/{BRANCH}"
REPOSITORY = "caiotheodoro/malha"
WORKFLOW_REL = ".github/workflows/repro-pool-container-w24-worker.yml"
JOB_NAME = "hosted-container-sample"
OUT_DIR = ROOT / "results" / "repro" / "pool_env" / "hosted_container_w24_sample"
RUN_OBS = OUT_DIR / "RUN_OBSERVATION.json"
JOB_OBS = OUT_DIR / "JOB_OBSERVATION.json"
ARTIFACT_OBS = OUT_DIR / "ARTIFACT_OBSERVATION.json"
BINDING = OUT_DIR / "HOSTED_CONTAINER_BINDING.json"
README = OUT_DIR / "README.md"
RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w24_hosted_sample.json"
SCHEMA_OBS = "malha.hosted_container_push_api_observation/1"
SCHEMA_BINDING = "malha.hosted_container_push_execution/1"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("repro_pool_container_for_push_execution", ROOT / "scripts" / "repro_pool_container.py")
V = _load("repro_pool_evidence_for_push_execution", ROOT / "scripts" / "repro_pool_evidence.py")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(*args: str, binary: bool = False):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    if r.returncode != 0:
        return None
    return r.stdout if binary else r.stdout.decode().strip()


def at_commit(commit: str, rel: str) -> bytes | None:
    return git("show", f"{commit}:{rel}", binary=True)


def gh_json(endpoint: str) -> tuple[dict, str]:
    r = subprocess.run(["gh", "api", endpoint], capture_output=True, check=False)
    if r.returncode != 0:
        raise SystemExit("gh api failed for " + endpoint + ": " + r.stderr.decode(errors="replace").strip())
    raw = r.stdout
    try:
        return json.loads(raw.decode()), sha256_bytes(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"gh api returned non-JSON for {endpoint}: {exc}")


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def privacy_sanitized(obj):
    """Redact e-mail addresses while keeping the API fields needed for binding."""
    if isinstance(obj, str):
        return EMAIL_RE.sub("[redacted-email]", obj)
    if isinstance(obj, list):
        return [privacy_sanitized(x) for x in obj]
    if isinstance(obj, dict):
        return {k: privacy_sanitized(v) for k, v in obj.items()}
    return obj


def write_observation(path: Path, endpoint: str) -> None:
    obj, raw_sha = gh_json(endpoint)
    obs = {
        "schema": SCHEMA_OBS,
        "what": "one pinned read-only GitHub Actions API observation used as intake corroboration",
        "observed_at_utc": utcnow(),
        "endpoint": endpoint,
        "method": "GET",
        "response_sha256": raw_sha,
        "response_json_redaction": "e-mail addresses in response_json are redacted; response_sha256 is the unredacted raw API response hash",
        "response_json": privacy_sanitized(obj),
        "observer_boundary": {
            "workflow_dispatched": False,
            "remote_written": False,
            "artifact_downloaded_by_this_call": False,
            "mutable_remote_point_in_time": True,
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json_text(obs))


def artifact_name(commit: str, run_id: str) -> str:
    return f"w24-worker-container-sample-receipt-{commit}-{run_id}"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def observation_payload(path: Path) -> dict:
    return load_json(path).get("response_json") or {}


def binding_inputs() -> tuple[dict, dict, dict, dict]:
    return (load_json(RECEIPT), observation_payload(RUN_OBS), observation_payload(JOB_OBS),
            observation_payload(ARTIFACT_OBS))


def build_binding() -> dict:
    receipt, run, jobs, artifacts = binding_inputs()
    gh = ((receipt.get("runner") or {}).get("github") or {})
    commit = str(receipt.get("git_commit"))
    run_id = str(run.get("id") or gh.get("GITHUB_RUN_ID") or "")
    artifact = artifact_name(commit, run_id)
    workflow_bytes = at_commit(commit, WORKFLOW_REL)
    job_rows = jobs.get("jobs") or []
    job = next((j for j in job_rows if j.get("name") == JOB_NAME), job_rows[0] if job_rows else {})
    artifact_rows = artifacts.get("artifacts") or []
    artifact_row = next((x for x in artifact_rows if x.get("name") == artifact), {})
    inner = (receipt.get("inner_receipt") or {}).get("pool_check") or {}
    report = inner.get("report") or {}
    input_changes_w23 = V.input_changes(commit, "811a912bd6594648034bf5be738e4c2973ff6bb4")
    return {
        "schema": SCHEMA_BINDING,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline binding of one preserved GitHub-hosted exact-commit sample container receipt to the read-only Actions run observations that corroborate it",
        "generator": {"path": "scripts/hosted_container_push_execution.py",
                      "sha256": sha256_file(ROOT / "scripts" / "hosted_container_push_execution.py")},
        "execution_reference": {
            "label": "wave-24 worker push-trigger commit",
            "commit": commit,
            "tree": receipt.get("git_tree"),
            "branch": BRANCH,
            "workflow_path": WORKFLOW_REL,
            "workflow_sha256_at_receipt_commit": sha256_bytes(workflow_bytes) if workflow_bytes else None,
        },
        "actions_observation": {
            "run_observation_path": str(RUN_OBS.relative_to(ROOT)),
            "run_observation_sha256": sha256_file(RUN_OBS),
            "job_observation_path": str(JOB_OBS.relative_to(ROOT)),
            "job_observation_sha256": sha256_file(JOB_OBS),
            "run_id": run.get("id"),
            "run_attempt": run.get("run_attempt"),
            "event": run.get("event"),
            "status": run.get("status"),
            "conclusion": run.get("conclusion"),
            "head_branch": run.get("head_branch"),
            "head_sha": run.get("head_sha"),
            "workflow_name": run.get("name"),
            "workflow_path": run.get("path"),
            "html_url": run.get("html_url"),
            "created_at": run.get("created_at"),
            "updated_at": run.get("updated_at"),
            "job_name": job.get("name"),
            "job_conclusion": job.get("conclusion"),
            "job_started_at": job.get("started_at"),
            "job_completed_at": job.get("completed_at"),
            "artifact_observation_path": str(ARTIFACT_OBS.relative_to(ROOT)),
            "artifact_observation_sha256": sha256_file(ARTIFACT_OBS),
            "artifact_id": artifact_row.get("id"),
            "artifact_digest": artifact_row.get("digest"),
            "artifact_size_in_bytes": artifact_row.get("size_in_bytes"),
            "artifact_expired": artifact_row.get("expired"),
        },
        "artifact_intake": {
            "artifact_name": artifact,
            "uploaded_receipt_name": "hosted_container_receipt.json",
            "preserved_receipt_path": str(RECEIPT.relative_to(ROOT)),
            "preserved_receipt_sha256": sha256_file(RECEIPT),
            "receipt_recorded_utc": receipt.get("recorded_utc"),
        },
        "receipt_facts": {
            "outcome": receipt.get("outcome"),
            "pool_scope": receipt.get("pool_scope"),
            "runner_kind": (receipt.get("runner") or {}).get("kind"),
            "github_run_id": gh.get("GITHUB_RUN_ID"),
            "github_sha": gh.get("GITHUB_SHA"),
            "github_ref": gh.get("GITHUB_REF"),
            "github_workflow": gh.get("GITHUB_WORKFLOW"),
            "network": (receipt.get("run") or {}).get("network"),
            "cpus": (receipt.get("run") or {}).get("cpus"),
            "workers": (receipt.get("run") or {}).get("workers"),
            "image_id": (receipt.get("image") or {}).get("id"),
            "exact_inspected_image_reference": (receipt.get("run") or {}).get("image_reference") == (receipt.get("image") or {}).get("id"),
            "worlds_regenerated": inner.get("worlds_regenerated", 0),
            "worlds_matching": inner.get("worlds_matching", 0),
            "covers_all_selected_slices_in_full": report.get("covers_all_selected_slices_in_full"),
        },
        "portability_reading": {
            "input_changes_from_wave23_integrated_head": input_changes_w23,
            "wave23_input_current_when_empty_list": input_changes_w23 == [],
            "exact_wave23_integrated_head_execution": commit == "811a912bd6594648034bf5be738e4c2973ff6bb4",
            "exact_later_wave24_worker_commit_execution": True,
        },
        "classification": "github_api_observed_github_hosted_exact_commit_sample_container_reproduction_tracked",
        "counts_as": {
            "github_hosted_container_execution": True,
            "exact_receipt_commit_sample_container_reproduction": receipt.get("outcome") == "reproduced_sample",
            "one_machine_other_than_the_prior_shared_vm_execution": True,
            "full_pool_reproduction": False,
            "third_party_execution": False,
            "independent_operator_execution": False,
            "evidence_for_later_commits": False,
        },
        "evidence_boundary": {
            "sample_is_not_full_pool": True,
            "github_hosted_is_not_third_party": True,
            "api_observation_is_not_independent_attestation": True,
            "one_success_is_not_evidence_for_other_commits_or_machines": True,
            "local_one_machine_limits_preserved": True,
        },
        "reading": [
            "This is GitHub-hosted container execution evidence for the exact commit named by the receipt, corroborated by read-only Actions API observations.",
            "The run is sample-scoped and one-machine; it is not full-pool evidence and does not extend to later commits or other machines.",
            "It is other-machine evidence relative to the prior shared VM because GitHub hosted the runner, but it is not third-party or independent-operator evidence.",
            "When input_changes_from_wave23_integrated_head is empty, the measurement is wave23-input-current but remains not exact wave-23-head execution.",
        ],
    }


def render_md(binding: dict) -> str:
    f = binding["receipt_facts"]
    obs = binding["actions_observation"]
    counts = binding["counts_as"]
    return f"""# Hosted container sample execution binding

Generated by `scripts/hosted_container_push_execution.py`; do not edit by hand.

This artifact binds the preserved container receipt to read-only GitHub Actions
API observations. It is exact-commit, sample-scope, one-machine GitHub-hosted
container evidence only. It is not full-pool reproduction, third-party
execution, independent-operator execution, or evidence for a later commit.

| field | value |
|---|---|
| receipt commit | `{binding['execution_reference']['commit']}` |
| Actions run | `{obs['run_id']}` (`{obs['status']}`/`{obs['conclusion']}`) |
| workflow | `{obs['workflow_path']}` |
| outcome | `{f['outcome']}` |
| scope | `{f['pool_scope']}` |
| network | `{f['network']}` |
| workers | `{f['workers']}` |
| worlds matching | `{f['worlds_matching']}` of `{f['worlds_regenerated']}` |
| exact inspected image | `{str(f['exact_inspected_image_reference']).lower()}` |
| third-party execution | `{str(counts['third_party_execution']).lower()}` |
| full-pool reproduction | `{str(counts['full_pool_reproduction']).lower()}` |

The numeric world counts are read from the preserved receipt by the generator;
they are not independently transcribed here.
"""


def write_outputs() -> None:
    binding = build_binding()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BINDING.write_text(json_text(binding))
    README.write_text(render_md(binding))


def semantic_problems(binding: dict) -> list[str]:
    bad = []
    try:
        receipt, run, jobs, artifacts = binding_inputs()
    except (OSError, json.JSONDecodeError) as exc:
        return [f"evidence inputs cannot be read: {exc}"]
    if binding.get("schema") != SCHEMA_BINDING or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    facts = binding.get("receipt_facts") or {}
    counts = binding.get("counts_as") or {}
    boundary = binding.get("evidence_boundary") or {}
    commit = receipt.get("git_commit")
    gh = ((receipt.get("runner") or {}).get("github") or {})
    if receipt.get("outcome") != "reproduced_sample" or receipt.get("pool_scope") != "sample":
        bad.append("the preserved receipt is not a reproduced sample")
    if (receipt.get("runner") or {}).get("kind") != "github-actions":
        bad.append("the preserved receipt is not GitHub-hosted")
    if (receipt.get("run") or {}).get("network") != "none":
        bad.append("the container run does not record network none")
    if (receipt.get("run") or {}).get("workers") != 1:
        bad.append("the container run does not record the one-worker bound")
    if run.get("id") is None or str(run.get("id")) != str(gh.get("GITHUB_RUN_ID")):
        bad.append("the API run id does not match the self-reported receipt run id")
    if run.get("head_sha") != commit or gh.get("GITHUB_SHA") != commit:
        bad.append("the API or receipt commit metadata does not match the receipt commit")
    if run.get("head_branch") != BRANCH or gh.get("GITHUB_REF") != REF:
        bad.append("the hosted run is not bound to the exact worker branch ref")
    if run.get("event") != "push" or run.get("status") != "completed" or run.get("conclusion") != "success":
        bad.append("the Actions observation is not a completed successful push run")
    job_rows = jobs.get("jobs") or []
    job = next((j for j in job_rows if j.get("name") == JOB_NAME), {})
    if job.get("conclusion") != "success":
        bad.append("the hosted-container-sample job is not a success")
    if run.get("path") != WORKFLOW_REL:
        bad.append("the API observation names another workflow path")
    artifact_rows = artifacts.get("artifacts") or []
    expected_artifact = artifact_name(str(commit), str(run.get("id")))
    artifact_row = next((x for x in artifact_rows if x.get("name") == expected_artifact), None)
    if len(artifact_rows) != 1:
        bad.append("the artifact-list observation does not contain exactly one artifact")
    if artifact_row is None:
        bad.append("the artifact-list observation does not contain the exact uploaded artifact name")
    elif artifact_row.get("expired") is not False or not artifact_row.get("id"):
        bad.append("the exact artifact observation is expired or lacks an artifact id")
    elif not str(artifact_row.get("digest") or "").startswith("sha256:"):
        bad.append("the exact artifact observation lacks a sha256 digest")
    if facts.get("worlds_regenerated", 0) < 1 or facts.get("worlds_regenerated") != facts.get("worlds_matching"):
        bad.append("the binding does not show every regenerated sample world matching")
    for key, want in (
        ("github_hosted_container_execution", True),
        ("exact_receipt_commit_sample_container_reproduction", True),
        ("one_machine_other_than_the_prior_shared_vm_execution", True),
        ("full_pool_reproduction", False),
        ("third_party_execution", False),
        ("independent_operator_execution", False),
        ("evidence_for_later_commits", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    for key in ("sample_is_not_full_pool", "github_hosted_is_not_third_party",
                "api_observation_is_not_independent_attestation",
                "one_success_is_not_evidence_for_other_commits_or_machines",
                "local_one_machine_limits_preserved"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    bad += [f"container receipt: {x}" for x in C.receipt_problems(receipt)]
    repo_bad, _notes = C.repository_problems(receipt)
    bad += [f"container receipt against repository: {x}" for x in repo_bad]
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, name in ((RECEIPT, "preserved receipt"), (RUN_OBS, "run observation"),
                       (JOB_OBS, "job observation"), (ARTIFACT_OBS, "artifact observation"),
                       (BINDING, "binding"), (README, "README")):
        if not path.is_file():
            bad.append(f"missing {name} at {path.relative_to(ROOT)}")
    if bad:
        return bad
    try:
        expected = build_binding()
        got = load_json(BINDING)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return [f"the binding cannot be read or rebuilt: {exc}"]
    if got != expected:
        bad.append("HOSTED_CONTAINER_BINDING.json is not the deterministic rendering of the preserved inputs")
    if README.read_text() != render_md(expected):
        bad.append("README.md is not the deterministic rendering of the binding")
    bad += semantic_problems(expected)
    combined = "".join(p.read_text() for p in (RECEIPT, RUN_OBS, JOB_OBS, ARTIFACT_OBS, BINDING, README))
    if "/home/" in combined or "/Users/" in combined:
        bad.append("a hosted evidence artifact holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("a hosted evidence artifact holds an unredacted e-mail address")
    return sorted(set(bad))


def cmd_collect(a) -> int:
    if shutil.which("gh") is None:
        print("collect: gh is not on PATH", file=sys.stderr)
        return 3
    run_endpoint = f"repos/{REPOSITORY}/actions/runs/{a.run_id}"
    jobs_endpoint = f"repos/{REPOSITORY}/actions/runs/{a.run_id}/jobs"
    artifacts_endpoint = f"repos/{REPOSITORY}/actions/runs/{a.run_id}/artifacts"
    write_observation(RUN_OBS, run_endpoint)
    write_observation(JOB_OBS, jobs_endpoint)
    write_observation(ARTIFACT_OBS, artifacts_endpoint)
    run = observation_payload(RUN_OBS)
    commit = str(run.get("head_sha") or "")
    artifact = artifact_name(commit, str(a.run_id))
    with tempfile.TemporaryDirectory(prefix="malha_hosted_container_collect_") as td:
        r = subprocess.run(["gh", "run", "download", str(a.run_id), "--repo", REPOSITORY,
                            "--name", artifact, "--dir", td], capture_output=True, text=True, check=False)
        if r.returncode != 0:
            print("collect: exact artifact download failed: " + r.stderr.strip(), file=sys.stderr)
            return r.returncode
        receipts = sorted(Path(td).rglob("hosted_container_receipt.json"))
        if len(receipts) != 1:
            print(f"collect: expected exactly one uploaded receipt, found {len(receipts)}", file=sys.stderr)
            return 1
        RECEIPT.parent.mkdir(parents=True, exist_ok=True)
        RECEIPT.write_bytes(receipts[0].read_bytes())
    write_outputs()
    bad = artifact_problems()
    if bad:
        for x in bad:
            print("collect: installed evidence does not check: " + x, file=sys.stderr)
        return 1
    print(f"collect: installed {RECEIPT} and wrote {BINDING}; GitHub-hosted exact sample only, never third-party")
    return 0


def cmd_write(a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING} and {README}; no network, container or world run")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for x in bad:
        print(f"hosted_container_push_execution check: {x}", file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    facts = binding["receipt_facts"]
    print("hosted_container_push_execution check: ok: GitHub-hosted exact-commit sample "
          f"container evidence is bound ({facts['worlds_matching']} of {facts['worlds_regenerated']} "
          "worlds match); not full-pool or third-party evidence")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--run-id", required=True, type=int)
    c.set_defaults(fn=cmd_collect)
    w = sub.add_parser("write")
    w.set_defaults(fn=cmd_write)
    k = sub.add_parser("check")
    k.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
