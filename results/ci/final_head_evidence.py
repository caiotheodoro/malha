"""The hosted run of the last commit of a closed wave, stored and reconciled with the receipts.

    uv run python results/ci/final_head_evidence.py fetch --wave w8   # needs GITHUB_TOKEN; one observation, all or nothing
    uv run python results/ci/final_head_evidence.py write --wave w8   # re-render the reconciliation from the stored files; no network
    uv run python results/ci/final_head_evidence.py check             # every pinned wave, no network; the evidence is never about HEAD
    uv run python results/ci/final_head_evidence.py check --require-stored   # the same, and a pinned run that is not stored fails
    uv run python results/ci/final_head_evidence.py fetch --wave w9 --dry-run   # needs GITHUB_TOKEN; every rule of fetch, nothing written

The D107 closing order ends with commits that change results/ci/ only: the receipts are
run on one commit, and the commits that add them, the closing record and the closure
record come after it. The receipts in the slot are therefore about the contents of the
last commit and name an earlier one, and the workflow run that the last push starts is in
no file, because it begins after that push. The wave-8 verifier read that run through
the API and reported it as green and not stored.

This script stores it. `fetch` reads one pinned run of one pinned commit, the artifacts
its jobs uploaded and the remote head of the branch, and writes either everything or
nothing:

    results/ci/final_head/<wave>/final_push_observation.json     what the API returned, trimmed to the keys read here
    results/ci/final_head/<wave>/final_push/<receipt>.json       each uploaded receipt, byte for byte
    results/ci/final_head/<wave>/FINAL_HEAD_EVIDENCE.json, .md   the reconciliation, recomputed from those files and git

The first two have the names and the keys `receipt_index.py observe-final` writes for an
archived wave, and the observation names each receipt by its path, so the index reads
them as they are once the wave is archived (a byte copy of the observation in the wave's
directory is enough). They are not under results/ci/<wave>/: that directory is the
archive's and does not exist while the wave is open. This script does not archive the
wave, does not touch the slot, a closing record, the index or an archived file, and
derives no state of the wave: the closing record stays what it was rendered from. An
observation is made once and is not replaced.

It refuses, and writes nothing, when
  - the pinned run is of another commit or another branch, is not completed, is not a
    success, has a job that is not a success, or was started by another workflow file;
  - any other run listed for the commit is not a completed success;
  - the remote branch no longer points at the pinned commit (the pin is stale);
  - a hosted tier has no unexpired receipt artifact named for the commit, or the bytes
    downloaded are not the digest the API gives for the artifact;
  - an uploaded receipt names another commit or another tier, is not green, or is about
    contents other than those of the pinned commit;
  - the slot receipts at the pinned commit are absent, not green, name more than one
    commit, name a commit that is not an ancestor, or that commit differs from the
    pinned one in any path outside results/ci/;
  - a hosted receipt of the pinned commit and the slot receipt of the same tier disagree
    on the step list, a step status, the number of tests collected or the frozen base.

A run that was run again (D211, wave-14 integration). The REST API lists the jobs of the
last attempt, and for a job of a re-run it can go on listing steps as `in_progress` or
`pending` after the job concluded `success`; it also lists every artifact of every
attempt, so one name can be held twice. Neither is read on trust and neither rule above
is dropped. A step the API lists as completed with a conclusion other than success or
skipped is refused as before. A step it does not list as completed is refused as before
too, unless the record of every attempt of that run (results/ci/run_attempts/<wave>/,
D204) is stored without a problem, is of the pinned commit and run and of the same
attempt, names that job as concluded `success` with a step list that is not final, and
counts for the job's tier a receipt whose every step passed: then the conclusion of the
job and the steps of its receipt are what is read. Where one artifact name is held more
than once, the artifact that record counts for the tier (the one uploaded by the job
that succeeded) is the one read, and without such a record the run is refused; it was
the first one listed before, whichever job uploaded it.

`check` repeats every one of these from the stored files and from git objects of the
pinned commits. It needs no token, reads nothing from HEAD or the working tree outside
results/ci/final_head/<wave>/, and fails when a stored byte or the rendering moved.

What `check` adds since D157 is about where a pin stands, and that part does read the
tree it runs in: the table of archived waves in receipt_index.py, the frozen-base record
and the archive directory of the wave. It is printed by `check` and is in no stored file,
so FINAL_HEAD_EVIDENCE.json stays a statement about the pinned commits only.
  - A pinned run that is not stored is `pending` while its wave is not archived: the pin
    and the slot at the pinned commit are checked, the line says the run is not stored,
    and the exit code is 0 (2 with --require-stored). It is not evidence and no file is
    written for it.
  - Once receipt_index.py holds the wave as archived, a pin without a stored run fails.
  - An archived wave from REQUIRED_FROM on that has no pin fails: a wave is not archived
    without the run of its pushed head.
  - The pinned commit must be the one the archive table and the frozen-base record name
    for the wave, where they name one, and the copies in the archive directory must be
    the stored bytes.
`fetch --dry-run` makes the same requests and applies the same rules as `fetch`, prints
what would be stored and writes nothing; it stores no evidence and replaces none.

The typed values are FINAL_HEADS below: a branch, a commit id and a run id per wave.
Everything else that is written is read from the API answer, a stored file or git. The
token is read from the environment, sent only in the request header and never written.
The script sits under results/ci/ for the reason closing_record.py does: a receipt is
about the tracked tree without this directory.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_spec = importlib.util.spec_from_file_location("ci_validate", ROOT / "scripts/ci_validate.py")
ci = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci)

# results/ci/<wave>/ belongs to the archive: it must not exist while the wave is open
# (tests/test_receipt_archive.py), so the evidence has a directory of its own
STORE = "final_head"
FINAL_OBS = "final_push_observation.json"       # the names receipt_index.py reads
FINAL_DIR = "final_push"
EVIDENCE = "FINAL_HEAD_EVIDENCE.json"
EVIDENCE_NOTE = "FINAL_HEAD_EVIDENCE.md"
OK, REFUSED, BLOCKED = 0, 2, 3

# wave -> the typed identifiers: the integrated branch, its last pushed commit (the one
# that closes the D107 order) and the workflow run that push started
FINAL_HEADS = {
    "w8": {"branch": "hillclimb/w8-integrated-malha",
           "final_head": "105bd1d23a34f2f1c70e3432e164fea6f81a737d",
           "run_id": 46875658455},
    # pinned by D157 and not stored by it: the integration that archives wave 9 runs
    # `fetch` once. Until then `check` reports the wave as pending
    "w9": {"branch": "hillclimb/w9-integrated-malha",
           "final_head": "5cb5770d2aeb0003cd34e9c4257e9428d1a2300d",
           "run_id": 46926480654},
    # wave 11: its closing order was ended on the wave-12 branch (D186,
    # closing_record.CLOSING_BRANCH), so the last pushed commit of that order is the head of
    # that branch. The pin names the branch the commit was pushed to; `placement` compares it
    # with the frozen-base entry of that branch, not with the entry numbered 11, which is the
    # head pushed earlier with the order unfinished and never closed (D179, D190)
    "w11": {"branch": "hillclimb/w12-integrated-malha",
            "final_head": "62cec51bc672fddd502334ccdcef64a147e90898",
            "run_id": 47115268207},
    # wave 13: closed on its own branch. The run was re-run once: attempt 1 was cancelled
    # (the fresh-clone-tex job met its time limit) and attempt 2 ran that job again;
    # results/ci/run_attempts/w13/ holds both attempts (D204)
    "w13": {"branch": "hillclimb/w13-integrated-malha",
            "final_head": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8",
            "run_id": 47219036052},
    # wave 14: pinned before the archive hand-over so `check` reports the run as pending
    # and the integration can fetch it once; the run id is the one the wave-14 verifier
    # report names for the final head. Nothing is stored by typing the pin.
    "w14": {"branch": "hillclimb/w14-integrated-malha",
            "final_head": "fb33f4917dcae57e57dde80903ae62dcb063365a",
            "run_id": 47319382552},
    # wave 15: pinned before the archive hand-over so `check` reports the run as pending
    # and the integration can fetch it once; the run id is the one the wave-15 verifier
    # report names for the final head. Nothing is stored by typing the pin.
    "w15": {"branch": "hillclimb/w15-integrated-malha",
            "final_head": "00df87dc626cf1664900e883d12614b96ff67a0e",
            "run_id": 47538429336},
    # wave 16: pinned before the archive hand-over so `check` reports the run as pending
    # and this integration can fetch it once; the run id is the exact-final-head hosted
    # run independently named by the wave-16 verifier and audit. Nothing is stored by typing the pin.
    "w16": {"branch": "hillclimb/w16-integrated-malha",
            "final_head": "b881778410975b6e172cf2c6d17b8ab668ac1cb4",
            "run_id": 47587083626},
}
# the first wave whose pushed head has a stored run (D145). An archived wave from this
# one on must have a pin and a stored run; earlier waves keep what the index says of them
REQUIRED_FROM = 8
FROZEN_BASES = "results/provenance/frozen_bases.json"
# tier -> prefix of the artifact the workflow uploads for it (.github/workflows/repro.yml);
# the commit id follows the prefix
ARTIFACT_PREFIX = {"extended": "validation-receipt-", "full": "validation-receipt-full-"}


class Refused(Exception):
    """The evidence is stale or does not match; nothing is written."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)


