"""Walk the D107 closing order at an integrated head, one step at a time, resumably.

    uv run python results/ci/closure_runbook.py plan --wave w8          # where HEAD stands; runs and writes nothing
    uv run python results/ci/closure_runbook.py next --wave w8 --apply  # run the one next step and commit its paths
    uv run python results/ci/closure_runbook.py run  --wave w8 --apply  # run steps until closed, refused or blocked
    uv run python results/ci/closure_runbook.py verify --wave w8        # the gates of a closed head, read-only

The wave-6 and wave-7 integrated heads were pushed with steps 1 to 3 of
docs/RELEASE_ORDERING.md walked and steps 4 and 5 not: no receipt, no closing record,
`make release-closure-check` red (the wave-6 and wave-7 verifier reports). The steps are
five commands whose order matters and one of which runs for a long time. This script
is the order as a program. It adds no check and relaxes none: every "done" below is
what scripts/release_ordering.py, scripts/ci_validate.py or scripts/fresh_clone_receipt.py
already say about the tree; the verdict for a head is still `make release-order` and the
gate is still `make release-closure-check`.

Resumable. There is no state file. Each call reads git and the files, derives which
steps hold, and names the first that does not. A call that was interrupted, or that
stopped because a hosted run was still in progress, is continued by calling again.
`closure-runbook.log.jsonl` in the git directory lists what was run; it is in no tree
and nothing reads it.

Without `--apply` nothing is run, written or committed: the plan is printed with the
command each step would run and the paths its commit may contain. That is the default.

What it refuses (exit 2), each held by a test in tests/test_closure_runbook.py:

  - a wave that closing_record.py does not hold as open, or a branch that is not the
    wave's integrated branch;
  - a working tree with a change outside the paths of the step it is about to run;
  - a top-level receipt at HEAD that is in no archive directory and is not about HEAD:
    the closing run would overwrite the only copy (results/ci/README.md, rules for a
    later wave);
  - a receipt in the slot that is a stored receipt moved there, or that was run on a commit
    that did not hold the last archive (D190): the receipt steps do not hold on it and are
    run again (tests/test_slot_transition.py);
  - a command that exits non-zero, or that leaves a change outside its step's paths:
    nothing is committed and nothing is reverted;
  - a closing record whose verdict line is not yes: it is left in the working tree to
    be read, and is not committed by this script;
  - a step that ran and still does not hold.

What blocks it (exit 3; call again later): no GITHUB_TOKEN for `make ci-fetch`, a hosted
run that is not green yet or whose receipts are not uploaded yet, and a push that was
not allowed with `--push`. A push is never made without `--push`.

Exit 0 means every step holds; exit 1 means a dry run found an open step.

This file sits under results/ci/ for the reason closing_record.py does: a receipt is
about the tracked tree without results/ci/ (D080), so adding it here changes no content
hash and no source digest. The wave-7 head can be closed with it by commits under
results/ci/ only. Its tests are source, and belong to the next head.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fresh_clone_receipt as fc
import release_ordering as ro

ci = ro.ci
_spec = importlib.util.spec_from_file_location("closing_record", HERE / "closing_record.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)

CI = ci.CI_DIR + "/"
SLOT_OTHER = (ci.OBSERVATION, fc.RECORD)
LOG = "closure-runbook.log.jsonl"  # inside the git directory
YES = "Every receipt green and about that content: **yes**."
TOKENS = ("GITHUB_TOKEN", "GH_TOKEN")
OK, OPEN, REFUSED, BLOCKED = 0, 1, 2, 3
PY = [sys.executable]
# D156 put the offline proof between steps 3 and 4 of docs/RELEASE_ORDERING.md; the numbers
# of the steps that were there are kept, in the documents and in the closing records.
STEP_NAME = {"offline_proof": f"D107 step 3b ({ro.LAYER_DECISION})"}
assert ro.LAYER_NAMES[-1] == "ci"


class Refused(Exception):
    """A negative control: the runbook will not do this, and calling again will not help."""


class Blocked(Exception):
    """Something outside this machine is not there yet; call again later."""


def branch_of(wave: str) -> str:
    # closing_record.CLOSING_BRANCH names a wave whose order is walked on another branch (D186)
    return cr.branch_of(wave)


def wave_of_branch(here: str) -> str | None:
    """The open wave a branch closes: the one that names it, else the one in its own name."""
    for w, b in cr.CLOSING_BRANCH.items():
        if b == here and w not in cr.ARCHIVED:
            return w
    m = re.fullmatch(r"hillclimb/(w\d+)-integrated-malha", here)
    return m.group(1) if m else None


def record_path(wave: str) -> str:
    return f"{CI}{wave.upper()}_CLOSING.md"


def wave_number(wave: str) -> int:
    m = re.fullmatch(r"w(\d+)", wave)
    return int(m.group(1)) if m else -1


def open_waves() -> list[str]:
    return sorted((w for w in cr.WAVES if w not in cr.ARCHIVED), key=wave_number)


def wave_problems(repo: Path, wave: str, branch: str | None) -> list[str]:
    bad = []
    if wave not in cr.WAVES:
        bad.append(f"closing_record.py holds no wave {wave!r} (open: {', '.join(open_waves())})")
    elif wave in cr.ARCHIVED:
        bad.append(f"wave {wave} is archived: its record is history and is never rewritten")
    for w in open_waves():
        # by number: as text "w7" is not before "w10", and the guard let wave 10 through (D165)
        if w != wave and wave_number(w) < wave_number(wave) and (repo / record_path(w)).is_file():
            bad.append(f"{record_path(w)} exists and wave {w} is not archived: archive it "
                       f"(copy the slot to {CI}{w}/, pin it in closing_record.py and "
                       f"receipt_index.py) before wave {wave} overwrites the slot")
    here = ro.git("rev-parse", "--abbrev-ref", "HEAD", repo=repo)
    want = branch or branch_of(wave)
    if here != want:
        bad.append(f"HEAD is on `{here}`, not on `{want}`: pass --branch to close another "
                   "branch as this wave")
    return bad


def dirty(repo: Path) -> list[str]:
    """Uncommitted paths. Not through ro.git(): it strips the output, and the status of the
    first line can begin with a space (" M path"), which shifts that path by one character."""
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo,
                         capture_output=True, text=True, check=True).stdout
    return [ln[3:].strip('"') for ln in out.splitlines()]


WRITTEN = "written and not committed"


def closure_problems(repo: Path, s: dict, checks: dict | None, ci_dirty: list[str]) -> list[str]:
    """ro.check, except that a record in the working tree that is about HEAD and only
    lacks its commit is reported as that, so a resumed call commits it and does not
    repeat the dry run."""
    if not ci_dirty:
        return [x.splitlines()[0] for x in ro.check(repo, checks)]
    if s.get("source_paths_changed_since") or not all(r["holds"] for r in s["layers"]):
        return ["the head is not closed"]
    rec = ro.read_json(repo, ro.CLOSURE)
    if rec is None:
        return [f"{ro.CLOSURE} is absent"]
    want = ro.determined(repo, {**s, "verdict": "closed"})
    bad = ro.record_shape_problems(rec) + [f"{ro.CLOSURE}: `{k}` is not what HEAD gives"
                                           for k in sorted(want) if rec.get(k) != want[k]]
    note = repo / ro.CLOSURE_NOTE
    if not bad and (not note.is_file() or note.read_text() != ro.render_record(rec)):
        bad.append(f"{ro.CLOSURE_NOTE} is not what the record renders to")
    return bad or [WRITTEN]


def committed(repo: Path, rel: str) -> bytes | None:
    p = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=repo, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def slot_problems(repo: Path) -> list[str]:
    """A committed slot file may be overwritten when a byte copy of it is in an archive
    directory, or when it already belongs to the run that is being continued."""
    archived = {hashlib.sha256((repo / p).read_bytes()).hexdigest()
                for p in ro.git("ls-files", "--", CI, repo=repo).splitlines()
                if p.count("/") >= 3}
    head_content = ro.content_digest("HEAD", repo)
    kept = lambda b: hashlib.sha256(b).hexdigest() in archived
    blobs = {rel: committed(repo, rel) for rel in (*ci.RECEIPTS, *SLOT_OTHER)}
    current = {rel: b is not None and not kept(b)
               and json.loads(b).get("content_tree_sha256") == head_content
               for rel, b in blobs.items() if rel in ci.RECEIPTS}
    bad = []
    for rel, b in blobs.items():
        if b is None or kept(b) or current.get(rel) or (rel in SLOT_OTHER and any(current.values())):
            continue
        bad.append(f"{rel} at HEAD is in no archive directory and is not about HEAD: a closing "
                   f"run would overwrite the only copy (archive it first, {CI}README.md)")
    return bad


def receipt_ok(repo: Path, rel: str, head_content: str) -> list[str]:
    r = ro.read_json(repo, rel)
    if r is None:
        return [f"{rel} is absent"]
    # D190: a receipt that is green and about HEAD by its hash is still not this wave's when
    # it is a stored receipt put or left in the slot, or was run before the last archive
    return ci.receipt_problems(r, head_content) + cr.moved_receipt_problems((repo / rel).read_bytes(), repo)


def local_problems(repo: Path, head_content: str) -> list[str]:
    bad = receipt_ok(repo, ci.RECEIPT, head_content)
    rec = ro.read_json(repo, fc.RECORD)
    if rec is None:
        bad.append(f"{fc.RECORD} is absent: the local receipt is not shown to come from a fresh clone")
    elif (repo / ci.RECEIPT).is_file():
        bad += fc.record_problems(rec, (repo / ci.RECEIPT).read_bytes())
    return bad


def default_remote_head(repo: Path, branch: str) -> str | None:
    out = ro.git("ls-remote", "origin", f"refs/heads/{branch}", repo=repo, check=False)
    return out.split()[0] if out else None


def pushed_problems(repo: Path, branch: str, remote_head) -> list[str]:
    sha = remote_head(repo, branch)
    if sha is None:
        return [f"`{branch}` is not on origin (or origin could not be read)"]
    if not ro.has_commit(sha, repo):
        return [f"origin has `{branch}` at {sha[:12]}, which this clone does not have"]
    if ro.content_digest(sha, repo) != ro.content_digest("HEAD", repo):
        return [f"origin has `{branch}` at {sha[:12]}, whose contents outside {CI} are not HEAD's"]
    return []


def record_problems(repo: Path, wave: str) -> list[str]:
    p = repo / record_path(wave)
    if not p.is_file():
        return [f"{record_path(wave)} is absent"]
    text = p.read_text()
    if repo.resolve() == ROOT.resolve() and text != cr.render(wave):
        return [f"{record_path(wave)} is not what the receipts render"]
    return [] if YES in text else [f"{record_path(wave)}: the verdict line is not yes"]


def plan(repo: Path = ROOT, wave: str = "w8", branch: str | None = None, checks: dict | None = None,
         remote_head=default_remote_head) -> dict:
    """Every step, whether it holds, and the first that does not. Reads only."""
    branch = branch or branch_of(wave)
    s = ro.status(repo, checks)
    holds = {r["layer"]: r["holds"] for r in s["layers"]}
    why = {r["layer"]: r["problems"] for r in s["layers"]}
    stale = bool(s.get("source_paths_changed_since")) or s["verdict"] in ("broken", "stale")
    head_content = s["content_tree_sha256"]
    changed = dirty(repo)
    steps = []

    def add(sid, layer, what, cmds, paths, problems, *, commit=True, needs=()):
        steps.append({"id": sid, "layer": layer, "what": what, "commands": cmds, "paths": paths,
                      "commits": commit, "problems": problems, "done": not problems,
                      "commit_only": problems == [WRITTEN],
                      "needs": list(needs)})

    layer_cmd = {n: step for n, _, _, step, _ in ro.LAYERS}
    layer_paths = {n: [*prefixes, *exact] for n, prefixes, exact, _, _ in ro.LAYERS}
    before = []  # a layer holds for the runbook only when the ones before it do
    for n in ro.LAYER_NAMES[:-1]:  # every layer before the receipts, the offline proof included (D156)
        bad = list(why.get(n, [f"not checked: the {ro.LAYER_NAMES[0]} layer names no usable commit"]))
        if n == "index" and stale:
            bad = bad + [(f"source paths changed since the indexes' commit: "
                         f"{', '.join((s.get('source_paths_changed_since') or [])[:5]) or s['verdict']}")]
        if not bad and before:
            bad = [f"redo after `{before[0]}`"]
        if not bad and any(ro.layer_of(p) == n for p in changed):
            bad = [WRITTEN]
        if bad:
            before.append(n)
        add(n, n, STEP_NAME.get(n) or f"D107 step {ro.LAYER_NAMES.index(n) + 1}",
            [["make", *layer_cmd[n].split()[1:]]],
            layer_paths[n], bad)

    ci_dirty = [p for p in changed if p.startswith(CI)]
    add("slot", "ci", "the slot may be overwritten", [], [CI], slot_problems(repo), commit=False)
    add("pushed", "ci", "origin holds these contents, so the hosted jobs run on them",
        [["git", "push", "origin", f"HEAD:refs/heads/{branch}"]], [CI],
        pushed_problems(repo, branch, remote_head), commit=False, needs=["--push"])
    add("local_receipt", "ci", "D107 step 4: fresh-clone full-tier receipt",
        [["make", "fresh-receipt", "CI_TIER=full"]], [CI], local_problems(repo, head_content),
        commit=False)
    hosted = [f"{rel}: {p}" for rel in ci.ACTIONS_RECEIPTS.values()
              for p in receipt_ok(repo, rel, head_content)]
    add("hosted_receipts", "ci", "D107 step 4: receipts of both hosted jobs",
        [["make", "ci-fetch", f"CI_BRANCH={branch}"]], [CI], hosted, commit=False,
        needs=["GITHUB_TOKEN"])
    add("closing_record", "ci", f"the closing record of wave {wave}",
        [[*PY, "results/ci/closing_record.py", "--wave", wave]], [CI],
        record_problems(repo, wave), commit=False)
    own = (ro.CLOSURE, ro.CLOSURE_NOTE)  # written by step 5, after the receipts are committed
    receipts_dirty = [p for p in ci_dirty if p not in own]
    receipts_committed = [] if holds.get("ci") and not receipts_dirty else (
        [WRITTEN] if holds.get("ci")
        else [f"{ro.LAYER_NAMES[-1]} layer: {p}" for p in why.get("ci", ["not checked"])])
    add("commit_receipts", "ci", f"commit {CI} alone", [], [CI], receipts_committed)
    closure = (["the head is not closed"] if stale or receipts_committed
               else closure_problems(repo, s, checks, ci_dirty))
    add("release_close", "ci", "D107 step 5: dry-run the publish, write the closure record",
        [["make", "release-close"]], [CI], closure)

    first = next((st for st in steps if not st["done"]), None)
    if first is not None:  # a step after an open one is not done, whatever its files say
        seen = False
        for st in steps:
            seen = seen or st is first
            if seen and st is not first and st["done"]:
                st["done"], st["problems"] = False, [f"after `{first['id']}`"]
    return {"schema": "malha-closure-runbook/1", "decision": ro.DECISION, "wave": wave,
            "branch": branch, "head": s["head"], "source_commit": s["source_commit"],
            "content_tree_sha256": head_content, "verdict": s["verdict"],
            "uncommitted_paths": changed, "steps": steps,
            "next": first["id"] if first else None,
            "outside": [p for p in changed if first is None
                        or not any(p == a or p.startswith(a) for a in first["paths"])]}


def render(p: dict) -> str:
    lines = [(f"closure runbook ({p['decision']}): wave {p['wave']}, branch `{p['branch']}`, HEAD "
             f"{p['head'][:12]}, source commit {str(p['source_commit'])[:12]}; "
             f"`make release-order` says {p['verdict']}")]
    for st in p["steps"]:
        mark = "done" if st["done"] else ("NEXT" if st["id"] == p["next"] else "open")
        lines.append(f"  [{mark}] {st['id']}: {st['what']}")
        if st["id"] == p["next"]:
            lines += [f"         - {x}" for x in st["problems"][:6]]
            if not st["commit_only"]:
                lines += [f"         would run: {' '.join(c)}" for c in st["commands"]]
            if st["commits"]:
                lines.append(f"         would commit only: {', '.join(st['paths'])}")
            if st["needs"]:
                lines.append(f"         needs: {', '.join(st['needs'])}")
    if p["outside"]:
        lines.append("  uncommitted outside the next step's paths: " + ", ".join(p["outside"][:8]))
    lines.append("  every step holds; run `verify`, then push" if p["next"] is None
                 else f"  next: {p['next']}")
    return "\n".join(lines)


def default_runner(cmd: list[str], repo: Path) -> int:
    return subprocess.run(cmd, cwd=repo, check=False).returncode


def log_path(repo: Path) -> Path:
    return (repo / ro.git("rev-parse", "--git-dir", repo=repo)) / LOG


def log(repo: Path, **row) -> None:
    f = log_path(repo)
    with f.open("a") as fh:
        fh.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **row},
                            sort_keys=True) + "\n")


def run_step(repo: Path, p: dict, *, runner=default_runner, push: bool = False,
             env=os.environ) -> str:
    """Run the next step of the plan and commit its paths. Raises Refused or Blocked."""
    st = next(x for x in p["steps"] if x["id"] == p["next"])
    if p["outside"]:
        raise Refused(f"uncommitted paths outside {', '.join(st['paths'])}: "
                      f"{', '.join(p['outside'][:8])}; commit or stash them, the runbook reverts nothing")
    if st["id"] == "slot":
        raise Refused("\n".join(st["problems"]))
    if st["id"] == "pushed" and not push:
        raise Blocked(f"{st['problems'][0]}; push it, or pass --push to let the runbook run "
                      f"`{' '.join(st['commands'][0])}`")
    if st["id"] == "commit_receipts" and any(x.startswith("ci layer:") for x in st["problems"]):
        raise Refused("the receipts in the working tree do not hold, so they are not committed "
                      "as a closing set:\n" + "\n".join(st["problems"][:6]))
    if "GITHUB_TOKEN" in st["needs"] and not any(env.get(t) for t in TOKENS):
        raise Blocked(f"`{' '.join(st['commands'][0])}` reads the hosted runs and needs "
                      "GITHUB_TOKEN in the environment; nothing was run")
    for cmd in ([] if st["commit_only"] else st["commands"]):
        rc = runner(cmd, repo)
        log(repo, wave=p["wave"], head=p["head"], step=st["id"], command=cmd, exit_code=rc)
        if rc != 0 and st["id"] == "hosted_receipts":
            raise Blocked(f"`{' '.join(cmd)}` exited {rc}: the hosted run at the branch head is "
                          "not green yet, or a job's receipt is not uploaded yet; call again")
        if rc != 0:
            raise Refused(f"`{' '.join(cmd)}` exited {rc}; nothing committed, nothing reverted")
    changed = dirty(repo)
    stray = [x for x in changed if not any(x == a or x.startswith(a) for a in st["paths"])]
    if stray:
        raise Refused(f"step `{st['id']}` left changes outside {', '.join(st['paths'])}: "
                      f"{', '.join(stray[:8])}; nothing committed, nothing reverted")
    if st["id"] == "index":
        # D149: an index that does not hold is not committed. Committing it moved HEAD, and
        # the next call of `make release-refresh` indexed that commit: in the second walk of
        # wave 8 the step was committed three times in a row, each index naming the index
        # commit before it as its source, until that commit was on the remote.
        _, bad = ro.index_layer(repo)
        if bad:
            raise Refused("step `index` wrote an index that does not hold:\n  - "
                          + "\n  - ".join(bad[:6]) + "\nnothing committed, nothing reverted, so "
                          "the source commit is still HEAD; remove the cause (a source commit "
                          "that is not on the remote is pushed first) and call again")
    if st["id"] == "closing_record" and YES not in (repo / record_path(p["wave"])).read_text():
        raise Refused(f"{record_path(p['wave'])} was rendered and its verdict line is not yes; "
                      "it is left in the working tree and not committed")
    if st["commits"] and changed:
        # A synthetic repair world need not carry every exact artifact of a layer.
        # A missing untracked exact path is not a git pathspec; skipping it here is not
        # a relaxation, because the layer check above decides whether the artifact is
        # absent or stale. A tracked path is kept even when deleted so deletion is staged.
        add_paths = []
        for rel in st["paths"]:
            if (repo / rel).exists() or ro.git("ls-files", "--", rel, repo=repo):
                add_paths.append(rel)
        if add_paths:
            ro.git("add", "-A", "--", *add_paths, repo=repo)
        said = " && ".join(" ".join(c) for c in st["commands"]) or "no command"
        ro.git("commit", "-q", "-m",
               f"{ro.DECISION} closing order, wave {p['wave']}, step `{st['id']}` ({said}): "
               f"changes {', '.join(st['paths'])} only (results/ci/closure_runbook.py)", repo=repo)
    return st["id"]


def advance(repo: Path = ROOT, wave: str = "w8", branch: str | None = None, *, execute=False,
            once=False, push=False, checks=None, remote_head=default_remote_head,
            runner=default_runner, env=os.environ, out=print) -> int:
    bad = wave_problems(repo, wave, branch)
    if bad:
        out("closure runbook: refused\n  - " + "\n  - ".join(bad))
        return REFUSED
    while True:
        p = plan(repo, wave, branch, checks, remote_head)
        out(render(p))
        if p["next"] is None:
            return OK if not p["uncommitted_paths"] else REFUSED
        if not execute:
            out("dry run: nothing was run, written or committed (pass --apply)")
            return OPEN
        try:
            ran = run_step(repo, p, runner=runner, push=push, env=env)
        except Refused as e:
            out(f"closure runbook: refused at `{p['next']}`\n{e}")
            return REFUSED
        except Blocked as e:
            out(f"closure runbook: blocked at `{p['next']}`\n{e}")
            return BLOCKED
        after = plan(repo, wave, branch, checks, remote_head)
        if after["next"] == ran:
            out(render(after))
            out(f"closure runbook: refused: step `{ran}` ran and still does not hold")
            return REFUSED
        if once:
            out(render(after))
            return OK if after["next"] is None else OPEN


# `skip-profile-check` is not a gate of the closure itself (D166): it is the one committed file under
# results/ci/ that a test of the suite compares with other files of results/ci/. The steps after
# the receipts change results/ci/ only, so no receipt ran the suite on what they left; the wave-10
# head was pushed closed with that file stale and its hosted run failed on it. The check runs no
# test and builds no clone.
# D167: the receipts are of a commit before the slot was replaced, and a test that reads
# results/ci/ can differ between that commit and this head (wave 10, verifier finding B1);
# `slot-tier` runs those tests here. It is last, so the read-only gates are judged first.
VERIFY = (["make", "release-closure-check"], ["make", "ci-receipt-check-all"],
          ["make", "fresh-receipt-check"], ["make", "ci-archive-check"],
          # D190: no receipt in the slot is a stored or archived one, each was run on a commit
          # that held the last archive, and every record of a later wave was added after it
          ["make", "slot-transition-gate"],
          ["make", "skip-profile-check"],
          # D202: the check targets added since the wave-12 head that read results/ci/ and
          # that an experiment saw hold at a receipt commit and at the closed head of one wave
          # (scripts/lane_check_tier.py); no receipt hashes what they read, and a test of the
          # tier of D167 does not always run the command
          ["make", "lane-check-tier-closed"],
          # D178: every receipt names the head or an ancestor of it, states that commit's own
          # hash, and every commit after it changes only the files the order writes; read from
          # the objects of HEAD, before the run of the suite is asked for
          ["make", "evidence-atomicity-gate"],
          # D168: the gates above compare content hashes without results/ci/, and the suite
          # reads that directory; a run of the test tier recorded for HEAD itself is green
          ["make", "final-head-tests-gate"],
          ["make", "slot-tier"])


def verify(repo: Path = ROOT, wave: str = "w8", runner=default_runner, out=print) -> int:
    """The gates a closed head passes; reads only. Not a substitute for any of them."""
    cmds = [*VERIFY, [*PY, "results/ci/closing_record.py", "--wave", wave, "--check"]]
    failed = [c for c in cmds if runner(list(c), repo) != 0]
    for c in failed:
        out(f"closure runbook: verify: FAILED `{' '.join(c)}`")
    if not failed:
        out(f"closure runbook: verify: {len(cmds)} gates passed at {ro.git('rev-parse', 'HEAD', repo=repo)[:12]}")
    return REFUSED if failed else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plan", "next", "run", "verify"))
    ap.add_argument("--wave", default=None, help="default: read from the branch name")
    ap.add_argument("--branch", default=None, help="default: hillclimb/<wave>-integrated-malha")
    ap.add_argument("--apply", action="store_true", help="run commands and commit; default is a dry run")
    ap.add_argument("--push", action="store_true", help="let the `pushed` step run git push")
    ap.add_argument("--json", default=None, help="plan: also write the plan here")
    a = ap.parse_args(argv)
    wave = a.wave
    if wave is None:
        wave = wave_of_branch(ro.git("rev-parse", "--abbrev-ref", "HEAD"))
        if wave is None:
            print("closure runbook: refused: the branch does not name a wave; pass --wave")
            return REFUSED
    if a.cmd == "verify":
        return verify(ROOT, wave)
    if a.cmd == "plan" and a.json and not wave_problems(ROOT, wave, a.branch):
        Path(a.json).write_bytes(ro.dumps(plan(ROOT, wave, a.branch)))
    return advance(ROOT, wave, a.branch, execute=a.apply and a.cmd != "plan",
                   once=a.cmd == "next", push=a.push)


if __name__ == "__main__":
    sys.exit(main())
