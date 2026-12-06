"""Every attempt of a pinned hosted run, stored, and which of them validated what (D204).

    uv run python results/ci/run_attempts.py fetch --wave w13             # needs GITHUB_TOKEN; one observation, all or nothing
    uv run python results/ci/run_attempts.py fetch --wave w13 --dry-run   # the same requests and rules, nothing written
    uv run python results/ci/run_attempts.py write --wave w13             # re-render the record from the stored files; no network
    uv run python results/ci/run_attempts.py check                        # every pinned run, from the stored files and git; no network

A workflow run that is run again keeps its id. The REST path of the run then answers
with the last attempt only: its conclusion, its jobs, and `run_attempt` as a bare
number. final_head_evidence.py (D145) and final_head_tests.py (D168) read that path, so
a run stored by them as `success` says nothing of an earlier attempt that did not end
that way, and a reader of the stored file cannot tell a run that was green once from a
run that was run until it was green. The wave-13 verifier found the second case at the
pushed head of wave 13 and reported it as told only outside the tree (not blocking, 4).

This script stores every attempt. `fetch` reads the pinned run, each attempt from the
first to the last, the jobs of each attempt with their steps, the annotations of each
job, the artifacts of the run and the bytes of each artifact, and writes all of it or
nothing:

    results/ci/run_attempts/<wave>/attempts_observation.json   what the API returned, trimmed to the keys read here
    results/ci/run_attempts/<wave>/receipts/<artifact id>.json  the validation receipt of each artifact that holds one, byte for byte
    results/ci/run_attempts/<wave>/RUN_ATTEMPTS.json, .md       the reading, recomputed from those files and git

The reading answers three questions and refuses to answer them loosely.

  Which attempts count.  An attempt counts as a validation run only when it is completed,
      concluded `success` and every one of its jobs concluded `success`. A cancelled,
      failed or timed-out attempt counts as none, whatever its jobs did, and it stays in
      the record with its jobs, the steps that did not succeed and the annotations.
  Which attempt ran what.  When only the jobs that did not succeed are run again, the
      new attempt lists the other jobs too, with the times of their first execution.
      A job of an attempt whose `completed_at` is before the attempt started did not run
      in it: it is `carried`, and its origin is the one earlier job with the same name,
      times, conclusion and runner. An attempt that ended `success` with a carried job
      did not run every tier.
  Which receipt counts.  An artifact is credited to the one executed job of the tier
      whose time span holds the artifact's `created_at`. Its receipt counts only when
      that job concluded `success`, the receipt is green, names the pinned commit and is
      about its contents. An artifact of the same name uploaded by a job that did not
      succeed is listed and never counted; neither is a second receipt of a tier.

It refuses (`fetch`) or fails (`check`) when
  - the run or an attempt is of another commit, branch or workflow file, or is not completed;
  - the attempts stored are not exactly 1 .. `run_attempt` of the run, in order (an
    attempt left out is the failure this script exists for);
  - the last attempt does not have the status and conclusion of the run;
  - a job is recorded under an attempt other than its own, or is of another commit;
  - an attempt concluded `success` and holds a job that did not, or did not conclude
    `success` and holds no job that says why;
  - a carried job has no origin, or more than one;
  - an artifact's bytes are not the digest the API gives, it can be credited to no job
    or to more than one, a job whose upload step succeeded has no artifact, or a stored
    receipt is not the bytes the observation names;
  - the run concluded `success` and a hosted tier has no counted receipt, or more than
    one, from a job the last attempt ran or carried;
  - RUN_ATTEMPTS.json or .md is not what the stored files render to.

`check` also reads the tree it runs in, and that part is printed and is in no stored
file: a run that D145 or D168 stored with `run_attempt` above 1 must have a record
here; a pin of the same wave there must be of the same commit and run; and when D145
has stored the run, the receipts it stored must be the artifacts counted here, by
digest, and never an artifact of the same name from a job that did not succeed.

The typed values are PINNED below. The cause of a cancellation is not typed: the
annotations of the job are stored as the API gave them, and the job's time limit is
read from the workflow file at the pinned commit. Who started or stopped an attempt is
not stored. The token is read from the environment, sent only in the request header
and never written. The script sits under results/ci/ for the reason closing_record.py
does: a receipt is about the tracked tree without this directory.
"""
from __future__ import annotations

import calendar
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DECISION = "D204"


def _load(name: str):
    key = f"_malha_run_attempts_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


fh = _load("final_head_evidence")
ci = fh.ci

STORE = "run_attempts"
OBS = "attempts_observation.json"
RECEIPT_DIR = "receipts"
RECORD = "RUN_ATTEMPTS.json"
NOTE = "RUN_ATTEMPTS.md"
OK, REFUSED, BLOCKED = 0, 2, 3

# wave -> the typed identifiers: the branch, the commit and the workflow run whose
# attempts are stored. The wave-13 pin is the pushed head of the wave-13 closing order
# and the run that push started (wave-13 verifier report, not blocking, 4)
PINNED = {
    "w13": {"branch": "hillclimb/w13-integrated-malha",
            "commit": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8",
            "run_id": 47219036052},
    # the first pushed head of the still-open wave-17 closing order and the hosted run
    # that completed red there (wave-17 verifier, blocking finding 1). This is not the
    # final head of a closed wave; storing it discloses the red attempt before the
    # repaired endgame is allowed to close. The pin is typed here; the observation and
    # artifact bytes are the evidence once `fetch` stores them, once and never replaced.
    "w17": {"branch": "hillclimb/w17-integrated-malha",
            "commit": "f1caac4fde598019c4f8f1ccfe5b17b289c3f495",
            "run_id": 47609288235},
    # the pushed head of the wave-18 integration and the hosted run that completed red
    # there (wave-18 verifier, blocking finding 1). As with w17, this pin stores red
    # evidence once; it neither counts the failed artifacts as validation nor closes a wave.
    "w18": {"branch": "hillclimb/w18-integrated-malha",
            "commit": "911a404e1a251889a5eb555436d31235933eef99",
            "run_id": 47623270817},
}

ATTEMPT_KEYS = ("id", "run_attempt", "event", "path", "status", "conclusion", "head_branch",
                "head_sha", "created_at", "updated_at", "run_started_at")
