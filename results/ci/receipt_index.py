"""Index of the archived closing receipts: what each file under results/ci/ is about.

    uv run python results/ci/receipt_index.py                # write INDEX.json and the READMEs
    uv run python results/ci/receipt_index.py --check        # fail unless they are this rendering and the archive is intact
    uv run python results/ci/receipt_index.py status         # the top-level slot against HEAD, printed, never committed
    uv run python results/ci/receipt_index.py observe-final --wave w5   # needs GITHUB_TOKEN; one observation

results/ci/ holds two kinds of file under the same names. The top-level receipts are a
slot: the last closing run wrote them, and whether they are about the tree you read is
answered only by `make ci-receipt-check-all`. The files under results/ci/<wave>/ and the
<WAVE>_CLOSING.md records are history: each is about the contents of one named commit and
is never rewritten. Read at a later head, a record's "yes" or "no" is easy to take for a
statement about that head, and the wave-4 "no" for a failed run. This script writes the
labels that say which is which.

Every count, hash, state and run id it writes is recomputed from the archived files and
from git; the commit ids below are the only typed values, and each is checked against the
files (a receipt names its commit; a byte copy is compared with the blob of its commit).
The index does not depend on HEAD: it is the same at every commit that holds these files
and their commits. It changes nothing in the archive, in scripts/ci_validate.py or in a
record, and it is no gate of `make validate`.

`observe-final` stores what GitHub Actions ran on the pushed head of a wave, which the
closing commit could not contain: the run starts after the push. It lists the runs of
that one commit, by commit id, and stores each uploaded receipt byte for byte under
results/ci/<wave>/final_push/. The token is read from the environment, sent only in the
request header and never written.

A wave that committed no closing run has no receipts and no record, and gets neither
afterwards (RETROSPECTIVE below; wave 6, D130). What can still be shown about it is
recomputed from history and from one observation of the run its push started, read
later, by commit id, with the same `observe-final`. The entry carries the time of that
reading beside the time the run ended. It is labelled retrospective everywhere it is
rendered, it has its own state, and it closes nothing.
"""
from __future__ import annotations

import calendar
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