def in_clone(commit: str) -> bool:
    return _git("cat-file", "-e", f"{commit}^{{commit}}").returncode == 0


def logical(wave: str, name: str) -> str:
    """The repository path a stored receipt has, whatever directory a test writes it in."""
    return f"{ci.CI_DIR}/{STORE}/{wave}/{FINAL_DIR}/{name}"


def tests_of(r: dict) -> dict:
    t = next((s.get("tests") for s in r.get("steps", []) if s.get("step") == "test"), None) or {}
    return {"collected": t.get("collected"), "passed": t.get("passed"),
            "failed_or_errored": len(t.get("failed", [])) + len(t.get("errors", [])),
            "skipped": len(t.get("skipped", []))}


def steps_of(r: dict) -> list[list]:
    return [[s.get("step"), s.get("status")] for s in r.get("steps", [])]


def base_of(r: dict) -> dict:
    b = r.get("frozen_base") or {}
    return {"ref": b.get("ref"), "commit": b.get("commit")}


# ------------------------------------------------------------------ git side


def slot_facts(final: str) -> tuple[dict, list[str]]:
    """The receipts in the slot at the pinned commit and the commit they were run on,
    from git objects only. The problems are the reasons the slot cannot be reconciled."""
    problems: list[str] = []
    content = ci.content_tree_sha256(final)
    rows, commits = [], set()
    for p in ci.RECEIPTS:
        blob = _git("show", f"{final}:{p}")
        if blob.returncode != 0:
            problems.append(f"{p} is absent at {final[:12]}")
            rows.append({"path": p, "present": False})
            continue
        r = json.loads(blob.stdout)
        bad = ci.receipt_problems(r, content)
        problems += [f"{p} at {final[:12]}: {x}" for x in bad]
        commits.add(r.get("commit"))
        rows.append({"path": p, "present": True, "sha256": sha256(blob.stdout),
                     "tier": r.get("tier"), "commit": r.get("commit"),
                     "content_tree_sha256": r.get("content_tree_sha256"),
                     "green_and_about_the_final_head_contents": not bad,
                     "steps": steps_of(r), "tests": tests_of(r), "frozen_base": base_of(r)})
    facts: dict = {"final_head": final, "final_head_content_tree_sha256": content,
                   "slot_receipts": rows, "receipts_commit": None}
    if len(commits) != 1 or None in commits:
        problems.append(f"the slot receipts at {final[:12]} name {len(commits)} commit(s), "
                        "not one")
        return facts, problems
    run_on = commits.pop()
    facts["receipts_commit"] = run_on
    if not in_clone(run_on):
        problems.append(f"commit {run_on} of the slot receipts is not in this clone")
        return facts, problems
    facts["receipts_commit_is_the_final_head"] = run_on == final
    facts["receipts_commit_is_an_ancestor_of_the_final_head"] = _git(
        "merge-base", "--is-ancestor", run_on, final).returncode == 0
    if not facts["receipts_commit_is_an_ancestor_of_the_final_head"]:
        problems.append(f"{run_on[:12]} is not an ancestor of {final[:12]}")
    changed = _git("diff", "--name-only", "-z", run_on, final).stdout.decode().split("\0")
    changed = sorted(x for x in changed if x)
    outside = [x for x in changed if not x.startswith(ci.CI_DIR + "/")]
    facts["commits_from_receipts_commit_to_final_head"] = len(
        _git("rev-list", f"{run_on}..{final}").stdout.split())
    facts["paths_changed_between_them"] = changed
    facts["paths_changed_outside_results_ci"] = outside
    facts["receipts_commit_content_tree_sha256"] = ci.content_tree_sha256(run_on)
    if outside:
        problems.append(f"{len(outside)} path(s) outside {ci.CI_DIR}/ differ between "
                        f"{run_on[:12]} and {final[:12]} (first: {outside[0]})")
    if facts["receipts_commit_content_tree_sha256"] != content:
        problems.append(f"the content hash of {run_on[:12]} is not that of {final[:12]}")
    return facts, problems