JOB_KEYS = ("id", "name", "run_attempt", "head_sha", "status", "conclusion", "created_at",
            "started_at", "completed_at", "runner_id")
STEP_KEYS = ("number", "name", "status", "conclusion", "started_at", "completed_at")
ARTIFACT_KEYS = ("id", "name", "size_in_bytes", "expired", "digest", "created_at")
RECEIPT_MEMBER = "validation_receipt.json"
TIER_OF_PREFIX = {v: k for k, v in fh.ARTIFACT_PREFIX.items()}
sha256 = fh.sha256
Refused = fh.Refused


def seconds(stamp: str | None) -> int | None:
    """An API time stamp (UTC, to the second) as seconds; None when there is none."""
    if not stamp:
        return None
    try:
        return calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def span(a: str | None, b: str | None) -> int | None:
    x, y = seconds(a), seconds(b)
    return None if x is None or y is None else y - x


def logical(wave: str, name: str) -> str:
    return f"{ci.CI_DIR}/{STORE}/{wave}/{name}"


# ------------------------------------------------------------------ git side


def workflow_jobs(commit: str) -> dict:
    """job name -> its time limit and the prefix of the artifact it uploads, read from
    the workflow file at the commit. A job the file does not hold is not in the answer."""
    blob = fh._git("show", f"{commit}:{ci.WORKFLOW_FILE}")
    if blob.returncode != 0:
        return {}
    jobs: dict = {}
    current, inside = None, False
    for line in blob.stdout.decode().splitlines():
        if re.match(r"^jobs:\s*$", line):
            inside = True
            continue
        if not inside:
            continue
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            current = jobs.setdefault(m.group(1), {"timeout_minutes": None,
                                                   "artifact_prefix": None})
            continue
        if current is None:
            continue
        m = re.match(r"^    timeout-minutes:\s*(\d+)\s*$", line)
        if m:
            current["timeout_minutes"] = int(m.group(1))
        m = re.match(r"^\s+name:\s*([A-Za-z0-9_-]+-)\$\{\{\s*github\.sha\s*\}\}\s*$", line)
        if m:
            current["artifact_prefix"] = m.group(1)
    return jobs


# ------------------------------------------------------------------ the reading


def carried(job: dict, attempt: dict) -> bool:
    """A job listed by an attempt that had ended before the attempt started."""
    end, start = seconds(job.get("completed_at")), seconds(attempt.get("run_started_at"))
    return attempt.get("run_attempt", 1) > 1 and end is not None and start is not None \
        and end < start


def origins(job: dict, attempt: dict, attempts: list[dict]) -> list[dict]:
    """The executed jobs of earlier attempts a carried job can be the copy of."""
    same = ("name", "started_at", "completed_at", "conclusion", "runner_id")
    return [j for a in attempts if a.get("run_attempt", 0) < attempt.get("run_attempt", 0)
            for j in a.get("jobs", []) if not carried(j, a)
            and all(j.get(k) == job.get(k) for k in same)]


def executed_jobs(attempts: list[dict]) -> list[tuple[dict, dict]]:
    return [(a, j) for a in attempts for j in a.get("jobs", []) if not carried(j, a)]


def uploaders(art: dict, attempts: list[dict], wf: dict, commit: str) -> list[tuple[dict, dict]]:
    """The executed jobs that can have uploaded an artifact: the job's artifact name in
    the workflow file is the artifact's, and the job was running when it was created."""
    made = seconds(art.get("created_at"))
    out = []
    for a, j in executed_jobs(attempts):
        prefix = (wf.get(j.get("name")) or {}).get("artifact_prefix")
        lo, hi = seconds(j.get("started_at")), seconds(j.get("completed_at"))
        if prefix and prefix + commit == art.get("name") and None not in (made, lo, hi) \
                and lo <= made <= hi:
            out.append((a, j))
    return out


def attempt_counts(a: dict) -> tuple[bool, str | None]:
    """Whether an attempt is a validation run, and why not when it is not."""
    if a.get("status") != "completed":
        return False, f"the attempt is {a.get('status')}, not completed"
    if a.get("conclusion") != "success":
        return False, f"the attempt concluded {a.get('conclusion')}, not success"
    bad = [j.get("name") for j in a.get("jobs", []) if j.get("conclusion") != "success"]
    if bad:
        return False, f"job {bad[0]} of the attempt did not conclude success"
    if not a.get("jobs"):
        return False, "the attempt lists no job"
    return True, None


