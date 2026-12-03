"""results/ci/closure_fixedpoint.py resumed after a call that was killed inside `local_receipt`
(wave 12): what the call that resumes inherits, and what it must not make of it.

The wave-11 closing run stopped there. Each case is made in a scratch repository with the
commands of the order replaced by stand-ins (the World of tests/test_closure_fixedpoint.py),
and the call is ended by the kernel (SIGKILL) in a second process, at one of four points of
the step. Where the script as wave 11 left it closed the head with nothing said, the test
first switches the repair off and asserts that, as a control that the test can see it. The
last tests are of `final_head_tests.py gate` at the head a resumed walk produces. None of
this shows that a real closing run passes: no receipt was run, fetched or committed here.
"""
from __future__ import annotations

import json
import signal
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import release_ordering as ro
from test_closure_fixedpoint import (
    BRANCH,
    LEDGER,
    ME,
    OUTCOME,
    REGISTRY_TEXT,
    REPORT,
    WAVE,
    FWorld,
    checked,
    events,
    fx,
    go,
    head,
    rows,
    run,
)
from test_final_head_tests import _gate, _repo, _run, _runner, ft
from test_release_ordering import commit, source, write  # noqa: F401  (source: fixture)
from test_release_packaging import g

rb, ci, CI = fx.rb, fx.ci, fx.CI
RECEIPT, RECORD = ci.RECEIPT, rb.fc.RECORD
FRESH = "make fresh-receipt"
CUT = '{"commit": "'                                        # a receipt the kill cut short


@pytest.fixture
def world(source):  # noqa: F811
    """The scratch repository of tests/test_closure_fixedpoint.py, made the same way."""
    repo, _ = source
    g(repo, "config", "user.name", "t")
    g(repo, "config", "user.email", "t" + "@example.invalid")
    write(repo, fx.REGISTRY, REGISTRY_TEXT)
    write(repo, REPORT, "# report\n\n" + fx.stanza(WAVE) + "\n")
    commit(repo, "source: the report with the stanza; the registry")
    return FWorld(repo)


def stops(w) -> list[dict]:
    return [r for r in rows(w) if r["event"] == "call_stopped"]


def journal(repo: Path) -> Path:
    return fx.common_dir(repo) / fx.JOURNAL


def sha_of(repo: Path, rel: str) -> str:
    return fx.sha256((repo / rel).read_bytes())


DRIVER = """
import os, signal, sys
sys.path.insert(0, {tests!r}); sys.path.insert(0, {scripts!r})
from test_closure_fixedpoint import BRANCH, ME, WAVE, FWorld, fx
from test_closure_runbook import receipt
from test_release_ordering import write
from pathlib import Path

MODE = {mode!r}

class Killed(FWorld):
    def run(self, cmd, repo):
        if cmd[:2] == ["make", "fresh-receipt"]:
            if MODE == "after":                             # the command ended; the call did not
                super().run(cmd, repo)
            elif MODE == "half":                            # the receipt is written, its record is not
                write(repo, fx.ci.RECEIPT, receipt(repo, "full"))
            elif MODE == "cut":                             # the receipt is opened and not finished
                (repo / fx.ci.RECEIPT).write_text({cut!r})
            os.kill(os.getpid(), signal.SIGKILL)            # the kernel ends the call inside the step
        return super().run(cmd, repo)

w = Killed(Path({repo!r}))
sys.exit(fx.advance(w.repo, WAVE, BRANCH, session=ME, execute=True, push=True, env={{"GITHUB_TOKEN": "x"}},
                    remote_head=w.remote_head, runner=w.run, out=lambda s: None))
"""