# ------------------------------------------------------------------ the rules


ATTEMPTS = "run_attempts"                       # results/ci/run_attempts/<wave>/ (D204)
ATTEMPTS_RECORD = "RUN_ATTEMPTS.json"


def attempts_record(wave: str, pin: dict, ci_dir: Path = HERE) -> dict | None:
    """The stored record of every attempt of the pinned run (D204), or None when there is
    none, it has a problem of its own, or it is of another commit or run."""
    f = ci_dir / ATTEMPTS / wave / ATTEMPTS_RECORD
    if not f.is_file():
        return None
    try:
        rec = json.loads(f.read_text())
    except ValueError:
        return None
    if rec.get("problems") != [] or rec.get("commit") != pin["final_head"] \
            or rec.get("run_id") != pin["run_id"]:
        return None
    return rec


def open_step_jobs(run: dict, attempts: dict | None) -> set[str]:
    """Names of the jobs whose step list the attempts record holds as not final: the job
    concluded success in the attempt the run is at, and the receipt the record counts for
    a tier was uploaded by that very job with every step passed."""
    if not attempts or (attempts.get("run") or {}).get("run_attempt") != run.get("run_attempt"):
        return set()
    out = set()
    for j in attempts.get("jobs_concluded_success_whose_step_list_is_not_final", []):
        if j.get("attempt") != run.get("run_attempt"):
            continue
        if any(t.get("job_id") == j.get("job_id") and t.get("job") == j.get("job")
               and t.get("job_conclusion") == "success" and t.get("steps")
               and t.get("steps") == t.get("steps_passed") for t in attempts.get("tiers", [])):
            out.add(j.get("job"))
    return out


def counted_artifact(tier: str, attempts: dict | None) -> int | None:
    for t in (attempts or {}).get("tiers", []):
        if t.get("tier") == tier and t.get("job_conclusion") == "success":
            return t.get("counted_artifact")
    return None


def run_problems(run: dict | None, pin: dict, attempts: dict | None = None) -> list[str]:
    """`attempts` is the D204 record of the run, when one is stored; without it every step
    that is not a completed success or skip is refused, as before D211."""
    final, rid = pin["final_head"], pin["run_id"]
    if run is None:
        return [f"run {rid} is not among the runs observed"]
    bad = []
    if run.get("head_sha") != final:
        bad.append(f"stale: run {rid} is of commit {run.get('head_sha')}, not of {final}")
    if run.get("head_branch") != pin["branch"]:
        bad.append(f"run {rid} is of branch {run.get('head_branch')}, not of {pin['branch']}")
    if run.get("path") != ci.WORKFLOW_FILE:
        bad.append(f"run {rid} was started by {run.get('path')}, not by {ci.WORKFLOW_FILE}")
    if run.get("status") != "completed":
        bad.append(f"run {rid} is {run.get('status')}, not completed")
    elif run.get("conclusion") != "success":
        bad.append(f"run {rid} concluded {run.get('conclusion')}, not success")
    jobs = run.get("jobs") or []
    if len(jobs) < len(ci.ACTIONS_RECEIPTS):
        bad.append(f"run {rid} lists {len(jobs)} job(s); the workflow has one per hosted tier")
    not_final = open_step_jobs(run, attempts)
    for j in jobs:
        if j.get("conclusion") != "success":
            bad.append(f"job {j.get('name')} of run {rid} concluded {j.get('conclusion')}")
        held = j.get("conclusion") == "success" and j.get("name") in not_final
        if any(s.get("conclusion") not in ("success", "skipped")
               and not (held and s.get("status") != "completed" and s.get("conclusion") is None)
               for s in j.get("steps", [])):
            bad.append(f"job {j.get('name')} of run {rid} has a workflow step that did not succeed")
    return bad


def other_run_problems(runs: list[dict], pin: dict) -> list[str]:
    return [f"run {r.get('id')} of the same commit is {r.get('status')}/{r.get('conclusion')}"
            for r in runs if r.get("id") != pin["run_id"] and r.get("head_sha") == pin["final_head"]
            and not (r.get("status") == "completed" and r.get("conclusion") == "success")]


def hosted_receipt_problems(tier: str, data: bytes, pin: dict, content: str) -> list[str]:
    try:
        r = json.loads(data)
    except ValueError:
        return [f"the {tier} receipt is not JSON"]
    bad = []
    if r.get("tier") != tier:
        bad.append(f"the {tier} artifact holds a receipt of tier {r.get('tier')}")
    if r.get("commit") != pin["final_head"]:
        bad.append(f"stale: the {tier} receipt names commit {r.get('commit')}, "
                   f"not {pin['final_head']}")
    return bad + [f"the {tier} receipt: {x}" for x in ci.receipt_problems(r, content)]