def reading(obs: dict, pin: dict, receipts: dict[int, bytes | None]) -> dict:
    """The record of one observation. `receipts` maps an artifact id to the stored bytes
    of its receipt (None: the file the observation names is absent). `problems` empty is
    the only consistent state; nothing here reads the network or the working tree."""
    commit, rid = pin["commit"], pin["run_id"]
    problems: list[str] = []
    out: dict = {
        "what": "every attempt of one pinned hosted run, which attempt ran which job, and "
                "which receipts count; generated by "
                f"{ci.CI_DIR}/run_attempts.py ({DECISION}), every value read from the stored "
                "observation, the stored receipts or git",
        "depends_on_head": False, "wave": obs.get("wave"), "branch": pin["branch"],
        "commit": commit, "run_id": rid, "problems": problems}
    if not fh.in_clone(commit):
        problems.append(f"commit {commit} is not in this clone; nothing about it is claimed")
        out["verdict"] = "unverifiable_in_this_clone"
        return out
    content = ci.content_tree_sha256(commit)
    wf = workflow_jobs(commit)
    run, attempts = obs.get("run") or {}, obs.get("attempts") or []
    if obs.get("commit") != commit or obs.get("run_id") != rid:
        problems.append(f"the observation is about run {obs.get('run_id')} of "
                        f"{obs.get('commit')}, not run {rid} of {commit}")

    def identity(what: str, r: dict) -> None:
        if r.get("id") != rid:
            problems.append(f"{what} has id {r.get('id')}, not {rid}")
        if r.get("head_sha") != commit:
            problems.append(f"stale: {what} is of commit {r.get('head_sha')}, not of {commit}")
        if r.get("head_branch") != pin["branch"]:
            problems.append(f"{what} is of branch {r.get('head_branch')}, not of {pin['branch']}")
        if r.get("path") != ci.WORKFLOW_FILE:
            problems.append(f"{what} was started by {r.get('path')}, not by {ci.WORKFLOW_FILE}")
        if r.get("status") != "completed":
            problems.append(f"{what} is {r.get('status')}, not completed")

    identity(f"run {rid}", run)
    last = run.get("run_attempt")
    numbers = [a.get("run_attempt") for a in attempts]
    if not isinstance(last, int) or numbers != list(range(1, (last or 0) + 1)):
        problems.append(f"the run is at attempt {last} and the attempts stored are "
                        f"{numbers}: every attempt from 1 to {last} is stored, in order, or "
                        "none is")
    for a in attempts:
        identity(f"attempt {a.get('run_attempt')} of run {rid}", a)
    if attempts and (attempts[-1].get("status"), attempts[-1].get("conclusion")) != (
            run.get("status"), run.get("conclusion")):
        problems.append(f"the last attempt stored is {attempts[-1].get('status')}/"
                        f"{attempts[-1].get('conclusion')} and the run is {run.get('status')}/"
                        f"{run.get('conclusion')}")

    # ---- attempts and their jobs
    rows = []
    for a in attempts:
        n = a.get("run_attempt")
        counts, why = attempt_counts(a)
        jobs = []
        for j in a.get("jobs", []):
            if j.get("run_attempt") != n:
                problems.append(f"job {j.get('id')} ({j.get('name')}) is recorded under attempt "
                                f"{n} and is of attempt {j.get('run_attempt')}")
            if j.get("head_sha") != commit:
                problems.append(f"job {j.get('id')} ({j.get('name')}) is of commit "
                                f"{j.get('head_sha')}")
            is_carried = carried(j, a)
            origin = None
            if is_carried:
                found = origins(j, a, attempts)
                if len(found) != 1:
                    problems.append(f"job {j.get('id')} ({j.get('name')}) of attempt {n} ended "
                                    f"before the attempt started and {len(found)} earlier "
                                    "job(s) have its name, times, conclusion and runner; "
                                    "one is needed to say where it ran")
                else:
                    origin = {"attempt": found[0].get("run_attempt"), "job_id": found[0].get("id")}
            steps = j.get("steps") or []
            limit = (wf.get(j.get("name")) or {}).get("timeout_minutes")
            took = span(j.get("started_at"), j.get("completed_at"))
            timed = [(span(s.get("started_at"), s.get("completed_at")), s) for s in steps]
            timed = [(t, s) for t, s in timed if t is not None]
            longest = max(timed, key=lambda x: x[0], default=None)
            open_steps = [s for s in steps if s.get("status") != "completed"]
            jobs.append({
                "id": j.get("id"), "name": j.get("name"),
                "tier": TIER_OF_PREFIX.get((wf.get(j.get("name")) or {}).get("artifact_prefix")),
                "conclusion": j.get("conclusion"),
                "executed_in_this_attempt": not is_carried,
                "carried_from": origin,
                "started_at": j.get("started_at"), "completed_at": j.get("completed_at"),
                "seconds": took,
                "time_limit_minutes_in_the_workflow_file_at_the_commit": limit,
                "ran_to_the_time_limit": None if limit is None or took is None
                else took >= limit * 60,
                "steps": len(steps),
                "steps_by_conclusion": _tally(s.get("conclusion") for s in steps),
                "steps_the_api_does_not_list_as_completed": len(open_steps),
                "step_list_is_final": not open_steps,
                "steps_that_did_not_succeed": [
                    {"number": s.get("number"), "name": s.get("name"), "status": s.get("status"),
                     "conclusion": s.get("conclusion"), "started_at": s.get("started_at"),
                     "completed_at": s.get("completed_at"),
                     "seconds": span(s.get("started_at"), s.get("completed_at"))}
                    for s in steps if s.get("status") == "completed"
                    and s.get("conclusion") not in ("success", "skipped")],
                "longest_step": None if longest is None else {
                    "number": longest[1].get("number"), "name": longest[1].get("name"),
                    "conclusion": longest[1].get("conclusion"), "seconds": longest[0]},
                "failure_annotations": [x.get("message") for x in j.get("annotations") or []
                                        if x.get("annotation_level") == "failure"]})
        if a.get("conclusion") == "success" and any(j["conclusion"] != "success" for j in jobs):
            problems.append(f"attempt {n} is stored as success and holds a job that did not "
                            "conclude success")
        if a.get("status") == "completed" and a.get("conclusion") != "success" \
                and all(j["conclusion"] == "success" for j in jobs):
            problems.append(f"attempt {n} concluded {a.get('conclusion')} and no job stored for "
                            "it says why: a job of it was left out")
        rows.append({"attempt": n, "status": a.get("status"), "conclusion": a.get("conclusion"),
                     "run_started_at": a.get("run_started_at"), "updated_at": a.get("updated_at"),
                     "counts_as_a_validation_run": counts, "why_not": why,
                     "jobs_executed": [j["name"] for j in jobs if j["executed_in_this_attempt"]],
                     "tiers_executed": [j["tier"] for j in jobs if j["executed_in_this_attempt"]],
                     "tiers_carried_from_an_earlier_attempt":
                         [j["tier"] for j in jobs if not j["executed_in_this_attempt"]],
                     "jobs_carried_from_an_earlier_attempt":
                         [j["name"] for j in jobs if not j["executed_in_this_attempt"]],
                     "jobs": jobs})
    out["run"] = {k: run.get(k) for k in ("status", "conclusion", "run_attempt", "event",
                                          "created_at", "updated_at", "html_url")}
    out["attempts"] = rows

    # ---- artifacts and their receipts
    arts = []
    for x in obs.get("artifacts") or []:
        aid = x.get("id")
        row: dict = {"id": aid, "name": x.get("name"), "created_at": x.get("created_at"),
                     "size_in_bytes": x.get("size_in_bytes"), "digest": x.get("digest"),
                     "expired_at_observation": x.get("expired"),
                     "members": len(x.get("members") or []), "uploaded_by": None,
                     "holds_a_receipt": x.get("receipt") is not None, "receipt": None,
                     "counted": False, "why_not_counted": None}
        if x.get("zip_sha256") is None:
            row["why_not_counted"] = "the artifact was not downloaded (expired)"
        elif x.get("digest") != "sha256:" + x["zip_sha256"]:
            problems.append(f"the bytes of artifact {aid} ({x.get('name')}) were not the digest "
                            "the API gives")
        who = uploaders(x, attempts, wf, commit)
        if len(who) != 1:
            problems.append(f"artifact {aid} ({x.get('name')}, created {x.get('created_at')}) "
                            f"can be credited to {len(who)} executed job(s), not to one")
        else:
            a, j = who[0]
            row["uploaded_by"] = {"job_id": j.get("id"), "job": j.get("name"),
                                  "job_conclusion": j.get("conclusion"),
                                  "attempt": a.get("run_attempt"),
                                  "attempt_conclusion": a.get("conclusion")}
        rec = x.get("receipt")
        has_member = any(m.endswith(RECEIPT_MEMBER) for m in x.get("members") or [])
        if (rec is not None) != has_member:
            problems.append(f"artifact {aid}: the member list and the receipt entry disagree on "
                            f"whether it holds a {RECEIPT_MEMBER}")
        green = False
        if rec is not None:
            data = receipts.get(aid)
            path = rec.get("stored_as")
            if data is None:
                problems.append(f"{path} is absent")
            elif sha256(data) != rec.get("sha256"):
                problems.append(f"{path} is not the bytes the observation stored")
            else:
                tier = TIER_OF_PREFIX.get(str(x.get("name"))[:-len(commit)])
                bad = fh.hosted_receipt_problems(tier, data, {"final_head": commit}, content)
                r = {} if any("not JSON" in b for b in bad) else json.loads(data)
                green = not bad
                row["receipt"] = {"path": path, "sha256": rec.get("sha256"), "tier": r.get("tier"),
                                  "commit": r.get("commit"),
                                  "content_tree_sha256": r.get("content_tree_sha256"),
                                  "steps": len(r.get("steps", [])),
                                  "steps_passed": sum(s.get("status") == "passed"
                                                      for s in r.get("steps", [])),
                                  "tests": fh.tests_of(r),
                                  "green_and_about_the_commit_contents": green,
                                  "problems": bad}
        up = row["uploaded_by"]
        if up is None:
            row["why_not_counted"] = row["why_not_counted"] or "no single job uploaded it"
        elif up["job_conclusion"] != "success":
            row["why_not_counted"] = (f"uploaded by job {up['job']} of attempt {up['attempt']}, "
                                      f"which concluded {up['job_conclusion']}")
        elif rec is None:
            row["why_not_counted"] = row["why_not_counted"] or f"it holds no {RECEIPT_MEMBER}"
        elif not green:
            row["why_not_counted"] = "its receipt is not green and about the commit's contents"
        else:
            row["counted"] = True
        arts.append(row)
    out["artifacts"] = arts
    credited = {(r["uploaded_by"] or {}).get("job_id") for r in arts}
    for a, j in executed_jobs(attempts):
        uploaded = any(s.get("conclusion") == "success" and "upload" in str(s.get("name")).lower()
                       and "post" not in str(s.get("name")).lower()
                       for s in j.get("steps") or [])
        if uploaded and (wf.get(j.get("name")) or {}).get("artifact_prefix") \
                and j.get("id") not in credited:
            problems.append(f"job {j.get('id')} ({j.get('name')}) of attempt "
                            f"{a.get('run_attempt')} has an upload step that succeeded and no "
                            "artifact stored for it: an artifact was left out")

    # ---- what the run validated, tier by tier
    final_jobs = {}                 # job id an artifact is credited to -> how the last attempt holds it
    if rows:
        for j in rows[-1]["jobs"]:
            if j["executed_in_this_attempt"]:
                final_jobs[j["id"]] = "executed"
            elif j["carried_from"]:
                final_jobs[j["carried_from"]["job_id"]] = "carried"
    tiers = []
    for tier in ci.ACTIONS_RECEIPTS:
        mine = [r for r in arts if r["name"] == fh.ARTIFACT_PREFIX[tier] + commit]
        good = [r for r in mine if r["counted"] and r["uploaded_by"]["job_id"] in final_jobs]
        t: dict = {"tier": tier, "artifacts_of_the_tier": [r["id"] for r in mine],
                   "artifacts_not_counted": [r["id"] for r in mine if r not in good],
                   "counted_artifact": None}
        if len(good) == 1:
            g = good[0]
            up = g["uploaded_by"]
            t.update({"counted_artifact": g["id"], "artifact_zip_digest": g["digest"],
                      "receipt_sha256": g["receipt"]["sha256"], "job": up["job"],
                      "job_id": up["job_id"], "job_conclusion": up["job_conclusion"],
                      "job_ran_in_attempt": up["attempt"],
                      "conclusion_of_that_attempt": up["attempt_conclusion"],
                      "held_by_the_last_attempt_as": final_jobs[up["job_id"]],
                      "tests": g["receipt"]["tests"],
                      "steps": g["receipt"]["steps"],
                      "steps_passed": g["receipt"]["steps_passed"]})
        elif run.get("conclusion") == "success":
            problems.append(f"the run concluded success and tier {tier} has {len(good)} counted "
                            "receipt(s) from a job the last attempt ran or carried, not one")
        tiers.append(t)
    out["tiers"] = tiers
    not_counted = [{"attempt": r["attempt"], "conclusion": r["conclusion"]} for r in rows
                   if not r["counts_as_a_validation_run"]]
    out["attempts_stored"] = len(rows)
    out["attempts_counted_as_validation_runs"] = [r["attempt"] for r in rows
                                                  if r["counts_as_a_validation_run"]]
    out["attempts_not_counted"] = not_counted
    out["last_attempt_ran_every_job"] = bool(rows) and not rows[-1][
        "jobs_carried_from_an_earlier_attempt"]
    out["tiers_whose_job_ran_in_an_attempt_that_is_not_counted"] = [
        t["tier"] for t in tiers if t["counted_artifact"] is not None
        and t["conclusion_of_that_attempt"] != "success"]
    out["steps_concluded_failure_in_any_attempt"] = sum(
        j["steps_by_conclusion"].get("failure", 0) for r in rows for j in r["jobs"]
        if j["executed_in_this_attempt"])
    out["jobs_concluded_success_whose_step_list_is_not_final"] = [
        {"attempt": r["attempt"], "job": j["name"], "job_id": j["id"],
         "steps_not_listed_as_completed": j["steps_the_api_does_not_list_as_completed"]}
        for r in rows for j in r["jobs"]
        if j["conclusion"] == "success" and not j["step_list_is_final"]]
    if problems:
        out["verdict"] = "inconsistent"
    elif run.get("conclusion") != "success":
        out["verdict"] = "not_success"
    elif not not_counted:
        out["verdict"] = "success_and_every_attempt_counts"
    else:
        out["verdict"] = "success_on_the_last_attempt_after_attempts_that_do_not_count"
    out["what_this_is_not"] = [
        "a statement about HEAD or about any commit other than the pinned one",
        ("a count of validation runs larger than the attempts listed as counted: an attempt "
        "that did not conclude success is evidence that it was started and how it ended, "
        "and of nothing else"),
        ("a statement that the last attempt ran every tier: a tier listed as carried was run "
        "once, in the attempt named, and its receipt is the one that job uploaded then"),
        "a statement of who started, cancelled or re-ran an attempt; no actor is stored",
        ("a cause typed by hand: the annotations are the API's text and the time limit is the "
        "workflow file's"),
        ("a reading of step outcomes where the API's step list of a job is not final; for such "
        "a job the conclusion of the job and the steps of its receipt are what is read"),
        ("the D145 evidence of the pushed head: this record reconciles no receipt with the "
        "slot and opens no gate"),
    ]
    return out