_spec = importlib.util.spec_from_file_location("closing_record", HERE / "closing_record.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)
ci = cr.ci

INDEX = HERE / "INDEX.json"
README = HERE / "README.md"
RECEIPT_NAMES = [Path(p).name for p in ci.RECEIPTS]
OBSERVATION_NAME = Path(ci.OBSERVATION).name
FINAL_OBS = "final_push_observation.json"
FINAL_DIR = "final_push"

# wave -> the typed identifiers. `slot_commit` is the last commit at which the top-level
# slot (results/ci/<name>) held this wave's files; every archived file must be that blob.
ARCHIVE = {
    "w4": {"branch": "hillclimb/w4-integrated-malha",
           "integrated_head": cr.W4_HEAD,
           "slot_commit": cr.W5_RECEIPT_COMMIT,
           "files": [*RECEIPT_NAMES[1:], OBSERVATION_NAME],
           "gap_closed_by": "w5"},
    "w5": {"branch": "hillclimb/w5-integrated-malha",
           "integrated_head": "63b2218015b03542151aa6bbfb99f6e7f34398f3",
           "slot_commit": "63b2218015b03542151aa6bbfb99f6e7f34398f3",
           "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
           "gap_closed_by": None},
    # wave 7: the head was pushed without receipts; the closing run was made afterwards,
    # on commits that change results/ci/ only, and merged at the wave-8 integration
    "w7": {"branch": "hillclimb/w7-integrated-malha",
           "integrated_head": cr.W7_RECEIPT_COMMIT,
           "slot_commit": "f0e2c3cb0d5dd4920dd91d0f6e1f61b0d8ff2304",
           "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
           "gap_closed_by": None},
    # wave 8: closed by its own integration; the receipts were run on cr.W8_RECEIPT_COMMIT
    # and the pushed head differs from it under results/ci/ only (as in wave 5)
    "w8": {"branch": "hillclimb/w8-integrated-malha",
           "integrated_head": "105bd1d23a34f2f1c70e3432e164fea6f81a737d",
           "slot_commit": "105bd1d23a34f2f1c70e3432e164fea6f81a737d",
           "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
           "gap_closed_by": None},
    # wave 9: closed by its own integration; the receipts were run on cr.W9_RECEIPT_COMMIT
    # and the pushed head differs from it under results/ci/ only (as in waves 5 and 8)
    "w9": {"branch": "hillclimb/w9-integrated-malha",
           "integrated_head": "5cb5770d2aeb0003cd34e9c4257e9428d1a2300d",
           "slot_commit": "5cb5770d2aeb0003cd34e9c4257e9428d1a2300d",
           "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
           "gap_closed_by": None},
    # wave 10: closed by its own integration; the receipts were run on cr.W10_RECEIPT_COMMIT
    # and the pushed head differs from it under results/ci/ only (as in waves 5, 8 and 9).
    # The hosted run of the pushed head itself ended red and is stored as red (D166, D168)
    "w10": {"branch": "hillclimb/w10-integrated-malha",
            "integrated_head": "4a2db80b694dd805957937721182a8b0f09c7719",
            "slot_commit": "4a2db80b694dd805957937721182a8b0f09c7719",
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "gap_closed_by": None},
    # wave 11: its order was ended on the wave-12 branch (closing_record.CLOSING_BRANCH, D186);
    # the receipts were run on cr.W11_RECEIPT_COMMIT and the head of that branch differs from
    # it under results/ci/ only. That head is also the integrated head of wave 12, which has
    # no slot of its own (closing_record.CLOSED_BY_EARLIER_ORDER, D190). The archive was
    # written by `slot_transition.py archive` from the objects of the slot commit
    "w11": {"branch": "hillclimb/w12-integrated-malha",
            "integrated_head": "62cec51bc672fddd502334ccdcef64a147e90898",
            "slot_commit": "62cec51bc672fddd502334ccdcef64a147e90898",
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "gap_closed_by": None},
    # wave 13: closed on its own branch; the receipts were run on cr.W13_RECEIPT_COMMIT and
    # the pushed head differs from it under results/ci/ only. Archived at the wave-14
    # integration (D211) by `slot_transition.py archive` from the objects of the slot
    # commit, before any record of wave 14 existed (D190, D203). The hosted run of the
    # pushed head was run twice; both attempts are in results/ci/run_attempts/w13/ (D204)
    "w13": {"branch": "hillclimb/w13-integrated-malha",
            "integrated_head": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8",
            "slot_commit": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8",
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "gap_closed_by": None},
    # wave 14: closed on its own branch; the receipts were run on cr.W14_RECEIPT_COMMIT and
    # the pushed head differs from it under results/ci/ only. Archived at the wave-15
    # integration in the order the hand-over plan prints (D217), before any record of
    # wave 15 existed. Both red intermediate runs remain visible in the closing records.
    "w14": {"branch": "hillclimb/w14-integrated-malha",
            "integrated_head": "fb33f4917dcae57e57dde80903ae62dcb063365a",
            "slot_commit": "fb33f4917dcae57e57dde80903ae62dcb063365a",
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "gap_closed_by": None},
    # wave 15: closed on its own branch; the receipts were run on cr.W15_RECEIPT_COMMIT and
    # the pushed head differs from it under results/ci/ only. Archived at the wave-16
    # integration in the order the hand-over plan prints (D217), before any record of
    # wave 16 existed. The stopped intermediate rows remain visible in the closing records.
    "w15": {"branch": "hillclimb/w15-integrated-malha",
            "integrated_head": "00df87dc626cf1664900e883d12614b96ff67a0e",
            "slot_commit": "00df87dc626cf1664900e883d12614b96ff67a0e",
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "gap_closed_by": None},
    # wave 16: closed on its own branch; the receipts were run on cr.W16_RECEIPT_COMMIT and
    # the pushed head differs from it under results/ci/ only. Archived at the wave-17
    # integration in the order the hand-over plan prints (D217), before any record of
    # wave 17 existed. The stopped and failed intermediate rows remain visible in the closing records.
    "w16": {"branch": "hillclimb/w16-integrated-malha",
            "integrated_head": "b881778410975b6e172cf2c6d17b8ab668ac1cb4",
            "slot_commit": "b881778410975b6e172cf2c6d17b8ab668ac1cb4",
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "gap_closed_by": None},
}

# wave -> the typed identifiers of a wave that made no closing run. Nothing here is a
# receipt slot: `previous` is the archived wave whose files the slot still held at the
# integrated head, `carried_to` the wave the open finding went to. `record` is the file
# the wave's own documents defer to; it must stay absent.
RETROSPECTIVE = {
    "w6": {"branch": "hillclimb/w6-integrated-malha",
           "integrated_head": "771203d0e14e71ac3329ca29db19bd8dd5f75b2d",
           "previous": "w5",
           "carried_to": "w7",
           "record": "W6_CLOSING.md"},
}
# what a retrospective directory may hold; anything else was added afterwards
RETRO_ALLOWED = ("README.md", FINAL_OBS, FINAL_DIR)
CLOSURE_NAMES = ["RELEASE_CLOSURE.json", "RELEASE_CLOSURE.md"]

STATE_MEANING = {
    "closed": "every expected receipt is present, green and about the contents of the commit",
    "not_closed_receipt_absent": "every receipt present is green and about the contents of the "
                                 "commit, and at least one expected receipt was never written; "
                                 "no failed step is recorded and no complete validation is either",
    "not_closed_receipt_not_green": "a receipt present is not green or is about other contents",
    "not_closed_no_closing_run": "no closing run of the commit was ever committed: no receipt "
                                 "about its contents and no closing record, and none is added "
                                 "afterwards; what was read later is labelled retrospective "
                                 "and closes nothing",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_ok(*args: str) -> str | None:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else None


def blob_of_file(path: Path) -> str:
    return subprocess.run(["git", "hash-object", "--no-filters", str(path)], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout.strip()


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def receipt_facts(r: dict, content: str) -> dict:
    t = cr.tests_of(r) or {}
    return {"tier": r["tier"], "commit": r["commit"],
            "content_tree_sha256": r["content_tree_sha256"],
            "problems": ci.receipt_problems(r, content),
            "steps": len(r["steps"]),
            "steps_passed": sum(s["status"] == "passed" for s in r["steps"]),
            "tests": {"collected": t.get("collected"), "passed": t.get("passed"),
                      "failed_or_errored": len(t.get("failed", [])) + len(t.get("errors", [])),
                      "skipped": len(t.get("skipped", []))}}


def state_of(receipts: list[dict]) -> str:
    """One of STATE_MEANING. An absent receipt is never read as green, and a receipt that
    is not green is never read as absent."""
    present = [r for r in receipts if r["present"]]
    if not present or any(r["problems"] for r in present):
        return "not_closed_receipt_not_green" if present else "not_closed_receipt_absent"
    return "closed" if len(present) == len(receipts) else "not_closed_receipt_absent"


def final_observation(wave: str, a: dict, content: str, problems: list[str]) -> dict:
    """What the stored observation of the pushed head shows, recomputed from its files."""
    f = HERE / wave / FINAL_OBS
    if not f.is_file():
        return {"state": "not_observed", "file": None,
                "meaning": "no observation of the run on the pushed head is stored; the "
                           "closing commit could not contain one"}
    obs = json.loads(f.read_text())
    head = a["integrated_head"]
    if obs.get("commit") != head:
        problems.append(f"{rel(f)} is about {obs.get('commit')}, not the integrated head")
    runs = [{"id": r["id"], "event": r["event"], "status": r["status"],
             "conclusion": r["conclusion"], "head_branch": r["head_branch"],
             "html_url": r["html_url"],
             "jobs": [{"name": j["name"], "runner_os_label": j["runner_os_label"],
                       "conclusion": j["conclusion"],
                       "steps_succeeded": sum(s["conclusion"] == "success" for s in j["steps"]),
                       "steps": len(j["steps"])} for j in r["jobs"]]}
            for r in obs.get("runs", []) if r.get("head_sha") == head]
    receipts = []
    for s in obs.get("receipts", []):
        p = ROOT / s["path"]
        if not p.is_file() or sha256(p.read_bytes()) != s["sha256"]:
            problems.append(f"{s['path']} is absent or is not the bytes the observation stored")
            continue
        r = json.loads(p.read_text())
        receipts.append({"path": s["path"], "sha256": s["sha256"], "run_id": s["run_id"],
                         "artifact": s["artifact"], **receipt_facts(r, content),
                         "about_the_wave_contents": r["content_tree_sha256"] == content,
                         "run_on_the_integrated_head": r["commit"] == head})
    all_runs_green = bool(runs) and all(
        r["status"] == "completed" and r["conclusion"] == "success"
        and all(j["conclusion"] == "success" for j in r["jobs"]) for r in runs)
    tiers = {r["tier"] for r in receipts if not r["problems"] and r["run_on_the_integrated_head"]}
    state = ("no_run_listed" if not runs
             else "green_with_both_receipts" if all_runs_green and tiers == set(ci.ACTIONS_RECEIPTS)
             else "green_without_every_receipt" if all_runs_green
             else "not_green")
    if "retrospective" in obs:
        # only a retrospective observation carries these; an archived wave's entry is unchanged
        timing = [{"id": r["id"], "created_at": r.get("created_at"),
                   "updated_at": r.get("updated_at")}
                  for r in obs.get("runs", []) if r.get("head_sha") == head]
        for r in receipts:
            body = json.loads((ROOT / r["path"]).read_text())
            r["failing_tests"] = sorted(body.get("failing_tests") or [])
            r["steps_not_passed"] = [s["step"] for s in body["steps"] if s["status"] != "passed"]
        extra = {"runs_timing": timing, "notes": obs.get("notes", [])}
    else:
        extra = {}
    return {"state": state, "file": rel(f), "file_sha256": sha256(f.read_bytes()),
            "observed_at_utc": obs.get("observed_at_utc"), "commit": obs.get("commit"),
            "runs": runs, "receipts": receipts, **extra,
            "meaning": "the workflow run that the push of the integrated head started; it is "
                       "a second run on the same contents and is not what the record was "
                       "rendered from"}


def wave_entry(wave: str, problems: list[str]) -> dict:
    a = ARCHIVE[wave]
    src, ref, record = cr.WAVES[wave]
    here = len(problems)
    for c in sorted({ref, a["integrated_head"], a["slot_commit"]}):
        if git_ok("cat-file", "-e", f"{c}^{{commit}}") is None:
            problems.append(f"{wave}: commit {c} is not in this clone; nothing about it is claimed")
    if len(problems) > here:
        return {"wave": wave, "kind": "archived", "state": "unverifiable_in_this_clone",
                "integrated_head": a["integrated_head"]}
    content = ci.content_tree_sha256(ref)
    files = []
    for name in a["files"]:
        f = src / name
        hist = git_ok("rev-parse", f"{a['slot_commit']}:{ci.CI_DIR}/{name}")
        same = f.is_file() and hist is not None and blob_of_file(f) == hist
        if not same:
            problems.append(f"{rel(f)} is absent or is not the blob "
                            f"{a['slot_commit'][:12]}:{ci.CI_DIR}/{name}")
        files.append({"path": rel(f), "sha256": sha256(f.read_bytes()) if f.is_file() else None,
                      "byte_identical_to": f"{a['slot_commit']}:{ci.CI_DIR}/{name}" if same else None})
    receipts = []
    for name in RECEIPT_NAMES:
        f = src / name
        label = cr.LABEL[f"{ci.CI_DIR}/{name}"].replace("`", "")
        if not f.is_file():
            receipts.append({"receipt": name, "job": label, "present": False})
            continue
        receipts.append({"receipt": name, "job": label, "present": True,
                         **receipt_facts(json.loads(f.read_text()), content)})
    present = [r for r in receipts if r["present"]]
    state = state_of(receipts)
    rc, _ = cr.check_output(src, ref)
    hist_record = git_ok("rev-parse", f"{a['slot_commit']}:{rel(record)}")
    record_ok = record.is_file() and record.read_text() == cr.render(wave)
    record_same = record.is_file() and blob_of_file(record) == hist_record
    if not record_ok:
        problems.append(f"{rel(record)} is not the rendering of the archived receipts")
    if not record_same:
        problems.append(f"{rel(record)} is not the blob {a['slot_commit'][:12]}:{rel(record)}")
    if (rc == 0) != (state == "closed"):
        problems.append(f"{wave}: the record's verdict and the state disagree")
    head_content = ci.content_tree_sha256(a["integrated_head"])
    obs_file = src / OBSERVATION_NAME
    obs = json.loads(obs_file.read_text()) if obs_file.is_file() else {}
    entry = {
        "wave": wave, "kind": "archived", "branch": a["branch"],
        "integrated_head": a["integrated_head"],
        "receipts_about_commit": ref,
        "content_tree_sha256": content,
        "integrated_head_content_tree_sha256": head_content,
        "integrated_head_has_the_same_contents_outside_results_ci": head_content == content,
        "state": state, "state_meaning": STATE_MEANING[state],
        "receipts_present": len(present), "receipts_expected": len(receipts),
        "receipts_absent": [r["receipt"] for r in receipts if not r["present"]],
        "steps_recorded_not_passed": sum(r["steps"] - r["steps_passed"] for r in present),
        "tests_recorded_failed_or_errored": sum(r["tests"]["failed_or_errored"] for r in present),
        "record": {"path": rel(record),
                   "sha256": sha256(record.read_bytes()) if record.is_file() else None,
                   "verdict_line": "yes" if rc == 0 else "no",
                   "equals_rendering_of_archived_receipts": record_ok,
                   "byte_identical_to": f"{a['slot_commit']}:{rel(record)}" if record_same else None},
        "receipts": receipts,
        "files": files,
        "hosted_observation_at_closing": {
            "file": rel(obs_file), "observed_at_utc": obs.get("observed_at_utc"),
            "branches": [{"branch": b["branch"], "remote_head": b["remote_head"],
                          "verdict": b["verdict"],
                          "run_ids": [r["id"] for r in b["runs_at_remote_head"]]}
                         for b in obs.get("branches", [])],
            "runs_listed_of_any_branch": obs.get("runs_listed"),
            "note": "the `runs` list in that file is every run the repository had then, lane "
                    "branches included; only `branches` is about the integrated branch"},
        "final_push_observation": final_observation(wave, a, content, problems),
        "gap_closed_by": a["gap_closed_by"],
    }
    fo, at_closing = entry["final_push_observation"], entry["hosted_observation_at_closing"]
    same = [b for b in at_closing["branches"] if b["remote_head"] == a["integrated_head"]]
    if fo["state"] == "not_observed" and same:
        # the record was written after the last push of this wave: its own observation
        # is already the run on the pushed head
        entry["final_push_observation"] = {
            "state": "is_the_run_in_the_record", "file": at_closing["file"],
            "verdict_in_that_file": same[0]["verdict"], "run_ids": same[0]["run_ids"],
            "meaning": "the observation the record was rendered from was read at the "
                       "integrated head; there is no later push to observe"}
    return entry


def _seconds(stamp: str | None) -> int | None:
    try:
        return calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")) if stamp else None
    except ValueError:
        return None


def retrospective_entry(wave: str, problems: list[str]) -> dict:
    """A wave with no closing run. Every value is recomputed from git objects of the
    integrated head, from the archive of the previous wave, and from the one stored
    observation of the run on the pushed head. Nothing is read from HEAD or the slot."""
    a = RETROSPECTIVE[wave]
    head, prev = a["integrated_head"], ARCHIVE[a["previous"]]
    for c in (head, prev["integrated_head"]):
        if git_ok("cat-file", "-e", f"{c}^{{commit}}") is None:
            problems.append(f"{wave}: commit {c} is not in this clone; nothing about it is claimed")
            return {"wave": wave, "kind": "retrospective", "state": "unverifiable_in_this_clone",
                    "integrated_head": head}
    content = ci.content_tree_sha256(head)
    # the slot as the tree of the integrated head had it
    slot = []
    for name in [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json", *CLOSURE_NAMES]:
        blob = git_ok("rev-parse", f"{head}:{ci.CI_DIR}/{name}")
        before = git_ok("rev-parse", f"{prev['integrated_head']}:{ci.CI_DIR}/{name}")
        row = {"file": name, "present_at_head": blob is not None,
               "is_the_blob_of_the_previous_integrated_head": blob is not None and blob == before}
        if blob is not None and name in RECEIPT_NAMES:
            r = json.loads(git_ok("cat-file", "blob", blob) or "{}")
            row.update({"receipt_commit": r.get("commit"),
                        "receipt_content_tree_sha256": r.get("content_tree_sha256"),
                        "about_the_contents_of_the_head": r.get("content_tree_sha256") == content})
        slot.append(row)
    about = [r["file"] for r in slot if r.get("about_the_contents_of_the_head")]
    record = HERE / a["record"]
    record_at_head = git_ok("rev-parse", f"{head}:{rel(record)}") is not None
    if record.is_file():
        problems.append(f"{rel(record)} exists; a wave with no closing run gets no closing "
                        "record afterwards")
    d = HERE / wave
    extra = sorted(x.name for x in d.iterdir() if x.name not in RETRO_ALLOWED
                   and x.name != "__pycache__") if d.is_dir() else []
    if extra:
        problems.append(f"{rel(d)}/ holds {', '.join(extra)}; a receipt is not added to a wave "
                        "that committed no closing run")
    named = git_ok("grep", "-l", "-F", a["record"], head, "--", "docs", "results/ci") or ""
    deferring = sorted(x.split(":", 1)[1] for x in named.splitlines() if ":" in x)
    fo = final_observation(wave, a, content, problems)
    if fo["state"] != "not_observed":
        ended = max((_seconds(r["updated_at"]) or 0 for r in fo["runs_timing"]), default=0)
        read = _seconds(fo["observed_at_utc"])
        fo["run_last_updated_utc"] = max((r["updated_at"] for r in fo["runs_timing"]), default=None)
        fo["read_seconds_after_the_run_was_last_updated"] = (read - ended if read and ended
                                                             else None)
        fo["meaning"] = ("the workflow run that the push of the integrated head started, read "
                         "afterwards by commit id; the run is of that time, the reading is not, "
                         "and no closing record was rendered from it")
        failing = sorted({t for r in fo["receipts"] for t in r["failing_tests"]})
        fo["failing_tests"] = failing
    state = "not_closed_no_closing_run"
    if about or record_at_head:
        problems.append(f"{wave}: the integrated head holds a receipt about its own contents or "
                        "a closing record; it is not a wave without a closing run")
    return {
        "wave": wave, "kind": "retrospective", "retrospective": True,
        "branch": a["branch"], "integrated_head": head,
        "integrated_head_committed_utc": time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(git_ok("show", "-s", "--format=%ct", head)))),
        "content_tree_sha256": content,
        "state": state, "state_meaning": STATE_MEANING[state],
        "receipts_present": 0, "receipts_expected": len(RECEIPT_NAMES),
        "receipts_absent": list(RECEIPT_NAMES),
        "record": {"path": rel(record), "present_at_the_integrated_head": record_at_head,
                   "present_now": record.is_file(), "verdict_line": "none"},
        "files_at_the_head_that_defer_to_the_record": deferring,
        "slot_at_the_integrated_head": {
            "previous_wave": a["previous"],
            "previous_integrated_head": prev["integrated_head"],
            "files": slot,
            "receipts_about_the_contents_of_the_head": about},
        "final_push_observation": fo,
        "carried_to": a["carried_to"],
        "carried_to_is_archived": a["carried_to"] in ARCHIVE,
    }


def build() -> dict:
    problems: list[str] = []
    waves = [wave_entry(w, problems) for w in ARCHIVE]
    waves += [retrospective_entry(w, problems) for w in RETROSPECTIVE]
    by = {w["wave"]: w for w in waves}
    for w in waves:
        nxt = w.get("gap_closed_by")
        w["gap_closed_at_next_wave"] = (None if not nxt or w.get("state") == "closed"
                                        else by[nxt].get("state") == "closed")
    return {
        "what": "index of the archived closing receipts under results/ci/; generated by "
                "results/ci/receipt_index.py, every value recomputed from the files and git",
        "depends_on_head": False,
        "slot": {
            "files": [*RECEIPT_NAMES, OBSERVATION_NAME, "fresh_clone_run.json"],
            "meaning": "the top-level files of these names are what the last closing run wrote; "
                       "this index says nothing about them",
            "is_it_about_this_tree": "make ci-receipt-check-all",
            "which_wave_wrote_it": "uv run python results/ci/receipt_index.py status"},
        "states": STATE_MEANING,
        "waves": waves,
        "problems": problems,
    }


# ------------------------------------------------------------------ rendering


def _receipt_rows(receipts: list[dict], key: str) -> list[str]:
    out = [(f"| {key} | job | tier | run on | steps passed | tests collected | passed | "
           "failed or errored | skipped |"), "|---|---|---|---|---|---|---|---|---|"]
    for r in receipts:
        if not r.get("present", True):
            out.append(f"| `{r['receipt']}` | {r['job']} | never written | | | | | | |")
            continue
        t = r["tests"]
        name = r.get("receipt") or r["path"]
        job = r.get("job") or f"run {r['run_id']}"
        out.append(f"| `{name}` | {job} | {r['tier']} | `{r['commit'][:12]}` | "
                   f"{r['steps_passed']} of {r['steps']} | {t['collected']} | {t['passed']} | "
                   f"{t['failed_or_errored']} | {t['skipped']} |")
    return out


def _blob(target: str | None) -> str:
    return f"`{target[:12]}:{target.split(':', 1)[1]}`" if target else "**no**"


def _lag(seconds: int | None) -> str:
    if seconds is None:
        return "an unknown time"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"


def retrospective_section(w: dict, level: str = "##") -> list[str]:
    n, head = w["wave"][1:], w["integrated_head"]
    s, fo, rec = w["slot_at_the_integrated_head"], w["final_push_observation"], w["record"]
    L = [f"{level} Wave {n}: `{w['state']}` (retrospective)", "",
         ("**Retrospective.** No closing run of this wave was ever committed. Nothing below was "
          "written when the wave ended; it was recomputed later from git and from one reading of "
          "the hosted run. It is not a closing record, it supplies no receipt of a closing run, "
          "and it does not change the state."),
         "",
         (f"- Branch `{w['branch']}`, integrated head `{head}`, committed "
         f"{w['integrated_head_committed_utc']} (content hash `{w['content_tree_sha256']}`)."),
         (f"- Receipts about those contents: {w['receipts_present']} of {w['receipts_expected']}. "
         f"None was ever committed."),
         f"- Record: `{rec['path']}` is "
         + ("absent" if not rec["present_at_the_integrated_head"] else "**present**")
         + " at the integrated head and "
         + ("absent" if not rec["present_now"] else "**present**") + " here. It is not written "
         "afterwards.", ""]
    if w["files_at_the_head_that_defer_to_the_record"]:
        L += ["Files of the integrated head that name that record: "
              + ", ".join(f"`{x}`" for x in w["files_at_the_head_that_defer_to_the_record"])
              + ". They point to a file that does not exist.", ""]
    L += [(f"**What the slot held at the integrated head.** Each top-level file, compared with "
           f"the blob of the wave-{s['previous_wave'][1:]} integrated head "
           f"`{s['previous_integrated_head'][:12]}`:"), "",
          "| file | at the head | blob of the previous head | receipt run on | about the head's contents |",
          "|---|---|---|---|---|"]
    for f in s["files"]:
        L.append(f"| `{f['file']}` | {'present' if f['present_at_head'] else 'absent'} | "
                 f"{'yes' if f['is_the_blob_of_the_previous_integrated_head'] else 'no'} | "
                 + (f"`{str(f['receipt_commit'])[:12]}` | "
                    f"{'yes' if f['about_the_contents_of_the_head'] else 'no'} |"
                    if "receipt_commit" in f else " | |"))
    L += ["", (f"**How to read `{w['state']}`.** It is not `not_closed_receipt_absent`: there the "
               "receipts that exist are green and about the commit. Here no receipt about the "
               "commit exists at all. It is not a pass, and the state alone records no failure "
               "either; what the hosted run recorded is below, beside the state."), ""]
    L.append(f"**Run on the pushed head: `{fo['state']}` (read afterwards).**")
    if fo["state"] == "not_observed":
        L += [("No observation of the workflow run that the push started is stored."), ""]
    else:
        L += [(f"Read through the GitHub REST API at {fo['observed_at_utc']}, by commit id "
               f"(`{fo['file']}`), {_lag(fo['read_seconds_after_the_run_was_last_updated'])} "
               f"after the run was last updated ({fo['run_last_updated_utc']}). The run is of "
               "that time. The reading is not: the wave committed no observation of it."), ""]
        for r in fo["runs"]:
            L.append(f"- Run {r['id']} ({r['event']}, branch `{r['head_branch']}`): {r['status']}, "
                     f"{r['conclusion']}. {r['html_url']}")
            for j in r["jobs"]:
                L.append(f"  - Job `{j['name']}` on `{j['runner_os_label']}`: {j['conclusion']}, "
                         f"{j['steps_succeeded']} of {j['steps']} workflow steps succeeded.")
        for x in fo["notes"]:
            L.append(f"- Note of the reading: {x}.")
        L.append("")
        if fo["receipts"]:
            L += _receipt_rows(fo["receipts"], "receipt stored byte for byte") + [""]
            for r in fo["receipts"]:
                L.append(f"- `{r['path']}`: SHA-256 `{r['sha256']}`, artifact `{r['artifact']}`; "
                         + ("about the contents of the integrated head"
                            if r["about_the_wave_contents"] else "about other contents")
                         + "; steps not passed: "
                         + (", ".join(f"`{x}`" for x in r["steps_not_passed"]) or "none") + ".")
            L.append("")
            if fo["failing_tests"]:
                L += ["Failing tests those receipts record:", ""]
                L += [f"- `{t}`" for t in fo["failing_tests"]] + [""]
            L += [("These files are what the hosted jobs uploaded. They are stored under "
                   f"`{FINAL_DIR}/`, never as a receipt of the wave, and no state is derived from "
                   "them."), ""]
        else:
            L += ["No uploaded receipt of that commit was stored.", ""]
    L += [(f"**Where the gap went.** The finding was carried to wave {w['carried_to'][1:]}. "
           + ("That wave is archived above." if w["carried_to_is_archived"] else
              "That wave is not archived here; while its receipts are the top-level slot, only "
              "`make ci-receipt-check-all` and `make release-closure-check`, run at that head, "
              "say whether it is closed.")), ""]
    return L


def wave_section(w: dict, level: str = "##") -> list[str]:
    n = w["wave"][1:]
    if w.get("state") == "unverifiable_in_this_clone":
        return [f"{level} Wave {n}", "", ("The commits this wave's files are about are not in this "
                "clone. Nothing is claimed about it here."), ""]
    if w.get("kind") == "retrospective":
        return retrospective_section(w, level)
    L = [f"{level} Wave {n}: `{w['state']}`", ""]
    head, ref = w["integrated_head"], w["receipts_about_commit"]
    verdict = w["record"]["verdict_line"]
    L.append(f"- Branch `{w['branch']}`, integrated head `{head}`.")
    if head == ref:
        L.append("- The receipts are about the contents of that commit "
                 f"(content hash `{w['content_tree_sha256']}`).")
    else:
        same = w["integrated_head_has_the_same_contents_outside_results_ci"]
        L.append(f"- The receipts were run on `{ref}` (content hash `{w['content_tree_sha256']}`). "
                 "The integrated head "
                 + ("differs from that commit under `results/ci/` only, so they are about its "
                    "contents too." if same else "has other contents; they are not about it."))
    L.append(f"- Receipts: {w['receipts_present']} of {w['receipts_expected']}. Steps recorded as "
             f"not passed: {w['steps_recorded_not_passed']}. Tests recorded as failed or errored: "
             f"{w['tests_recorded_failed_or_errored']}.")
    L.append(f"- Record: `{w['record']['path']}`, verdict line \"{verdict}\".")
    L.append("")
    if w["state"] == "not_closed_receipt_absent":
        absent = ", ".join(f"`{x}`" for x in w["receipts_absent"])
        L += [(f"**How to read the \"{verdict}\".** It means a receipt is absent ({absent}), not "
              "that a run failed. Each receipt that exists is green and about the contents of "
              "the integrated head. It is not a pass either: the absent run validated nothing, "
              "and the record's question (every receipt green and about that content) has the "
              "answer no."), "",
              ("**This does not change.** A run made today would not be a run of that time, and "
              "this directory is archived. The record's sentences that begin \"when present\" "
              "or end \"if and only if the verdict above is yes\" were written while the run "
              "was pending. No receipt of it was committed, so those conditions are settled as "
              "not met."), ""]
        if w["gap_closed_by"]:
            L += [f"**Where the gap went.** The finding this record answers was carried to wave "
                  f"{w['gap_closed_by'][1:]}, whose state is "
                  + ("`closed`: every expected receipt on the next integrated head. That closes "
                     "the finding for the later tree. It adds no receipt for this one."
                     if w["gap_closed_at_next_wave"] else "not `closed`; the finding is open."), ""]
    elif w["state"] == "closed":
        L += [(f"**How to read the \"{verdict}\".** It is about the contents of `{ref[:12]}` and "
              "of any commit with the same files outside `results/ci/`. It is not about the "
              "tree this file is read in, unless `make ci-receipt-check-all` says so there. A "
              "later commit that changes any other file is not covered."), ""]
    else:
        L += [(f"**How to read the \"{verdict}\".** A receipt that exists is not green or is "
              "about other contents; the record lists which."), ""]
    L += _receipt_rows(w["receipts"], "receipt") + [""]
    hc = w["hosted_observation_at_closing"]
    for b in hc["branches"]:
        L.append(f"Hosted run read when the record was written ({hc['observed_at_utc']}): branch "
                 f"`{b['branch']}` at `{str(b['remote_head'])[:12]}`, `{b['verdict']}`, run "
                 + ", ".join(str(i) for i in b["run_ids"]) + ".")
    L += [(f"`{hc['file']}` also lists {hc['runs_listed_of_any_branch']} runs of every branch the "
          "repository had then, lane branches included. Those are not runs of the integrated "
          "head; only the `branches` block is."), ""]
    fo = w["final_push_observation"]
    L.append(f"**Run on the pushed head: `{fo['state']}`.**")
    if fo["state"] == "is_the_run_in_the_record":
        L += [f"The record was written after the last push of this wave, so the run it reports "
              f"(`{fo['verdict_in_that_file']}`, run "
              + ", ".join(str(i) for i in fo["run_ids"]) + ") is the run on the pushed head. "
              "There is no later one.", ""]
    elif fo["state"] == "not_observed":
        L += [("No observation of the workflow run that the last push started is stored. The "
              "closing commit could not hold one, and none was fetched afterwards."), ""]
    else:
        L += [(f"Read through the GitHub REST API at {fo['observed_at_utc']}, by commit id "
              f"(`{fo['file']}`). This is a second run on the same contents. The record was not "
              "rendered from it."), ""]
        for r in fo["runs"]:
            L.append(f"- Run {r['id']} ({r['event']}, branch `{r['head_branch']}`): {r['status']}, "
                     f"{r['conclusion']}. {r['html_url']}")
            for j in r["jobs"]:
                L.append(f"  - Job `{j['name']}` on `{j['runner_os_label']}`: {j['conclusion']}, "
                         f"{j['steps_succeeded']} of {j['steps']} workflow steps succeeded.")
        L.append("")
        if fo["receipts"]:
            L += _receipt_rows(fo["receipts"], "receipt stored byte for byte") + [""]
            about = all(r["about_the_wave_contents"] for r in fo["receipts"])
            L += ["Their content hash " + ("equals" if about else "does not equal")
                  + " the one in the receipts above.", ""]
    L += ["Archived files, each compared with the blob of the commit it was last in the slot at:",
          "", "| file | SHA-256 | byte-identical to |", "|---|---|---|"]
    for f in [*w["files"], w["record"]]:
        L.append(f"| `{f['path']}` | `{f['sha256']}` | {_blob(f['byte_identical_to'])} |")
    L.append("")
    return L


def render_readme(idx: dict) -> str:
    full = [w for w in idx["waves"] if w.get("kind") == "archived" and "record" in w]
    L = ["# results/ci: which file is about which tree (generated)", "",
         ("Generated by `results/ci/receipt_index.py` from the files here and from git; `--check` "
         "re-renders it. No figure below is typed. The same data is in `INDEX.json`."), "",
         "## Two kinds of file", "",
         "| | files | about | answers \"does the tree I am reading validate?\" |",
         "|---|---|---|---|",
         "| slot | " + ", ".join(f"`{f}`" for f in idx["slot"]["files"])
         + " | whatever tree the last closing run was made on | only through "
           "`make ci-receipt-check-all`, run where you read |",
         "| archive | " + ", ".join(f"`{w['wave']}/`" for w in full) + ", "
         + ", ".join(f"`{Path(w['record']['path']).name}`" for w in full)
         + " | the contents of one named commit each | never |",
         *[f"| retrospective | `{w['wave']}/` | a wave that committed no closing run: what history and "
           "the hosted run of its pushed head show, read afterwards | never |"
           for w in idx["waves"] if w.get("kind") == "retrospective"], "",
         ("A record's verdict line is a fact about its commit. It keeps the same value at every "
         "later head, whatever that head contains. `uv run python results/ci/receipt_index.py "
         "status` prints which wave the slot holds and what the gate says at HEAD; that output "
         "is not committed, because it changes with every commit."), "",
         "## States", "",
         "| wave | integrated head | receipts | state | record says | run on the pushed head |",
         "|---|---|---|---|---|---|"]
    for w in idx["waves"]:
        if "record" not in w:
            L.append(f"| {w['wave']} | `{w['integrated_head'][:12]}` | | `{w['state']}` | | |")
            continue
        if w.get("kind") == "retrospective":
            L.append(f"| {w['wave']} | `{w['integrated_head'][:12]}` | {w['receipts_present']} of "
                     f"{w['receipts_expected']} | `{w['state']}` | no record | "
                     f"`{w['final_push_observation']['state']}`, read afterwards |")
            continue
        L.append(f"| {w['wave']} | `{w['integrated_head'][:12]}` | {w['receipts_present']} of "
                 f"{w['receipts_expected']} | `{w['state']}` | {w['record']['verdict_line']} | "
                 f"`{w['final_push_observation']['state']}` |")
    L.append("")
    for s, m in idx["states"].items():
        L.append(f"- `{s}`: {m}.")
    L.append("")
    for w in idx["waves"]:
        L += wave_section(w)
    L += ["## Rules for a later wave", "",
          ("- Before a closing run overwrites the slot, copy the slot's files, unchanged, to "
          "`results/ci/<wave>/`, add the wave to `ARCHIVE` here and pin its entry in `WAVES` of "
          "`closing_record.py` to the commit its receipts were run on."),
          ("- The copy is made by `results/ci/slot_transition.py archive --wave <wave>` from the "
           "objects of the slot commit, before a closing record of a later wave exists, and "
           "`results/ci/slot_transition/README.md` says for each wave which commit added its "
           "archive and what that commit's tree held (D190). A receipt the archived wave left "
           "in the slot, or a stored receipt put back there, is not a receipt of the open wave: "
           "its record marks it `MOVED` and `make slot-transition-gate` refuses the tree."),
          ("- A wave whose integrated head is the last commit of an earlier wave's closing "
           "order has no slot, ledger or record of its own "
           "(`closing_record.CLOSED_BY_EARLIER_ORDER`: "
           + ", ".join(f"wave {k[1:]} by the order of wave {v[1:]}"
                       for k, v in sorted(cr.CLOSED_BY_EARLIER_ORDER.items())) + ")."),
          ("- An archived file is never edited, moved or regenerated. `closing_record.py` refuses "
          "to write an archived record; `--check` re-renders it against its own commit."),
          ("- A missing receipt is not added afterwards. The state stays "
          "`not_closed_receipt_absent`."),
          ("- A wave that committed no closing run gets no receipt and no closing record afterwards. "
          "It is listed in `RETROSPECTIVE` here, its state stays `not_closed_no_closing_run`, and "
          "its directory holds only this rendering and the observation of the run on its pushed "
          "head, with the time that was read."),
          ("- The run a push starts is observed after the push, with `observe-final`, into "
          "`<wave>/final_push_observation.json`. It is reported beside the record and never "
          "merged into it."), "",
          "## Checks", "",
          ("- `uv run python results/ci/receipt_index.py --check` (`make ci-archive-check`): this "
          "file, `INDEX.json` and the per-wave READMEs are the rendering, every archived file is "
          "the blob of its commit, and each record equals the rendering of its receipts."),
          "- `uv run python results/ci/closing_record.py --wave <wave> --check`: one record.",
          ("- `tests/test_receipt_archive.py`: the same, and that a record's verdict does not move "
          "when the slot or HEAD does."), ""]
    if idx["problems"]:
        L += ["## Problems", ""] + [f"- {p}" for p in idx["problems"]] + [""]
    return "\n".join(L)


def render_wave_readme(w: dict) -> str:
    if w.get("kind") == "retrospective":
        L = [f"# results/ci/{w['wave']}/: retrospective, not a closing record (generated)", "",
             ("Generated by `results/ci/receipt_index.py`; `--check` re-renders it. No figure "
              "below is typed. `results/ci/README.md` says how the directory is organised."), ""]
        return "\n".join(L + wave_section(w))
    L = [f"# results/ci/{w['wave']}/: archived, not about the tree you are reading (generated)", "",
         ("Generated by `results/ci/receipt_index.py`; `--check` re-renders it. No figure below is "
         "typed. The files here are history and are never rewritten. `results/ci/README.md` "
         "says how the directory is organised."), ""]
    return "\n".join(L + wave_section(w))


def outputs(idx: dict) -> dict[Path, str]:
    out = {INDEX: json.dumps(idx, indent=1) + "\n", README: render_readme(idx)}
    for w in idx["waves"]:
        out[HERE / w["wave"] / "README.md"] = render_wave_readme(w)
    return out


# ------------------------------------------------------------------ commands


def cmd_status() -> int:
    idx = build()
    print("slot (top-level files of results/ci/):")
    for name in idx["slot"]["files"]:
        f = HERE / name
        if not f.is_file():
            print(f"  {name}: absent")
            continue
        same = [w["wave"] for w in idx["waves"] for x in w.get("files", [])
                if Path(x["path"]).name == name and x["sha256"] == sha256(f.read_bytes())]
        print(f"  {name}: " + (f"the bytes archived as {', '.join(same)}" if same
                               else "not an archived file (a later closing run)"))
    _, lines = cr.check_output(HERE, "HEAD")
    print(f"against HEAD {git_ok('rev-parse', '--short=12', 'HEAD')} "
          "(without the clean-tree clause of the gate):")
    print("  " + lines.replace("\n", "\n  "))
    print("archive:")
    for w in idx["waves"]:
        print(f"  {w['wave']}: {w['state']}"
              + (f"; run on the pushed head: {w['final_push_observation']['state']}"
                 if "final_push_observation" in w else ""))
    for p in idx["problems"]:
        print(f"  PROBLEM {p}")
    return 1 if idx["problems"] else 0


def cmd_observe_final(wave: str) -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("observe-final: no GITHUB_TOKEN/GH_TOKEN; nothing was queried and nothing is written")
        return 1
    retro = wave in RETROSPECTIVE
    head = (RETROSPECTIVE if retro else ARCHIVE)[wave]["integrated_head"]
    out = HERE / wave / FINAL_OBS
    if out.is_file():
        print(f"observe-final: {rel(out)} exists; an observation is made once and not replaced")
        return 1
    listed = ci.api(f"/repos/{ci.REPO}/actions/runs?head_sha={head}&per_page=100", token)
    runs = [{**{k: r.get(k) for k in ci.RUN_KEYS}, **ci.run_detail(r["id"], token)}
            for r in listed["workflow_runs"] if r.get("head_sha") == head]
    stored: list[dict] = []
    notes: list[str] = []
    for run in runs:
        if run["status"] != "completed":
            notes.append(f"run {run['id']} is {run['status']}; its artifacts were not read")
            continue
        for art in run["artifacts"]:
            if not art["name"].startswith("validation-receipt-") or art["expired"]:
                continue
            with zipfile.ZipFile(io.BytesIO(ci.download_artifact(art["id"], token))) as z:
                name = next((n for n in z.namelist() if n.endswith("validation_receipt.json")), None)
                if name is None:
                    continue
                data = z.read(name)
            dest = ci.receipt_destination(json.loads(data), head)
            if dest is None:
                notes.append(f"{art['name']}: names another commit or an unknown tier; not stored")
                continue
            path = HERE / wave / FINAL_DIR / Path(dest).name
            if any(s["path"] == rel(path) for s in stored):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            stored.append({"path": rel(path), "run_id": run["id"], "artifact": art["name"],
                           "artifact_zip_digest": art["digest"], "sha256": sha256(data)})
    obs = {"what": "GitHub Actions runs of one commit as returned by the REST API, listed by "
                   "commit id; runs of other commits are not listed",
           "repository": ci.REPO, "workflow_file": ci.WORKFLOW_FILE,
           "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "wave": wave, "commit": head, "runs": runs, "receipts": stored, "notes": notes}
    if retro:
        obs["retrospective"] = ("read after the wave ended, for a wave that made no closing run; "
                                "the runs are of their own time (created_at, updated_at), the "
                                "reading is of observed_at_utc; it is not a closing observation "
                                "and no closing record is rendered from it")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(obs, indent=1) + "\n")
    print(f"observe-final: {len(runs)} run(s) of {head[:12]}; {len(stored)} receipt(s) stored; "
          f"wrote {rel(out)}")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["status"]:
        return cmd_status()
    if args[:1] == ["observe-final"]:
        wave = args[args.index("--wave") + 1] if "--wave" in args else None
        if wave not in ARCHIVE and wave not in RETROSPECTIVE:
            print(f"observe-final: --wave must be one of {', '.join([*ARCHIVE, *RETROSPECTIVE])}")
            return 2
        return cmd_observe_final(wave)
    idx = build()
    out = outputs(idx)
    if "--check" in args:
        stale = [rel(p) for p, text in out.items() if not p.is_file() or p.read_text() != text]
        for p in stale:
            print(f"receipt index: STALE ({p} is not what the archive renders)")
        for p in idx["problems"]:
            print(f"receipt index: PROBLEM ({p})")
        if stale or idx["problems"]:
            return 1
        print(f"receipt index: ok ({len(out)} files equal the rendering; "
              + "; ".join(f"{w['wave']} {w['state']}" for w in idx["waves"]) + ")")
        return 0
    for p, text in out.items():
        p.write_text(text)
        print(f"wrote {rel(p)}")
    for p in idx["problems"]:
        print(f"receipt index: PROBLEM ({p})")
    return 1 if idx["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