def pair_problems(tier: str, hosted: dict, slot: dict | None) -> list[str]:
    """A receipt of the final head against the slot receipt of the same tier."""
    if slot is None or not slot.get("present"):
        return [f"no slot receipt of tier {tier} to reconcile with"]
    bad = []
    if hosted.get("content_tree_sha256") != slot.get("content_tree_sha256"):
        bad.append(f"{tier}: the two receipts are about different contents")
    if steps_of(hosted) != slot["steps"]:
        bad.append(f"{tier}: the two receipts do not record the same steps with the same status")
    if tests_of(hosted)["collected"] != slot["tests"]["collected"]:
        bad.append(f"{tier}: the two receipts collected a different number of tests")
    if base_of(hosted) != slot["frozen_base"]:
        bad.append(f"{tier}: the two receipts compared with different frozen bases")
    return bad


# ------------------------------------------------------------------ network side


def collect(wave: str, api, download, remote_head: str | None, now: str) -> tuple[dict, dict]:
    """(observation, {receipt file name: bytes}) or Refused. `api(path)` returns the JSON
    of one REST path, `download(artifact_id)` the zip of one artifact; nothing is written."""
    pin = FINAL_HEADS[wave]
    final, rid = pin["final_head"], pin["run_id"]
    if not in_clone(final):
        raise Refused([f"commit {final} is not in this clone; nothing about it is claimed"])
    problems: list[str] = []
    if remote_head != final:
        problems.append(f"stale: the remote head of {pin['branch']} is {remote_head}, not the "
                        f"pinned commit {final}")
    facts, slot_bad = slot_facts(final)
    problems += slot_bad
    one = api(f"/repos/{ci.REPO}/actions/runs/{rid}")
    listed = api(f"/repos/{ci.REPO}/actions/runs?head_sha={final}&per_page=100")
    heads = {r.get("id"): r for r in listed.get("workflow_runs", []) if r.get("head_sha") == final}
    heads.setdefault(one.get("id"), one)       # the pinned run is recorded even when it is not listed
    runs = []
    for r in heads.values():
        detail = ({"jobs": [], "artifacts": []} if r.get("id") != rid
                  else _detail(rid, api))
        runs.append({**{k: r.get(k) for k in ci.RUN_KEYS}, **detail})
    run = next((r for r in runs if r["id"] == rid), None)
    attempts = attempts_record(wave, pin)
    problems += run_problems(run, pin, attempts) + other_run_problems(runs, pin)
    if problems:                               # no artifact of a run that is refused is read
        raise Refused(problems)
    content = facts["final_head_content_tree_sha256"]
    slot_by_tier = {s.get("tier"): s for s in facts["slot_receipts"]
                    if s["path"] in ci.ACTIONS_RECEIPTS.values()}
    files: dict[str, bytes] = {}
    stored = []
    for tier, dest in ci.ACTIONS_RECEIPTS.items():
        want = ARTIFACT_PREFIX[tier] + final
        named = [a for a in run["artifacts"] if a["name"] == want]
        if len(named) > 1:                     # a run that was run again holds a name per attempt
            counted = counted_artifact(tier, attempts)
            art = next((a for a in named if a["id"] == counted), None)
            if art is None:
                problems.append(f"run {rid} holds {len(named)} artifacts named {want} and no stored "
                                f"record of its attempts ({ci.CI_DIR}/{ATTEMPTS}/{wave}/) says which "
                                "one the job that succeeded uploaded")
                continue
        else:
            art = named[0] if named else None
        if art is None or art.get("expired"):
            problems.append(f"run {rid} has no unexpired artifact {want}")
            continue
        blob = download(art["id"])
        digest = art.get("digest")
        if digest and digest != "sha256:" + sha256(blob):
            problems.append(f"the bytes of artifact {want} are not the digest the API gives")
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                name = next((n for n in z.namelist() if n.endswith("validation_receipt.json")), None)
                data = z.read(name) if name else None
        except zipfile.BadZipFile:
            data = None
        if data is None:
            problems.append(f"artifact {want} holds no validation_receipt.json")
            continue
        bad = hosted_receipt_problems(tier, data, pin, content)
        if not bad:
            bad = pair_problems(tier, json.loads(data), slot_by_tier.get(tier))
        problems += bad
        files[Path(dest).name] = data
        stored.append({"path": logical(wave, Path(dest).name), "run_id": rid,
                       "artifact": art["name"], "artifact_zip_digest": digest,
                       "sha256": sha256(data),
                       **({"artifact_id": art["id"], "artifacts_of_that_name": len(named)}
                          if len(named) > 1 else {})})
    if problems:
        raise Refused(problems)
    obs = {"what": "GitHub Actions runs of one commit as returned by the REST API, listed by "
                   "commit id; runs of other commits are not listed",
           "repository": ci.REPO, "workflow_file": ci.WORKFLOW_FILE,
           "observed_at_utc": now, "wave": wave, "commit": final,
           "branch": pin["branch"], "remote_head_of_branch_at_observation": remote_head,
           "pinned_run_id": rid,
           "runs": runs, "receipts": stored, "notes": []}
    return obs, files