def _tally(values) -> dict:
    out: dict = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return dict(sorted(out.items()))


# ------------------------------------------------------------------ rendering


def _dur(s: int | None) -> str:
    return "not given" if s is None else f"{s // 60} min {s % 60} s"


def render(e: dict) -> str:
    L = [f"# The attempts of hosted run {e['run_id']} ({e['wave']})", "",
         (f"Generated by `{ci.CI_DIR}/run_attempts.py` ({DECISION}) from "
          f"`{logical(e['wave'], OBS)}`, the receipts beside it and git objects of "
          f"`{e['commit']}`. Do not edit; `make run-attempts-check` fails when this is not "
          "what the stored files render to. It is about one run of one commit and never "
          "about HEAD."), ""]
    if "run" not in e:
        return "\n".join(L + [f"Verdict: `{e['verdict']}`.", ""] +
                         [f"- PROBLEM: {p}" for p in e["problems"]]) + "\n"
    r = e["run"]
    o = e.get("observation", {})
    L += [f"- Commit `{e['commit']}` on `{e['branch']}`, run <{r['html_url']}>.",
          (f"- The API's answer for the run: `{r['status']}`/`{r['conclusion']}`, attempt "
          f"{r['run_attempt']}. Read at {o.get('observed_at_utc')}; observation SHA-256 "
          f"`{o.get('sha256')}`."),
          f"- Attempts stored: {e['attempts_stored']}. Counted as validation runs: "
          f"{_list(e['attempts_counted_as_validation_runs'])}. Not counted: "
          + (_list([f"{x['attempt']} ({x['conclusion']})" for x in e["attempts_not_counted"]]))
          + ".",
          f"- The last attempt ran every job: **{fh._yn(e['last_attempt_ran_every_job'])}**.",
          (f"- Workflow steps that concluded `failure`, all attempts: "
          f"{e['steps_concluded_failure_in_any_attempt']}."),
          f"- Verdict: `{e['verdict']}`."]
    for p in e["problems"]:
        L.append(f"- PROBLEM: {p}")
    L += ["", "## Attempts", ""]
    for a in e["attempts"]:
        L += [f"### Attempt {a['attempt']}: `{a['status']}`/`{a['conclusion']}`", "",
              (f"Started {a['run_started_at']}, last updated {a['updated_at']}. Counts as a "
               f"validation run: **{fh._yn(a['counts_as_a_validation_run'])}**"
               + (f" ({a['why_not']})." if a["why_not"] else ".")
               + f" Tiers it ran: {_list(a['tiers_executed'])}. Tiers it lists and did not "
               f"run: {_list(a['tiers_carried_from_an_earlier_attempt'])}."), "",
              ("| job | tier | conclusion | ran in this attempt | started | ended | took | "
              "time limit in the workflow file |"),
              "|---|---|---|---|---|---|---|---|"]
        for j in a["jobs"]:
            where = "yes" if j["executed_in_this_attempt"] else (
                f"no: carried from job {j['carried_from']['job_id']} of attempt "
                f"{j['carried_from']['attempt']}" if j["carried_from"] else "no: origin not found")
            limit = j["time_limit_minutes_in_the_workflow_file_at_the_commit"]
            L.append(f"| `{j['name']}` ({j['id']}) | {j['tier']} | `{j['conclusion']}` | {where} | "
                     f"{j['started_at']} | {j['completed_at']} | {_dur(j['seconds'])} | "
                     f"{'not given' if limit is None else f'{limit} min'} |")
        L.append("")
        for j in a["jobs"]:
            if not j["executed_in_this_attempt"]:
                continue
            notes = []
            for s in j["steps_that_did_not_succeed"]:
                notes.append(f"step {s['number']} `{s['name']}` concluded `{s['conclusion']}` "
                             f"({s['started_at']} to {s['completed_at']}, {_dur(s['seconds'])})")
            if j["conclusion"] != "success":
                if j["longest_step"]:
                    s = j["longest_step"]
                    notes.append(f"longest step: {s['number']} `{s['name']}`, "
                                 f"`{s['conclusion']}`, {_dur(s['seconds'])}")
                if j["ran_to_the_time_limit"] is not None:
                    notes.append("the job ran to its time limit: "
                                 f"{fh._yn(j['ran_to_the_time_limit'])}")
                for m in j["failure_annotations"]:
                    notes.append(f"annotation of the job (level failure): \"{m}\"")
            if not j["step_list_is_final"]:
                notes.append(f"the API lists {j['steps_the_api_does_not_list_as_completed']} of "
                             f"{j['steps']} steps as not completed although the job is "
                             f"`{j['conclusion']}`: the step list is not final and is not read "
                             "as step outcomes")
            if notes:
                L.append(f"- `{j['name']}` ({j['id']}): " + "; ".join(notes) + ".")
        L.append("")
    L += ["## Artifacts of the run", "",
          "| artifact | created | bytes | uploaded by | holds a receipt | counted |",
          "|---|---|---|---|---|---|"]
    for x in e["artifacts"]:
        up = x["uploaded_by"]
        who = "no single job" if up is None else (
            f"`{up['job']}` ({up['job_id']}, `{up['job_conclusion']}`) in attempt "
            f"{up['attempt']} (`{up['attempt_conclusion']}`)")
        L.append(f"| `{x['name']}` ({x['id']}) | {x['created_at']} | {x['size_in_bytes']} | {who} | "
                 f"{fh._yn(x['holds_a_receipt'])} | "
                 + ("**yes**" if x["counted"] else f"no: {x['why_not_counted']}") + " |")
    L += ["", "## What validated each hosted tier", ""]
    for t in e["tiers"]:
        if t["counted_artifact"] is None:
            L.append(f"- **{t['tier']}**: no counted receipt.")
            continue
        ts = t["tests"]
        L.append(
            f"- **{t['tier']}**: artifact {t['counted_artifact']} (zip digest "
            f"`{t['artifact_zip_digest']}`, receipt SHA-256 `{t['receipt_sha256']}`), uploaded by "
            f"job `{t['job']}` ({t['job_id']}, `{t['job_conclusion']}`), which ran in attempt "
            f"{t['job_ran_in_attempt']} (`{t['conclusion_of_that_attempt']}`); the last attempt "
            f"holds that job as **{t['held_by_the_last_attempt_as']}**. The receipt: "
            f"{t['steps_passed']} of {t['steps']} steps passed, {ts['collected']} tests "
            f"collected, {ts['passed']} passed, {ts['failed_or_errored']} failed or errored, "
            f"{ts['skipped']} skipped."
            + (f" Artifacts of the same name not counted: {_list(t['artifacts_not_counted'])}."
               if t["artifacts_not_counted"] else ""))
    if e["tiers_whose_job_ran_in_an_attempt_that_is_not_counted"]:
        L += ["", ("Tier(s) whose job ran in an attempt that is not counted: "
                   f"{_list(e['tiers_whose_job_ran_in_an_attempt_that_is_not_counted'])}. The "
                   "job itself concluded `success` and its receipt is green; the attempt it "
                   "ran in is still not a validation run, and the last attempt did not run "
                   "that tier again.")]
    L += ["", "## What this is not", ""] + [f"- {x[0].upper() + x[1:]}." for x in
                                            e["what_this_is_not"]]
    L += ["", "## Checks", "",
          (f"- `uv run python {ci.CI_DIR}/run_attempts.py check` (`make run-attempts-check`): the "
           "stored bytes, every rule in the script's first lines and this rendering, from the "
           "files and git; no network, no token."),
          ("- `tests/test_run_attempts.py`: the same, and one changed copy per rule: an attempt "
           "left out, a cancelled attempt relabelled, a job or an artifact left out, a receipt "
           "credited to the cancelled job, a store that took the wrong artifact.")]
    return "\n".join(L) + "\n"


