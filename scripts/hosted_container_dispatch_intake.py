"""Hosted/manual container-dispatch intake evidence, without dispatching anything.

    uv run python scripts/hosted_container_dispatch_intake.py observe
    uv run python scripts/hosted_container_dispatch_intake.py write
    uv run python scripts/hosted_container_dispatch_intake.py check

`observe` is the only network-read command. It uses GET-shaped GitHub CLI API
reads and `git ls-remote`; it never calls a dispatch endpoint, writes no remote
ref, builds no image, starts no container and regenerates no world. Its output
is a pinned mutable-remote observation.

`write` is deterministic given that pinned observation and the git objects in
this clone. It separates three states that earlier readiness wording could
blur: static workflow wiring in a branch, GitHub workflow-registration intake,
and hosted container execution. `check` recomputes the committed JSON and
Markdown byte-for-byte and enforces the negative evidence boundary. Neither
`write` nor `check` contacts the network.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_OBSERVATION = "malha.hosted_container_remote_intake_observation/1"
SCHEMA_REPORT = "malha.hosted_container_dispatch_intake/1"
DECISION = "D311"
LANE = "hosted-container-replication-workflow-readiness"
OUT_DIR = ROOT / "results" / "repro" / "pool_env" / "hosted_container_dispatch_intake_w22"
OBSERVATION = OUT_DIR / "REMOTE_INTAKE_OBSERVATION.json"
OUT_JSON = OUT_DIR / "HOSTED_CONTAINER_DISPATCH_INTAKE.json"
OUT_MD = OUT_DIR / "HOSTED_CONTAINER_DISPATCH_INTAKE.md"
REPOSITORY = "caiotheodoro/malha"
PUBLIC_REMOTE = f"https://github.com/{REPOSITORY}.git"
WORKFLOW_REL = ".github/workflows/repro-pool-container.yml"
REPRO_WORKFLOW_REL = ".github/workflows/repro.yml"
MANUAL_WORKFLOW_API = f"repos/{REPOSITORY}/actions/workflows/repro-pool-container.yml"
REPRO_WORKFLOW_API = f"repos/{REPOSITORY}/actions/workflows/repro.yml"
WORKFLOWS_API = f"repos/{REPOSITORY}/actions/workflows"
REPO_API = f"repos/{REPOSITORY}"

TARGETS = (
    {
        "label": "wave-17 integrated head",
        "commit": "f1caac4fde598019c4f8f1ccfe5b17b289c3f495",
        "dispatch_ref": "hillclimb/w17-integrated-malha",
    },
    {
        "label": "wave-18 integrated head",
        "commit": "911a404e1a251889a5eb555436d31235933eef99",
        "dispatch_ref": "hillclimb/w18-integrated-malha",
    },
    {
        "label": "wave-21 integrated head",
        "commit": "16671503b1ac61336ab27584fafa1973010d8dcc",
        "dispatch_ref": "hillclimb/w21-integrated-malha",
    },
    {
        "label": "wave-22 integrated head",
        "commit": "76a3876505b24e3b76c41c9696735d62ab21eb9f",
        "dispatch_ref": "hillclimb/w22-integrated-malha",
    },
)
REMOTE_REFS = tuple(["main"] + [t["dispatch_ref"] for t in TARGETS])
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def _utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git(*args: str, binary: bool = False):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    if r.returncode != 0:
        return None
    return r.stdout if binary else r.stdout.decode().strip()


def _at_commit(commit: str, rel: str) -> bytes | None:
    return _git("show", f"{commit}:{rel}", binary=True)


def _commit_tree(commit: str) -> str | None:
    return _git("rev-parse", f"{commit}^{{tree}}")


def _harness_version(data: bytes | None) -> int | None:
    if data is None:
        return None
    m = re.search(rb"^HARNESS_VERSION = (\d+)$", data, re.MULTILINE)
    return int(m.group(1)) if m else None


def _without_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def workflow_static_facts(text: str) -> dict:
    active = _without_comments(text)
    header = active.split("\njobs:", 1)[0]
    return {
        "manual_dispatch_only": "workflow_dispatch:" in header and "push:" not in header
        and "pull_request:" not in header,
        "exact_commit_input": "commit:" in header and "^[0-9a-f]{40}$" in text,
        "checks_out_input_commit": "ref: ${{ inputs.commit }}" in text,
        "full_pool_confirmation_required": "REGENERATE-EVERY-SELECTED-WORLD" in text,
        "harness_v3_guard": "HARNESS_VERSION = (\\d+)" in text and "int(m.group(1)) < 3" in text,
        "uses_container_harness_build": "scripts/repro_pool_container.py build" in text,
        "uses_container_harness_run": "scripts/repro_pool_container.py run $args" in text,
        "uploads_hosted_receipt": "hosted_container_receipt.json" in text,
        "push_triggered": "push:" in header,
    }


def file_facts_at(commit: str, rel: str) -> dict:
    data = _at_commit(commit, rel)
    out = {"path": rel, "present": data is not None,
           "sha256": _sha256(data) if data is not None else None}
    if data is not None and rel.endswith((".yml", ".yaml")):
        out["static_facts"] = workflow_static_facts(data.decode())
    return out


def target_facts() -> list[dict]:
    rows = []
    for t in TARGETS:
        commit = t["commit"]
        if not HEX40.match(commit) or _git("cat-file", "-e", f"{commit}^{{commit}}") is None:
            rows.append({**t, "object_present_in_clone": False})
            continue
        harness = _at_commit(commit, "scripts/repro_pool_container.py")
        workflow = file_facts_at(commit, WORKFLOW_REL)
        repro = file_facts_at(commit, REPRO_WORKFLOW_REL)
        rows.append({
            **t,
            "object_present_in_clone": True,
            "tree": _commit_tree(commit),
            "harness": {"path": "scripts/repro_pool_container.py",
                        "sha256": _sha256(harness) if harness is not None else None,
                        "harness_version": _harness_version(harness)},
            "manual_container_workflow": workflow,
            "repro_workflow": repro,
        })
    return rows


def default_branch_facts(observation: dict) -> dict:
    default = (observation.get("repository") or {}).get("default_branch")
    head = ((observation.get("remote_heads") or {}).get(default or "") or {}).get("sha")
    out = {"branch": default, "head": head, "object_present_in_clone": False,
           "workflow_files": [], "manual_container_workflow_present": None}
    if not default or not head or not HEX40.match(head):
        return out
    if _git("cat-file", "-e", f"{head}^{{commit}}") is None:
        return out
    listing = _git("ls-tree", "-r", "--name-only", head, ".github/workflows") or ""
    files = [x for x in listing.splitlines() if x]
    out.update({
        "object_present_in_clone": True,
        "tree": _commit_tree(head),
        "workflow_files": files,
        "manual_container_workflow_present": WORKFLOW_REL in files,
    })
    return out


def load_observation(path: Path = OBSERVATION) -> dict:
    return json.loads(path.read_text())


def observation_sha256(path: Path = OBSERVATION) -> str:
    return _sha256(path.read_bytes())


def build_report(observation: dict | None = None) -> dict:
    observation = load_observation() if observation is None else observation
    rows = ((observation.get("workflow_list") or {}).get("workflows") or [])
    manual_rows = [w for w in rows if w.get("path") == WORKFLOW_REL]
    lookup = observation.get("manual_workflow_lookup") or {}
    lookup_status = lookup.get("http_status")
    manual_registered = bool(manual_rows) or lookup_status == 200
    default_facts = default_branch_facts(observation)
    targets = target_facts()
    w22 = next((r for r in targets if r["label"] == "wave-22 integrated head"), {})
    w22_repro_static = ((w22.get("repro_workflow") or {}).get("static_facts") or {})
    repro_registered = any(w.get("path") == REPRO_WORKFLOW_REL for w in rows)
    repro_invokes_container = bool(w22_repro_static.get("uses_container_harness_build")) and \
        bool(w22_repro_static.get("uses_container_harness_run"))
    ref_rows = []
    remote_heads = observation.get("remote_heads") or {}
    for t in TARGETS:
        got = (remote_heads.get(t["dispatch_ref"]) or {}).get("sha")
        ref_rows.append({"ref": t["dispatch_ref"], "expected": t["commit"], "observed": got,
                         "matches_expected_exact_commit": got == t["commit"]})
    blocking = []
    corroborating = []
    if not manual_registered:
        blocking.append("the GitHub workflow lookup/list observation has no repro-pool-container workflow registration")
    if default_facts.get("manual_container_workflow_present") is False:
        corroborating.append("the pinned default-branch head has no .github/workflows/repro-pool-container.yml bytes")
    if not repro_invokes_container:
        blocking.append("the registered push workflow is validation machinery and does not invoke the container harness")
    intake_state = ("blocked_registration_absent_observed" if not manual_registered
                    else "registered_but_not_executed")
    existing_lawful = manual_registered or repro_invokes_container
    return {
        "schema": SCHEMA_REPORT,
        "decision": DECISION,
        "lane": LANE,
        "what": "pinned intake evidence for manual/hosted container replication workflow readiness; "
                "a readiness and blockage report, never a hosted container execution or pool reproduction",
        "generator": {"path": "scripts/hosted_container_dispatch_intake.py",
                      "sha256": _sha256(Path(__file__).read_bytes())},
        "observation": {
            "path": str(OBSERVATION.relative_to(ROOT)),
            "sha256": observation_sha256(),
            "observed_at_utc": observation.get("observed_at_utc"),
            "mutable_remote_point_in_time": True,
        },
        "github_intake": {
            "repository": REPOSITORY,
            "default_branch": (observation.get("repository") or {}).get("default_branch"),
            "registered_workflows": rows,
            "manual_workflow_lookup": lookup,
            "validation_workflow_lookup": observation.get("validation_workflow_lookup") or {},
            "manual_container_workflow_registered_observed": manual_registered,
            "manual_dispatch_intake_status": intake_state,
        },
        "default_branch_bytes": default_facts,
        "remote_refs": ref_rows,
        "target_tree_facts": targets,
        "existing_hosted_machinery_reading": {
            "repro_workflow_registered_observed": repro_registered,
            "repro_workflow_push_triggered_in_wave22_tree": bool(w22_repro_static.get("push_triggered")),
            "repro_workflow_invokes_container_harness": repro_invokes_container,
            "manual_container_workflow_push_triggered_in_wave22_tree": bool(
                ((w22.get("manual_container_workflow") or {}).get("static_facts") or {}).get("push_triggered")),
            "manual_container_workflow_statically_wired_in_wave22_tree": bool(
                (w22.get("manual_container_workflow") or {}).get("present")),
            "existing_lawful_hosted_container_replication_machinery_observed": bool(existing_lawful),
        },
        "intake_decision": {
            "readiness_state": "static_wiring_present_but_manual_registration_absent_observed",
            "execution_state": "not_executed_no_hosted_container_replication_evidence",
            "existing_lawful_hosted_container_machinery_without_external_branch_action":
                "none_observed" if not existing_lawful else "see rows; registration alone is not execution",
            "blocking_facts": blocking,
            "corroborating_facts": corroborating,
            "worker_branch_boundary": "this lane may commit and push only its own worker branch; it does not move main or a release ref",
            "execution_boundary": "even a later valid hosted receipt is exact-scope GitHub-hosted evidence only, never third-party execution",
        },
        "evidence_boundary": {
            "is_hosted_container_execution": False,
            "is_container_pool_reproduction": False,
            "is_full_pool_reproduction": False,
            "is_third_party_execution": False,
            "is_workflow_dispatch": False,
            "is_owner_action_or_default_branch_change": False,
            "proves_registration_impossible_after_observation": False,
        },
        "reading": [
            "Static workflow bytes in a hillclimb branch are wiring, not GitHub registration and not execution.",
            "The pinned API observation lists no repro-pool-container workflow registration and the direct workflow lookup is absent; no dispatch was attempted.",
            "The registered repro workflow is validation machinery, not container replication machinery, in the wave-22 tree facts inspected here.",
            "No new push-triggered container workflow was authored or executed; the ability to author one later is not existing machinery.",
            "This artifact does not prove a future remote state. It is intake evidence at its pinned observation time only.",
        ],
    }


def render_json(report: dict) -> str:
    return _json_text(report)


def render_md(report: dict) -> str:
    gi = report["github_intake"]
    decision = report["intake_decision"]
    boundary = report["evidence_boundary"]
    rows = [
        "# Hosted/manual container dispatch intake at the pinned wave-22 observation",
        "",
        "Generated by `scripts/hosted_container_dispatch_intake.py`; do not edit by hand.",
        "This is readiness/intake evidence only. It is not a workflow dispatch, not a hosted",
        "container execution, not a pool reproduction, and not third-party evidence.",
        "",
        f"Pinned observation: `{report['observation']['observed_at_utc']}`; the remote is mutable.",
        "",
        "## Intake decision",
        "",
        "| question | answer |",
        "|---|---|",
        f"| manual workflow registered in the pinned API observation | `{str(gi['manual_container_workflow_registered_observed']).lower()}` |",
        f"| manual dispatch intake status | `{gi['manual_dispatch_intake_status']}` |",
        f"| readiness state | `{decision['readiness_state']}` |",
        f"| execution state | `{decision['execution_state']}` |",
        f"| existing lawful hosted container machinery observed | `{decision['existing_lawful_hosted_container_machinery_without_external_branch_action']}` |",
        "",
        "Blocking facts:",
        "",
    ]
    rows += [f"- {x}" for x in decision["blocking_facts"]]
    rows += [
        "",
        "Corroborating intake facts:",
        "",
    ]
    rows += [f"- {x}" for x in decision["corroborating_facts"]]
    rows += [
        "",
        "## Workflow observations",
        "",
        "| workflow | state | id |",
        "|---|---|---:|",
    ]
    for w in gi["registered_workflows"]:
        rows.append(f"| `{w.get('path')}` | `{w.get('state')}` | {w.get('id')} |")
    rows += [
        "",
        (f"Direct lookup of `{WORKFLOW_REL}`: HTTP `{gi['manual_workflow_lookup'].get('http_status')}` "
         f"(`{gi['manual_workflow_lookup'].get('outcome')}`)."),
        (f"Positive-control lookup of `{REPRO_WORKFLOW_REL}`: HTTP "
         f"`{gi['validation_workflow_lookup'].get('http_status')}` "
         f"(`{gi['validation_workflow_lookup'].get('outcome')}`)."),
        "",
        "## Exact-target static wiring",
        "",
        "| reference | harness | container workflow in tree | manual-only | push-triggered |",
        "|---|---:|---|---|---|",
    ]
    for t in report["target_tree_facts"]:
        wf = t.get("manual_container_workflow") or {}
        static = wf.get("static_facts") or {}
        rows.append(
            f"| {t['label']} | `{t.get('harness', {}).get('harness_version')}` | "
            f"`{str(wf.get('present')).lower()}` | `{str(static.get('manual_dispatch_only')).lower()}` | "
            f"`{str(static.get('push_triggered')).lower()}` |")
    rows += [
        "",
        "## Negative boundary",
        "",
    ]
    rows += [f"- `{k}`: `{str(v).lower()}`" for k, v in boundary.items()]
    rows += ["", "## Reading", ""]
    rows += [f"- {x}" for x in report["reading"]]
    return "\n".join(rows) + "\n"


def observation_problems(observation: dict) -> list[str]:
    bad = []
    if observation.get("schema") != SCHEMA_OBSERVATION:
        bad.append("remote intake observation schema mismatch")
    if (observation.get("observer") or {}).get("dispatched_workflow") is not False:
        bad.append("the observation does not exclude workflow dispatch")
    if (observation.get("observer") or {}).get("wrote_remote") is not False:
        bad.append("the observation does not exclude remote writes")
    if not observation.get("observed_at_utc"):
        bad.append("the observation has no pinned UTC time")
    lookup = observation.get("manual_workflow_lookup") or {}
    if lookup.get("endpoint") != MANUAL_WORKFLOW_API:
        bad.append("the manual workflow lookup endpoint is not the pinned GET endpoint")
    validation = observation.get("validation_workflow_lookup") or {}
    if validation.get("endpoint") != REPRO_WORKFLOW_API:
        bad.append("the validation workflow positive-control endpoint is not the pinned GET endpoint")
    if validation.get("http_status") != 200 or validation.get("path") != REPRO_WORKFLOW_REL:
        bad.append("the validation workflow positive control is not a 200 lookup of repro.yml")
    rows = ((observation.get("workflow_list") or {}).get("workflows") or [])
    if any(w.get("path") == WORKFLOW_REL for w in rows) and lookup.get("http_status") == 404:
        bad.append("the workflow list and direct lookup disagree about registration")
    return bad


def semantic_problems(report: dict) -> list[str]:
    bad = []
    if report.get("schema") != SCHEMA_REPORT:
        bad.append("report schema mismatch")
    boundary = report.get("evidence_boundary") or {}
    want_false = {
        "is_hosted_container_execution": False,
        "is_container_pool_reproduction": False,
        "is_full_pool_reproduction": False,
        "is_third_party_execution": False,
        "is_workflow_dispatch": False,
        "is_owner_action_or_default_branch_change": False,
        "proves_registration_impossible_after_observation": False,
    }
    if boundary != want_false:
        bad.append("the evidence boundary is not exactly the seven negative claims")
    gi = report.get("github_intake") or {}
    rows = gi.get("registered_workflows") or []
    manual_present = any(w.get("path") == WORKFLOW_REL for w in rows)
    if manual_present and gi.get("manual_dispatch_intake_status") == "blocked_registration_absent_observed":
        bad.append("a registered manual workflow is simultaneously called registration-blocked")
    if (gi.get("validation_workflow_lookup") or {}).get("http_status") != 200:
        bad.append("the report lacks the positive-control validation workflow lookup")
    machinery = report.get("existing_hosted_machinery_reading") or {}
    if machinery.get("repro_workflow_invokes_container_harness") is not False:
        bad.append("the validation workflow is misclassified as container replication machinery")
    decision = report.get("intake_decision") or {}
    if "not_executed" not in str(decision.get("execution_state")):
        bad.append("the execution state does not say not executed")
    if decision.get("existing_lawful_hosted_container_machinery_without_external_branch_action") != "none_observed":
        bad.append("the lane reports existing lawful hosted container machinery")
    if report.get("default_branch_bytes", {}).get("manual_container_workflow_present") is not False:
        bad.append("the pinned default-branch bytes are not reported as lacking the manual workflow")
    return bad


def check_files() -> list[str]:
    bad = []
    for path, name in ((OBSERVATION, "remote intake observation"),
                       (OUT_JSON, "dispatch intake JSON"), (OUT_MD, "dispatch intake Markdown")):
        if not path.is_file():
            bad.append(f"missing {name} at {path.relative_to(ROOT)}")
    if bad:
        return bad
    try:
        observation = load_observation()
        report = json.loads(OUT_JSON.read_text())
    except json.JSONDecodeError as exc:
        return [f"an intake artifact is not JSON: {exc}"]
    bad += [f"observation: {x}" for x in observation_problems(observation)]
    expected = build_report(observation)
    if report != expected:
        bad.append("HOSTED_CONTAINER_DISPATCH_INTAKE.json is not the deterministic rendering")
    if OUT_MD.read_text() != render_md(expected):
        bad.append("HOSTED_CONTAINER_DISPATCH_INTAKE.md is not the deterministic rendering")
    bad += semantic_problems(report)
    combined = OBSERVATION.read_text() + OUT_JSON.read_text() + OUT_MD.read_text()
    if "/home/" in combined or "/Users/" in combined:
        bad.append("an intake artifact holds a home path")
    return bad


def _gh_api_json(endpoint: str) -> tuple[dict, int | None, str]:
    r = subprocess.run(["gh", "api", endpoint], capture_output=True, text=True, check=False)
    outcome = "success" if r.returncode == 0 else "error"
    status = 200 if r.returncode == 0 else None
    try:
        body = json.loads(r.stdout)
        if r.returncode != 0:
            try:
                status = int(body.get("status"))
            except (TypeError, ValueError):
                status = None
            outcome = "not_found" if status == 404 else "error"
    except json.JSONDecodeError:
        body = {"unparsed_stdout_sha256": _sha256(r.stdout.encode())}
    return body, status, outcome


def observe_remote() -> dict:
    if subprocess.run(["sh", "-c", "command -v gh >/dev/null"], check=False).returncode != 0:
        raise RuntimeError("gh is not on PATH; no observation written")
    repo, repo_status, repo_outcome = _gh_api_json(REPO_API)
    workflows, workflows_status, _workflows_outcome = _gh_api_json(WORKFLOWS_API)
    lookup, lookup_status, lookup_outcome = _gh_api_json(MANUAL_WORKFLOW_API)
    validation, validation_status, validation_outcome = _gh_api_json(REPRO_WORKFLOW_API)
    if repo_status != 200 or workflows_status != 200 or validation_status != 200:
        raise RuntimeError("the repository, workflow-list or positive-control API read did not succeed; no observation written")
    refspecs = [f"refs/heads/{x}" for x in REMOTE_REFS]
    r = subprocess.run(["git", "ls-remote", PUBLIC_REMOTE, *refspecs], capture_output=True,
                       text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError("git ls-remote failed; no observation written")
    heads = {}
    for line in r.stdout.splitlines():
        sha, ref = line.split("\t", 1)
        if ref.startswith("refs/heads/"):
            heads[ref.removeprefix("refs/heads/")] = {"sha": sha, "ref": ref}
    rows = []
    for w in workflows.get("workflows") or []:
        rows.append({"id": w.get("id"), "name": w.get("name"), "path": w.get("path"),
                     "state": w.get("state")})
    return {
        "schema": SCHEMA_OBSERVATION,
        "decision": DECISION,
        "what": "one pinned read-only observation of GitHub workflow intake state and remote branch heads; "
                "not a dispatch and mutable after its timestamp",
        "repository": {"name": REPOSITORY,
                       "default_branch": repo.get("default_branch"),
                       "private": repo.get("private"),
                       "api_read_status": repo_status,
                       "api_read_outcome": repo_outcome},
        "workflow_list": {"endpoint": WORKFLOWS_API, "http_status": workflows_status,
                          "total_count": workflows.get("total_count"), "workflows": rows},
        "manual_workflow_lookup": {"endpoint": MANUAL_WORKFLOW_API, "http_status": lookup_status,
                                   "outcome": lookup_outcome,
                                   "body_status": lookup.get("status"),
                                   "message": lookup.get("message")},
        "validation_workflow_lookup": {"endpoint": REPRO_WORKFLOW_API, "http_status": validation_status,
                                       "outcome": validation_outcome,
                                       "workflow_id": validation.get("id"),
                                       "path": validation.get("path"),
                                       "state": validation.get("state")},
        "remote_heads": heads,
        "observed_at_utc": _utcnow(),
        "observer": {
            "commands": ["gh api <GET endpoint>", "git ls-remote <public-remote> <branch-refs>"],
            "dispatched_workflow": False,
            "wrote_remote": False,
            "downloaded_artifact": False,
            "built_image": False,
            "started_container": False,
            "regenerated_world": False,
        },
    }


def cmd_observe(a) -> int:
    try:
        observation = observe_remote()
    except RuntimeError as exc:
        print(f"hosted_container_dispatch_intake observe: refused: {exc}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OBSERVATION.write_text(_json_text(observation))
    print(f"hosted_container_dispatch_intake observe: wrote {OBSERVATION}; read-only intake observation, "
          "no dispatch or execution")
    return 0


def cmd_write(a) -> int:
    report = build_report()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(render_json(report))
    OUT_MD.write_text(render_md(report))
    print(f"hosted_container_dispatch_intake: wrote {OUT_JSON} and {OUT_MD}; readiness only, "
          "and this intake itself claims no hosted container execution")
    return 0


def cmd_check(a) -> int:
    bad = check_files()
    for x in bad:
        print(f"hosted_container_dispatch_intake check: {x}", file=sys.stderr)
    if bad:
        return 1
    print("hosted_container_dispatch_intake check: ok: pinned intake evidence is current; manual "
          "registration remains absent at that pinned observation, readiness is not execution, "
          "and this intake itself claims no hosted pool reproduction")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("observe")
    o.set_defaults(fn=cmd_observe)
    w = sub.add_parser("write")
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
