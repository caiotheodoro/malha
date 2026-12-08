"""The test tier at the last commit of a wave: run on that commit, and stored when it is red.

    uv run python results/ci/final_head_tests.py run                        # the whole suite at a clean HEAD; a row in the git directory
    uv run python results/ci/final_head_tests.py observe                    # needs GITHUB_TOKEN; the hosted run of HEAD; a row in the git directory
    uv run python results/ci/final_head_tests.py gate                       # is the last row of exactly HEAD green? reads only
    uv run python results/ci/final_head_tests.py fetch --wave w10 --dry-run # needs GITHUB_TOKEN; every rule of fetch, nothing written
    uv run python results/ci/final_head_tests.py fetch --wave w10           # needs GITHUB_TOKEN; store the pinned red run, all or nothing
    uv run python results/ci/final_head_tests.py write --wave w10           # re-render from the stored files; no network
    uv run python results/ci/final_head_tests.py check                      # every wave from REQUIRED_FROM on, no network

A receipt names the commit it was run on and holds a hash of the tracked tree without
results/ci/ (D080). The D107 closing order runs the receipts on one commit and then adds
commits that change results/ci/ only, so the receipts in the slot at the last commit are
about its contents by that hash and were run on an earlier commit. Every closing gate
compares the hash. The test suite reads files under results/ci/: at the wave-10 last
commit a rendering there was held by a test to the slot, the closing commits replaced
the slot, and the suite failed on a commit whose receipts, closing record, closure
record and fixed point all said yes (the wave-10 verifier report, B1). The hash was
equal and the test result was not.

The rule this script holds: the test tier of a commit is known from a run whose record
names that commit, and from nothing else. Three things follow.

1. Before a head is called closed (`run`, `observe`, `gate`). `run` refuses a tree that
   differs from HEAD in any path, results/ci/ included, runs the command of the `test`
   step of scripts/ci_validate.py and appends what happened to
   <git dir>/final-head-tests/<commit>.jsonl. `observe` appends the same kind of row from
   the hosted run of HEAD and the receipts its jobs uploaded. `gate` exits 0 only when
   the last full row of exactly HEAD is green, the tree is still HEAD, and the number of
   tests collected is the number the slot receipts about these contents collected. It is
   one of the gates of `make closure-verify`. The rows are in no tree: a row about a
   commit cannot be in that commit, and a later commit would be another head. What a
   later reader holds is the hosted run of the pushed head, stored at the archive.

2. At the archive of a wave (`fetch`, `write`, `check`). A green run of the last pushed
   commit is stored by final_head_evidence.py (D145), which refuses any other. A wave
   whose pushed head ran red could not be archived at all (D157: no archive without a
   stored run). `fetch` stores such a run as what it is, in
   results/ci/final_head_tests/<wave>/ under the names D145 uses, so receipt_index.py
   reads a byte copy in the archive directory and renders the run as `not_green`:

       final_push_observation.json       what the API returned, trimmed to the keys read here
       final_push/<receipt>.json         each uploaded receipt, byte for byte
       FINAL_HEAD_TESTS.json, .md        the verdict and the failing tests, recomputed from those files and git

   It refuses, and writes nothing, when the run is of another commit, branch or workflow
   file, is not completed, the branch no longer points at the pinned commit, a job that
   succeeded uploaded no receipt, the bytes are not the digest the API gives, a receipt
   names another commit or tier or is about other contents, or everything is green (a
   green run is D145's to store). An observation is made once and is not replaced.

3. `check` gives every archived wave from REQUIRED_FROM on exactly one of two states,
   and fails on anything else: `green`, stored by D145, whose receipts name the pinned
   commit itself; or `red`, stored here, with the entry of docs/DECISIONS.md that says
   so typed beside the pin and naming the commit. A wave in both tables fails, so a
   pushed head that ran red is in no file as green. A red pin that is not stored is
   pending while its wave is open (exit 0, 2 with --require-stored) and a failure once
   it is archived. The pin must be the integrated head of the archive table and of the
   frozen-base record, and the archive directory must hold the stored bytes.

What is typed is RED_FINAL_HEADS below. Every count, name, digest and verdict that is
written is read from the API answer, a stored file, a JUnit report or git. The token is
read from the environment, sent only in the request header and never written. The
stored evidence does not depend on HEAD. The script sits under results/ci/ for the
reason closing_record.py does: a receipt is about the tracked tree without this
directory. Its tests are source and belong to the next head.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import platform
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_KEY = "_malha_final_head_tests_fe"
if _KEY not in sys.modules:
    _spec = importlib.util.spec_from_file_location(_KEY, HERE / "final_head_evidence.py")
    sys.modules[_KEY] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules[_KEY])
fe = sys.modules[_KEY]
ci = fe.ci

STORE = "final_head_tests"
FINAL_OBS, FINAL_DIR = fe.FINAL_OBS, fe.FINAL_DIR      # the names receipt_index.py reads
EVIDENCE = "FINAL_HEAD_TESTS.json"
EVIDENCE_NOTE = "FINAL_HEAD_TESTS.md"
OK, RED, REFUSED, BLOCKED = 0, 1, 2, 3
REQUIRED_FROM = fe.REQUIRED_FROM
DECISIONS = "docs/DECISIONS.md"
LOCAL_DIR = "final-head-tests"                         # inside the git directory
RUN_SCHEMA = "malha-final-head-test-run/1"
# the command of the `test` step of scripts/ci_validate.py, before its --junitxml
PYTEST = ("uv", "run", "pytest")
# D179: variables pytest reads its options and plugins from. A run made with one of them set
# is not the command above (a plugin from outside the tree can turn a failure into a pass and
# leave the tree and the number collected as they were); it is recorded and is not full.
PYTEST_ENV = ("PYTEST_ADDOPTS", "PYTEST_PLUGINS")

# wave -> the typed identifiers of a pushed head whose hosted run is not green: the
# integrated branch, its last pushed commit, the workflow run that push started, and the
# entry of docs/DECISIONS.md that states it. Nothing is stored by typing a pin: the
# integration that archives the wave runs `fetch` once.
RED_FINAL_HEADS = {
    "w10": {"branch": "hillclimb/w10-integrated-malha",
            "final_head": "4a2db80b694dd805957937721182a8b0f09c7719",
            "run_id": 47002995860,
            "disclosed_in": "D168"},
    "w17": {"branch": "hillclimb/w17-integrated-malha",
            "final_head": "f1caac4fde598019c4f8f1ccfe5b17b289c3f495",
            "run_id": 47609288235,
            "disclosed_in": "D254"},
    # the pushed head of the wave-18 integration and the hosted run that completed red
    # there (wave-18 verifier, blocking finding 1). Storing it discloses failure evidence;
    # it is not a close of wave 18 or of the still-open wave-17 endgame.
    "w18": {"branch": "hillclimb/w18-integrated-malha",
            "final_head": "911a404e1a251889a5eb555436d31235933eef99",
            "run_id": 47623270817,
            "disclosed_in": "D258"},
    # the pushed head of the wave-20 integration and the hosted run that completed red
    # there (wave-20 verifier, blocking finding 1, observed completed after that report).
    # Storing it discloses failure evidence; it is not a close of wave 20.
    "w20": {"branch": "hillclimb/w20-integrated-malha",
            "final_head": "d05f21e5daa9a988e6922c06ee51b2946735e984",
            "run_id": 47692452632,
            "disclosed_in": "D284"},
    # the pushed head of the wave-21 integration and the hosted run that completed red
    # there (wave-21 verifier, blocking finding 1). Storing it discloses failure evidence;
    # it is not a close of wave 21 and not validation evidence for any repaired later head.
    "w21": {"branch": "hillclimb/w21-integrated-malha",
            "final_head": "16671503b1ac61336ab27584fafa1973010d8dcc",
            "run_id": 47710382492,
            "disclosed_in": "D293"},
    # the pushed head of the wave-23 integration and the hosted run that completed red
    # there (wave-23 verifier, blocking findings 1 and 2: the D307 stale generated
    # transport closure scope and the D313 closed-wave debt contradiction). Storing it
    # discloses failure evidence; it is not a close of wave 23 and not validation
    # evidence for any repaired later head.
    "w23": {"branch": "hillclimb/w23-integrated-malha",
            "final_head": "811a912bd6594648034bf5be738e4c2973ff6bb4",
            "run_id": 47789911563,
            "disclosed_in": "D317"},
    # the pushed head of the wave-24 integration and the hosted run that completed red
    # there (wave-24 verifier, blocking findings 1-4: a stale third-party execution
    # proof cascade, a stale final-head export rehearsal with a vacuous hosted-red
    # negative control, and wall-clock leakage in the missing-cells quota test).
    # Storing it discloses failure evidence; it is not a close of wave 24 and not
    # validation evidence for any repaired later head.
    "w24": {"branch": "hillclimb/w24-integrated-malha",
            "final_head": "b19087098e62f84b787a640edf77c242f09b812b",
            "run_id": 48014244814,
            "disclosed_in": "D327"},
    # the pushed head of the wave-26 integration and the hosted run that completed red
    # there (wave-26 verifier, blocking findings 1 and 2: generated-cascade test
    # failures in the full tier and no extended-tier validation after the micromamba
    # download failure). Storing it discloses failure evidence; it is not a close of
    # wave 26 and not validation evidence for any repaired later head.
    "w26": {"branch": "hillclimb/w26-integrated-malha",
            "final_head": "537ea1fefc3de9433682fb43659dba851e30799f",
            "run_id": 48109241008,
            "disclosed_in": "D351"},
}


class Refused(Exception):
    """The evidence is stale, incomplete or not of the pinned commit; nothing is written."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*args: str, repo: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def logical(wave: str, name: str) -> str:
    """The repository path of a stored receipt, whatever directory a test writes it in."""
    return f"{ci.CI_DIR}/{STORE}/{wave}/{FINAL_DIR}/{name}"