def killed_in_local_receipt(w, mode: str) -> dict:
    """A second process walks the order from the start and is killed (SIGKILL) while the
    command of `local_receipt` runs. Returns what it left in the git directory."""
    p = subprocess.run([sys.executable, "-B", "-c", DRIVER.format(
        tests=str(ROOT / "tests"), scripts=str(ROOT / "scripts"), repo=str(w.repo), mode=mode, cut=CUT)],
        cwd=w.repo, capture_output=True, check=False)
    assert p.returncode == -signal.SIGKILL, p.stderr.decode()[-2000:]
    w.remote = head(w.repo)                                  # what the dead call pushed: the entry commit
    left = json.loads(journal(w.repo).read_text())
    assert (left["step"], left["walk"], left["session"], left["wave"]) == ("local_receipt", 1, ME, WAVE)
    assert left["head"] == head(w.repo) and stops(w) == []   # the dead call wrote no row
    assert events(w) == ["walk_open", "pushed_head_entry"]
    return left


# ---------------------------------------------------------------- the wave-11 case: nothing left

def test_a_call_killed_before_the_receipt_was_written_is_a_row_and_the_step_is_run_again(world):
    repo = world.repo
    left = killed_in_local_receipt(world, "before")
    assert rb.dirty(repo) == [] and not (repo / RECEIPT).exists()
    assert go(world)[0] == fx.OPEN and checked(world)[0] == fx.OPEN and journal(repo).exists()
    world.hosted_pending = True                              # the hosted run has not ended yet
    rc, out = run(world)
    assert rc == fx.BLOCKED and "did not end; recorded: row" in out
    [stop] = stops(world)
    assert (stop["kind"], stop["step"], stop["head"], stop["left_in_slot"]) == (
        "interrupted", "local_receipt", left["head"], [])
    assert world.calls.count(FRESH) == 1                     # run again by this call, once
    # the half-replaced slot is in no commit, and the walk is not recorded as closed
    assert rb.committed(repo, RECEIPT) is None and RECEIPT in rb.dirty(repo)
    assert "receipts_closed" not in events(world) and not (repo / OUTCOME).exists()
    assert checked(world)[0] == fx.OPEN
    world.hosted_pending = False
    rc, out = run(world)
    assert rc == fx.OK, out
    assert world.calls.count(FRESH) == 1                     # a receipt that holds is not run twice
    assert events(world) == ["walk_open", "pushed_head_entry", "call_stopped", "receipts_closed"]
    text = (repo / OUTCOME).read_text()
    assert "step `local_receipt`: the call did not end; found by a later call at" in text
    assert "  - it left no receipt, record or observation of the slot changed." in text
    assert fx.render_outcome(WAVE, rows(world)) == text and checked(world)[0] == fx.OK
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    assert run(world)[0] == fx.OK                            # the fixed point: nothing more
    assert (head(repo), (repo / LEDGER).read_bytes(), journal(repo).exists()) == (at, ledger, False)


# ---------------------------------------------------------------- a receipt the dead call left

def test_reproduction_the_receipt_of_a_dead_call_closed_the_head_and_no_file_said_whose_it_was(world, monkeypatch):
    repo = world.repo
    killed_in_local_receipt(world, "after")
    was = sha_of(repo, RECEIPT)
    monkeypatch.setattr(fx, "left_in_slot", lambda *a, **k: ([], []))   # the script as wave 11 left it:
    monkeypatch.setattr(fx, "render_left", lambda *a, **k: [])          # paths in a sentence, no bytes
    rc, _ = run(world)
    assert rc == fx.OK and FRESH not in world.calls          # the step held on what the dead call left
    assert rows(world)[-1]["files"][RECEIPT] == was          # and that file is the closing receipt
    [stop] = stops(world)
    assert any("it left uncommitted: " in x and RECEIPT in x for x in stop["reason"])
    text = (repo / OUTCOME).read_text()
    assert text.count(was) == 1 and "left in the slot" not in text      # named once, as a receipt of the set
    assert not list((repo / CI / "walks").rglob("interrupted-*"))