def _list(xs) -> str:
    xs = [str(x) for x in xs]
    return ", ".join(xs) if xs else "none"


# ------------------------------------------------------------------ offline side


def stored_receipts(obs: dict, d: Path) -> dict[int, bytes | None]:
    out: dict[int, bytes | None] = {}
    for x in obs.get("artifacts") or []:
        if x.get("receipt") is not None:
            p = d / RECEIPT_DIR / f"{x.get('id')}.json"
            out[x.get("id")] = p.read_bytes() if p.is_file() else None
    return out


def record(wave: str, ci_dir: Path = HERE) -> dict:
    pin = PINNED[wave]
    d = ci_dir / STORE / wave
    f = d / OBS
    if not f.is_file():
        return {"wave": wave, "branch": pin["branch"], "commit": pin["commit"],
                "run_id": pin["run_id"], "verdict": "not_stored",
                "problems": [f"{logical(wave, OBS)} is absent: the attempts were not stored"]}
    obs = json.loads(f.read_text())
    e = reading(obs, pin, stored_receipts(obs, d))
    if obs.get("wave") != wave:
        e["problems"].append(f"the observation says wave {obs.get('wave')}, not {wave}")
        e["verdict"] = "inconsistent"
    e["wave"] = wave
    e["observation"] = {"file": logical(wave, OBS), "sha256": sha256(f.read_bytes()),
                        "observed_at_utc": obs.get("observed_at_utc"),
                        "remote_head_of_branch_at_observation":
                            obs.get("remote_head_of_branch_at_observation")}
    listed = {f"{x.get('id')}.json" for x in obs.get("artifacts") or [] if x.get("receipt")}
    have = {p.name for p in (d / RECEIPT_DIR).iterdir()} if (d / RECEIPT_DIR).is_dir() else set()
    for name in sorted(have - listed):
        e["problems"].append(f"{logical(wave, RECEIPT_DIR)}/{name} is in no entry of the "
                             "observation")
        e["verdict"] = "inconsistent"
    return e