def _detail(run_id: int, api) -> dict:
    """ci.run_detail with an injected reader: jobs with their steps, and the artifacts."""
    jobs = api(f"/repos/{ci.REPO}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]
    arts = api(f"/repos/{ci.REPO}/actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
    return {
        "jobs": [{"name": j["name"], "status": j["status"], "conclusion": j["conclusion"],
                  "started_at": j.get("started_at"), "completed_at": j.get("completed_at"),
                  "runner_os_label": (j.get("labels") or [None])[0],
                  "steps": [{"name": st["name"], "status": st["status"],
                             "conclusion": st["conclusion"]} for st in j.get("steps", [])]}
                 for j in jobs],
        "artifacts": [{"id": x["id"], "name": x["name"], "size_in_bytes": x["size_in_bytes"],
                       "expired": x["expired"], "digest": x.get("digest")} for x in arts]}


# ------------------------------------------------------------------ offline side


def evidence(wave: str, ci_dir: Path = HERE) -> dict:
    """The reconciliation, recomputed from the stored files under ci_dir/<wave>/ and from
    git objects of the pinned commits. `problems` empty is the only passing state."""
    pin = FINAL_HEADS[wave]
    final, rid = pin["final_head"], pin["run_id"]
    out: dict = {
        "what": "the hosted run of the last pushed commit of a wave, reconciled with the "
                "receipts in the slot at that commit; generated by "
                f"{ci.CI_DIR}/final_head_evidence.py, every value read from the stored "
                "observation, the stored receipts or git",
        "depends_on_head": False, "wave": wave, "branch": pin["branch"],
        "final_head": final, "pinned_run_id": rid}
    problems: list[str] = []
    out["problems"] = problems
    if not in_clone(final):
        problems.append(f"commit {final} is not in this clone; nothing about it is claimed")
        out["verdict"] = "unverifiable_in_this_clone"
        return out
    facts, slot_bad = slot_facts(final)
    problems += slot_bad
    out.update({k: v for k, v in facts.items() if k != "final_head"})
    content = facts["final_head_content_tree_sha256"]
    f = ci_dir / STORE / wave / FINAL_OBS
    if not f.is_file():
        problems.append(f"{ci.CI_DIR}/{STORE}/{wave}/{FINAL_OBS} is absent: the run was not stored")
        out["verdict"] = "not_stored"
        return out
    obs = json.loads(f.read_text())
    out["observation"] = {"file": f"{ci.CI_DIR}/{STORE}/{wave}/{FINAL_OBS}",
                          "sha256": sha256(f.read_bytes()),
                          "observed_at_utc": obs.get("observed_at_utc"),
                          "remote_head_of_branch_at_observation":
                              obs.get("remote_head_of_branch_at_observation")}
    if obs.get("commit") != final:
        problems.append(f"the observation is about {obs.get('commit')}, not {final}")
    if obs.get("remote_head_of_branch_at_observation") != final:
        problems.append("stale: the branch did not point at the pinned commit when it was read")
    runs = obs.get("runs", [])
    run = next((r for r in runs if r.get("id") == rid), None)
    attempts = attempts_record(wave, pin, ci_dir)
    problems += run_problems(run, pin, attempts) + other_run_problems(runs, pin)
    if run is not None:
        out["run"] = {**{k: run.get(k) for k in ("id", "event", "status", "conclusion",
                                                 "head_branch", "head_sha", "run_attempt",
                                                 "created_at", "updated_at", "html_url")},
                      "jobs": [{"name": j["name"], "runner_os_label": j.get("runner_os_label"),
                                "conclusion": j["conclusion"],
                                "steps_succeeded": sum(s["conclusion"] == "success"
                                                       for s in j["steps"]),
                                "steps": len(j["steps"])} for j in run.get("jobs", [])]}
    out["runs_listed_for_the_commit"] = len([r for r in runs if r.get("head_sha") == final])
    slot_by_tier = {s.get("tier"): s for s in facts["slot_receipts"]
                    if s["path"] in ci.ACTIONS_RECEIPTS.values()}
    by_path = {s.get("path"): s for s in obs.get("receipts", [])}
    pairs = []
    for tier, dest in ci.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        path, s = logical(wave, name), by_path.get(logical(wave, name))
        p = ci_dir / STORE / wave / FINAL_DIR / name
        if s is None or not p.is_file():
            problems.append(f"{path} is absent or is not listed in the observation")
            continue
        data = p.read_bytes()
        if sha256(data) != s.get("sha256"):
            problems.append(f"{path} is not the bytes the observation stored")
            continue
        if s.get("run_id") != rid or s.get("artifact") != ARTIFACT_PREFIX[tier] + final:
            problems.append(f"{path} is recorded as artifact {s.get('artifact')} of run "
                            f"{s.get('run_id')}, not as the pinned run's artifact for {final[:12]}")
        bad = hosted_receipt_problems(tier, data, pin, content)
        r = json.loads(data) if not any("not JSON" in x for x in bad) else {}
        slot = slot_by_tier.get(tier)
        pair_bad = pair_problems(tier, r, slot) if r else []
        problems += bad + pair_bad
        pairs.append({
            "tier": tier,
            "final_head_receipt": {"path": path, "sha256": s["sha256"], "artifact": s["artifact"],
                                   "artifact_zip_digest": s.get("artifact_zip_digest"),
                                   "commit": r.get("commit"),
                                   "content_tree_sha256": r.get("content_tree_sha256"),
                                   "platform": r.get("platform"),
                                   "steps": len(r.get("steps", [])),
                                   "steps_passed": sum(x.get("status") == "passed"
                                                       for x in r.get("steps", [])),
                                   "tests": tests_of(r), "frozen_base": base_of(r)},
            "slot_receipt": None if slot is None else {
                "path": slot["path"], "sha256": slot.get("sha256"), "commit": slot.get("commit"),
                "content_tree_sha256": slot.get("content_tree_sha256"),
                "steps": len(slot.get("steps", [])),
                "steps_passed": sum(st == "passed" for _, st in slot.get("steps", [])),
                "tests": slot.get("tests"), "frozen_base": slot.get("frozen_base")},
            "same_contents": bool(r) and slot is not None
                             and r.get("content_tree_sha256") == slot.get("content_tree_sha256"),
            "same_steps_and_statuses": bool(r) and slot is not None
                                       and steps_of(r) == slot.get("steps"),
            "same_tests_collected": bool(r) and slot is not None
                                    and tests_of(r)["collected"] == slot["tests"]["collected"],
            "same_frozen_base": bool(r) and slot is not None
                                and base_of(r) == slot.get("frozen_base"),
            "reconciled": not bad and not pair_bad})
    out["pairs"] = pairs
    # dedupe, keep order: a slot problem is found once by slot_facts and can recur per pair
    problems[:] = list(dict.fromkeys(problems))
    out["verdict"] = ("final_head_run_green_stored_and_reconciled" if not problems
                      else "refused")
    out["what_this_is_not"] = [
        ("not a receipt of the wave: the closing record was rendered from the slot receipts "
         "and is not changed"),
        "not an archive of the wave: the slot, the index and the closing record are untouched",
        "not a statement about HEAD or about any commit after the pinned one",
        ("not a check that was not a step of the hosted jobs: the step lists in the stored "
         "receipts are what ran")]
    return out


def render(e: dict) -> str:
    n = e["wave"][1:]
    L = [f"# Wave-{n} final head: the hosted run, stored and reconciled", "",
         (f"Generated by `{ci.CI_DIR}/final_head_evidence.py write --wave {e['wave']}` from the "
          f"stored observation, the stored receipts and git; `check` re-renders it. No figure "
          "below is typed. It is about the commits it names and not about the tree it is read in."),
         "", f"**Verdict: `{e['verdict']}`.**", ""]
    if e["problems"]:
        L += ["Problems:", ""] + [f"- {p}" for p in e["problems"]] + [""]
    L += [f"- Branch `{e['branch']}`, last pushed commit `{e['final_head']}`."]
    if "final_head_content_tree_sha256" in e:
        L += [(f"- Content hash of that commit without `{ci.CI_DIR}/`: "
               f"`{e['final_head_content_tree_sha256']}`.")]
    if e.get("receipts_commit"):
        L += [(f"- The receipts in the slot at that commit were run on `{e['receipts_commit']}`"
               + (", which is that commit." if e.get("receipts_commit_is_the_final_head") else
                  f", {e.get('commits_from_receipts_commit_to_final_head')} commit(s) earlier "
                  f"(ancestor: {_yn(e.get('receipts_commit_is_an_ancestor_of_the_final_head'))}).")),
              (f"- Paths that differ between the two commits: "
               f"{len(e.get('paths_changed_between_them', []))}, of which outside "
               f"`{ci.CI_DIR}/`: {len(e.get('paths_changed_outside_results_ci', []))}. "
               f"Content hash of the earlier commit: "
               f"`{e.get('receipts_commit_content_tree_sha256')}`.")]
    o = e.get("observation")
    if o:
        L += [(f"- Read through the GitHub REST API at {o['observed_at_utc']} "
               f"(`{o['file']}`, SHA-256 `{o['sha256']}`); the branch pointed at "
               f"`{o['remote_head_of_branch_at_observation']}` then."),
              f"- Runs listed for the commit: {e.get('runs_listed_for_the_commit')}."]
    r = e.get("run")
    if r:
        L += ["", "## The run", "",
              (f"Run {r['id']} ({r['event']}, attempt {r['run_attempt']}) of `{r['head_sha']}` on "
               f"`{r['head_branch']}`: {r['status']}, {r['conclusion']}; created {r['created_at']}, "
               f"last updated {r['updated_at']}. {r['html_url']}"), ""]
        L += [f"- Job `{j['name']}` on `{j['runner_os_label']}`: {j['conclusion']}, "
              f"{j['steps_succeeded']} of {j['steps']} workflow steps succeeded." for j in r["jobs"]]
    if e.get("pairs"):
        L += ["", "## Receipts of the final head against the slot receipts", "",
              ("Each hosted job uploaded a receipt for the last commit. It is stored byte for "
               "byte and set beside the slot receipt of the same tier, which an earlier run of "
               "the same workflow wrote on the earlier commit."), "",
              ("| tier | receipt | run on | steps passed | tests collected | passed | failed or "
               "errored | skipped | frozen base |"), "|---|---|---|---|---|---|---|---|---|"]
        for p in e["pairs"]:
            for key in ("final_head_receipt", "slot_receipt"):
                x = p[key]
                if x is None:
                    L.append(f"| {p['tier']} | slot receipt | absent | | | | | | |")
                    continue
                t, b = x["tests"], x["frozen_base"]
                L.append(f"| {p['tier']} | `{x['path']}` | `{str(x['commit'])[:12]}` | "
                         f"{x['steps_passed']} of {x['steps']} | {t['collected']} | {t['passed']} | "
                         f"{t['failed_or_errored']} | {t['skipped']} | `{b['ref']}` at "
                         f"`{str(b['commit'])[:12]}` |")
        L += [""]
        for p in e["pairs"]:
            x = p["final_head_receipt"]
            L.append(f"- `{p['tier']}`: same contents {_yn(p['same_contents'])}, same steps and "
                     f"statuses {_yn(p['same_steps_and_statuses'])}, same number of tests "
                     f"collected {_yn(p['same_tests_collected'])}, same frozen base "
                     f"{_yn(p['same_frozen_base'])}; reconciled: **{_yn(p['reconciled'])}**. "
                     f"Stored file SHA-256 `{x['sha256']}`, artifact `{x['artifact']}`, "
                     f"content hash in the receipt `{x['content_tree_sha256']}`, platform "
                     f"`{x['platform']}`.")
    L += ["", "## What this is not", ""] + [f"- {x[0].upper() + x[1:]}." for x in
                                            e.get("what_this_is_not", [])]
    L += ["", "## Checks", "",
          (f"- `uv run python {ci.CI_DIR}/final_head_evidence.py check` (`make ci-final-head-check`): "
           "the stored bytes, every rule above and this rendering, from the files and git; no "
           "network, no token."),
          ("- `tests/test_final_head_evidence.py`: the same, and that a stale or mismatched run, "
           "receipt or slot is refused with nothing written.")]
    return "\n".join(L) + "\n"


def _yn(v) -> str:
    return "yes" if v else "no"


def outputs(wave: str, ci_dir: Path = HERE) -> tuple[dict, dict[Path, str]]:
    e = evidence(wave, ci_dir)
    return e, {ci_dir / STORE / wave / EVIDENCE: json.dumps(e, indent=1) + "\n",
               ci_dir / STORE / wave / EVIDENCE_NOTE: render(e)}


# ------------------------------------------------------------------ where a pin stands


def wave_number(wave: str) -> int:
    return int(wave[1:])


def archived_waves() -> dict:
    """wave -> the typed archive entry of receipt_index.py (branch, integrated head)."""
    key = "_malha_final_head_receipt_index"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / "receipt_index.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key].ARCHIVE


def frozen_base_of_wave(wave: str, root: Path = ROOT, branch: str | None = None) -> str | None:
    """The commit the frozen-base record names for the wave, None when it names none.

    D190: when the pin of the wave is on a branch that is not the wave's own (wave 11, whose
    order was ended on the wave-12 branch), the entry read is the one of that branch, by
    its `ref`. The entry numbered as the wave is then the head pushed with the order
    unfinished; it is not the commit the pin is about and is not compared with it."""
    f = root / FROZEN_BASES
    if not f.is_file():
        return None
    own = branch is None or branch == f"hillclimb/{wave}-integrated-malha"
    for b in json.loads(f.read_text()).get("bases", []):
        if (b.get("wave") == wave_number(wave)) if own else (b.get("ref") == branch):
            return b.get("commit")
    return None


def is_stored(wave: str, ci_dir: Path = HERE) -> bool:
    """Whether anything is under the wave's directory of the store. A directory that
    holds a part of an observation is stored and is judged by `evidence`, never pending."""
    d = ci_dir / STORE / wave
    return d.is_dir() and any(d.iterdir())


def placement(wave: str, ci_dir: Path = HERE, archive: dict | None = None,
              frozen: str | None = None) -> tuple[dict, list[str]]:
    """Where the pin of a wave stands in the tree this is run in, and what is wrong with
    it. Not part of the stored evidence: it reads the archive table, the frozen-base
    record and the archive directory, which later commits change."""
    pin = FINAL_HEADS[wave]
    final = pin["final_head"]
    archive = archived_waves() if archive is None else archive
    frozen = frozen_base_of_wave(wave, branch=pin["branch"]) if frozen is None else frozen
    a = archive.get(wave)
    out = {"wave": wave, "archived": a is not None, "stored": is_stored(wave, ci_dir),
           "frozen_base_commit_of_the_wave": frozen}
    problems: list[str] = []
    if frozen is not None and frozen != final:
        problems.append(f"the pin of {wave} is {final}; {FROZEN_BASES} names {frozen} "
                        "for the wave")
    if a is not None:
        if a.get("integrated_head") != final:
            problems.append(f"the pin of {wave} is {final}; the archive holds "
                            f"{a.get('integrated_head')} as its integrated head")
        if a.get("branch") != pin["branch"]:
            problems.append(f"the pin of {wave} is on {pin['branch']}; the archive names "
                            f"{a.get('branch')}")
        if not out["stored"]:
            problems.append(f"{wave} is archived and the run of its pushed head is not "
                            f"stored under {ci.CI_DIR}/{STORE}/{wave}/")
        problems += archive_copy_problems(wave, ci_dir)
    return out, problems


def archive_copy_problems(wave: str, ci_dir: Path = HERE) -> list[str]:
    """The archive directory of a wave holds byte copies of the stored observation and
    receipts (receipt_index.py reads the copy). Nothing is asked of a directory that
    does not exist: a test's copy of the store has none."""
    arch, store = ci_dir / wave, ci_dir / STORE / wave
    if not arch.is_dir() or not (store / FINAL_OBS).is_file():
        return []
    bad = []
    pairs = [(arch / FINAL_OBS, store / FINAL_OBS, True)]
    pairs += [(arch / FINAL_DIR / Path(p).name, store / FINAL_DIR / Path(p).name, False)
              for p in ci.ACTIONS_RECEIPTS.values()]
    for copy, src, required in pairs:
        name = f"{ci.CI_DIR}/{wave}/{copy.relative_to(arch).as_posix()}"
        if not copy.is_file():
            if required:
                bad.append(f"{name} is absent: the archive holds no copy of the stored "
                           "observation")
        elif not src.is_file() or copy.read_bytes() != src.read_bytes():
            bad.append(f"{name} is not the bytes stored under {ci.CI_DIR}/{STORE}/{wave}/")
    return bad


def red_pins() -> dict:
    """wave -> the pin of a pushed head whose run did not end green. This script stores
    green runs only; final_head_tests.py (D168) holds the others, stores them as red and
    checks them (second command of `make ci-final-head-check`). Read from the file, not
    imported at load: that script imports this one."""
    f = HERE / "final_head_tests.py"
    if not f.is_file():
        return {}
    key = "_malha_final_head_evidence_red"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, f)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key].RED_FINAL_HEADS


