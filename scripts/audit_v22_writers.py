"""Which step of the v2.2 rebuild writes which tracked file, and is any file left
in a state that is not the committed one when the rebuild stops early.

    uv run python scripts/audit_v22_writers.py            # write results/v22/WRITERS.json
    uv run python scripts/audit_v22_writers.py --check    # fail unless it equals the committed one

docs/DECISIONS.md D106. `scripts/rebuild_v22.sh` is a list of steps. Two of them,
`scripts/build_v22_tables.py` and `scripts/build_v22_paper.py`, used to write
different bytes to the same three files under `results/v22/tables/`, so the
committed file was whichever step ran last. `make repro-v22` could not see that:
it compares the tree once, after the last step.

This program copies the tracked tree into a scratch git repository of its own
(under `results/generated/`, a new directory each run), runs the steps of the
rebuild script there one at a time, and after each step records

  * the files in scope the step wrote (changed modification time, size or bytes,
    or new), and
  * the files in scope that differ from the committed bytes at that moment.

A file that differs from the committed bytes after any step is a transient
divergence. It is allowed only when `STAGED` below names it, with the ordered
writers and the reason; anything else fails. A file two steps write is allowed
when every writer leaves the committed bytes (a copy, or a check that rewrites
the same content); it is listed, not failed.

The report holds no time, no host path and no commit, so the same tree gives the
same bytes. It measures the steps of this checkout on this machine; it says
nothing about a script the rebuild does not run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/audit_v22_writers.py"
SCHEMA = "malha-v22-writers-1"
REBUILD = "scripts/rebuild_v22.sh"
SCOPE = ("results", "paper", "README.md", "docs")       # the scope of scripts/repro_check.sh
OUT = "results/v22/WRITERS.json"

# Files that are built in stages on purpose: a later step extends what an earlier
# step wrote, so between the two the file is not the committed one. Each entry
# names the steps (script paths, in order) that may leave it short of the
# committed bytes, and why. The last writer is not listed: after it the file
# must be the committed one. Adding a line here is a decision, not a fix.
STAGED: dict[str, dict] = {
    # observed by the first complete run of this audit (docs/DECISIONS.md D109)
    "results/v22/SUMMARY.md": {
        "writers_before_last": ["scripts/build_v22_paper.py"],
        "reason": ("scripts/build_v22_paper.py writes the summary of the registered readings; "
                   "scripts/build_v22_posthoc_digest.py, a later step, reads the post hoc "
                   "artifacts built in between and appends its section (D072). Between the two "
                   "steps the file lacks that section."),
    },
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_steps(text: str) -> list[list[str]]:
    """The `$PY ...` lines of the rebuild script, continuation lines joined,
    comments and output redirections dropped."""
    steps = []
    for line in text.replace("\\\n", " ").splitlines():
        if not line.startswith("$PY "):
            continue
        argv = shlex.split(line, comments=True)[1:]
        for i, tok in enumerate(argv):
            if tok.startswith(">") or tok in ("2>&1", "|"):
                argv = argv[:i]
                break
        steps.append(argv)
    return steps


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, check=False, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed in {cwd}:\n{r.stderr[-800:]}")
    return r.stdout


def copy_tracked(repo: Path, dest: Path) -> None:
    """The tracked files as they are in the working tree, committed in a new
    repository, so that `git status` there means 'differs from the audited tree'."""
    names = [n for n in git(repo, "ls-files", "-z").split("\0") if n]
    for n in names:
        src = repo / n
        if not src.is_file():
            continue                                   # deleted in the working tree
        (dest / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest / n)
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "-c", "user.name=audit", "-c", "user.email=audit",
        "-c", "commit.gpgsign=false", "commit", "-q", "-m", "audited tree")


def in_scope(dest: Path, scope: tuple[str, ...]) -> list[str]:
    names = git(dest, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                "--", *scope).split("\0")
    return sorted(n for n in names if n and (dest / n).is_file())


def stat_all(dest: Path, names: list[str]) -> dict[str, tuple[int, int]]:
    out = {}
    for n in names:
        st = os.stat(dest / n)
        out[n] = (st.st_mtime_ns, st.st_size)
    return out


def differing(dest: Path, scope: tuple[str, ...]) -> list[str]:
    out = []
    for rec in git(dest, "status", "--porcelain", "-z", "--untracked-files=all",
                   "--", *scope).split("\0"):
        if rec:
            out.append(rec[3:])
    return sorted(out)


def audit(repo: Path, rebuild: str, scope: tuple[str, ...], python: str,
          staged: dict[str, dict], keep: bool = False) -> dict:
    steps = parse_steps((repo / rebuild).read_text())
    if not steps:
        raise SystemExit(f"{rebuild}: no `$PY` step found")
    base = repo / "results" / "generated"
    base.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="writers-audit-", dir=base))
    try:
        dest = work / "tree"
        dest.mkdir()
        copy_tracked(repo, dest)
        before = stat_all(dest, in_scope(dest, scope))
        hashes = {n: sha(dest / n) for n in before}
        committed = dict(hashes)
        env = {**os.environ, "PY": python, "PYTHONHASHSEED": "0", "MPLBACKEND": "Agg"}
        env.pop("PYTHONPATH", None)
        records, writers = [], {}
        for i, argv in enumerate(steps, 1):
            label = " ".join(argv)
            r = subprocess.run([python, *argv], cwd=dest, env=env, check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if r.returncode != 0:
                raise SystemExit(f"step {i} ({label}) exited {r.returncode}:\n{r.stderr[-2000:]}")
            after = stat_all(dest, in_scope(dest, scope))
            touched = sorted(n for n, st in after.items() if before.get(n) != st)
            removed = sorted(n for n in before if n not in after)
            changed = []
            for n in touched:
                h = sha(dest / n)
                if hashes.get(n) != h:
                    changed.append(n)
                hashes[n] = h
                writers.setdefault(n, []).append(
                    {"step": i, "script": argv[0], "leaves_committed_bytes": committed.get(n) == h})
            diff = differing(dest, scope)
            records.append({"step": i, "command": label, "script": argv[0],
                            "n_files_written": len(touched),
                            "files_changed_by_this_step": changed,
                            "files_removed": removed,
                            "differs_from_committed_after": diff})
            before = after
    finally:
        if not keep:
            shutil.rmtree(work, ignore_errors=True)

    return classify({
        "rebuild_script": rebuild,
        "rebuild_script_sha256": hashlib.sha256((repo / rebuild).read_bytes()).hexdigest(),
        "scope": list(scope), "steps": records,
        "writes": {n: w for n, w in sorted(writers.items())}}, staged)


def classify(obs: dict, staged: dict[str, dict]) -> dict:
    """The verdict from what was observed. Pure: no file is read and no step is
    run, so a change to STAGED can be applied to a recorded observation."""
    records, writers = obs["steps"], obs["writes"]
    final = records[-1]["differs_from_committed_after"]
    multi = {n: w for n, w in sorted(writers.items()) if len({x["script"] for x in w}) > 1}
    transient: dict[str, list[int]] = {}
    for rec in records[:-1]:
        for n in rec["differs_from_committed_after"]:
            transient.setdefault(n, []).append(rec["step"])
    unexpected, declared = {}, {}
    for n, seen in sorted(transient.items()):
        allowed = set(staged.get(n, {}).get("writers_before_last", []))
        # the scripts that wrote the file and left it short of the committed bytes; a
        # step that did not write it only inherits that state
        short = sorted({w["script"] for w in writers.get(n, [])
                        if not w["leaves_committed_bytes"]})
        if n in staged and set(short) <= allowed:
            declared[n] = {"steps": seen, "scripts": short, "reason": staged[n]["reason"]}
        else:
            unexpected[n] = {"steps": seen, "scripts": short}
    unused = sorted(n for n in staged if n not in declared)
    ok = not final and not unexpected and not unused
    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "decision": "D106",
        "rebuild_script": obs["rebuild_script"],
        "rebuild_script_sha256": obs["rebuild_script_sha256"],
        "scope": obs["scope"],
        "what_this_is": (
            "Each step of the rebuild script run alone, in order, in a scratch copy of the "
            "tracked tree; after each step, the files it wrote and the files that differ from "
            "the audited tree. One run on one machine."),
        "what_this_is_not": (
            "Not a statement about scripts the rebuild script does not run, about another "
            "interpreter or platform, or about the numbers in any file."),
        "n_steps": len(records),
        "steps": records,
        "n_files_written": len(writers),
        "writes": writers,
        "writers": {n: [w["script"] for w in ws] for n, ws in sorted(writers.items())},
        "files_with_more_than_one_writing_script": {
            n: {"writers": [w["script"] for w in ws],
                "every_writer_leaves_committed_bytes": all(w["leaves_committed_bytes"]
                                                           for w in ws)}
            for n, ws in multi.items()},
        "staged_files_declared": declared,
        "staged_declarations_not_observed": unused,
        "transient_divergence_not_declared": unexpected,
        "differs_from_committed_after_last_step": final,
        "verdict": "ok" if ok else "fail",
    }


def render(report: dict) -> str:
    return json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=str(REPO))
    ap.add_argument("--rebuild-script", default=REBUILD)
    ap.add_argument("--scope", action="append", default=None)
    ap.add_argument("--out", default=None, help=f"default: <repo>/{OUT}")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail unless the report equals the committed one")
    ap.add_argument("--reclassify", action="store_true",
                    help="run nothing: apply the current STAGED list to the observations in "
                         "the existing report (after a declaration is added or removed)")
    ap.add_argument("--keep", action="store_true", help="leave the scratch tree in place")
    a = ap.parse_args(argv)
    repo = Path(a.repo).resolve()
    out = Path(a.out) if a.out else repo / OUT
    staged = STAGED if repo == REPO else {}
    if a.reclassify:
        report = classify(json.loads(out.read_text()), staged)
    else:
        report = audit(repo, a.rebuild_script, tuple(a.scope or SCOPE), a.python, staged, a.keep)
    text = render(report)
    multi = report["files_with_more_than_one_writing_script"]
    print(f"writers audit: {report['n_steps']} steps, {report['n_files_written']} files written, "
          f"{len(multi)} with more than one writing script, "
          f"{len(report['transient_divergence_not_declared'])} undeclared transient divergence, "
          f"{len(report['differs_from_committed_after_last_step'])} differing after the last step "
          f"-> {report['verdict']}")
    for n, e in report["transient_divergence_not_declared"].items():
        print(f"  NOT DECLARED: {n} differs from the committed bytes after step(s) {e['steps']}"
              f" (written short by {', '.join(e['scripts']) or 'no step that wrote it'})",
              file=sys.stderr)
    for n in report["differs_from_committed_after_last_step"]:
        print(f"  DRIFT: {n} differs after the last step", file=sys.stderr)
    for n in report["staged_declarations_not_observed"]:
        print(f"  STALE DECLARATION: {n} is declared staged but was not seen so", file=sys.stderr)
    if a.check:
        if not out.is_file():
            print(f"writers audit: {out} is missing", file=sys.stderr)
            return 1
        if out.read_text() != text:
            print(f"writers audit: {out} is not what this tree produces; rerun without --check",
                  file=sys.stderr)
            return 1
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
    return 0 if report["verdict"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
