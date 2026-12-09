"""Author-e-mail history boundary ledger and forward control (D377).

The committed ledger is rebuilt from the local git object store, and the
forward control is exercised on throwaway repositories. No network, model,
provider, container, episode or broad validation tier is run, and no address
is written by these tests outside a temporary repository.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
AT = "@"
USER = "12345+some-user" + AT + "users.noreply.github.com"
BOT = "67890+some-app[bot]" + AT + "users.noreply.github.com"
PERSON = "person" + AT + "example.org"
STRANGER = "stranger" + AT + "example.net"


def _load():
    key = "_malha_test_author_email_history_boundary"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "author_email_history_boundary.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _git(root: Path, *args: str, email: str = USER) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t",
           "GIT_AUTHOR_EMAIL": email, "GIT_COMMITTER_EMAIL": email,
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    return subprocess.run(["git", *args], cwd=root, env=env, capture_output=True,
                          text=True, check=True).stdout.strip()


def _commit(root: Path, name: str, text: str, email: str) -> str:
    (root / name).write_text(text)
    _git(root, "add", name, email=email)
    _git(root, "commit", "-q", "-m", name, email=email)
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture()
def repo(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "r"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _commit(root, "a", "a\n", USER)
    _commit(root, "b", "b\n", PERSON)
    boundary = _commit(root, "c", "c\n", BOT)
    return root, boundary


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(M.RECORD.read_text())


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    missing = M.history_missing()
    if missing:
        pytest.skip(f"the author-e-mail boundary history is not in this clone: {'; '.join(missing)}")
    return M.outputs()


def test_shapes_are_exact():
    assert M.shape(USER) == "service_noreply_user"
    assert M.shape(BOT) == "service_noreply_bot"
    assert M.shape(PERSON) == M.OTHER
    assert M.shape("x" + AT + "users.noreply.github.com") == M.OTHER
    assert M.shape(USER + ".evil.example") == M.OTHER


def test_committed_ledger_is_what_git_says_now(rebuilt):
    assert M.RECORD.read_text() == rebuilt[M.RECORD]
    assert M.DOC.read_text() == rebuilt[M.DOC]


def test_head_passes_the_forward_control(rebuilt):
    found = M.forward_findings()
    assert found["boundary_is_ancestor_of_head"]
    assert found["failures"] == []


def test_ledger_is_hash_and_shape_only(committed):
    text = M.RECORD.read_text() + M.DOC.read_text()
    patterns = set(committed["shape_definitions"].values())
    stripped = text
    for p in patterns:
        stripped = stripped.replace(json.dumps(p)[1:-1], "")
    assert AT not in stripped
    assert committed["privacy"] == {
        "addresses_written": 0, "address_hashes_written": 0,
        "rule": "commits are named by hash and address shape only"}
    ex = committed["exception_commits"]
    assert ex["count"] == len(ex["rows"]) > 0
    for row in ex["rows"]:
        assert set(row) == {"commit", "merge", "author_shape", "committer_shape"}
        assert re.fullmatch(r"[0-9a-f]{40}", row["commit"])
        assert M.OTHER in (row["author_shape"], row["committer_shape"])
    counts = committed["history_shape_counts"]
    assert sum(counts["author"].values()) == counts["commits"] == sum(counts["committer"].values())
    assert committed["boundary"]["commit"] == M.BOUNDARY_COMMIT
    assert committed["decision"] == "D377" and committed["post_hoc"] is True


def test_boundary_tree_holds_no_address_and_exposure_is_named_by_hash(committed):
    ce = committed["content_exposure"]
    assert ce["boundary_tree_files_holding_an_address"] == 0
    assert all(re.fullmatch(r"[0-9a-f]{40}", c) for c in ce["commits_changing_occurrence_count"])


def test_synthetic_ledger_names_only_the_exception(repo):
    root, boundary = repo
    rec = M.build_record(boundary, boundary, root)
    assert rec["history_shape_counts"]["author"] == {
        "service_noreply_user": 1, "service_noreply_bot": 1, M.OTHER: 1}
    assert rec["exception_commits"]["count"] == 1
    assert PERSON not in json.dumps(rec) and "example.org" not in json.dumps(rec)


def test_known_addresses_after_the_boundary_are_reported_not_refused(repo):
    root, boundary = repo
    _commit(root, "d", "d\n", PERSON)
    _commit(root, "e", "e\n", USER)
    found = M.forward_findings(boundary, "HEAD", root)
    assert found["failures"] == []
    assert len(found["post_boundary_not_service_noreply_commits"]) == 1
    assert found["post_boundary_shape_counts"]["commits"] == 2


def test_address_new_to_history_is_refused_without_being_printed(repo):
    root, boundary = repo
    bad = _commit(root, "d", "d\n", STRANGER)
    found = M.forward_findings(boundary, "HEAD", root)
    assert found["failures"] == ["post_boundary_commit_with_address_new_to_history"]
    assert [r["commit"] for r in found["novel_address_commits"]] == [bad]
    assert found["novel_address_commits"][0]["novel_fields"] == ["author", "committer"]
    assert "example.net" not in json.dumps(found)


def test_new_noreply_shaped_address_is_still_new(repo):
    root, boundary = repo
    _commit(root, "d", "d\n", "999+another-user" + AT + "users.noreply.github.com")
    found = M.forward_findings(boundary, "HEAD", root)
    assert "post_boundary_commit_with_address_new_to_history" in found["failures"]


def test_rewritten_history_is_refused(repo):
    root, boundary = repo
    _git(root, "checkout", "-q", "--orphan", "rewritten")
    _git(root, "commit", "-q", "-m", "squashed")
    found = M.forward_findings(boundary, "HEAD", root)
    assert not found["boundary_is_ancestor_of_head"]
    assert "boundary_commit_not_an_ancestor_of_head" in found["failures"]


def test_tracked_address_is_refused(repo):
    root, boundary = repo
    _commit(root, "leak.json", json.dumps({"email": PERSON}) + "\n", USER)
    found = M.forward_findings(boundary, "HEAD", root)
    assert found["failures"] == ["tracked_file_holds_non_noreply_history_address"]
    assert found["tracked_files_holding_address"] == ["leak.json"]
    rec = M.build_record(_git(root, "rev-parse", "HEAD"), boundary, root)
    assert len(rec["content_exposure"]["commits_changing_occurrence_count"]) == 1
    assert rec["content_exposure"]["boundary_tree_files_holding_an_address"] == 1


def test_absent_history_is_incomplete_not_red_or_green(repo):
    root, _ = repo
    absent = "0" * 40
    assert M.history_missing(absent, root) == [f"boundary commit {absent}"]
    with pytest.raises(M.HistoryAbsent):
        M.forward_findings(absent, "HEAD", root)
    with pytest.raises(M.HistoryAbsent):
        M.build_record(absent, absent, root)
    assert M.EXIT_INCOMPLETE not in (M.EXIT_OK, M.EXIT_FAIL)


def test_preflight_reports_shape_and_refuses_only_what_it_says(repo, monkeypatch):
    root, boundary = repo
    for var in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        monkeypatch.setenv(var, os.devnull)
    for field in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{field}_NAME", "t")

    def run(email: str, require: bool):
        for field in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{field}_EMAIL", email)
        return M.preflight(require, root, boundary)

    code, rep = run(USER, True)
    assert code == M.EXIT_OK and rep["failures"] == []
    code, rep = run(PERSON, False)
    assert code == M.EXIT_OK and rep["author"]["shape"] == M.OTHER
    code, rep = run(PERSON, True)
    assert code == M.EXIT_FAIL and rep["failures"] == ["configured_address_is_not_service_noreply"]
    code, rep = run(STRANGER, False)
    assert code == M.EXIT_FAIL and rep["failures"] == ["configured_address_is_new_to_history"]
    assert "example" not in json.dumps(rep)


def test_decision_entry_states_the_boundary_and_a_reversal():
    text = (REPO / "docs" / "DECISIONS.md").read_text()
    m = re.search(r"^## D377\b.*?(?=^## D\d+\b|\Z)", text, re.MULTILINE | re.DOTALL)
    assert m, "D377 entry missing"
    entry = m.group(0)
    assert "POST HOC" in entry and "Reversal clause" in entry
    assert M.BOUNDARY_COMMIT in entry
    assert "not rewritten" in entry