def test_a_receipt_the_dead_call_left_is_named_by_its_bytes_kept_and_said_to_be_the_closing_one(world):
    repo = world.repo
    killed_in_local_receipt(world, "after")
    was, was_record = sha_of(repo, RECEIPT), sha_of(repo, RECORD)
    rc, out = run(world)
    assert rc == fx.OK, out
    assert FRESH not in world.calls                          # judged by the step, as any receipt is
    [stop] = stops(world)
    left = {e["path"]: e for e in stop["left_in_slot"]}
    assert set(left) == {RECEIPT, RECORD}
    assert (left[RECEIPT]["sha256"], left[RECORD]["sha256"]) == (was, was_record)
    for e in left.values():
        assert e["copy"].startswith(fx.left_dir(WAVE, 1, "local_receipt"))
        assert fx.sha256(rb.committed(repo, e["copy"])) == e["sha256"]   # committed, byte for byte
    assert rows(world)[-1]["files"][RECEIPT] == was
    text = (repo / OUTCOME).read_text()
    assert f"  - left in the slot: `{RECEIPT}`, SHA-256 `{was}`" in text
    assert text.count("The receipt set below names these bytes: the file the dead call left was kept") == 1
    assert f"`{RECORD}`, SHA-256 `{was_record}`" in text and "Not a file the receipt set below names" in text
    assert str(repo.resolve()) not in json.dumps(stop) and checked(world)[0] == fx.OK
    # negative control: the copy cannot be taken back by a commit
    at = head(repo)
    g(repo, "rm", "-q", left[RECEIPT]["copy"])
    commit(repo, "results/ci: tidied")
    rc, out = checked(world)
    assert rc == fx.OPEN and "names what an interrupted call left" in out and "which is not committed" in out
    assert run(world)[0] == fx.REFUSED
    g(repo, "reset", "-q", "--hard", at)
    # negative control: a row that points its copy elsewhere, or is not in the form of a row
    moved = {**stop, "left_in_slot": [{**left[RECEIPT], "copy": f"{CI}walks/{WAVE}/elsewhere.json"}]}
    assert any("not where the script puts" in x for x in fx.evidence_problems(repo, WAVE, [moved]))
    assert not fx._left_ok({**stop, "left_in_slot": [{"path": RECEIPT}]})
    assert not fx._left_ok({**stop, "kind": "refused"}) and not fx._left_ok({**stop, "carried": True})
    assert fx._left_ok(stop) and fx._left_ok({k: v for k, v in stop.items() if k != "left_in_slot"})


def test_a_receipt_without_its_record_is_run_again_and_the_bytes_it_had_are_kept_and_named(world):
    repo = world.repo
    killed_in_local_receipt(world, "half")
    was = sha_of(repo, RECEIPT)
    assert not (repo / RECORD).exists()
    rc, out = run(world)
    assert rc == fx.OK, out
    assert world.calls.count(FRESH) == 1                     # the step did not hold on half a run
    [stop] = stops(world)
    [e] = stop["left_in_slot"]
    assert (e["path"], e["sha256"]) == (RECEIPT, was)
    assert fx.sha256(rb.committed(repo, e["copy"])) == was   # the bytes are kept though the slot moved on
    now = rows(world)[-1]["files"][RECEIPT]
    assert now != was and now == sha_of(repo, RECEIPT)
    text = (repo / OUTCOME).read_text()
    assert f"  - left in the slot: `{RECEIPT}`, SHA-256 `{was}`" in text
    assert ("The receipt set below names other bytes: the file was replaced after the call, and these "
            "bytes are a receipt of no head.") in text
    assert "the file the dead call left was kept" not in text and checked(world)[0] == fx.OK