def tests_of(r: dict) -> dict | None:
    """The `test` step of a receipt: counts, and the names of what failed. None when the
    receipt has no such step or the step wrote no JUnit report."""
    t = next((s.get("tests") for s in r.get("steps", []) if s.get("step") == "test"), None)
    if not t:
        return None
    return {"collected": t.get("collected"), "passed": t.get("passed"),
            "failed": sorted(t.get("failed", [])), "errors": sorted(t.get("errors", [])),
            "skipped": len(t.get("skipped", []))}


def tests_green(t: dict | None) -> bool:
    return bool(t) and bool(t["collected"]) and not t["failed"] and not t["errors"] \
        and t["collected"] == t["passed"] + t["skipped"]


# ------------------------------------------------------------------ 1. before a head is closed


def status_lines(repo: Path = ROOT) -> list[str]:
    """Every path that differs from HEAD, results/ci/ and untracked files included."""
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo,
                         capture_output=True, text=True, check=True).stdout
    return [x for x in out.splitlines() if x]


def head_of(repo: Path = ROOT) -> tuple[str, str]:
    return (_git("rev-parse", "HEAD", repo=repo).stdout.strip(),
            _git("rev-parse", "HEAD^{tree}", repo=repo).stdout.strip())


def local_dir(repo: Path = ROOT) -> Path:
    d = Path(_git("rev-parse", "--git-common-dir", repo=repo).stdout.strip())
    return (d if d.is_absolute() else repo / d) / LOCAL_DIR


def rows_of(commit: str, repo: Path = ROOT) -> list[dict]:
    f = local_dir(repo) / f"{commit}.jsonl"
    if not f.is_file():
        return []
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()]


def append_row(row: dict, repo: Path = ROOT) -> Path:
    f = local_dir(repo) / f"{row['commit']}.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return f


def default_runner(cmd: list[str], repo: Path) -> int:
    return subprocess.run(cmd, cwd=repo, check=False).returncode


def run(repo: Path = ROOT, runner=default_runner, pytest_cmd: tuple[str, ...] = PYTEST,
        extra: tuple[str, ...] = (), out=print) -> int:
    """Run the suite at HEAD and append what happened. 0 green, 1 red, 2 refused. A run
    with another command or with a selection is recorded as not full and no gate reads it."""
    before = status_lines(repo)
    if before:
        out(f"final head tests: REFUSED ({len(before)} path(s) differ from HEAD, first "
            f"`{before[0]}`: a run in this tree is not a run of the commit; nothing was run)")
        return REFUSED
    commit, tree = head_of(repo)
    d = local_dir(repo)
    d.mkdir(parents=True, exist_ok=True)
    junit = d / f"{commit}.junit.xml"
    junit.unlink(missing_ok=True)
    cmd = [*pytest_cmd, f"--junitxml={junit}", *extra]
    env_set = [k for k in PYTEST_ENV if os.environ.get(k)]
    started, t0 = utc(), time.monotonic()
    rc = runner(cmd, repo)
    after = status_lines(repo)
    t = ci.parse_junit(junit) if junit.is_file() else None
    tests = None if t is None else {"collected": t["collected"], "passed": t["passed"],
                                    "failed": t["failed"], "errors": t["errors"],
                                    "skipped": len(t["skipped"])}
    row = {"schema": RUN_SCHEMA, "source": "local", "commit": commit, "tree": tree,
           "command": [*pytest_cmd, "--junitxml=<git dir>/" + LOCAL_DIR + f"/{commit}.junit.xml",
                       *extra],
           "full": tuple(pytest_cmd) == PYTEST and not extra and not env_set,
           "pytest_environment_set": env_set,                 # names only, never the values
           "exit_code": rc, "started_utc": started, "finished_utc": utc(),
           "seconds": round(time.monotonic() - t0), "tree_clean_before": True,
           "tree_clean_after": not after, "changed_by_the_run": [x[3:] for x in after][:40],
           "tests": tests, "platform": ci.scrub(platform.platform())}
    row["verdict"] = row_verdict(row)
    f = append_row(row, repo)
    n = len(rows_of(commit, repo))
    out(f"final head tests: {row['verdict'].upper()} at {commit[:12]} ("
        + ("no JUnit report was written" if tests is None else
           f"{tests['collected']} collected, {tests['passed']} passed, "
           f"{len(tests['failed']) + len(tests['errors'])} failed or errored, "
           f"{tests['skipped']} skipped")
        + f", exit {rc}, tree clean afterwards: {'yes' if not after else 'no'}"
        + ("" if row["full"] else "; NOT the full suite, no gate reads this row")
        + (f"; {', '.join(env_set)} set" if env_set else "")
        + f"); row {n} of {f.name} in the git directory")
    for name in ([] if tests is None else tests["failed"] + tests["errors"]):
        out(f"final head tests: FAILED {name}")
    return OK if row["verdict"] == "green" else RED


