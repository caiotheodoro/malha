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
}

STATE_MEANING = {
    "closed": "every expected receipt is present, green and about the contents of the commit",
    "not_closed_receipt_absent": "every receipt present is green and about the contents of the "
                                 "commit, and at least one expected receipt was never written; "
                                 "no failed step is recorded and no complete validation is either",
    "not_closed_receipt_not_green": "a receipt present is not green or is about other contents",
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
    return {"state": state, "file": rel(f), "file_sha256": sha256(f.read_bytes()),
            "observed_at_utc": obs.get("observed_at_utc"), "commit": obs.get("commit"),
            "runs": runs, "receipts": receipts,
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


def build() -> dict:
    problems: list[str] = []
    waves = [wave_entry(w, problems) for w in ARCHIVE]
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


def wave_section(w: dict, level: str = "##") -> list[str]:
    n = w["wave"][1:]
    if w.get("state") == "unverifiable_in_this_clone":
        return [f"{level} Wave {n}", "", ("The commits this wave's files are about are not in this "
                "clone. Nothing is claimed about it here."), ""]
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
    full = [w for w in idx["waves"] if "record" in w]
    L = ["# results/ci: which file is about which tree (generated)", "",
         ("Generated by `results/ci/receipt_index.py` from the files here and from git; `--check` "
         "re-renders it. No figure below is typed. The same data is in `INDEX.json`."), "",
         "## Two kinds of file", "",
         "| | files | about | answers \"does the tree I am reading validate?\" |",
         "|---|---|---|---|",
         "| slot | " + ", ".join(f"`{f}`" for f in idx["slot"]["files"])
         + " | whatever tree the last closing run was made on | only through "
           "`make ci-receipt-check-all`, run where you read |",
         "| archive | " + ", ".join(f"`{w['wave']}/`" for w in idx["waves"]) + ", "
         + ", ".join(f"`{Path(w['record']['path']).name}`" for w in full)
         + " | the contents of one named commit each | never |", "",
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
          ("- An archived file is never edited, moved or regenerated. `closing_record.py` refuses "
          "to write an archived record; `--check` re-renders it against its own commit."),
          ("- A missing receipt is not added afterwards. The state stays "
          "`not_closed_receipt_absent`."),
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
    head = ARCHIVE[wave]["integrated_head"]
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
        if wave not in ARCHIVE:
            print(f"observe-final: --wave must be one of {', '.join(ARCHIVE)}")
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