def outputs(wave: str, ci_dir: Path = HERE) -> tuple[dict, dict[Path, str]]:
    e = record(wave, ci_dir)
    d = ci_dir / STORE / wave
    return e, {d / RECORD: json.dumps(e, indent=1) + "\n", d / NOTE: render(e)}


def other_stores(ci_dir: Path = HERE) -> dict:
    """wave -> what D145 or D168 holds of its pushed head: the pin and, when stored, the
    observation. Read from the tree this runs in; later commits change it."""
    out: dict = {}
    red = fh.red_pins()
    for store, pins, key in (("final_head", fh.FINAL_HEADS, "final_head"),
                             ("final_head_tests", red, "final_head")):
        for wave, pin in pins.items():
            f = ci_dir / store / wave / fh.FINAL_OBS
            obs = json.loads(f.read_text()) if f.is_file() else None
            out.setdefault(wave, []).append({
                "store": store, "commit": pin.get(key), "run_id": pin.get("run_id"),
                "observation": obs})
    return out


def relation_problems(wave: str | None, ci_dir: Path = HERE, stores: dict | None = None,
                      records: dict | None = None) -> tuple[list[str], list[str]]:
    """(lines, problems) about how the records here stand beside the stores of D145 and
    D168. `records` maps a wave to its reading (default: every pinned wave)."""
    stores = other_stores(ci_dir) if stores is None else stores
    records = {w: record(w, ci_dir) for w in PINNED} if records is None else records
    lines, problems = [], []
    for w in sorted(stores, key=fh.wave_number):
        if wave is not None and w != wave:
            continue
        for s in stores[w]:
            obs = s["observation"]
            run = None if obs is None else next(
                (r for r in obs.get("runs", []) if r.get("id") == s["run_id"]), None)
            mine = records.get(w)
            name = f"{ci.CI_DIR}/{s['store']}/{w}/"
            if mine is None:
                if run is not None and (run.get("run_attempt") or 1) > 1:
                    problems.append(
                        f"{name} holds run {s['run_id']} at attempt {run.get('run_attempt')} and "
                        f"{ci.CI_DIR}/{STORE}/ has no record of {w}: the earlier attempt(s) are "
                        "in no file")
                continue
            if (s["commit"], s["run_id"]) != (mine["commit"], mine["run_id"]):
                problems.append(f"{name} pins run {s['run_id']} of {s['commit']}; the attempts "
                                f"stored for {w} are of run {mine['run_id']} of {mine['commit']}")
                continue
            if obs is None or run is None:
                lines.append(f"{w}: pinned by {s['store']} and not stored there")
                continue
            if run.get("run_attempt") != (mine.get("run") or {}).get("run_attempt"):
                problems.append(f"{name} read the run at attempt {run.get('run_attempt')}; the "
                                f"attempts stored end at "
                                f"{(mine.get('run') or {}).get('run_attempt')}")
            tiers = {t["tier"]: t for t in mine.get("tiers", [])}
            artifacts = mine.get("artifacts", [])
            for rec in obs.get("receipts", []):
                tier = next((t for t, p in ci.ACTIONS_RECEIPTS.items()
                             if Path(p).name == Path(str(rec.get("path"))).name), None)
                t = tiers.get(tier) or {}
                if t.get("counted_artifact") is not None:
                    if rec.get("artifact_zip_digest") != t.get("artifact_zip_digest") \
                            or rec.get("sha256") != t.get("receipt_sha256"):
                        problems.append(
                            f"{name} stores for tier {tier} an artifact with digest "
                            f"{rec.get('artifact_zip_digest')}; the artifact counted here is "
                            f"{t.get('counted_artifact')} with digest {t.get('artifact_zip_digest')}: "
                            "the store took another artifact of the run")
                    continue
                # D256: final_head_tests.py stores the receipts of a red run as red evidence.
                # They are deliberately not counted validation receipts here, but they still have
                # to be byte-identical to an uncounted artifact receipt of the same stored run.
                tier_ids = set(t.get("artifacts_of_the_tier", []))
                matching = [x for x in artifacts if x.get("id") in tier_ids
                            and x.get("digest") == rec.get("artifact_zip_digest")
                            and (x.get("receipt") or {}).get("sha256") == rec.get("sha256")]
                red_evidence = (s["store"] == "final_head_tests"
                                and (mine.get("run") or {}).get("conclusion") != "success")
                if red_evidence and matching and all(not x.get("counted") for x in matching):
                    continue
                if red_evidence:
                    problems.append(f"{name} stores red evidence of tier {tier} whose artifact "
                                    "and receipt bytes are not an uncounted artifact of the "
                                    "stored run")
                else:
                    problems.append(f"{name} stores a receipt of tier {tier} and no artifact of "
                                    "that tier is counted here")
            lines.append(f"{w}: {s['store']} stores the same run; attempt and receipts compared")
    for w in sorted(records, key=fh.wave_number):
        if (wave is None or w == wave) and w not in stores:
            lines.append(f"{w}: neither D145 nor D168 pins this wave in this tree")
    return lines, problems