def row_verdict(row: dict) -> str:
    if row.get("source") == "hosted":
        return "green" if row.get("hosted", {}).get("verdict") == "green" else "red"
    return ("green" if row.get("exit_code") == 0 and tests_green(row.get("tests"))
            and row.get("tree_clean_before") and row.get("tree_clean_after") else "red")


def content_tree_sha256(ref: str, repo: Path) -> str:
    """ci.content_tree_sha256 for a repository given by path."""
    raw = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=repo, capture_output=True,
                         check=True).stdout
    keep = [e for e in raw.split(b"\0")
            if e and not e.split(b"\t", 1)[1].startswith(ci.CI_DIR.encode() + b"/")]
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


def slot_collected(repo: Path = ROOT) -> dict[str, int | None]:
    """receipt path -> tests collected, for each slot receipt at HEAD that is about the
    contents of HEAD. A slot about other contents says nothing and is left out."""
    content = content_tree_sha256("HEAD", repo)
    out = {}
    for p in ci.RECEIPTS:
        blob = _git("show", f"HEAD:{p}", repo=repo)
        if blob.returncode != 0:
            continue
        try:
            r = json.loads(blob.stdout)
        except ValueError:
            continue
        if r.get("content_tree_sha256") == content:
            out[p] = (tests_of(r) or {}).get("collected")
    return out


def row_collected(row: dict) -> list[int | None]:
    if row.get("source") == "hosted":
        return [(t.get("tests") or {}).get("collected") for t in row["hosted"]["tiers"]
                if t.get("receipt_stored")]
    return [(row.get("tests") or {}).get("collected")]


def gate_problems(repo: Path = ROOT) -> tuple[list[str], list[str]]:
    """(problems, notes) of the last full row about exactly HEAD."""
    commit, tree = head_of(repo)
    problems, notes = [], []
    changed = status_lines(repo)
    if changed:
        problems.append(f"{len(changed)} path(s) differ from HEAD (first `{changed[0]}`): the "
                        "tree is not the commit a row could be about")
    try:
        rows = rows_of(commit, repo)
        if not all(isinstance(r, dict) for r in rows):
            raise ValueError
    except ValueError:
        # wave 12: a row cut short (a run that was killed while it wrote) ended the gate in a
        # traceback. Leaving the line out would let the full row before it speak for a run
        # that came after it, so the file is refused as a whole and nothing is removed.
        problems.append(
            f"<git dir>/{LOCAL_DIR}/{commit}.jsonl holds a line that is not a row: a run of "
            f"{commit[:12]} was being recorded and did not end, so the last run of this commit "
            "is not known and no earlier row speaks for it; run the suite again after moving "
            "the file aside (it is kept, not edited)")
        return problems, notes
    full = [r for r in rows if r.get("full")]
    if not full:
        problems.append(
            f"no full run of the test tier at {commit[:12]} is recorded in this clone"
            + (f" ({len(rows)} row(s) of a selection or another command are not read)"
               if rows else "")
            + ": receipts of another commit with the same contents outside "
            f"{ci.CI_DIR}/ are not a run of this one; `make final-head-tests-run` runs the "
            "suite here, `make final-head-tests-observe` reads the hosted run of this commit")
        return problems, notes
    last = full[-1]
    if last.get("commit") != commit or last.get("tree") != tree:
        problems.append(f"the row names commit {last.get('commit')} and tree {last.get('tree')}, "
                        f"not HEAD {commit} with tree {tree}")
    if row_verdict(last) != "green" or last.get("verdict") != "green":
        failing = (last.get("tests") or {}).get("failed", []) + \
                  (last.get("tests") or {}).get("errors", []) if last.get("source") != "hosted" \
            else last["hosted"].get("failing_tests", [])
        problems.append(f"the last full run at {commit[:12]} ({last.get('source')}, "
                        f"{last.get('finished_utc')}) is RED: {len(failing)} test(s) failed or "
                        "errored" + (": " + ", ".join(failing[:10]) if failing else "")
                        + ("" if last.get("tree_clean_after", True)
                           else "; the run changed the tree"))
    slot = slot_collected(repo)
    if not slot:
        notes.append("no slot receipt at HEAD is about these contents, so the number of tests "
                     "collected was compared with nothing")
    for p, n in slot.items():
        for got in row_collected(last):
            if got != n:
                problems.append(f"the run collected {got} test(s) and {p}, about these contents, "
                                f"collected {n}: not the same suite")
    red_before = sum(r.get("verdict") != "green" for r in full[:-1])
    if red_before:
        notes.append(f"{red_before} earlier full run(s) of this commit were red; the rows are "
                     "kept")
    notes.append(f"last full row: {last.get('source')}, finished {last.get('finished_utc')}, "
                 f"collected {', '.join(str(x) for x in row_collected(last))}")
    # D179: said, not judged. The rows are files in the git directory of this clone; this
    # script does not show who wrote one. The run a later reader can check is the hosted one.
    notes.append("a row is a file in the git directory of this clone and is taken as written; "
                 "a hosted row can be read again from the run it names, a local one cannot")
    return problems, notes


def gate(repo: Path = ROOT, out=print) -> int:
    commit, _ = head_of(repo)
    problems, notes = gate_problems(repo)
    for p in problems:
        out(f"final head tests gate: REFUSED ({p})")
    for n in notes:
        out(f"final head tests gate: note ({n})")
    if not problems:
        out(f"final head tests gate: ok (the last full run of the test tier recorded for "
            f"{commit[:12]} is green and the tree is that commit)")
    return REFUSED if problems else OK


# ------------------------------------------------------------------ the hosted side


