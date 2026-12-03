"""D166: the tests whose result can move after the receipts are run (scripts/final_head_tier.py).

The selection is held on a generated tree with a chain of modules, then on this tree by
structure (never by a count). The comparison with the receipt commit is held in a small
git repository made here. No test is run by these tests, and no network is used."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("final_head_tier_under_test", ROOT / "scripts/final_head_tier.py")
T = importlib.util.module_from_spec(_spec)
sys.modules["final_head_tier_under_test"] = T
_spec.loader.exec_module(T)

CI = T.CI_DIR


def _tree(tmp_path: Path) -> Path:
    files = {
        "scripts/reads_ci.py": f'DIR = "{CI}"\n',
        "scripts/wraps.py": "import reads_ci\n",
        "scripts/wraps_again.py": 'load("scripts/wraps.py")\n',
        "scripts/elsewhere.py": 'DIR = "results/v2"\n',
        "scripts/reads_ci_not.py": "X = 1\n",                # a longer name is not the reader's name
        f"{CI}/record.py": "X = 1\n",
        "tests/test_direct.py": f'P = "{CI}/x.json"\n',
        "tests/test_through_two.py": "import wraps_again\n",
        "tests/test_record.py": 'load("record")\n',
        "tests/test_elsewhere.py": "import elsewhere\n",
        "tests/test_longer_name.py": "import reads_ci_not\n",
        "tests/helper.py": f'P = "{CI}"\n',                  # not a test file
    }
    for rel, src in files.items():
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(src)
    return tmp_path


def test_a_reader_is_followed_through_the_modules_that_name_it(tmp_path):
    root = _tree(tmp_path)
    assert T.readers(T.modules(root)) == [f"{CI}/record.py", "scripts/reads_ci.py", "scripts/wraps.py",
                                          "scripts/wraps_again.py"]
    assert T.select(root) == ["tests/test_direct.py", "tests/test_record.py", "tests/test_through_two.py"]


def test_the_tests_that_failed_at_the_wave_10_head_are_selected_here():
    chosen = set(T.select())
    assert "tests/test_skip_profile.py" in chosen           # wave-10 verifier, B1
    tests = sorted((ROOT / "tests").glob("test_*.py"))
    naming = {t.relative_to(ROOT).as_posix() for t in tests if CI in t.read_text()}
    assert naming and naming <= chosen
    assert chosen < {t.relative_to(ROOT).as_posix() for t in tests}      # a part of the suite, not all of it
    # the three files of the slot are the ones the receipt scripts name
    S = importlib.util.module_from_spec(s := importlib.util.spec_from_file_location(
        "skip_reconciliation_for_tier", ROOT / "scripts/skip_reconciliation.py"))
    sys.modules["skip_reconciliation_for_tier"] = S
    s.loader.exec_module(S)
    assert set(T.SLOT) == set(S.RECEIPT_NAMES) and T.CI_DIR == S.CI_DIR


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def _commit(repo: Path, rel: str, text: str) -> str:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@" + "example.invalid", "commit", "-q", "-m", rel)
    return _git(repo, "rev-parse", "HEAD")


def _receipts(repo: Path, commits: list[str]) -> None:
    for name, c in zip(T.SLOT, commits):
        f = repo / CI / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"commit": c}))


def test_the_part_is_enough_only_while_nothing_outside_the_directory_moved(tmp_path):
    repo = _tree(tmp_path)
    _git(repo, "init", "-q")
    ran_at = _commit(repo, "src/a.py", "A = 1\n")
    # no receipt: nothing to compare with, and that is said, not refused
    facts, bad = T.since_receipts(repo)
    assert facts["receipt_commits"] == [] and bad == []
    # the closing commits: receipts and a rendering, under the directory only
    _receipts(repo, [ran_at] * len(T.SLOT))
    _commit(repo, f"{CI}/rendering.md", "rows\n")
    facts, bad = T.since_receipts(repo)
    assert bad == [] and f"{CI}/rendering.md" in facts["changed"]
    assert all(p.startswith(CI + "/") for p in facts["changed"])
    lines, tests, bad = T.plan_lines(repo)
    assert bad == [] and tests == T.select(repo) and any(ran_at[:12] in ln for ln in lines)
    # an uncommitted file outside the directory is seen: the tests read the working tree
    (repo / "src/new.py").write_text("B = 2\n")
    assert T.since_receipts(repo)[1] != []
    (repo / "src/new.py").unlink()
    assert T.since_receipts(repo)[1] == []
    # a committed change outside the directory: the receipts are about other contents
    _commit(repo, "src/a.py", "A = 2\n")
    facts, bad = T.since_receipts(repo)
    assert len(bad) == 1 and "src/a.py" in bad[0] and "whole suite" in bad[0]
    # receipts of two commits, and of a commit the clone does not hold
    _receipts(repo, [ran_at, _git(repo, "rev-parse", "HEAD"), ran_at])
    assert "more than one commit" in T.since_receipts(repo)[1][0]
    _receipts(repo, ["0" * 40] * len(T.SLOT))
    assert "not in this clone" in T.since_receipts(repo)[1][0]


def test_the_script_writes_nothing_and_the_makefile_has_the_targets():
    src = (ROOT / "scripts/final_head_tier.py").read_text()
    assert "write_text(" not in src and "write_bytes(" not in src and "open(" not in src
    assert "requests" not in src and "urllib" not in src
    mk = (ROOT / "Makefile").read_text()
    for target in ("final-head-tier", "final-head-tier-plan"):
        assert target in mk.split("\n\n")[0] and f"\n{target}:" in mk