def coverage_problems(archive: dict | None = None, red: dict | None = None) -> list[str]:
    """An archived wave from REQUIRED_FROM on without a pin. Since D168 a pin of a red
    pushed head counts as a pin here; that it is stored as red is the other check's."""
    archive = archived_waves() if archive is None else archive
    red = red_pins() if red is None else red
    return [f"{w} is archived and has no pinned final head: the run of its pushed head "
            f"is neither stored nor checked"
            for w in sorted(archive, key=wave_number)
            if wave_number(w) >= REQUIRED_FROM and w not in FINAL_HEADS and w not in red]


def pending(wave: str) -> tuple[str, list[str]]:
    """The line and the problems of a pin whose run is not stored: the pinned commit and
    the slot at it are checked from git, nothing else can be."""
    pin = FINAL_HEADS[wave]
    final, rid = pin["final_head"], pin["run_id"]
    if not in_clone(final):
        return "", [f"commit {final} is not in this clone; nothing about it is claimed"]
    facts, problems = slot_facts(final)
    if problems:
        return "", problems
    return (f"pending (run {rid} of {final[:12]} is pinned and NOT stored; {wave} is not "
            f"archived; the slot receipts at that commit were run on "
            f"{facts['receipts_commit'][:12]}, "
            f"{len(facts['paths_changed_outside_results_ci'])} path(s) differ outside "
            f"{ci.CI_DIR}/; `make ci-final-head FINAL_HEAD_WAVE={wave}` stores it)"), []