def run_integrity(run: dict | None, pin: dict) -> list[str]:
    """Whether the run is the pinned commit's and has ended. Its colour is not asked here."""
    final, rid = pin["final_head"], pin["run_id"]
    if run is None:
        return [f"run {rid} is not among the runs observed"]
    bad = []
    if run.get("head_sha") != final:
        bad.append(f"stale: run {rid} is of commit {run.get('head_sha')}, not of {final}")
    if pin.get("branch") and run.get("head_branch") != pin["branch"]:
        bad.append(f"run {rid} is of branch {run.get('head_branch')}, not of {pin['branch']}")
    if run.get("path") != ci.WORKFLOW_FILE:
        bad.append(f"run {rid} was started by {run.get('path')}, not by {ci.WORKFLOW_FILE}")
    if run.get("status") != "completed":
        bad.append(f"run {rid} is {run.get('status')}, not completed: there is no result to "
                   "store yet")
    return bad


def receipt_integrity(tier: str, data: bytes, pin: dict, content: str) -> list[str]:
    """Whether the bytes are a receipt of that tier run on the pinned commit itself."""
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
    if r.get("content_tree_sha256") != content:
        bad.append(f"the {tier} receipt is about contents other than those of "
                   f"{pin['final_head'][:12]}")
    return bad


def run_job_state(run: dict) -> str:
    """`green`, `not_green` or `jobs_unobserved` for one run.

    Older stored observations carry job detail only for the pinned run and use an empty
    list as a collection omission for every other run. Such a successful non-validation
    workflow is not evidence of failure, but it is not shown green either. Fresh intake
    sets `jobs_observed` after asking the API for that run's jobs, so an empty list there
    really is a run with no successful job evidence.
    """
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        return "not_green"
    jobs = run.get("jobs")
    observed = run.get("jobs_observed") is True or bool(jobs)
    if not observed:
        return "jobs_unobserved"
    return "green" if jobs and all(j.get("conclusion") == "success" for j in jobs) else "not_green"


def run_green(run: dict) -> bool:
    return run_job_state(run) == "green"


def judge(runs: list[dict], receipts: dict[str, bytes], pin: dict, content: str) -> dict:
    """The colour of a pushed head from its runs and the receipts its jobs uploaded.
    `receipts` is file name -> bytes for the tiers that uploaded one."""
    rid = pin["run_id"]
    run = next((r for r in runs if r.get("id") == rid), {})
    others = [r for r in runs if r.get("id") != rid and r.get("head_sha") == pin["final_head"]]
    tiers = []
    for tier, dest in ci.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        if name not in receipts:
            tiers.append({"tier": tier, "receipt_stored": False, "green": False,
                          "tests_green": False, "tests": None, "steps_not_passed": None})
            continue
        r = json.loads(receipts[name])
        t = tests_of(r)
        tiers.append({"tier": tier, "receipt_stored": True, "file": name,
                      "sha256": sha256(receipts[name]), "commit": r.get("commit"),
                      "platform": r.get("platform"), "steps": len(r.get("steps", [])),
                      "steps_not_passed": [s.get("step") for s in r.get("steps", [])
                                           if s.get("status") != "passed"],
                      "tests": t, "tests_green": tests_green(t),
                      "green": not ci.receipt_problems(r, content)})
    stored = [t for t in tiers if t["receipt_stored"]]
    failing = sorted({n for t in stored if t["tests"] for n in t["tests"]["failed"] + t["tests"]["errors"]})
    tests_verdict = ("red" if any(not t["tests_green"] for t in stored)
                     else "green" if len(stored) == len(tiers) else "not_recorded")
    other_states = {r.get("id"): run_job_state(r) for r in others}
    green = (run_green(run) and all(state == "green" for state in other_states.values())
             and all(t["green"] and t["tests_green"] for t in tiers))
    not_green = sorted(rid for rid, state in other_states.items() if state == "not_green")
    unobserved = sorted(rid for rid, state in other_states.items() if state == "jobs_unobserved")
    return {"verdict": "green" if green else "red", "tests_verdict": tests_verdict,
            "run_conclusion": run.get("conclusion"),
            "jobs_not_succeeded": [j.get("name") for j in run.get("jobs", [])
                                   if j.get("conclusion") != "success"],
            "other_runs_of_the_commit_not_green": not_green,
            "other_runs_of_the_commit_jobs_unobserved": unobserved,
            "other_runs_of_the_commit_not_shown_green": sorted(not_green + unobserved),
            "other_runs_of_the_commit_green": sorted(rid for rid, state in other_states.items()
                                                     if state == "green"),
            "failing_tests": failing,
            "steps_not_passed": sorted({s for t in stored for s in t["steps_not_passed"]}),
            "tiers": tiers}


def collect(pin: dict, api, download, remote_head: str | None, now: str,
            wave: str | None = None) -> tuple[dict, dict[str, bytes]]:
    """(observation, {receipt file name: bytes}) of the pinned run whatever its colour, or
    Refused when it is not a completed run of the pinned commit with readable receipts.
    `api(path)` returns the JSON of one REST path, `download(id)` the zip of an artifact."""
    final, rid = pin["final_head"], pin["run_id"]
    if not fe.in_clone(final):
        raise Refused([f"commit {final} is not in this clone; nothing about it is claimed"])
    problems: list[str] = []
    if remote_head != final:
        problems.append(f"stale: the remote head of {pin.get('branch')} is {remote_head}, not "
                        f"the pinned commit {final}")
    one = api(f"/repos/{ci.REPO}/actions/runs/{rid}")
    listed = api(f"/repos/{ci.REPO}/actions/runs?head_sha={final}&per_page=100")
    heads = {r.get("id"): r for r in listed.get("workflow_runs", []) if r.get("head_sha") == final}
    heads.setdefault(one.get("id"), one)
    runs = []
    for r in heads.values():
        detail = fe._detail(r.get("id"), api)
        detail["jobs_observed"] = True
        runs.append({**{k: r.get(k) for k in ci.RUN_KEYS}, **detail})
    run = next((r for r in runs if r["id"] == rid), None)
    problems += run_integrity(run, pin)
    if problems:                               # no artifact of a run that is refused is read
        raise Refused(problems)
    content = ci.content_tree_sha256(final)
    files: dict[str, bytes] = {}
    stored = []
    for tier, dest in ci.ACTIONS_RECEIPTS.items():
        want = fe.ARTIFACT_PREFIX[tier] + final
        art = next((a for a in run["artifacts"] if a["name"] == want), None)
        if art is None or art.get("expired"):
            if run_green(run):
                problems.append(f"run {rid} succeeded and has no unexpired artifact {want}")
            continue                           # a job that died uploads nothing: the tier is red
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
        problems += receipt_integrity(tier, data, pin, content)
        files[Path(dest).name] = data
        stored.append({"path": logical(wave, Path(dest).name) if wave else Path(dest).name,
                       "run_id": rid, "artifact": art["name"], "artifact_zip_digest": digest,
                       "sha256": sha256(data)})
    if problems:
        raise Refused(problems)
    obs = {"what": "GitHub Actions runs of one commit as returned by the REST API, listed by "
                   "commit id; runs of other commits are not listed",
           "repository": ci.REPO, "workflow_file": ci.WORKFLOW_FILE,
           "observed_at_utc": now, "wave": wave, "commit": final,
           "branch": pin.get("branch"), "remote_head_of_branch_at_observation": remote_head,
           "pinned_run_id": rid, "runs": runs, "receipts": stored, "notes": []}
    return obs, files


