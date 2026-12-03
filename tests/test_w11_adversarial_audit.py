"""D179: the pushed wave-11 head read against what is said about it.

The record is about one pinned commit and is rebuilt here from git and the stored files.
The controls run the tree's own tools: the owner-decision check of the prereg-v3 package
on a file a worker typed, and the final-head run with an option variable of pytest set.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


A = _load("scripts/w11_adversarial_audit.py", "_test_w11_audit")
ft = A.tools()[0]
HAVE = A.in_clone(A.AUDITED_HEAD)
MAILBOX = "audit" + "@" + "example" + ".invalid"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=audit", "-c", f"user.email={MAILBOX}",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, capture_output=True,
                          text=True, check=True).stdout


def _repo(tmp: Path) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    _git(tmp, "init", "-q")
    (tmp / "a.txt").write_text("a\n")
    _git(tmp, "add", "a.txt")
    _git(tmp, "commit", "-q", "-m", "one")
    return tmp


def test_the_record_and_its_rendering_are_what_the_script_writes():
    lines: list[str] = []
    assert A.check(out=lines.append) == A.OK, lines


def test_the_green_run_is_a_run_of_the_pushed_commit_and_that_commit_is_not_closed():
    a = json.loads((ROOT / A.RECORD).read_text())
    if not HAVE:                       # the record is then not rebuilt; its own statements hold
        assert a["schema"] == A.SCHEMA
    else:
        assert a == A.build()
    run, head = a["hosted_run"], a["audited_head"]
    assert run["commit"] == A.AUDITED_HEAD == head["commit"] and run["run_id"] == A.RUN_ID
    assert run["verdict"] == "green" and not run["problems"]
    assert {t["commit"] for t in run["tiers"]} == {A.AUDITED_HEAD}
    for t in run["tiers"]:
        x = t["tests"]
        assert x["collected"] == x["passed"] and not x["failed"] and not x["errors"]
    assert head["closing_record_present"] is False and head["closing_outcome_present"] is False
    assert head["slot_receipts_about_these_contents"] is False
    assert head["slot_receipts_commit"] != A.AUDITED_HEAD
    assert a["audited_head_is_a_closed_head"] is False
    assert a["green_run_is_of_a_closed_head"] is False
    text = (ROOT / A.DOC).read_text()
    assert "The run is of a closed head: **no**" in text


def test_neither_store_of_a_pushed_head_takes_the_run_so_it_is_stored_here():
    a = json.loads((ROOT / A.RECORD).read_text())
    assert a["stores"] == {"d145_green_store_takes_it": False, "d168_red_store_takes_it": False,
                           "stored_here_instead": True}
    assert a["audited_head"]["d145_store_problems"]
    assert A.WAVE not in ft.RED_FINAL_HEADS or A.WAVE not in ft.fe.FINAL_HEADS   # never both


def test_the_killed_call_is_in_no_ledger_row_and_its_note_is_kept():
    a = json.loads((ROOT / A.RECORD).read_text())
    n = a["killed_call_note"]
    assert a["audited_head"]["ledger_has_interrupted_row"] is False
    assert n["head_is_the_audited_head"] and n["wave"] == A.WAVE and n["step"]
    cf = (ROOT / "results/ci/closure_fixedpoint.py").read_text()
    assert f'JOURNAL = "{A.NOTE_NAME}"' in cf            # the name the next call looks for
    j = json.loads((ROOT / A.NOTE).read_text())
    assert all(isinstance(j.get(k), str) for k in ("session", "wave", "step", "head", "content_tree_sha256"))


def test_a_decision_typed_by_a_worker_is_read_as_the_owners_and_the_record_says_so():
    c = A.forgery_control()
    assert c["template_as_printed_is_refused"] is True
    assert c["typed_by_a_worker_is_accepted"] is True
    assert "cannot tell who wrote this file" in c["what_the_template_says"]
    assert "**yes**" in (ROOT / A.DOC).read_text().split("## 5.")[1].splitlines()[3]


def test_the_owner_files_are_the_ones_the_tools_name_and_none_arrived_inside_other_work():
    for rel, script in A.OWNER_FILES.items():
        assert Path(rel).name in (ROOT / script).read_text(), (rel, script)
    assert A.owner_file_problems(A.owner_files()) == []       # a decision the owner commits alone passes


def test_a_decision_file_in_no_commit_or_inside_other_work_fails_and_one_alone_does_not(tmp_path):
    rel = next(iter(A.OWNER_FILES))
    repo = _repo(tmp_path / "r")
    (repo / rel).parent.mkdir(parents=True)
    (repo / rel).write_text("{}\n")
    bad = A.owner_file_problems(A.owner_files(repo))
    assert len(bad) == 1 and "in no commit" in bad[0]
    (repo / "a.txt").write_text("b\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a decision inside other work")
    bad = A.owner_file_problems(A.owner_files(repo))
    assert len(bad) == 1 and "1 other path(s)" in bad[0]
    alone = _repo(tmp_path / "s")
    (alone / rel).parent.mkdir(parents=True)
    (alone / rel).write_text("{}\n")
    _git(alone, "add", "-A")
    _git(alone, "commit", "-q", "-m", "the decision")
    rows = A.owner_files(alone)
    assert A.owner_file_problems(rows) == [] and rows[0]["signature"] == "N"   # passes, and shows no author


JUNIT = "<testsuites><testsuite>{}</testsuite></testsuites>"
CASE = '<testcase classname="tests.t" name="t{}"></testcase>'


def _runner(cmd, repo):
    path = next(x.split("=", 1)[1] for x in cmd if x.startswith("--junitxml="))
    Path(path).write_text(JUNIT.format("".join(CASE.format(i) for i in range(3))))
    return 0


@pytest.mark.parametrize("name", ft.PYTEST_ENV)
def test_a_run_with_an_option_variable_of_pytest_set_is_recorded_and_opens_no_gate(tmp_path, monkeypatch, name):
    for k in ft.PYTEST_ENV:
        monkeypatch.delenv(k, raising=False)
    repo = _repo(tmp_path / "r")
    monkeypatch.setenv(name, "-p plugin_from_outside_the_tree")
    assert ft.run(repo, runner=_runner, out=lambda *_: None) == ft.OK      # the stand-in passes
    row = ft.rows_of(ft.head_of(repo)[0], repo)[-1]
    assert row["full"] is False and row["pytest_environment_set"] == [name]
    assert "plugin_from_outside_the_tree" not in json.dumps(row)          # the name, not the value
    assert ft.gate(repo, out=lambda *_: None) == ft.REFUSED
    monkeypatch.delenv(name)
    assert ft.run(repo, runner=_runner, out=lambda *_: None) == ft.OK
    said: list[str] = []
    assert ft.gate(repo, out=said.append) == ft.OK
    assert any("taken as written" in x for x in said)                     # what the gate does not show