def dry_run(wave: str, api, download, remote_head: str | None, ci_dir: Path = HERE,
            now: str | None = None, out=print) -> int:
    """Every request and every rule of `fetch`; what would be stored is printed and
    nothing is written, whether or not the wave is already stored."""
    try:
        obs, files = collect(wave, api, download, remote_head,
                             now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    except Refused as exc:
        for p in exc.problems:
            out(f"final head dry run: REFUSED ({p})")
        out("final head dry run: nothing was written")
        return REFUSED
    run = next(r for r in obs["runs"] if r["id"] == obs["pinned_run_id"])
    out(f"final head dry run: run {run['id']} of {obs['commit'][:12]} on {obs['branch']} is "
        f"{run['status']}/{run['conclusion']} with {len(run['jobs'])} job(s); the branch "
        f"points at {str(remote_head)[:12]}")
    for name, data in files.items():
        r = json.loads(data)
        t = tests_of(r)
        stored = ci_dir / STORE / wave / FINAL_DIR / name
        same = ("not stored" if not stored.is_file()
                else "equal to the stored bytes" if stored.read_bytes() == data
                else "NOT the stored bytes")
        out(f"final head dry run: {name} ({r.get('tier')} tier of {str(r.get('commit'))[:12]}, "
            f"{sum(s.get('status') == 'passed' for s in r.get('steps', []))} of "
            f"{len(r.get('steps', []))} steps passed, {t['collected']} tests collected, "
            f"{t['failed_or_errored']} failed or errored) reconciles with the slot receipt; "
            f"SHA-256 {sha256(data)}; {same}")
    out(f"final head dry run: {len(files)} receipt(s) would be stored; nothing was written")
    return OK


# ------------------------------------------------------------------ commands


def fetch(wave: str, api, download, remote_head: str | None, ci_dir: Path = HERE,
          now: str | None = None, out=print) -> int:
    """Store the pinned run and its receipts, or refuse and write nothing."""
    target = ci_dir / STORE / wave / FINAL_OBS
    if target.exists() or (ci_dir / STORE / wave / FINAL_DIR).exists():
        out(f"final head: {ci.CI_DIR}/{STORE}/{wave}/{FINAL_OBS} or {FINAL_DIR}/ exists; an observation "
            "is made once and not replaced")
        return REFUSED
    try:
        obs, files = collect(wave, api, download, remote_head,
                             now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    except Refused as exc:
        for p in exc.problems:
            out(f"final head: REFUSED ({p})")
        out("final head: nothing was written")
        return REFUSED
    (ci_dir / STORE / wave / FINAL_DIR).mkdir(parents=True)
    for name, data in files.items():
        (ci_dir / STORE / wave / FINAL_DIR / name).write_bytes(data)
    target.write_text(json.dumps(obs, indent=1) + "\n")
    e, texts = outputs(wave, ci_dir)
    for p, text in texts.items():
        p.write_text(text)
    out(f"final head: run {obs['pinned_run_id']} of {obs['commit'][:12]} stored with "
        f"{len(files)} receipt(s); verdict {e['verdict']}")
    for p in e["problems"]:
        out(f"final head: PROBLEM ({p})")
    return OK if not e["problems"] else REFUSED


def check(waves: list[str], ci_dir: Path = HERE, out=print, require_stored: bool = False,
          archive: dict | None = None, coverage: bool = False) -> int:
    """0 when every wave holds. A pin that is not stored is pending (0, or 2 with
    require_stored) while the wave is not archived and fails once it is. `coverage` adds
    the rule that an archived wave from REQUIRED_FROM on has a pin."""
    rc = OK
    if coverage:
        for p in coverage_problems(archive):
            out(f"final head: PROBLEM ({p})")
            rc = 1
    for wave in waves:
        where, placed = placement(wave, ci_dir, archive)
        if not where["stored"] and not where["archived"]:
            line, bad = pending(wave)
            for p in placed + bad:
                out(f"final head {wave}: PROBLEM ({p})")
            if placed or bad:
                rc = 1
                continue
            out(f"final head {wave}: {line}")
            if require_stored:
                out(f"final head {wave}: REFUSED (--require-stored: the run is not stored)")
                rc = rc or REFUSED
            continue
        e, texts = outputs(wave, ci_dir)
        e["problems"] = list(dict.fromkeys(e["problems"] + placed))
        stale = [p.name for p, text in texts.items() if not p.is_file() or p.read_text() != text]
        for p in e["problems"]:
            out(f"final head {wave}: PROBLEM ({p})")
        for name in stale:
            out(f"final head {wave}: STALE ({name} is not what the stored files render to)")
        if e["problems"] or stale:
            rc = 1
            continue
        out(f"final head {wave}: ok (run {e['pinned_run_id']} of {e['final_head'][:12]} is "
            f"green and stored; {len(e['pairs'])} receipt(s) of that commit reconciled with the "
            f"slot receipts run on {e['receipts_commit'][:12]}; "
            f"{len(e['paths_changed_outside_results_ci'])} path(s) differ outside {ci.CI_DIR}/)")
    return rc


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    wave = args[args.index("--wave") + 1] if "--wave" in args[:-1] else None
    if wave is not None and wave not in FINAL_HEADS:
        print(f"final head: --wave must be one of {', '.join(FINAL_HEADS)}")
        return REFUSED
    waves = [wave] if wave else list(FINAL_HEADS)
    if cmd == "check":
        return check(waves, require_stored="--require-stored" in args, coverage=wave is None)
    if cmd == "write":
        rc = OK
        for w in waves:
            e, texts = outputs(w)
            if e["verdict"] in ("not_stored", "unverifiable_in_this_clone"):
                print(f"final head {w}: {e['verdict']}; nothing is written")
                rc = 1
                continue
            for p, text in texts.items():
                p.write_text(text)
                print(f"wrote {p.relative_to(ROOT).as_posix()}")
            for p in e["problems"]:
                print(f"final head {w}: PROBLEM ({p})")
            rc = rc or (1 if e["problems"] else OK)
        return rc
    if cmd == "fetch":
        if wave is None:
            print("final head: fetch needs --wave")
            return REFUSED
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("final head: no GITHUB_TOKEN/GH_TOKEN; nothing was queried and nothing is written")
            return BLOCKED
        ref = subprocess.run(["git", "ls-remote", "origin",
                              f"refs/heads/{FINAL_HEADS[wave]['branch']}"], cwd=ROOT,
                             capture_output=True, text=True, check=False).stdout.split()
        return (dry_run if "--dry-run" in args else fetch)(
            wave, lambda path: ci.api(path, token),
            lambda artifact_id: ci.download_artifact(artifact_id, token),
            ref[0] if ref else None)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
