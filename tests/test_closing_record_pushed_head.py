"""D132: the open wave's closing record types nothing about who wrote it or when.

What it says about the pushed integrated head is computed from git where it is rendered,
and a receipt left in the slot by an earlier closing run is named as that. Every test
runs in a small repository made here, so none needs the history of this one."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECEIPT_NAMES = ("validation_receipt.json", "github_actions_receipt.json",
                 "github_actions_full_receipt.json")


def g(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def commit(repo: Path, msg: str) -> str:
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", msg)
    return g(repo, "rev-parse", "HEAD")


def receipt(content: str, commit_id: str = "c" * 40) -> dict:
    return {"commit": commit_id, "tier": "full", "platform": "test", "tools": {},
            "content_tree_sha256": content, "tree_clean_before": True, "tree_clean_after": True,
            "all_steps_passed": True, "failing_tests": [],
            "frozen_base": {"ref": "base", "commit": "b" * 40},
            "steps": [{"step": "test", "status": "passed", "exit_code": 0, "seconds": 1,
                       "tests": {"collected": 1, "passed": 1, "failed": [], "errors": [],
                                 "skipped": []}}]}


def put_receipts(repo: Path, content: str, commit_id: str = "c" * 40) -> None:
    for n in RECEIPT_NAMES:
        (repo / "results/ci" / n).write_text(json.dumps(receipt(content, commit_id)) + "\n")


@pytest.fixture
def repo(tmp_path):
    """A checkout that holds results/ci/ and scripts/ci_validate.py and one source file:
    what the record script is documented to need, and no more. Its first commit plays the
    pushed integrated head: three receipts in the slot, none about its contents, no record."""
    d = tmp_path / "repo"
    (d / "results/ci/w5").mkdir(parents=True)
    (d / "scripts").mkdir()
    shutil.copy(ROOT / "results/ci/closing_record.py", d / "results/ci/closing_record.py")
    shutil.copy(ROOT / "scripts/ci_validate.py", d / "scripts/ci_validate.py")
    (d / "src.txt").write_text("source\n")
    (d / ".gitignore").write_text("__pycache__/\n")  # loading the two scripts writes bytecode
    (d / "results/ci/github_observation.json").write_text('{"observed_at_utc": "then"}\n')
    put_receipts(d, "0" * 64)
    # one of the three is a byte copy of an archived file, the other two are not
    shutil.copy(d / "results/ci" / RECEIPT_NAMES[0], d / "results/ci/w5" / RECEIPT_NAMES[0])
    (d / "results/ci/w5" / RECEIPT_NAMES[1]).write_text("{}\n")
    g(d, "init", "-q")
    pushed = commit(d, "pushed integrated head")
    spec = importlib.util.spec_from_file_location("_cr_d131", d / "results/ci/closing_record.py")
    cr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cr)
    # wave 7 is archived in the committed script (pinned to a commit this scratch repository
    # does not hold); here it is opened again, as it was when these sentences were written
    cr.WAVES["w7"] = (cr.HERE, "HEAD", cr.HERE / "W7_CLOSING.md")
    cr.ARCHIVED = frozenset(cr.ARCHIVED - {"w7"})
    cr.PUSHED_HEAD = {"w7": pushed}
    return d, cr, pushed


def header(text: str) -> str:
    return text.split("## Verdict")[0]


def test_at_the_pushed_head_the_header_says_what_git_says_and_names_no_author(repo):
    _, cr, pushed = repo
    f = cr.pushed_head_facts("w7", "HEAD")
    assert f["in_clone"] and not f["record_at_pushed_head"] and f["same_content"]
    assert (f["receipts_at_pushed_head"], f["receipts_about_pushed_head"]) == (3, 0)
    h = header(cr.render("w7"))
    assert f"(`{pushed}`) did not contain `results/ci/W7_CLOSING.md`" in h
    assert "of 3 expected receipts, 3 were in the slot at that commit and 0 of those" in h
    assert "written after that push" in h and "git log --diff-filter=A" in h
    assert "written by the wave-7 integration" not in h and "lane `" not in h
    assert "**no**" in cr.render("w7")


def test_a_leftover_receipt_is_named_with_the_archive_file_that_has_its_bytes(repo):
    _, cr, _ = repo
    lines = [ln for ln in cr.render("w7").splitlines() if "is marked `stale`" in ln]
    assert len(lines) == 3
    by = {n: next(ln for ln in lines if ln.startswith(f"- `{n}`")) for n in RECEIPT_NAMES}
    assert "its bytes are those of `results/ci/w5/validation_receipt.json`" in by[RECEIPT_NAMES[0]]
    # a file of the same name with other bytes, and no file at all, are both not a copy
    for n in RECEIPT_NAMES[1:]:
        assert "no archive directory holds a file with its bytes" in by[n]
    assert all("not a failed run of this tree" in ln and "cccccccccccc" in ln for ln in lines)


def test_receipts_about_the_tree_close_it_and_leave_no_leftover_line(repo):
    d, cr, pushed = repo
    put_receipts(d, cr.ci.content_tree_sha256("HEAD"), pushed)
    commit(d, "receipts, results/ci only")
    text = cr.render("w7")
    assert "about that content: **yes**" in text and "is marked `stale`" not in text
    h = header(text)
    # the record still was not at the pushed head, and the tree still has its contents
    assert "did not contain" in h and "has the contents of that commit outside" in h
    assert "so a receipt about this tree is about the pushed head's contents too" in h
    # the slot at the pushed head is read from that commit, not from the working tree
    assert "0 of those were about its contents" in h


def test_a_source_change_after_the_push_is_said_and_the_path_is_named(repo):
    d, cr, _ = repo
    (d / "src.txt").write_text("changed after the push\n")
    (d / "results/ci/only_here.txt").write_text("not a source path\n")
    commit(d, "later source work")
    f = cr.pushed_head_facts("w7", "HEAD")
    assert not f["same_content"] and f["pushed_is_ancestor"]
    assert f["paths_differing_outside_ci"] == ["src.txt"]
    h = header(cr.render("w7"))
    assert "does NOT have the contents of that commit: 1 path(s)" in h and "`src.txt`" in h
    assert "is an ancestor of it" in h and "say nothing of the integrated head as pushed" in h
    assert "about the pushed head's contents too" not in h


def test_a_tree_that_does_not_descend_from_the_pushed_head_is_said_so(repo):
    d, cr, _ = repo
    g(d, "checkout", "-q", "--orphan", "other")
    (d / "src.txt").write_text("another line of work\n")
    commit(d, "unrelated")
    h = header(cr.render("w7"))
    assert "does NOT have the contents" in h and "is not an ancestor of it" in h


def test_a_pushed_head_that_is_not_in_the_clone_claims_nothing(repo):
    _, cr, _ = repo
    cr.PUSHED_HEAD = {"w7": "f" * 40}
    assert cr.pushed_head_facts("w7", "HEAD") == {
        "pushed_head": "f" * 40, "record": "results/ci/W7_CLOSING.md", "in_clone": False}
    h = header(cr.render("w7"))
    assert "is not in the clone this file was rendered in" in h and "could not be computed" in h
    assert "did not contain `" not in h and ") contained `" not in h
    assert "written after that push" not in h and "has the contents of that commit" not in h


def test_a_pushed_head_that_held_its_record_and_receipts_is_said_to(repo):
    d, cr, _ = repo
    put_receipts(d, cr.ci.content_tree_sha256("HEAD"))
    (d / "results/ci/W7_CLOSING.md").write_text("a record\n")
    closed = commit(d, "an integrated head pushed with its record")
    cr.PUSHED_HEAD = {"w7": closed}
    f = cr.pushed_head_facts("w7", "HEAD")
    assert f["record_at_pushed_head"] and f["receipts_about_pushed_head"] == 3
    h = header(cr.render("w7"))
    assert f"(`{closed}`) contained `results/ci/W7_CLOSING.md`" in h
    assert "3 of those were about its contents" in h and "written after that push" not in h


def test_the_committed_script_types_no_author_and_imports_one_script():
    spec = importlib.util.spec_from_file_location("_cr_d131_here", ROOT / "results/ci/closing_record.py")
    cr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cr)
    # an archived wave is history: nothing about it is computed against HEAD. A record
    # archived with the sentences keeps them against the commit it is pinned to (D141)
    assert not set(cr.PUSHED_HEAD) & cr.ARCHIVED
    assert all(cr.pushed_head_facts(w, "HEAD") is None for w in cr.ARCHIVED)
    assert set(cr.PUSHED_AT_ARCHIVE) <= cr.ARCHIVED
    for w, pushed in cr.PUSHED_AT_ARCHIVE.items():
        assert cr.WAVES[w][1] != "HEAD" and cr.archived_head_facts(w)["pushed_head"] == pushed
    # every open wave has an entry, so no open record falls back to a typed sentence
    assert {w for w in cr.WAVES if w not in cr.ARCHIVED} == set(cr.PUSHED_HEAD)
    src = (ROOT / "results/ci/closing_record.py").read_text()
    body = src.split('"""', 2)[2]
    for wave in [*cr.PUSHED_HEAD, *cr.PUSHED_AT_ARCHIVE]:
        n = wave.lstrip("w")
        assert f"written by the wave-{n} integration" not in " ".join(body.split())
        assert f'written by the " "wave-{n} integration' not in " ".join(body.split())
    # scripts/ci_validate.py is the one script it loads: it runs where only that one exists
    assert "release_ordering" not in body and body.count("spec_from_file_location") == 1