def test_a_receipt_cut_short_is_refused_by_name_kept_and_never_judged_or_restored(world, monkeypatch):
    repo = world.repo
    killed_in_local_receipt(world, "cut")
    was = fx.sha256(CUT.encode())
    with monkeypatch.context() as m:                         # the script as wave 11 left it
        m.setattr(fx, "slot_unreadable", lambda *a, **k: [])
        with pytest.raises(ValueError):                      # a traceback: no state, no sentence
            fx.state(repo, WAVE, BRANCH, remote_head=world.remote_head)
    rc, out = go(world)
    assert rc == fx.REFUSED and f"{RECEIPT} in the working tree is not a JSON object" in out
    assert "a call with --apply records what an interrupted call left" in out
    rc, out = checked(world)
    assert rc == fx.OPEN and "is not a JSON object" in out
    at = head(repo)
    rc, out = run(world)
    assert rc == fx.REFUSED and "did not end; recorded: row" in out
    assert "not a ledger row: the state could not be read and no step of this call had run" in out
    assert world.calls == []                                 # nothing was run on a state that is none
    [stop] = stops(world)
    [e] = stop["left_in_slot"]
    assert (e["path"], e["sha256"], e["bytes"]) == (RECEIPT, was, len(CUT))
    assert rb.committed(repo, e["copy"]) == CUT.encode()
    assert (repo / RECEIPT).read_text() == CUT               # the script restored nothing
    assert len(ro.git("rev-list", f"{at}..HEAD", repo=repo).split()) == 1 and not journal(repo).exists()
    rc, out = run(world)                                     # the same refusal, and no second row
    assert rc == fx.REFUSED and f"its bytes are kept as `{e['copy']}`" in out and len(stops(world)) == 1
    (repo / RECEIPT).unlink()                                # what the refusal says to do (not committed)
    rc, out = run(world)
    assert rc == fx.OK, out
    assert world.calls.count(FRESH) == 1
    text = (repo / OUTCOME).read_text()
    assert f"SHA-256 `{was}`" in text and "these bytes are a receipt of no head" in text
    assert rows(world)[-1]["files"][RECEIPT] != was and checked(world)[0] == fx.OK


# ---------------------------------------------------------------- resumed in another clone

def cloned(w, tmp_path: Path, name: str) -> FWorld:
    """A second clone of the scratch repository as the dead call left it; origin is where it was."""
    there = tmp_path / name
    subprocess.run(["git", "clone", "-q", str(w.repo), str(there)], check=True, capture_output=True)
    g(there, "config", "user.name", "t")
    g(there, "config", "user.email", "t" + "@example.invalid")
    assert ro.git("rev-parse", "--abbrev-ref", "HEAD", repo=there) == BRANCH and head(there) == head(w.repo)
    w2 = FWorld(there)
    w2.remote = w.remote
    return w2


def test_reproduction_a_resume_in_another_clone_closed_the_walk_with_no_row_of_the_dead_call(world, tmp_path):
    killed_in_local_receipt(world, "before")
    other = cloned(world, tmp_path, "other")
    assert not journal(other.repo).exists()                  # the file is of the clone the call ran in
    rc, out = run(other)
    assert rc == fx.OK and "did not end" not in out
    assert events(other) == ["walk_open", "pushed_head_entry", "receipts_closed"]
    assert "Stopped calls" not in (other.repo / OUTCOME).read_text()   # a call was killed in this walk
    assert checked(other)[0] == fx.OK and journal(world.repo).exists()


def test_the_file_of_a_dead_call_is_carried_from_its_clone_and_is_a_row_that_says_so(world, tmp_path):
    left = killed_in_local_receipt(world, "after")           # it left a receipt there, which stays there
    src, raw = journal(world.repo), journal(world.repo).read_bytes()
    other = cloned(world, tmp_path, "other")
    repo = other.repo
    rc, out = go(other, found_journal=src)                   # a dry run makes no row
    assert rc == fx.REFUSED and "needs `run --apply --session NAME`" in out
    rc, out = run(other, found_journal=src)
    assert rc == fx.OK, out
    assert f"entered step `local_receipt` of wave {WAVE} at {left['head'][:12]} in another clone" in out
    assert "recorded: row" in out and "carried" in out
    [stop] = stops(other)
    assert (stop["kind"], stop["step"], stop["head"], stop["walk"]) == ("interrupted", "local_receipt", left["head"], 1)
    assert stop["carried"] is True and stop["left_in_slot"] is None
    assert stop["content_tree_sha256"] == left["content_tree_sha256"]
    assert str(tmp_path) not in json.dumps(stop) and str(world.repo) not in json.dumps(stop)
    assert other.calls.count(FRESH) == 1                     # the receipt of that clone is not this clone's
    assert events(other) == ["walk_open", "pushed_head_entry", "call_stopped", "receipts_closed"]
    text = (repo / OUTCOME).read_text()
    assert "Calls that stopped inside a walk with no failed command: 1." in text
    assert "carried from another clone by hand (`--found-journal`)" in text
    assert "is not known to the ledger" in text and "left in the slot:" not in text
    assert checked(other)[0] == fx.OK and src.read_bytes() == raw       # read, never written
    assert not journal(repo).exists()
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    rc, out = run(other, found_journal=src)                  # carried again: one row per dead call
    assert rc == fx.OK and "already in the ledger" in out
    assert (head(repo), (repo / LEDGER).read_bytes()) == (at, ledger)


