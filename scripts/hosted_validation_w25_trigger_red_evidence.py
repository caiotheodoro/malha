"""Intake for the red ordinary-validation run of the wave-25 trigger commit (D336).

    uv run python scripts/hosted_validation_w25_trigger_red_evidence.py collect
    uv run python scripts/hosted_validation_w25_trigger_red_evidence.py write
    uv run python scripts/hosted_validation_w25_trigger_red_evidence.py check

`collect` is the only network/download command. It uses the existing final-head
receipt intake machinery to read the completed `repro` workflow run of the exact
worker-trigger commit, validates artifact zip digests and receipt commit/content
pins, and stores the two uploaded validation receipt files byte-for-byte. The
result is exact-trigger-commit red hosted validation evidence only. It is not a
green validation, not container reproduction evidence, not evidence for the
wave-24 reproduction commit, and not evidence for the later evidence-committee
commit that preserves it.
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
DECISION = "D336"
LANE = "HEAVY_ALLOWED-container-fullpool-exactw24-reproduction"
BRANCH = "hillclimb/w25/malha-HEAVY_ALLOWED-container-fullpool-exactw24-reproduction"
TRIGGER_COMMIT = "8f7e23f1f43065fb82fa0e6718d68e03e39b50bb"
RUN_ID = 48030397970
PIN = {"branch": BRANCH, "final_head": TRIGGER_COMMIT, "run_id": RUN_ID, "disclosed_in": DECISION}
OUT_DIR = ROOT / "results" / "repro" / "hosted_validation_w25_trigger_red"
OBS = OUT_DIR / "final_push_observation.json"
RECEIPT_DIR = OUT_DIR / "final_push"
BINDING = OUT_DIR / "TRIGGER_RED_VALIDATION_BINDING.json"
README = OUT_DIR / "README.md"
SCHEMA = "malha-hosted-validation-w25-trigger-red/2"
LEGACY_OTHER_RUNS_FIELD = "other_runs_of_the_commit_not_green"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _load("final_head_tests_for_w25_trigger_red", ROOT / "results" / "ci" / "final_head_tests.py")
CI = FT.ci


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def privacy_sanitized(obj):
    if isinstance(obj, str):
        return EMAIL_RE.sub("[redacted-email]", obj)
    if isinstance(obj, list):
        return [privacy_sanitized(x) for x in obj]
    if isinstance(obj, dict):
        return {k: privacy_sanitized(v) for k, v in obj.items()}
    return obj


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


def receipt_files() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(RECEIPT_DIR.glob("*.json"))}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def judged() -> tuple[dict, dict[str, bytes], str, dict]:
    obs = load_json(OBS)
    files = receipt_files()
    content = CI.content_tree_sha256(TRIGGER_COMMIT)
    return obs, files, content, FT.judge(obs.get("runs") or [], files, PIN, content)


def other_run_rows(obs: dict) -> list[dict]:
    """Job-aware rows for the non-pinned runs of the trigger commit.

    The intake observation stores job detail only for the pinned validation run.
    An empty job array on another row therefore means "detail not stored", not
    "the workflow was observed to be not green".  Positive green proof still
    uses the stricter job-detail predicate of final_head_tests.run_green.
    """
    rows = []
    for r in obs.get("runs") or []:
        if r.get("id") == RUN_ID or r.get("head_sha") != TRIGGER_COMMIT:
            continue
        jobs = r.get("jobs")
        job_count = len(jobs) if isinstance(jobs, list) else 0
        if job_count:
            classification = ("green_by_stored_job_detail" if FT.run_green(r)
                              else "not_green_by_stored_job_detail")
        elif r.get("status") != "completed":
            classification = "not_completed"
        elif r.get("conclusion") == "success":
            classification = "success_with_job_detail_not_stored"
        else:
            classification = "not_green_by_workflow_conclusion"
        rows.append({"id": r.get("id"),
                     "workflow_file": r.get("path"),
                     "name": r.get("name"),
                     "status": r.get("status"),
                     "conclusion": r.get("conclusion"),
                     "job_rows_stored": job_count,
                     "classification": classification})
    return sorted(rows, key=lambda row: row.get("id") or 0)


def other_run_semantics(obs: dict) -> dict:
    """Conservative successor to the legacy not-green field.

    `observed_not_green` is limited to rows with an observed non-green workflow
    or job conclusion.  A successful row whose per-job detail was not stored is
    not renamed as a failure, but it also is not positive job-level green proof.
    """
    rows = other_run_rows(obs)

    def ids(*classes: str) -> list[int]:
        return [r["id"] for r in rows if r["classification"] in classes]

    return {
        "semantics": "job-aware conservative classification; absence of stored job detail is not observed failure and is not positive job-level green proof",
        "replaces_legacy_field": LEGACY_OTHER_RUNS_FIELD,
        "observed_not_green": ids("not_green_by_stored_job_detail",
                                  "not_green_by_workflow_conclusion"),
        "not_completed": ids("not_completed"),
        "success_with_job_detail_not_stored": ids("success_with_job_detail_not_stored"),
        "not_proven_green_at_job_detail_standard": [
            r["id"] for r in rows if r["classification"] != "green_by_stored_job_detail"],
        "rows": rows,
    }


def build_binding() -> dict:
    obs, files, content, j = judged()
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    tiers = []
    for row in j.get("tiers") or []:
        name = row.get("file")
        meta = stored.get(name) or {}
        tiers.append({**row,
                      "stored_receipt_sha256": sha256(files[name]) if name in files else None,
                      "artifact_zip_digest": meta.get("artifact_zip_digest"),
                      "artifact_name": meta.get("artifact")})
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline binding of the ordinary repro workflow's completed red hosted validation run at the exact wave-25 trigger commit",
        "generator": {"path": "scripts/hosted_validation_w25_trigger_red_evidence.py",
                      "sha256": sha256((ROOT / "scripts" / "hosted_validation_w25_trigger_red_evidence.py").read_bytes())},
        "observation": {
            "path": str(OBS.relative_to(ROOT)), "sha256": sha256(OBS.read_bytes()),
            "observed_at_utc": obs.get("observed_at_utc"),
            "remote_head_of_branch_at_observation": obs.get("remote_head_of_branch_at_observation"),
        },
        "run": {"id": RUN_ID, "commit": TRIGGER_COMMIT, "branch": BRANCH,
                "workflow_file": CI.WORKFLOW_FILE,
                "conclusion": j.get("run_conclusion")},
        "content_tree_sha256_at_trigger_commit": content,
        "verdict": j.get("verdict"),
        "tests_verdict": j.get("tests_verdict"),
        "jobs_not_succeeded": j.get("jobs_not_succeeded"),
        "other_runs_of_the_commit": other_run_semantics(obs),
        "failing_tests": j.get("failing_tests"),
        "steps_not_passed": j.get("steps_not_passed"),
        "tiers": tiers,
        "counts_as": {
            "completed_hosted_validation_run_evidence_at_trigger_commit": True,
            "red_validation_evidence": j.get("verdict") == "red",
            "green_validation_evidence": False,
            "container_reproduction_evidence": False,
            "evidence_for_wave24_reproduction_commit": False,
            "evidence_for_later_evidence_preservation_commits": False,
            "independent_or_third_party_execution": False,
        },
        "evidence_boundary": {
            "red_evidence_is_not_green_validation": True,
            "ordinary_repro_failure_does_not_negate_separate_container_reproduction_scope": True,
            "container_success_does_not_make_this_validation_run_green": True,
            "point_in_time_remote_head_observation_is_not_a_current_branch_claim": True,
            "absent_other_run_job_detail_is_not_observed_failure": True,
            "unstored_other_run_job_detail_is_not_positive_green_proof": True,
        },
        "reading": [
            "This is byte-stored hosted red validation evidence of the exact wave-25 worker trigger commit, not a validation pass.",
            "The ordinary repro workflow failed in both hosted tiers at that trigger commit; the separate exact-wave-24 container workflow succeeded with a deliberately narrower full-pool container scope.",
            "Neither hosted result may be silently substituted for the other: validation red evidence is not container reproduction evidence, and container reproduction is not whole-repository validation evidence.",
        ],
    }


def render_md(binding: dict) -> str:
    others = binding["other_runs_of_the_commit"]

    def ids(key: str) -> str:
        return ", ".join(str(x) for x in others[key]) or "none"

    lines = [
        "# Red ordinary-validation evidence at the wave-25 trigger commit", "",
        "Generated by `scripts/hosted_validation_w25_trigger_red_evidence.py`; do not edit by hand.", "",
        "This is red hosted validation evidence only. It is not green validation, not container reproduction evidence, and not evidence for the exact wave-24 reproduction commit or any later commit.", "",
        "| field | value |", "|---|---|",
        f"| run | `{binding['run']['id']}` |",
        f"| commit | `{binding['run']['commit']}` |",
        f"| conclusion | `{binding['run']['conclusion']}` |",
        f"| verdict | `{binding['verdict']}` |",
        f"| tests verdict | `{binding['tests_verdict']}` |",
        f"| jobs not succeeded | `{', '.join(binding['jobs_not_succeeded'])}` |",
        f"| failing tests | `{len(binding['failing_tests'])}` |",
        f"| other runs observed not green | `{ids('observed_not_green')}` |",
        ("| successful other runs with job detail not stored | "
         f"`{ids('success_with_job_detail_not_stored')}` |"),
        "| green validation evidence | `false` |",
        "", "## Failing tests", "",
    ]
    lines += [f"- `{x}`" for x in binding["failing_tests"]]
    lines += ["", "The count and names are recomputed from the stored receipt bytes; none is transcribed by hand.", "",
              ("The legacy `other_runs_of_the_commit_not_green` field is replaced by the job-aware "
               "`other_runs_of_the_commit` block. An empty job array means that detail was not stored "
               "for that unpinned row; it is neither observed failure nor positive job-level green proof. "
               "The red verdict above comes from the pinned ordinary validation run and its receipts."), ""]
    return "\n".join(lines)


def write_outputs() -> None:
    binding = build_binding()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BINDING.write_text(json_text(binding))
    README.write_text(render_md(binding))


def semantic_problems(binding: dict) -> list[str]:
    bad = []
    try:
        obs, files, content, j = judged()
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"stored red validation evidence cannot be read or judged: {exc}"]
    if binding.get("schema") != SCHEMA or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), None)
    bad += FT.run_integrity(run, PIN)
    if not run or run.get("conclusion") != "failure":
        bad.append("the pinned ordinary repro run is not completed failure evidence")
    if obs.get("commit") != TRIGGER_COMMIT or obs.get("pinned_run_id") != RUN_ID:
        bad.append("the observation does not pin the exact trigger commit and run")
    if obs.get("remote_head_of_branch_at_observation") != TRIGGER_COMMIT:
        bad.append("the observation was not made while the worker branch pointed at the trigger commit")
    expected = {Path(dest).name for dest in CI.ACTIONS_RECEIPTS.values()}
    if set(files) != expected:
        bad.append("the stored receipt files are not exactly the extended and full hosted validation receipts")
    for tier, dest in CI.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        if name in files:
            bad += FT.receipt_integrity(tier, files[name], PIN, content)
    if j.get("verdict") != "red" or binding.get("verdict") != "red":
        bad.append("the recomputed ordinary validation verdict is not red")
    if not j.get("failing_tests"):
        bad.append("the red validation evidence has no failing tests")
    if set(j.get("jobs_not_succeeded") or []) != {"fresh-clone", "fresh-clone-tex"}:
        bad.append("the red run does not show both hosted validation jobs not succeeding")
    if LEGACY_OTHER_RUNS_FIELD in binding:
        bad.append("the misleading legacy other-runs-not-green field is still present")
    others = binding.get("other_runs_of_the_commit") or {}
    if others != other_run_semantics(obs):
        bad.append("the other-runs block is not the job-aware rendering of the stored observation")
    if others.get("success_with_job_detail_not_stored") and \
            any(x in (others.get("observed_not_green") or [])
                for x in others["success_with_job_detail_not_stored"]):
        bad.append("a successful row with unstored job detail is still called observed-not-green")
    if not others.get("success_with_job_detail_not_stored"):
        bad.append("the successful non-validation workflow row with unstored job detail is not disclosed")
    counts = binding.get("counts_as") or {}
    for key, want in (
        ("completed_hosted_validation_run_evidence_at_trigger_commit", True),
        ("red_validation_evidence", True),
        ("green_validation_evidence", False),
        ("container_reproduction_evidence", False),
        ("evidence_for_wave24_reproduction_commit", False),
        ("evidence_for_later_evidence_preservation_commits", False),
        ("independent_or_third_party_execution", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    boundary = binding.get("evidence_boundary") or {}
    for key in ("red_evidence_is_not_green_validation",
                "ordinary_repro_failure_does_not_negate_separate_container_reproduction_scope",
                "container_success_does_not_make_this_validation_run_green",
                "point_in_time_remote_head_observation_is_not_a_current_branch_claim",
                "absent_other_run_job_detail_is_not_observed_failure",
                "unstored_other_run_job_detail_is_not_positive_green_proof"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, label in ((OBS, "run observation"), (BINDING, "binding"), (README, "README")):
        if not path.is_file():
            bad.append(f"missing {label} at {path.relative_to(ROOT)}")
    for dest in CI.ACTIONS_RECEIPTS.values():
        path = RECEIPT_DIR / Path(dest).name
        if not path.is_file():
            bad.append(f"missing stored receipt at {path.relative_to(ROOT)}")
    if bad:
        return bad
    try:
        expected = build_binding()
        got = load_json(BINDING)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"the red validation binding cannot be read or rebuilt: {exc}"]
    if got != expected:
        bad.append("TRIGGER_RED_VALIDATION_BINDING.json is not the deterministic rendering of the stored inputs")
    if README.read_text() != render_md(expected):
        bad.append("README.md is not the deterministic rendering of the binding")
    obs = load_json(OBS)
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    for name, data in receipt_files().items():
        meta = stored.get(name) or {}
        if meta.get("sha256") != sha256(data):
            bad.append(f"{name} is not the byte file whose hash is pinned in the observation")
        if not str(meta.get("artifact_zip_digest") or "").startswith("sha256:"):
            bad.append(f"{name} lacks the artifact zip digest recorded at intake")
    bad += semantic_problems(expected)
    combined = "".join(p.read_text() for p in [OBS, BINDING, README] + sorted(RECEIPT_DIR.glob("*.json")))
    if "/home/" in combined or "/Users/" in combined:
        bad.append("a red validation evidence artifact holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("a red validation evidence artifact holds an unredacted e-mail address")
    return sorted(set(bad))


def cmd_collect(a) -> int:
    try:
        branch = gh_api(f"/repos/{CI.REPO}/branches/{BRANCH}")
        remote_head = ((branch.get("commit") or {}).get("sha"))
        obs, files = FT.collect(PIN, gh_api, gh_download, remote_head, utcnow(), wave=None)
        content = CI.content_tree_sha256(TRIGGER_COMMIT)
        j = FT.judge(obs["runs"], files, PIN, content)
        if j["verdict"] == "green":
            print("collect: refused: the pinned ordinary validation run is green, not red evidence", file=sys.stderr)
            return 2
    except (FT.Refused, RuntimeError, json.JSONDecodeError) as exc:
        problems = exc.problems if isinstance(exc, FT.Refused) else [str(exc)]
        for p in problems:
            print("collect: refused: " + p, file=sys.stderr)
        print("collect: nothing was written", file=sys.stderr)
        return 3
    obs = privacy_sanitized(obs)
    obs["privacy_redaction"] = "e-mail addresses in this selected API observation are redacted; validation receipt files themselves are stored byte-for-byte"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    OBS.write_text(json_text(obs))
    for name, data in files.items():
        (RECEIPT_DIR / name).write_bytes(data)
    write_outputs()
    bad = artifact_problems()
    if bad:
        for x in bad:
            print("collect: installed evidence does not check: " + x, file=sys.stderr)
        return 1
    print(f"collect: stored red ordinary-validation evidence of run {RUN_ID} at {TRIGGER_COMMIT[:12]}; never green or container evidence")
    return 0


def cmd_write(a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING} and {README}; no network or validation run")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for x in bad:
        print("hosted_validation_w25_trigger_red_evidence check: " + x, file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    print("hosted_validation_w25_trigger_red_evidence check: ok: completed ordinary hosted validation "
          f"run {RUN_ID} is byte-stored red evidence at {TRIGGER_COMMIT[:12]} "
          f"({len(binding['failing_tests'])} failing tests); never green, container, wave-24 or later-commit evidence")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect").set_defaults(fn=cmd_collect)
    sub.add_parser("write").set_defaults(fn=cmd_write)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