def observe(api, download, remote_head_of, repo: Path = ROOT, now: str | None = None,
            out=print) -> int:
    """The hosted run of HEAD as a row in the git directory. 0 green, 1 red, 3 when no run
    of HEAD has ended yet, 2 when what was read is not of HEAD."""
    changed = status_lines(repo)
    if changed:
        out(f"final head tests: REFUSED ({len(changed)} path(s) differ from HEAD; the hosted "
            "run is of the commit, not of this tree)")
        return REFUSED
    commit, tree = head_of(repo)
    listed = api(f"/repos/{ci.REPO}/actions/runs?head_sha={commit}&per_page=100")
    runs = [r for r in listed.get("workflow_runs", [])
            if r.get("head_sha") == commit and r.get("path") == ci.WORKFLOW_FILE]
    if not runs:
        out(f"final head tests: BLOCKED (no run of {ci.WORKFLOW_FILE} is listed for "
            f"{commit[:12]}: origin does not hold it, or the run has not been created)")
        return BLOCKED
    if any(r.get("status") != "completed" for r in runs):
        out(f"final head tests: BLOCKED ({sum(r.get('status') != 'completed' for r in runs)} "
            f"run(s) of {commit[:12]} have not ended; call again later)")
        return BLOCKED
    last = max(runs, key=lambda r: r.get("id"))
    pin = {"final_head": commit, "run_id": last["id"], "branch": last.get("head_branch")}
    try:
        obs, files = collect(pin, api, download, remote_head_of(pin["branch"]), now or utc())
    except Refused as exc:
        for p in exc.problems:
            out(f"final head tests: REFUSED ({p})")
        return REFUSED
    j = judge(obs["runs"], files, pin, content_tree_sha256(commit, repo))
    row = {"schema": RUN_SCHEMA, "source": "hosted", "commit": commit, "tree": tree, "full": True,
           "finished_utc": obs["observed_at_utc"], "run_id": last["id"],
           "run_ids_of_the_commit": sorted(r["id"] for r in obs["runs"]), "hosted": j}
    row["verdict"] = row_verdict(row)
    append_row(row, repo)
    out(f"final head tests: {row['verdict'].upper()} at {commit[:12]} (hosted run {last['id']} "
        f"concluded {j['run_conclusion']}; {len(j['failing_tests'])} test(s) failed or errored; "
        f"a row was appended in the git directory)")
    for name in j["failing_tests"]:
        out(f"final head tests: FAILED {name}")
    return OK if row["verdict"] == "green" else RED


# ------------------------------------------------------------------ 2. the store of a red head


def evidence(wave: str, ci_dir: Path = HERE) -> dict:
    """The verdict of a stored red run, recomputed from the files under
    ci_dir/final_head_tests/<wave>/ and from git objects of the pinned commit. `problems`
    empty is the only passing state; a red verdict is not a problem, a green one is."""
    pin = RED_FINAL_HEADS[wave]
    final, rid = pin["final_head"], pin["run_id"]
    out: dict = {
        "what": "the hosted run of the last pushed commit of a wave that did not end green, "
                f"stored as it was read; generated by {ci.CI_DIR}/final_head_tests.py, every "
                "value read from the stored observation, the stored receipts or git",
        "depends_on_head": False, "wave": wave, "branch": pin["branch"],
        "final_head": final, "pinned_run_id": rid}
    problems: list[str] = []
    out["problems"] = problems
    if not fe.in_clone(final):
        problems.append(f"commit {final} is not in this clone; nothing about it is claimed")
        out["verdict"] = "unverifiable_in_this_clone"
        return out
    content = ci.content_tree_sha256(final)
    out["final_head_content_tree_sha256"] = content
    store = ci_dir / STORE / wave
    f = store / FINAL_OBS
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
    if obs.get("pinned_run_id") != rid:
        problems.append(f"the observation pins run {obs.get('pinned_run_id')}, not {rid}")
    runs = obs.get("runs", [])
    run = next((r for r in runs if r.get("id") == rid), None)
    problems += run_integrity(run, pin)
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
    by_path = {s.get("path"): s for s in obs.get("receipts", [])}
    files: dict[str, bytes] = {}
    for tier, dest in ci.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        path, s, p = logical(wave, name), by_path.get(logical(wave, name)), store / FINAL_DIR / name
        if s is None and not p.is_file():
            if run is not None and run_green(run):
                problems.append(f"{path} is absent and the run is recorded as a success")
            continue
        if s is None or not p.is_file():
            problems.append(f"{path} is stored and not listed in the observation, or listed "
                            "and not stored")
            continue
        data = p.read_bytes()
        if sha256(data) != s.get("sha256"):
            problems.append(f"{path} is not the bytes the observation stored")
            continue
        if s.get("run_id") != rid or s.get("artifact") != fe.ARTIFACT_PREFIX[tier] + final:
            problems.append(f"{path} is recorded as artifact {s.get('artifact')} of run "
                            f"{s.get('run_id')}, not as the pinned run's artifact for {final[:12]}")
        bad = receipt_integrity(tier, data, pin, content)
        problems += bad
        if not any("not JSON" in x for x in bad):
            files[name] = data
    known = {Path(d).name for d in ci.ACTIONS_RECEIPTS.values()}
    extra = sorted(x.name for x in (store / FINAL_DIR).glob("*") if x.name not in known) \
        if (store / FINAL_DIR).is_dir() else []
    if extra:
        problems.append(f"{ci.CI_DIR}/{STORE}/{wave}/{FINAL_DIR}/ holds {', '.join(extra)}, "
                        "which no hosted tier uploads")
    j = judge(runs, files, pin, content)
    out.update({k: j[k] for k in ("tests_verdict", "run_conclusion", "jobs_not_succeeded",
                                  "other_runs_of_the_commit_not_green",
                                  "other_runs_of_the_commit_jobs_unobserved",
                                  "other_runs_of_the_commit_not_shown_green",
                                  "other_runs_of_the_commit_green", "failing_tests",
                                  "steps_not_passed", "tiers")})
    for t in out["tiers"]:
        if t["receipt_stored"]:
            t["path"] = logical(wave, t.pop("file"))
            t["artifact"] = by_path[t["path"]]["artifact"]
    # what the closing gates read at that commit: the slot receipts, by content hash
    facts, slot_bad = fe.slot_facts(final)
    out["slot_at_the_final_head"] = {
        "receipts_commit": facts.get("receipts_commit"),
        "receipts_green_and_about_the_final_head_contents_by_hash": not slot_bad,
        "problems": slot_bad,
        "commits_from_receipts_commit_to_final_head":
            facts.get("commits_from_receipts_commit_to_final_head"),
        "paths_changed_between_them": facts.get("paths_changed_between_them"),
        "paths_changed_outside_results_ci": facts.get("paths_changed_outside_results_ci"),
        "tests": [{"path": s["path"], "tier": s.get("tier"), "commit": s.get("commit"),
                   **{k: (s.get("tests") or {}).get(k)
                      for k in ("collected", "passed", "failed_or_errored", "skipped")}}
                  for s in facts.get("slot_receipts", []) if s.get("present")]}
    if j["verdict"] == "green":
        problems.append("the stored run and receipts are green: a green run of a pushed head "
                        f"is stored by {ci.CI_DIR}/final_head_evidence.py (D145), not here")
    problems[:] = list(dict.fromkeys(problems))
    out["verdict"] = "final_head_run_red_stored" if not problems else "refused"
    out["what_this_is_not"] = [
        ("not a receipt of the wave and not a correction of one: the slot receipts and the "
         "closing record are about the earlier commit and are not changed"),
        ("not a statement that the contents outside results/ci/ fail: the slot receipts are "
         "of those contents on another commit, and are listed above as they are"),
        "not a statement about HEAD or about any commit after the pinned one",
        "not a repair: what a later head does about the failing tests is that head's to show"]
    return out


