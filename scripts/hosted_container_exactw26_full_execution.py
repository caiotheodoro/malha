"""Intake for exact wave-26 GitHub-hosted full-pool container evidence (D356).

    uv run python scripts/hosted_container_exactw26_full_execution.py collect --run-id ID
    uv run python scripts/hosted_container_exactw26_full_execution.py write
    uv run python scripts/hosted_container_exactw26_full_execution.py check

`collect` is the only network/download command. It reads one completed GitHub
Actions run, downloads the exact uploaded artifact, installs the receipt under
its evidence name, and pins selected API observations. `write` and `check` are
offline. The preserved evidence is exact-wave-26-commit, full-pool-scope,
one-machine GitHub-hosted container evidence only. It is not third-party,
independent-operator, arbitrary-machine, wave-25-exact, later-commit, or
whole-repository validation evidence.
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
DECISION = "D356"
LANE = "HEAVY_ALLOWED-container-exactw26-fullpool-reproduction"
BRANCH = "hillclimb/w27/malha-HEAVY_ALLOWED-container-exactw26-fullpool-reproduction"
REF = f"refs/heads/{BRANCH}"
REPOSITORY = "caiotheodoro/malha"
W25_INTEGRATED_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
W26_INTEGRATED_HEAD = "537ea1fefc3de9433682fb43659dba851e30799f"
WORKFLOW_REL = ".github/workflows/repro-pool-container-w27-exactw26-full.yml"
JOB_NAME = "hosted-container-exactw26-full"
OUT_DIR = ROOT / "results" / "repro" / "pool_env" / "hosted_container_w27_exactw26_full"
RUN_OBS = OUT_DIR / "RUN_OBSERVATION.json"
JOB_OBS = OUT_DIR / "JOB_OBSERVATION.json"
ARTIFACT_OBS = OUT_DIR / "ARTIFACT_OBSERVATION.json"
BINDING = OUT_DIR / "HOSTED_CONTAINER_EXACTW26_FULL_BINDING.json"
README = OUT_DIR / "README.md"
RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w26_hosted_full.json"
W22_RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w22_operator_full.json"
SCHEMA_OBS = "malha.hosted_container_exactw26_full_api_observation/1"
SCHEMA_BINDING = "malha.hosted_container_exactw26_full_execution/1"
HARNESS_REL = "scripts/repro_pool_container.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("repro_pool_container_for_exactw26_full", ROOT / "scripts" / "repro_pool_container.py")
V = _load("repro_pool_evidence_for_exactw26_full", ROOT / "scripts" / "repro_pool_evidence.py")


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
    if not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
        return None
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
    return f"w27-exactw26-container-full-receipt-{commit}-{run_id}"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def observation_payload(path: Path) -> dict:
    return load_json(path).get("response_json") or {}


def binding_inputs() -> tuple[dict, dict, dict, dict]:
    return (load_json(RECEIPT), observation_payload(RUN_OBS), observation_payload(JOB_OBS),
            observation_payload(ARTIFACT_OBS))


def is_ancestor(ancestor: str, descendant: str) -> bool | None:
    if not (re.fullmatch(r"[0-9a-f]{40}", ancestor or "") and re.fullmatch(r"[0-9a-f]{40}", descendant or "")):
        return None
    r = subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", ancestor, descendant],
                       capture_output=True, check=False)
    if r.returncode not in (0, 1):
        return None
    return r.returncode == 0


def build_binding() -> dict:
    receipt, run, jobs, artifacts = binding_inputs()
    gh = ((receipt.get("runner") or {}).get("github") or {})
    reproduction_commit = str(receipt.get("git_commit"))
    trigger_commit = str(run.get("head_sha") or gh.get("GITHUB_SHA") or "")
    run_id = str(run.get("id") or gh.get("GITHUB_RUN_ID") or "")
    artifact = artifact_name(reproduction_commit, run_id)
    workflow_bytes = at_commit(trigger_commit, WORKFLOW_REL)
    harness_bytes = at_commit(reproduction_commit, HARNESS_REL)
    job_rows = jobs.get("jobs") or []
    job = next((j for j in job_rows if j.get("name") == JOB_NAME), job_rows[0] if job_rows else {})
    artifact_rows = artifacts.get("artifacts") or []
    artifact_row = next((x for x in artifact_rows if x.get("name") == artifact), {})
    inner = (receipt.get("inner_receipt") or {}).get("pool_check") or {}
    report = inner.get("report") or {}
    input_changes_w25 = V.input_changes(reproduction_commit, W25_INTEGRATED_HEAD)
    input_changes_trigger = V.input_changes(reproduction_commit, trigger_commit)
    reproduced_full = receipt.get("outcome") == "reproduced_full" and receipt.get("pool_scope") == "full"
    exact_w26 = reproduction_commit == W26_INTEGRATED_HEAD
    return {
        "schema": SCHEMA_BINDING,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline binding of one preserved GitHub-hosted exact-wave-26 full-pool container receipt to the read-only Actions run observations that corroborate it",
        "generator": {"path": "scripts/hosted_container_exactw26_full_execution.py",
                      "sha256": sha256_file(ROOT / "scripts" / "hosted_container_exactw26_full_execution.py")},
        "execution_reference": {
            "label": "wave-27 worker push trigger reproducing the exact wave-26 integrated head",
            "reproduction_commit": reproduction_commit,
            "reproduction_tree": receipt.get("git_tree"),
            "wave26_integrated_head": W26_INTEGRATED_HEAD,
            "actions_trigger_commit": trigger_commit,
            "trigger_descends_from_reproduction_commit": is_ancestor(reproduction_commit, trigger_commit),
            "branch": BRANCH,
            "workflow_path": WORKFLOW_REL,
            "workflow_sha256_at_trigger_commit": sha256_bytes(workflow_bytes) if workflow_bytes else None,
            "harness_path": HARNESS_REL,
            "harness_sha256_at_reproduction_commit": sha256_bytes(harness_bytes) if harness_bytes else None,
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
            "harness_script_sha256": receipt.get("harness_script_sha256"),
            "worlds_regenerated": inner.get("worlds_regenerated", 0),
            "worlds_matching": inner.get("worlds_matching", 0),
            "covers_all_selected_slices_in_full": report.get("covers_all_selected_slices_in_full"),
        },
        "wave22_full_pool_receipt_boundary": {
            "path": str(W22_RECEIPT.relative_to(ROOT)),
            "sha256": sha256_file(W22_RECEIPT),
            "git_commit": (w22 := load_json(W22_RECEIPT)).get("git_commit"),
            "outcome": w22.get("outcome"),
            "pool_scope": w22.get("pool_scope"),
            "runner_kind": (w22.get("runner") or {}).get("kind"),
            "github_metadata": (w22.get("runner") or {}).get("github"),
            "network": (w22.get("run") or {}).get("network"),
            "cpus": (w22.get("run") or {}).get("cpus"),
            "workers": (w22.get("run") or {}).get("workers"),
            "self_reported_one_machine_local_evidence": True,
            "upgraded_or_reexecuted_by_this_wave26_receipt": False,
        },
        "portability_reading": {
            "input_changes_from_wave25_integrated_head": input_changes_w25,
            "wave25_input_current_when_empty_list": input_changes_w25 == [],
            "input_changes_from_reproduction_commit_to_trigger_commit": input_changes_trigger,
            "trigger_input_current_when_empty_list": input_changes_trigger == [],
            "exact_wave25_integrated_head_execution": reproduction_commit == W25_INTEGRATED_HEAD,
            "exact_wave26_integrated_head_execution": exact_w26,
        },
        "classification": "github_api_observed_github_hosted_exact_wave26_full_container_reproduction_tracked",
        "counts_as": {
            "github_hosted_container_execution": True,
            "exact_wave26_integrated_head_full_pool_container_reproduction": exact_w26 and reproduced_full,
            "full_pool_reproduction": reproduced_full,
            "one_machine_other_than_the_prior_shared_vm_execution": True,
            "third_party_execution": False,
            "independent_operator_execution": False,
            "arbitrary_machine_execution": False,
            "exact_wave25_integrated_head_execution": reproduction_commit == W25_INTEGRATED_HEAD,
            "evidence_for_later_commits": False,
            "whole_repository_validation": False,
        },
        "evidence_boundary": {
            "github_hosted_is_not_third_party": True,
            "api_observation_is_not_independent_attestation": True,
            "one_success_is_not_evidence_for_other_commits_or_machines": True,
            "one_github_machine_is_not_arbitrary_machine_evidence": True,
            "full_pool_reproduction_is_not_whole_repository_validation": True,
            "trigger_commit_is_not_the_reproduction_commit": True,
        },
        "reading": [
            "This is GitHub-hosted full-pool container execution evidence for the exact wave-26 integrated head named by the receipt, corroborated by read-only Actions API observations.",
            "The workflow was triggered by a later wave-27 worker commit; the container image and regenerated worlds are bound to the exact wave-26 reproduction commit checked out by the workflow.",
            "The run is one GitHub-hosted machine and one image. It is not third-party, independent-operator or arbitrary-machine evidence and does not extend to later commits or other machines.",
            "Full-pool reproduction means the selected pool worlds regenerated to the committed hashes; it is not a claim that the wave-26 head passes the whole repository validation suite.",
            "When input_changes_from_wave25_integrated_head is empty, the measurement is wave25-input-current but remains not exact wave-25-head execution.",
            "The older wave-22 full-pool receipt remains self-reported one-machine local evidence; this hosted wave-26 row does not upgrade, reexecute or replace it.",
        ],
    }


def render_md(binding: dict) -> str:
    f = binding["receipt_facts"]
    obs = binding["actions_observation"]
    ref = binding["execution_reference"]
    counts = binding["counts_as"]
    return f"""# Hosted exact wave-26 full-pool container execution binding