def test_negative_control_a_carried_file_that_git_does_not_hold_is_refused_and_nothing_runs(world, tmp_path):
    left = killed_in_local_receipt(world, "before")
    other = cloned(world, tmp_path, "other")
    repo, f = other.repo, tmp_path / "typed.json"
    orphan = ro.git("commit-tree", "HEAD^{tree}", "-m", "no parent", repo=repo)   # a commit, in no history
    g(repo, "update-ref", "refs/heads/side", orphan)
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    cases = [
        ("{", "cannot be read as JSON"),
        (json.dumps({**left, "wave": "w7"}), "is of wave w7, not of wave"),
        (json.dumps({**left, "note": "typed"}), "is not what a call of this script leaves"),
        (json.dumps({k: v for k, v in left.items() if k != "walk"}), "is not what a call of this script leaves"),
        (json.dumps({**left, "step": "walk"}), "is not a step inside a walk"),
        (json.dumps({**left, "step": "make it green"}), "is not a step inside a walk"),
        (json.dumps({**left, "session": "Not A Name"}), "is not a step inside a walk"),
        (json.dumps({**left, "head": "a" * 40}), "is not a commit in the history of HEAD here"),
        (json.dumps({**left, "head": orphan}), "is not a commit in the history of HEAD here"),
        (json.dumps({**left, "content_tree_sha256": "0" * 64}), "the contents the file names are not those of"),
        (json.dumps({**left, "walk": 2}), "is of walk 2 and the ledger here is at walk 1"),
    ]
    for text, said in cases:
        f.write_text(text)
        rc, out = run(other, found_journal=f)
        assert rc == fx.REFUSED and said in out, (said, out)
        assert "nothing was run" in out and other.calls == []
        assert (head(repo), (repo / LEDGER).read_bytes(), rb.dirty(repo)) == (at, ledger, [])
    rc, out = run(other, found_journal=tmp_path / "absent.json")
    assert rc == fx.REFUSED and "cannot be read as JSON" in out
    # a clone that holds the file of a call of its own: that one is this clone's to find
    f.write_text(json.dumps(left))
    journal(repo).write_text(json.dumps(left))
    for path, said in ((journal(repo), "names the file of this clone"), (f, "a call of its own that did not end")):
        rc, out = run(other, found_journal=path)
        assert rc == fx.REFUSED and said in out and other.calls == []
    assert (head(repo), (repo / LEDGER).read_bytes()) == (at, ledger) and journal(repo).exists()
    # an uncommitted change in the tree: the row is not committed beside it
    journal(repo).unlink()
    write(repo, "docs/x.md", "typed\n")
    rc, out = run(other, found_journal=f)
    assert rc == fx.REFUSED and "commits its own paths only" in out
    assert (head(repo), (repo / LEDGER).read_bytes()) == (at, ledger)
    assert fx.read_lease(repo)["session"] == ME               # the refusals left the lease with the session


# ---------------------------------------------------------------- the last commit and its test run