def _yn(v) -> str:
    return "yes" if v else "no"


def render(e: dict) -> str:
    n = e["wave"][1:]
    L = [f"# Wave-{n} final head: the hosted run did not end green, stored as it was read", "",
         (f"Generated by `{ci.CI_DIR}/final_head_tests.py write --wave {e['wave']}` from the "
          "stored observation, the stored receipts and git; `check` re-renders it. No figure "
          "below is typed. It is about the commits it names and not about the tree it is read in."),
         "", f"**Verdict: `{e['verdict']}`.**", ""]
    if e["problems"]:
        L += ["Problems:", ""] + [f"- {p}" for p in e["problems"]] + [""]
    L += [f"- Branch `{e['branch']}`, last pushed commit `{e['final_head']}`."]
    if "final_head_content_tree_sha256" in e:
        L += [(f"- Content hash of that commit without `{ci.CI_DIR}/`: "
               f"`{e['final_head_content_tree_sha256']}`.")]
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
               f"`{r['head_branch']}`: {r['status']}, **{r['conclusion']}**; created "
               f"{r['created_at']}, last updated {r['updated_at']}. {r['html_url']}"), ""]
        L += [f"- Job `{j['name']}` on `{j['runner_os_label']}`: {j['conclusion']}, "
              f"{j['steps_succeeded']} of {j['steps']} workflow steps succeeded." for j in r["jobs"]]
    if "tiers" in e:
        L += ["", "## The test tier on the final head itself", "",
              (f"Test verdict: **`{e['tests_verdict']}`**. Each receipt below was uploaded by a "
               "job of that run, names the last pushed commit as the commit it was run on, and "
               "is stored byte for byte."), "",
              "| tier | receipt | run on | steps not passed | tests collected | passed | failed | errored | skipped |",
              "|---|---|---|---|---|---|---|---|---|"]
        for t in e["tiers"]:
            if not t["receipt_stored"]:
                L.append(f"| {t['tier']} | none uploaded | | | | | | | |")
                continue
            x = t["tests"] or {"collected": None, "passed": None, "failed": [], "errors": [],
                               "skipped": None}
            L.append(f"| {t['tier']} | `{t['path']}` | `{str(t['commit'])[:12]}` | "
                     f"{', '.join(f'`{s}`' for s in t['steps_not_passed']) or 'none'} of "
                     f"{t['steps']} | {x['collected']} | {x['passed']} | {len(x['failed'])} | "
                     f"{len(x['errors'])} | {x['skipped']} |")
        L += [""] + [f"- `{t['tier']}`: stored file SHA-256 `{t['sha256']}`, artifact "
                     f"`{t['artifact']}`, platform `{t['platform']}`."
                     for t in e["tiers"] if t["receipt_stored"]]
        L += ["", "Tests that failed or errored on that commit, by name:", ""]
        L += [f"- `{x}`" for x in e["failing_tests"]] or ["- none recorded in a receipt"]
    s = e.get("slot_at_the_final_head")
    if s:
        L += ["", "## What the closing gates read at that commit", "",
              (f"The receipts in the slot at the last pushed commit were run on "
               f"`{s['receipts_commit']}`, {s['commits_from_receipts_commit_to_final_head']} "
               "commit(s) earlier. Green and about the contents of the last commit by the hash "
               f"without `{ci.CI_DIR}/`: "
               f"**{_yn(s['receipts_green_and_about_the_final_head_contents_by_hash'])}**. Paths "
               f"that differ between the two commits: {len(s['paths_changed_between_them'] or [])}"
               f", of which outside `{ci.CI_DIR}/`: "
               f"{len(s['paths_changed_outside_results_ci'] or [])}."), "",
              "| slot receipt | tier | run on | tests collected | passed | failed or errored | skipped |",
              "|---|---|---|---|---|---|---|"]
        L += [f"| `{t['path']}` | {t['tier']} | `{str(t['commit'])[:12]}` | {t['collected']} | "
              f"{t['passed']} | {t['failed_or_errored']} | {t['skipped']} |" for t in s["tests"]]
        L += ["", "The paths that differ:", ""]
        L += [f"- `{p}`" for p in (s["paths_changed_between_them"] or [])]
        L += ["", ("An equal hash without that directory did not carry the test result from the "
                   "earlier commit to the last one: the suite reads files under it.")]
    L += ["", "## What this is not", ""] + [f"- {x[0].upper() + x[1:]}." for x in
                                            e.get("what_this_is_not", [])]
    L += ["", "## Checks", "",
          (f"- `uv run python {ci.CI_DIR}/final_head_tests.py check` (second command of `make "
           "ci-final-head-check`, also `make final-head-tests-check`): the stored bytes, every "
           "rule above and this rendering, from the files and git; no network, no token."),
          ("- `tests/test_final_head_tests.py`: the same, and that a stale, incomplete or green "
           "run is refused with nothing written.")]
    return "\n".join(L) + "\n"


def outputs(wave: str, ci_dir: Path = HERE) -> tuple[dict, dict[Path, str]]:
    e = evidence(wave, ci_dir)
    return e, {ci_dir / STORE / wave / EVIDENCE: json.dumps(e, indent=1) + "\n",
               ci_dir / STORE / wave / EVIDENCE_NOTE: render(e)}