Generated by `scripts/hosted_container_exactw26_full_execution.py`; do not edit by hand.

This artifact binds the preserved container receipt to read-only GitHub Actions
API observations. It is exact-wave-26-commit, full-pool-scope, one-machine
GitHub-hosted container evidence only. It is not third-party execution,
independent-operator execution, arbitrary-machine evidence, wave-25-exact
execution, evidence for a later commit, or whole-repository validation.

| field | value |
|---|---|
| reproduction commit | `{ref['reproduction_commit']}` |
| Actions trigger commit | `{ref['actions_trigger_commit']}` |
| Actions run | `{obs['run_id']}` (`{obs['status']}`/`{obs['conclusion']}`) |
| workflow | `{obs['workflow_path']}` |
| outcome | `{f['outcome']}` |
| scope | `{f['pool_scope']}` |
| network | `{f['network']}` |
| workers | `{f['workers']}` |
| worlds matching | `{f['worlds_matching']}` of `{f['worlds_regenerated']}` |
| exact inspected image | `{str(f['exact_inspected_image_reference']).lower()}` |
| full-pool reproduction | `{str(counts['full_pool_reproduction']).lower()}` |
| third-party execution | `{str(counts['third_party_execution']).lower()}` |
| independent-operator execution | `{str(counts['independent_operator_execution']).lower()}` |
| arbitrary-machine execution | `{str(counts['arbitrary_machine_execution']).lower()}` |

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
    ref = binding.get("execution_reference") or {}
    commit = receipt.get("git_commit")
    trigger = run.get("head_sha")
    gh = ((receipt.get("runner") or {}).get("github") or {})
    if commit != W26_INTEGRATED_HEAD:
        bad.append("the preserved receipt is not for the exact wave-26 integrated head")
    if receipt.get("outcome") != "reproduced_full" or receipt.get("pool_scope") != "full":
        bad.append("the preserved receipt is not a reproduced full-pool run")
    if (receipt.get("runner") or {}).get("kind") != "github-actions":
        bad.append("the preserved receipt is not GitHub-hosted")
    if (receipt.get("run") or {}).get("network") != "none":
        bad.append("the container run does not record network none")
    if (receipt.get("run") or {}).get("workers") != 1:
        bad.append("the container run does not record the one-worker bound")
    if (receipt.get("run") or {}).get("cpus") != 2:
        bad.append("the container run does not record the two-CPU bound")
    if run.get("id") is None or str(run.get("id")) != str(gh.get("GITHUB_RUN_ID")):
        bad.append("the API run id does not match the self-reported receipt run id")
    if not trigger or gh.get("GITHUB_SHA") != trigger:
        bad.append("the API trigger commit and the self-reported Actions sha disagree")
    if trigger == commit:
        bad.append("the trigger commit is the reproduction commit, contrary to the exact-checkout design")
    if ref.get("reproduction_commit") != commit or ref.get("actions_trigger_commit") != trigger:
        bad.append("the binding does not keep reproduction and trigger commits distinct and correct")
    if ref.get("trigger_descends_from_reproduction_commit") is not True:
        bad.append("the trigger commit is not observed as a descendant of the exact wave-26 reproduction commit")
    harness_bytes = at_commit(str(commit), HARNESS_REL)
    harness_sha = sha256_bytes(harness_bytes) if harness_bytes else None
    if not harness_sha or receipt.get("harness_script_sha256") != harness_sha:
        bad.append("the receipt harness hash is not the harness hash at the exact reproduction commit")
    if ref.get("harness_sha256_at_reproduction_commit") != harness_sha:
        bad.append("the binding harness hash is not the harness hash at the exact reproduction commit")
    if not ref.get("workflow_sha256_at_trigger_commit"):
        bad.append("the workflow file is not pinned at the trigger commit")
    if run.get("head_branch") != BRANCH or gh.get("GITHUB_REF") != REF:
        bad.append("the hosted run is not bound to the exact worker branch ref")
    if run.get("event") != "push" or run.get("status") != "completed" or run.get("conclusion") != "success":
        bad.append("the Actions observation is not a completed successful push run")
    job_rows = jobs.get("jobs") or []
    job = next((j for j in job_rows if j.get("name") == JOB_NAME), {})
    if job.get("conclusion") != "success":
        bad.append("the hosted-container-exactw26-full job is not a success")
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
    elif (artifact_row.get("workflow_run") or {}).get("id") != run.get("id"):
        bad.append("the exact artifact observation belongs to another workflow run")
    elif (artifact_row.get("workflow_run") or {}).get("head_sha") != trigger:
        bad.append("the exact artifact observation belongs to another trigger commit")
    elif (artifact_row.get("workflow_run") or {}).get("head_branch") != BRANCH:
        bad.append("the exact artifact observation belongs to another branch")
    if facts.get("worlds_regenerated", 0) < 1 or facts.get("worlds_regenerated") != facts.get("worlds_matching"):
        bad.append("the binding does not show every regenerated full-pool world matching")
    if facts.get("covers_all_selected_slices_in_full") is not True:
        bad.append("the binding does not show full coverage of every selected slice")
    try:
        w22 = load_json(W22_RECEIPT)
    except (OSError, json.JSONDecodeError):
        w22 = {}
    w22b = binding.get("wave22_full_pool_receipt_boundary") or {}
    if w22b.get("path") != str(W22_RECEIPT.relative_to(ROOT)) or w22b.get("sha256") != sha256_file(W22_RECEIPT):
        bad.append("the binding does not pin the wave-22 full-pool receipt path and bytes")
    if w22b.get("git_commit") != w22.get("git_commit") or w22b.get("outcome") != "reproduced_full" or w22b.get("pool_scope") != "full":
        bad.append("the binding does not keep the wave-22 receipt a full-pool receipt of its own commit")
    if w22b.get("runner_kind") != "local" or w22b.get("github_metadata") is not None:
        bad.append("the binding does not keep the wave-22 full-pool receipt self-reported local rather than hosted")
    if w22b.get("self_reported_one_machine_local_evidence") is not True or w22b.get("upgraded_or_reexecuted_by_this_wave26_receipt") is not False:
        bad.append("the binding does not keep the wave-22 local receipt unupgraded by the wave-26 hosted row")
    for key, want in (
        ("github_hosted_container_execution", True),
        ("exact_wave26_integrated_head_full_pool_container_reproduction", True),
        ("full_pool_reproduction", True),
        ("one_machine_other_than_the_prior_shared_vm_execution", True),
        ("third_party_execution", False),
        ("independent_operator_execution", False),
        ("arbitrary_machine_execution", False),
        ("exact_wave25_integrated_head_execution", False),
        ("evidence_for_later_commits", False),
        ("whole_repository_validation", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    for key in ("github_hosted_is_not_third_party", "api_observation_is_not_independent_attestation",
                "one_success_is_not_evidence_for_other_commits_or_machines",
                "one_github_machine_is_not_arbitrary_machine_evidence",
                "full_pool_reproduction_is_not_whole_repository_validation",
                "trigger_commit_is_not_the_reproduction_commit"):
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
        bad.append("HOSTED_CONTAINER_EXACTW26_FULL_BINDING.json is not the deterministic rendering of the preserved inputs")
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
    artifact = artifact_name(W26_INTEGRATED_HEAD, str(a.run_id))
    with tempfile.TemporaryDirectory(prefix="malha_exactw26_full_collect_") as td:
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
    print(f"collect: installed {RECEIPT} and wrote {BINDING}; GitHub-hosted exact wave-26 full pool only, never third-party")
    return 0


def cmd_write(a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING} and {README}; no network, container or world run")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for x in bad:
        print(f"hosted_container_exactw26_full_execution check: {x}", file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    facts = binding["receipt_facts"]
    print("hosted_container_exactw26_full_execution check: ok: GitHub-hosted exact wave-26 full-pool "
          f"container evidence is bound ({facts['worlds_matching']} of {facts['worlds_regenerated']} "
          "worlds match); not third-party, independent-operator, arbitrary-machine or later-commit evidence")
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
