"""The tests whose result can move after the receipts are run, and a run of only those (D175).

    uv run python scripts/final_head_tier.py plan    # the receipt commit, what changed since, the tests selected; runs nothing
    uv run python scripts/final_head_tier.py run     # pytest on the selected files, one process; exit code is pytest's
    uv run python scripts/final_head_tier.py select  # the selected test files, one per line

Why this exists. The D107 closing order runs the suite once, at the receipt commit, and
then adds commits that change `results/ci/` only (the receipts, the closing record, the
closure record). A receipt is about the tree without `results/ci/` (D080), so those
commits leave every receipt valid. They do not leave every test result valid: a test
that reads a file under `results/ci/` can pass at the receipt commit and fail at the head
the order closes. That happened at the wave-10 head (verifier report, B1): the suite was
green at the receipt commit and red two commits later, and every closing gate passed.

What it does. It names the test files that can read `results/ci/`, by text:

  1. a module under `scripts/` or `results/ci/` is a reader if it sits under
     `results/ci/`, names that directory, or names a reader (to a fixed point);
  2. a test file is selected if it names that directory or a reader.

`run` runs those files and nothing else. It is the part of the suite that the commits
after the receipt commit can change, run at the head they produce.

What it is NOT. Not a receipt and not a validation run: it writes no file, and a green
exit says nothing about the tests it did not select. The selection is by text, so it
over-selects (a test that names a reader and never reads the directory) and can
under-select (a path assembled at run time from pieces none of which names the
directory or a reader). The hosted run of the pushed head runs the whole suite and is
the evidence (D157); this is what can be asked before the push.

`plan` and `run` refuse (exit 2) when the slot receipts name more than one commit, a
commit that is not in the clone, or a commit that differs from HEAD in a path outside
`results/ci/`: then the receipts are not about these contents and the whole suite is
owed, not a part of it. With no slot receipt the selection is still printed.

No figure is typed here. Standard library only; no network.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D175"
CI_DIR = "results/ci"
SLOT = ("validation_receipt.json", "github_actions_receipt.json", "github_actions_full_receipt.json")
MODULE_DIRS = ("scripts", CI_DIR)


def modules(root: Path = ROOT) -> dict[str, str]:
    """Path -> source of every Python module directly under the module directories."""
    out = {}
    for d in MODULE_DIRS:
        for p in sorted((root / d).glob("*.py")):
            out[p.relative_to(root).as_posix()] = p.read_text()
    return out


def _names(stem: str, text: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(stem)}(?![A-Za-z0-9_])", text) is not None


def readers(mods: dict[str, str]) -> list[str]:
    """The modules that can read results/ci/: there, naming it, or naming one that does."""
    found = {m for m, src in mods.items() if m.startswith(CI_DIR + "/") or CI_DIR in src}
    while True:
        stems = {Path(m).stem for m in found}
        more = {m for m, src in mods.items() if m not in found and any(_names(s, src) for s in stems)}
        if not more:
            return sorted(found)
        found |= more


def select(root: Path = ROOT) -> list[str]:
    stems = {Path(m).stem for m in readers(modules(root))}
    out = []
    for p in sorted((root / "tests").glob("test_*.py")):
        src = p.read_text()
        if CI_DIR in src or any(_names(s, src) for s in stems):
            out.append(p.relative_to(root).as_posix())
    return out


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def since_receipts(root: Path = ROOT) -> tuple[dict, list[str]]:
    """What the slot receipts name and what changed since; problems make the part not enough."""
    commits = set()
    for name in SLOT:
        f = root / CI_DIR / name
        if f.is_file():
            commits.add(json.loads(f.read_text()).get("commit"))
    facts = {"receipt_commits": sorted(str(c) for c in commits), "changed": []}
    if not commits:
        return facts, []
    if len(commits) > 1:
        return facts, ["the slot receipts name more than one commit"]
    commit = facts["receipt_commits"][0]
    if _git(root, "cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        return facts, [f"the receipt commit {commit[:12]} is not in this clone"]
    # against the working tree, not HEAD: the tests read the files that are there
    diff = _git(root, "diff", "--name-only", commit)
    new = _git(root, "ls-files", "--others", "--exclude-standard")
    if diff.returncode != 0 or new.returncode != 0:
        return facts, [f"git could not compare {commit[:12]} with the working tree"]
    facts["changed"] = sorted({ln for ln in (diff.stdout + new.stdout).splitlines() if ln})
    outside = [p for p in facts["changed"] if not p.startswith(CI_DIR + "/")]
    if outside:
        why = (f"{len(outside)} path(s) outside {CI_DIR}/ differ from the receipt commit "
               f"{commit[:12]} (first: {outside[0]}): the receipts are not about these contents "
               "and the whole suite is owed")
        return facts, [why]
    return facts, []


def plan_lines(root: Path = ROOT) -> tuple[list[str], list[str], list[str]]:
    facts, bad = since_receipts(root)
    tests = select(root)
    L = [f"final-head tier ({DECISION}): {len(tests)} test file(s) can read {CI_DIR}/"]
    if not facts["receipt_commits"]:
        L.append(f"  no slot receipt under {CI_DIR}/: nothing to compare HEAD with")
    else:
        L.append("  slot receipts run at: " + ", ".join(c[:12] for c in facts["receipt_commits"]))
        L.append(f"  paths changed since, all under {CI_DIR}/: {len(facts['changed'])}"
                 if not bad else "  " + "; ".join(bad))
        L += [f"    {p}" for p in facts["changed"] if p.startswith(CI_DIR + "/")]
    L += [f"  {t}" for t in tests]
    return L, tests, bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("plan", "run", "select"))
    ap.add_argument("pytest_args", nargs="*", help="after --, passed to pytest")
    a = ap.parse_args()
    if a.cmd == "select":
        print("\n".join(select()))
        return 0
    lines, tests, bad = plan_lines()
    print("\n".join(lines))
    if bad:
        return 2
    if a.cmd == "plan":
        return 0
    cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *a.pytest_args, *tests]
    return subprocess.run(cmd, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