def fetch(wave: str, api, download, remote_head: str | None, ci_dir: Path = HERE,
          now: str | None = None, out=print, dry_run: bool = False) -> int:
    """Store the pinned run and its receipts, or refuse and write nothing. With dry_run the
    same requests and rules, what would be stored is printed and nothing is written."""
    tag = "final head tests dry run" if dry_run else "final head tests"
    store = ci_dir / STORE / wave
    if not dry_run and store.exists() and any(store.iterdir()):
        out(f"{tag}: {ci.CI_DIR}/{STORE}/{wave}/ holds files; an observation is made once and "
            "not replaced")
        return REFUSED
    pin = RED_FINAL_HEADS[wave]
    try:
        obs, files = collect(pin, api, download, remote_head, now or utc(), wave)
        j = judge(obs["runs"], files, pin, ci.content_tree_sha256(pin["final_head"]))
        if j["verdict"] == "green":
            raise Refused([(f"run {pin['run_id']} of {pin['final_head'][:12]} and its "
                            "receipts are green: nothing red to store; `make ci-final-head` "
                            "(D145) stores a green run")])
    except Refused as exc:
        for p in exc.problems:
            out(f"{tag}: REFUSED ({p})")
        out(f"{tag}: nothing was written")
        return REFUSED
    out(f"{tag}: run {pin['run_id']} of {pin['final_head'][:12]} on {pin['branch']} concluded "
        f"{j['run_conclusion']}; test verdict {j['tests_verdict']}; jobs not succeeded: "
        f"{', '.join(j['jobs_not_succeeded']) or 'none'}")
    for t in j["tiers"]:
        x = t["tests"]
        out(f"{tag}: {t['tier']}: " + ("no receipt uploaded" if not t["receipt_stored"] else
            f"{t['file']} run on {str(t['commit'])[:12]}, steps not passed: "
            f"{', '.join(t['steps_not_passed']) or 'none'}; "
            + ("no test step recorded" if x is None else
               f"{x['collected']} collected, {x['passed']} passed, {len(x['failed'])} failed, "
               f"{len(x['errors'])} errored, {x['skipped']} skipped")
            + f"; SHA-256 {t['sha256']}"))
    for name in j["failing_tests"]:
        out(f"{tag}: FAILED {name}")
    if dry_run:
        out(f"{tag}: {len(files)} receipt(s) would be stored as RED; nothing was written")
        return OK
    (store / FINAL_DIR).mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (store / FINAL_DIR / name).write_bytes(data)
    (store / FINAL_OBS).write_text(json.dumps(obs, indent=1) + "\n")
    e, texts = outputs(wave, ci_dir)
    for p, text in texts.items():
        p.write_text(text)
    out(f"{tag}: stored with {len(files)} receipt(s); verdict {e['verdict']}")
    for p in e["problems"]:
        out(f"{tag}: PROBLEM ({p})")
    return OK if not e["problems"] else REFUSED


# ------------------------------------------------------------------ 3. one state per wave


def is_stored(wave: str, ci_dir: Path = HERE) -> bool:
    d = ci_dir / STORE / wave
    return d.is_dir() and any(d.iterdir())


def disclosure_problems(wave: str, decisions: str | None = None) -> list[str]:
    """The entry typed beside a red pin exists, names the commit and says red."""
    pin = RED_FINAL_HEADS[wave]
    did = pin.get("disclosed_in")
    if not did:
        return [f"the red pin of {wave} names no entry of {DECISIONS}"]
    if decisions is None:
        f = ROOT / DECISIONS
        decisions = f.read_text() if f.is_file() else ""
    m = re.search(rf"^## {re.escape(did)}\b.*?(?=^## D\d+\b|\Z)", decisions, re.MULTILINE | re.DOTALL)
    if not m:
        return [f"{DECISIONS} has no entry {did}, which the red pin of {wave} names"]
    body = m.group(0)
    bad = []
    if pin["final_head"][:9] not in body:
        bad.append(f"entry {did} does not name the commit {pin['final_head'][:9]} of the red "
                   f"pin of {wave}")
    if not re.search(r"\bred\b", body):
        bad.append(f"entry {did} does not say that the run of the pushed head of {wave} is red")
    return bad


def archive_copy_problems(wave: str, ci_dir: Path = HERE) -> list[str]:
    """The archive directory of a wave holds byte copies of what is stored here; the index
    reads the copy. Nothing is asked of a directory that does not exist."""
    arch, store = ci_dir / wave, ci_dir / STORE / wave
    if not arch.is_dir() or not (store / FINAL_OBS).is_file():
        return []
    bad = []
    names = [FINAL_OBS] + [f"{FINAL_DIR}/{x.name}" for x in sorted((store / FINAL_DIR).glob("*"))]
    for name in names:
        copy = arch / name
        if not copy.is_file():
            bad.append(f"{ci.CI_DIR}/{wave}/{name} is absent: the archive holds no copy of what "
                       f"is stored under {ci.CI_DIR}/{STORE}/{wave}/")
        elif copy.read_bytes() != (store / name).read_bytes():
            bad.append(f"{ci.CI_DIR}/{wave}/{name} is not the bytes stored under "
                       f"{ci.CI_DIR}/{STORE}/{wave}/")
    have = sorted(x.name for x in (arch / FINAL_DIR).glob("*")) if (arch / FINAL_DIR).is_dir() else []
    for x in have:
        if f"{FINAL_DIR}/{x}" not in names:
            bad.append(f"{ci.CI_DIR}/{wave}/{FINAL_DIR}/{x} is in the archive and not in the store")
    return bad


def placement(wave: str, ci_dir: Path = HERE, archive: dict | None = None,
              frozen: str | None = None, green_pins: dict | None = None,
              decisions: str | None = None) -> tuple[dict, list[str]]:
    """Where a red pin stands in the tree this is run in, and what is wrong with it. It
    reads the archive table, the frozen-base record, the D145 table and the decision log,
    which later commits change, and is in no stored file."""
    pin = RED_FINAL_HEADS[wave]
    final = pin["final_head"]
    archive = fe.archived_waves() if archive is None else archive
    frozen = fe.frozen_base_of_wave(wave, branch=pin["branch"]) if frozen is None else frozen
    green_pins = fe.FINAL_HEADS if green_pins is None else green_pins
    a = archive.get(wave)
    where = {"wave": wave, "archived": a is not None, "stored": is_stored(wave, ci_dir)}
    problems: list[str] = []
    if wave in green_pins:
        problems.append(f"{wave} is pinned as a red pushed head here and as a green one in "
                        f"{ci.CI_DIR}/final_head_evidence.py: a wave has one pushed head and it "
                        "is one or the other")
    if frozen is not None and frozen != final:
        problems.append(f"the red pin of {wave} is {final}; {fe.FROZEN_BASES} names {frozen} "
                        "for the wave")
    problems += disclosure_problems(wave, decisions)
    if a is not None:
        if a.get("integrated_head") != final:
            problems.append(f"the red pin of {wave} is {final}; the archive holds "
                            f"{a.get('integrated_head')} as its integrated head")
        if a.get("branch") != pin["branch"]:
            problems.append(f"the red pin of {wave} is on {pin['branch']}; the archive names "
                            f"{a.get('branch')}")
        if not where["stored"]:
            problems.append(f"{wave} is archived and the red run of its pushed head is not "
                            f"stored under {ci.CI_DIR}/{STORE}/{wave}/")
        problems += archive_copy_problems(wave, ci_dir)
    return where, problems