# ------------------------------------------------------------------ network side


def collect(wave: str, api, download, remote_head: str | None, now: str) -> tuple[dict, dict]:
    """(observation, {artifact id: receipt bytes}) or Refused. `api(path)` returns the
    JSON of one REST path, `download(artifact_id)` the zip of one artifact."""
    pin = PINNED[wave]
    commit, rid = pin["commit"], pin["run_id"]
    if not fh.in_clone(commit):
        raise Refused([f"commit {commit} is not in this clone; nothing about it is claimed"])
    base = f"/repos/{ci.REPO}"
    run = api(f"{base}/actions/runs/{rid}")
    last = run.get("run_attempt")
    if not isinstance(last, int) or last < 1:
        raise Refused([f"run {rid} gives no attempt number"])
    attempts = []
    for n in range(1, last + 1):
        a = api(f"{base}/actions/runs/{rid}/attempts/{n}")
        jobs = api(f"{base}/actions/runs/{rid}/attempts/{n}/jobs?per_page=100")["jobs"]
        rows = []
        for j in jobs:
            notes = api(f"{base}/check-runs/{j['id']}/annotations?per_page=100")
            rows.append({**{k: j.get(k) for k in JOB_KEYS},
                         "runner_os_label": (j.get("labels") or [None])[0],
                         "steps": [{k: s.get(k) for k in STEP_KEYS} for s in j.get("steps", [])],
                         "annotations": [{"annotation_level": x.get("annotation_level"),
                                          "message": x.get("message")} for x in notes]})
        attempts.append({**{k: a.get(k) for k in ATTEMPT_KEYS}, "jobs": rows})
    arts, files = [], {}
    listed = api(f"{base}/actions/runs/{rid}/artifacts?per_page=100")["artifacts"]
    for x in sorted(listed, key=lambda x: x["id"]):
        row = {k: x.get(k) for k in ARTIFACT_KEYS}
        row.update({"zip_sha256": None, "members": None, "receipt": None})
        if not x.get("expired"):
            blob = download(x["id"])
            row["zip_sha256"] = sha256(blob)
            try:
                with zipfile.ZipFile(io.BytesIO(blob)) as z:
                    row["members"] = sorted(z.namelist())
                    name = next((m for m in row["members"] if m.endswith(RECEIPT_MEMBER)), None)
                    data = z.read(name) if name else None
            except zipfile.BadZipFile:
                raise Refused([f"artifact {x['id']} ({x['name']}) is not a zip"]) from None
            if data is not None:
                files[x["id"]] = data
                row["receipt"] = {"member": name, "sha256": sha256(data),
                                  "stored_as": logical(wave, f"{RECEIPT_DIR}/{x['id']}.json")}
        arts.append(row)
    obs = {"what": "every attempt of one GitHub Actions run as returned by the REST API: the "
                   "run, each attempt, the jobs of each attempt with their steps and "
                   "annotations, and the artifacts of the run; trimmed to the keys read by "
                   f"{ci.CI_DIR}/run_attempts.py; no actor is stored",
           "decision": DECISION, "repository": ci.REPO, "workflow_file": ci.WORKFLOW_FILE,
           "observed_at_utc": now, "wave": wave, "commit": commit, "branch": pin["branch"],
           "remote_head_of_branch_at_observation": remote_head, "run_id": rid,
           "run": {k: run.get(k) for k in (*ATTEMPT_KEYS, "html_url")},
           "attempts": attempts, "artifacts": arts}
    e = reading(obs, pin, dict(files))
    if e["problems"]:
        raise Refused(e["problems"])
    return obs, files