def test_a_run_of_the_head_before_the_row_of_the_dead_call_says_nothing_of_the_head_after_it(tmp_path):
    """The row of a dead call is a commit under results/ci/: the contents the receipts are
    about do not move, and the commit a run of the suite names does."""
    repo = _repo(tmp_path)
    assert _run(repo, runner=_runner())[0] == ft.OK and _gate(repo)[0] == ft.OK
    before, content = ft.head_of(repo)[0], ft.content_tree_sha256("HEAD", repo)
    (repo / "results/ci/ledger.jsonl").write_text('{"event":"call_stopped"}\n')
    for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid",
                                 "commit", "-qm", "a row"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    assert ft.content_tree_sha256("HEAD", repo) == content and ft.head_of(repo)[0] != before
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "no full run of the test tier" in lines[0]
    assert len(ft.rows_of(before, repo)) == 1                # the green row is there, and is of another commit


def test_a_run_of_the_suite_that_was_killed_is_no_row_and_a_row_cut_short_closes_the_gate(tmp_path):
    repo = _repo(tmp_path)
    commit_id = ft.head_of(repo)[0]
    green = _runner()

    def dies(cmd, where):
        green(cmd, where)                                    # the report is written, the row is not
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        _run(repo, runner=dies)
    assert ft.rows_of(commit_id, repo) == [] and (ft.local_dir(repo) / f"{commit_id}.junit.xml").is_file()
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "no full run of the test tier" in lines[0]   # a report is not a row
    assert _run(repo, runner=_runner())[0] == ft.OK and _gate(repo)[0] == ft.OK
    # a later run whose row was cut short: its verdict is not known, and the green row before it
    # does not speak for it
    f = ft.local_dir(repo) / f"{commit_id}.jsonl"
    whole = f.read_bytes()
    f.write_bytes(whole + b'{"schema": "malha-final-head-test-run/1", "full": true, "verd')
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "holds a line that is not a row" in lines[0] and len(lines) == 1
    f.write_bytes(whole + b"[]\n")                           # JSON, and not a row
    assert _gate(repo)[0] == ft.REFUSED
    f.write_bytes(whole)
    assert _gate(repo)[0] == ft.OK


# ---------------------------------------------------------------- what is committed stays as it is

def test_the_committed_ledgers_read_as_before_and_the_runbook_says_what_a_resumed_call_inherits():
    for wave in ("w9", "w10", "w11"):
        got, bad = fx.read_ledger(ROOT, wave)
        assert bad == [] and got, (wave, bad)
        # rows of before wave 12. The wave-11 ledger went on in wave 12 (D186): its first three
        # rows are the ones written before, and they are held as they were; of the later rows,
        # the only one that says `carried` is the call killed in the wave-11 clone (walk 1)
        before = got[:3] if wave == "w11" else got
        assert len(before) == 3 or wave != "w11"
        assert all("left_in_slot" not in r and "carried" not in r for r in before)
        assert all(fx.render_left(r, got, None) == [] for r in before if r["event"] == "call_stopped")
        later = [r for r in got[len(before):] if "carried" in r]
        assert all(r["event"] == "call_stopped" and r["walk"] == 1 and r["carried"] is True
                   and r["left_in_slot"] is None for r in later) and len(later) <= 1
        assert fx.evidence_problems(ROOT, wave, got) == []
    for wave in ("w9", "w10"):
        in_head = [json.loads(x) for x in rb.committed(ROOT, fx.ledger_path(wave)).decode().splitlines()]
        assert fx.render_outcome(wave, in_head) == rb.committed(ROOT, fx.outcome_path(wave)).decode()
    assert fx.slot_unreadable(ROOT, "w11") == []
    assert set(fx.SLOT_FILES) == {*ci.RECEIPTS, ci.OBSERVATION, RECORD}
    doc = (ROOT / "docs/CLOSURE_FIXEDPOINT_RUNBOOK.md").read_text()
    for needle in ("--found-journal", "left_in_slot", "interrupted-<step>", "is not a JSON object", "D177"):
        assert needle in doc, needle
    src = (ROOT / "results/ci/closure_fixedpoint.py").read_text()
    assert "--force" not in src and 'push", "-f' not in src and "+HEAD" not in src
    assert "checkout" not in src.split("def left_in_slot")[1].split("def state_read_stop")[0].replace(
        "git checkout -- {rel}", "")                         # what records a dead call restores nothing