def coverage_problems(archive: dict | None = None, green_pins: dict | None = None) -> list[str]:
    """An archived wave from REQUIRED_FROM on that is in neither table."""
    archive = fe.archived_waves() if archive is None else archive
    green_pins = fe.FINAL_HEADS if green_pins is None else green_pins
    return [f"{w} is archived and its pushed head is pinned neither as green "
            f"({ci.CI_DIR}/final_head_evidence.py) nor as red ({ci.CI_DIR}/final_head_tests.py): "
            "what its test tier was on that commit is in no file"
            for w in sorted(archive, key=fe.wave_number)
            if fe.wave_number(w) >= REQUIRED_FROM and w not in green_pins
            and w not in RED_FINAL_HEADS]


def green_line(wave: str) -> tuple[str, list[str]]:
    """A wave of the D145 table: its state there, and that its stored receipts are of the
    pinned commit itself with no failing test. Reads the committed store only."""
    pin = fe.FINAL_HEADS[wave]
    if not fe.is_stored(wave):
        return ("pending (pinned as green in the D145 table and NOT stored; "
                "`make ci-final-head-check` says where it stands)"), []
    bad, n = [], 0
    for dest in ci.ACTIONS_RECEIPTS.values():
        p = HERE / fe.STORE / wave / FINAL_DIR / Path(dest).name
        if not p.is_file():
            bad.append(f"{ci.CI_DIR}/{fe.STORE}/{wave}/{FINAL_DIR}/{p.name} is absent")
            continue
        r = json.loads(p.read_text())
        if r.get("commit") != pin["final_head"]:
            bad.append(f"{p.name} of {wave} names {r.get('commit')}, not the pinned commit")
        if not tests_green(tests_of(r)):
            bad.append(f"{p.name} of {wave} does not record a green test step")
        n += 1
    return (f"green ({n} receipt(s) stored by D145 name {pin['final_head'][:12]} itself and "
            "record no failing test)"), bad


def check(ci_dir: Path = HERE, out=print, require_stored: bool = False,
          archive: dict | None = None, waves: list[str] | None = None) -> int:
    """0 when every wave holds. A red pin that is not stored is pending (0, or 2 with
    require_stored) while its wave is open and a failure once it is archived."""
    rc = OK
    for p in coverage_problems(archive):
        out(f"final head tests: PROBLEM ({p})")
        rc = RED
    for wave in sorted(fe.FINAL_HEADS, key=fe.wave_number) if waves is None else []:
        line, bad = green_line(wave)
        for p in bad:
            out(f"final head tests {wave}: PROBLEM ({p})")
            rc = RED
        if not bad:
            out(f"final head tests {wave}: {line}")
    for wave in sorted(RED_FINAL_HEADS, key=fe.wave_number) if waves is None else waves:
        where, placed = placement(wave, ci_dir, archive)
        pin = RED_FINAL_HEADS[wave]
        if not where["stored"] and not where["archived"]:
            if not fe.in_clone(pin["final_head"]):
                placed.append(f"commit {pin['final_head']} is not in this clone; nothing about "
                              "it is claimed")
            for p in placed:
                out(f"final head tests {wave}: PROBLEM ({p})")
            if placed:
                rc = RED
                continue
            out(f"final head tests {wave}: pending (run {pin['run_id']} of "
                f"{pin['final_head'][:12]} is pinned as RED and NOT stored; {wave} is not "
                f"archived; `make final-head-tests FINAL_HEAD_WAVE={wave}` stores it)")
            if require_stored:
                out(f"final head tests {wave}: REFUSED (--require-stored: the run is not stored)")
                rc = rc or REFUSED
            continue
        e, texts = outputs(wave, ci_dir)
        problems = list(dict.fromkeys(e["problems"] + placed))
        stale = [p.name for p, text in texts.items() if not p.is_file() or p.read_text() != text]
        for p in problems:
            out(f"final head tests {wave}: PROBLEM ({p})")
        for name in stale:
            out(f"final head tests {wave}: STALE ({name} is not what the stored files render to)")
        if problems or stale:
            rc = RED
            continue
        out(f"final head tests {wave}: RED, stored and disclosed in {pin['disclosed_in']} (run "
            f"{e['pinned_run_id']} of {e['final_head'][:12]} concluded {e['run_conclusion']}; "
            f"test verdict {e['tests_verdict']}, {len(e['failing_tests'])} test(s) failed or "
            f"errored on that commit; the slot receipts there were run on "
            f"{str(e['slot_at_the_final_head']['receipts_commit'])[:12]})")
    return rc


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    wave = args[args.index("--wave") + 1] if "--wave" in args[:-1] else None
    if wave is not None and wave not in RED_FINAL_HEADS:
        print(f"final head tests: --wave must be one of {', '.join(RED_FINAL_HEADS)}")
        return REFUSED
    if cmd == "check":
        return check(require_stored="--require-stored" in args, waves=[wave] if wave else None)
    if cmd == "gate":
        return gate()
    if cmd == "run":
        extra = tuple(args[args.index("--") + 1:]) if "--" in args else ()
        return run(extra=extra)
    if cmd == "write":
        rc = OK
        for w in [wave] if wave else list(RED_FINAL_HEADS):
            e, texts = outputs(w)
            if e["verdict"] in ("not_stored", "unverifiable_in_this_clone"):
                print(f"final head tests {w}: {e['verdict']}; nothing is written")
                rc = RED
                continue
            for p, text in texts.items():
                p.write_text(text)
                print(f"wrote {p.relative_to(ROOT).as_posix()}")
            for p in e["problems"]:
                print(f"final head tests {w}: PROBLEM ({p})")
            rc = rc or (RED if e["problems"] else OK)
        return rc
    if cmd in ("fetch", "observe"):
        if cmd == "fetch" and wave is None:
            print("final head tests: fetch needs --wave")
            return REFUSED
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("final head tests: no GITHUB_TOKEN/GH_TOKEN; nothing was queried and nothing "
                  "is written")
            return BLOCKED

        def remote_head_of(branch: str | None) -> str | None:
            ref = _git("ls-remote", "origin", f"refs/heads/{branch}").stdout.split()
            return ref[0] if ref else None

        def api(path):
            return ci.api(path, token)

        def download(artifact_id):
            return ci.download_artifact(artifact_id, token)

        if cmd == "observe":
            return observe(api, download, remote_head_of)
        return fetch(wave, api, download, remote_head_of(RED_FINAL_HEADS[wave]["branch"]),
                     dry_run="--dry-run" in args)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