def fetch(wave: str, api, download, remote_head: str | None, ci_dir: Path = HERE,
          now: str | None = None, out=print, dry: bool = False) -> int:
    """Store every attempt of the pinned run, or refuse and write nothing."""
    d = ci_dir / STORE / wave
    tag = "run attempts dry run" if dry else "run attempts"
    if not dry and d.exists() and any(d.iterdir()):
        out(f"{tag}: {logical(wave, '')} exists; an observation is made once and not replaced")
        return REFUSED
    try:
        obs, files = collect(wave, api, download, remote_head,
                             now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    except Refused as exc:
        for p in exc.problems:
            out(f"{tag}: REFUSED ({p})")
        out(f"{tag}: nothing was written")
        return REFUSED
    if dry:
        e = reading(obs, PINNED[wave], dict(files))
        out(f"{tag}: run {obs['run_id']} of {obs['commit'][:12]}: {len(obs['attempts'])} "
            f"attempt(s), {len(obs['artifacts'])} artifact(s), {len(files)} receipt(s) would be "
            f"stored; verdict {e['verdict']}; nothing was written")
        return OK
    (d / RECEIPT_DIR).mkdir(parents=True)
    for aid, data in files.items():
        (d / RECEIPT_DIR / f"{aid}.json").write_bytes(data)
    (d / OBS).write_text(json.dumps(obs, indent=1) + "\n")
    e, texts = outputs(wave, ci_dir)
    for p, text in texts.items():
        p.write_text(text)
    out(f"{tag}: run {obs['run_id']} of {obs['commit'][:12]} stored with {len(obs['attempts'])} "
        f"attempt(s) and {len(files)} receipt(s); verdict {e['verdict']}")
    return OK if not e["problems"] else REFUSED


def check(waves: list[str], ci_dir: Path = HERE, out=print, stores: dict | None = None,
          relation: bool = True) -> int:
    rc = OK
    records = {}
    for wave in waves:
        e, texts = outputs(wave, ci_dir)
        records[wave] = e
        stale = [p.name for p, text in texts.items() if not p.is_file() or p.read_text() != text]
        for p in e["problems"]:
            out(f"run attempts {wave}: PROBLEM ({p})")
        if not e["problems"]:
            for name in stale:
                out(f"run attempts {wave}: STALE ({name} is not what the stored files render to)")
        if e["problems"] or stale:
            rc = 1
            continue
        out(f"run attempts {wave}: ok (run {e['run_id']} of {e['commit'][:12]}: "
            f"{e['attempts_stored']} attempt(s) stored, counted as validation runs: "
            f"{_list(e['attempts_counted_as_validation_runs'])}; not counted: "
            f"{_list([f'''{x['attempt']} ({x['conclusion']})''' for x in e['attempts_not_counted']])}"
            f"; the last attempt ran every job: {fh._yn(e['last_attempt_ran_every_job'])}; "
            f"verdict {e['verdict']})")
    if relation:
        only = waves[0] if len(waves) == 1 and len(PINNED) > 1 else None
        lines, problems = relation_problems(only, ci_dir, stores, None if only is None else records)
        for line in lines:
            out(f"run attempts: {line}")
        for p in problems:
            out(f"run attempts: PROBLEM ({p})")
            rc = 1
    return rc


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    wave = args[args.index("--wave") + 1] if "--wave" in args[:-1] else None
    if wave is not None and wave not in PINNED:
        print(f"run attempts: --wave must be one of {', '.join(PINNED)}")
        return REFUSED
    waves = [wave] if wave else list(PINNED)
    if cmd == "check":
        return check(waves)
    if cmd == "write":
        rc = OK
        for w in waves:
            e, texts = outputs(w)
            if e["verdict"] in ("not_stored", "unverifiable_in_this_clone"):
                print(f"run attempts {w}: {e['verdict']}; nothing is written")
                rc = 1
                continue
            for p, text in texts.items():
                p.write_text(text)
                print(f"wrote {p.relative_to(ROOT).as_posix()}")
            for p in e["problems"]:
                print(f"run attempts {w}: PROBLEM ({p})")
            rc = rc or (1 if e["problems"] else OK)
        return rc
    if cmd == "fetch":
        if wave is None:
            print("run attempts: fetch needs --wave")
            return REFUSED
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("run attempts: no GITHUB_TOKEN/GH_TOKEN; nothing was queried and nothing is "
                  "written")
            return BLOCKED
        ref = subprocess.run(["git", "ls-remote", "origin",
                              f"refs/heads/{PINNED[wave]['branch']}"], cwd=ROOT,
                             capture_output=True, text=True, check=False).stdout.split()
        return fetch(wave, lambda path: ci.api(path, token),
                     lambda artifact_id: ci.download_artifact(artifact_id, token),
                     ref[0] if ref else None, dry="--dry-run" in args)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
