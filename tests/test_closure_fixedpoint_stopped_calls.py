"""results/ci/closure_fixedpoint.py attacked where a stop, a failure or a refusal could be
taken back after it was written, or never written at all (wave 11).

Each attack is made in a scratch repository, with the commands of the order replaced by
stand-ins (the World of tests/test_closure_fixedpoint.py). Where the script as wave 10
left it let the attack through, the test first switches the repair off and asserts that
the head closed with nothing said, as a control that the test can see the laundering;
then it shows the same sequence refused or recorded. One call is ended by the kernel
(SIGKILL) in a second process. None of this shows that a real closing run passes: no
receipt was run, fetched or committed for these tests.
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
    LEDGER,
    ME,
    OUTCOME,
    PUSH,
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
    st,
)
from test_release_ordering import commit, source, write  # noqa: F401  (source: fixture)
from test_release_packaging import g

rb, ci, CI = fx.rb, fx.ci, fx.CI
def NONE(*a, **k):  # a repair switched off
    return []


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


def rechained(kept: list[dict]) -> bytes:
    """What a hand makes of a ledger after taking rows out: a whole chain over the rest."""
    out, prev = [], fx.ZERO
    for n, r in enumerate(kept, 1):
        line = fx.canonical({**r, "seq": n, "prev": prev})
        prev = fx.sha256(line.encode())
        out.append(line)
    return ("\n".join(out) + "\n").encode()


def ledger_step(w) -> list[str]:
    return next(x for x in st(w)["steps"] if x["id"] == "ledger")["problems"]


def journal(w) -> Path:
    return fx.common_dir(w.repo) / fx.JOURNAL


def refused_once(w) -> dict:
    """A walk under way with one refusal in it (a registry typed by hand), and the cause removed."""
    repo = w.repo
    for _ in range(3):
        go(w, execute=True)                                            # the walk row and steps 1 to 3
    literal = '{{"w7": "{}", "w10": "{}"}}'.format("a" * 40, "a" * 40)
    write(repo, fx.REGISTRY, REGISTRY_TEXT.replace("{}", literal))
    commit(repo, "results/ci: a registry typed by hand")
    rc, out = run(w)
    assert rc == fx.REFUSED and "recorded: row" in out
    [stop] = stops(w)
    write(repo, fx.REGISTRY, REGISTRY_TEXT)
    commit(repo, "results/ci: the registry, repaired")
    return stop


# ---------------------------------------------------------------- a stop taken back by a commit

def test_reproduction_a_commit_that_drops_the_stop_row_closed_the_head_with_no_stop_named(world, monkeypatch):
    repo = world.repo
    stop = refused_once(world)
    (repo / LEDGER).write_bytes(rechained([r for r in rows(world) if r["event"] != "call_stopped"]))
    assert fx.read_ledger(repo, WAVE)[1]                               # not a prefix of the commit under it
    commit(repo, "results/ci: the ledger, tidied")
    assert fx.read_ledger(repo, WAVE) == (rows(world), [])             # and whole once the tidying is that commit
    monkeypatch.setattr(fx, "history_problems", NONE)                  # the script as wave 10 left it
    rc, out = run(world)
    assert rc == fx.OK and checked(world)[0] == fx.OK
    assert events(world) == ["walk_open", "pushed_head_entry", "receipts_closed"]
    text = (repo / OUTCOME).read_text()
    assert "Stopped calls" not in text and "Calls that stopped" not in text
    assert stop["reason"][0] not in text                               # laundered: a closed head, no stop
    # the same head, read with the history: not a fixed point, and nothing more is run on it
    monkeypatch.undo()
    rc, out = checked(world)
    assert rc == fx.OPEN and "`ledger`" in out and "is not a prefix of the committed ledger" in out
    assert "a row was dropped or rewritten by a commit" in out
    n, at = len(world.calls), head(repo)
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `ledger`" in out
    assert "not a ledger row: the call stopped before a walk was entered" in out
    assert (len(world.calls), head(repo), rb.dirty(repo)) == (n, at, [])


def test_the_stop_row_cannot_be_dropped_edited_or_deleted_with_its_ledger_by_a_commit(world):
    repo = world.repo
    stop = refused_once(world)
    at, n = head(repo), len(world.calls)
    kept = rows(world)
    softened = [{**r, "reason": ["a note"]} if r["seq"] == stop["seq"] else r for r in kept]
    for what, said in ((rechained([r for r in kept if r["seq"] != stop["seq"]]), "is not a prefix of the committed ledger"),
                       (rechained(softened), "is not a prefix of the committed ledger"),
                       (None, "removed the ledger")):
        if what is None:
            g(repo, "rm", "-q", LEDGER)
        else:
            (repo / LEDGER).write_bytes(what)
        commit(repo, "results/ci: the ledger, by hand")
        assert any(said in x for x in ledger_step(world)), (said, ledger_step(world))
        rc, out = checked(world)                                       # read only: the lease saw `at` last
        assert rc == fx.OPEN and "`ledger`" in out and len(world.calls) == n
        g(repo, "reset", "-q", "--hard", at)
    # a ledger deleted and begun again is still held to what the history holds
    g(repo, "rm", "-q", LEDGER)
    commit(repo, "results/ci: the ledger removed")
    (repo / LEDGER).parent.mkdir(parents=True, exist_ok=True)
    (repo / LEDGER).write_bytes(rechained([kept[0]]))
    commit(repo, "results/ci: a new ledger")
    bad = ledger_step(world)
    assert any("removed the ledger" in x for x in bad) and any("is not a prefix" in x for x in bad)
    g(repo, "reset", "-q", "--hard", at)
    # untouched, the walk closes and the outcome names the stop
    assert ledger_step(world) == []
    rc, out = run(world)
    assert rc == fx.OK, out
    assert stop["reason"][0] in (repo / OUTCOME).read_text() and checked(world)[0] == fx.OK


def test_negative_control_a_row_of_no_known_event_or_without_its_fields_breaks_the_ledger(world):
    world.red.add("make release-close")
    assert run(world)[0] == fx.REFUSED                                 # a `step_failed` row to start from
    world.red.clear()
    assert run(world)[0] == fx.OK
    repo, p = world.repo, world.repo / LEDGER
    kept, got = p.read_bytes(), rows(world)
    fail = next(r for r in got if r["event"] == "step_failed")
    closed = got[-1]
    assert closed["event"] == "receipts_closed"
    tip = {"seq": len(got) + 1, "prev": fx.sha256(fx.canonical(got[-1]).encode())}
    stop = {**fail, **tip, "event": "call_stopped", "walk": 1, "step": "outcome", "kind": "refused",
            "reason": ["x"], "reason_key_sha256": "0" * 64}
    for row, said in (({**stop, "event": "call_noted"}, "no event of a ledger"),
                      ({**stop, "event": "note"}, "no event of a ledger"),
                      ({**stop, "kind": "noted"}, "does not say what stopped"),
                      ({**fail, **tip, "command": "make x"}, "does not say what failed"),
                      ({**fail, **tip, "exit_code": "0"}, "does not say what failed"),
                      ({**fail, **tip, "evidence": [{"path": "x"}]}, "does not say what failed"),
                      ({k: v for k, v in {**fail, **tip}.items() if k != "hosted_runs"}, "does not say what failed"),
                      ({**closed, **tip, "files": []}, "does not name the files")):
        p.write_bytes(kept + (fx.canonical(row) + "\n").encode())
        bad = fx.read_ledger(repo, WAVE)[1]
        assert any(said in x for x in bad), (said, bad)
        assert checked(world)[0] == fx.OPEN
    for kind in fx.STOP_KINDS:                                         # each kind the script writes is a row
        p.write_bytes(kept + (fx.canonical({**stop, "kind": kind}) + "\n").encode())
        assert fx.read_ledger(repo, WAVE)[1] == []
    p.write_bytes(kept)
    assert checked(world)[0] == fx.OK
    assert {r["event"] for r in got} <= set(fx.EVENTS)


# ---------------------------------------------------------------- failed evidence taken back

def test_failed_evidence_removed_or_replaced_by_a_commit_is_refused(world, monkeypatch):
    repo = world.repo
    world.red_receipt = True
    assert run(world)[0] == fx.REFUSED
    fail = rows(world)[-1]
    [ev] = fail["evidence"]
    (repo / ci.RECEIPT).unlink()                                       # the slot file the failed command left
    at = head(repo)
    assert ledger_step(world) == []
    g(repo, "rm", "-q", ev["copy"])
    commit(repo, "results/ci: tidy the walks directory")
    with monkeypatch.context() as m:                                   # the script as wave 10 left it
        m.setattr(fx, "evidence_problems", NONE)
        assert ledger_step(world) == [] and fx.read_ledger(repo, WAVE)[1] == []
    assert any("which is not committed" in x and ev["copy"] in x for x in ledger_step(world))
    n = len(world.calls)
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `ledger`" in out and len(world.calls) == n
    g(repo, "reset", "-q", "--hard", at)
    write(repo, ev["copy"], {"all_steps_passed": True})                # a green file where the red one was
    commit(repo, "results/ci: the evidence, replaced")
    assert any("has other bytes" in x for x in ledger_step(world))
    assert checked(world)[0] == fx.OPEN
    g(repo, "reset", "-q", "--hard", at)
    # a row that points outside the directory of its walk and step is not evidence of it
    moved = {**fail, "evidence": [{**ev, "copy": f"{CI}walks/{WAVE}/elsewhere.json"}]}
    assert any("not where the script puts" in x for x in fx.evidence_problems(repo, WAVE, [moved]))
    assert fx.evidence_problems(repo, WAVE, rows(world)) == []


# ---------------------------------------------------------------- a call that does not end

DRIVER = """
import os, signal, sys
sys.path.insert(0, {tests!r}); sys.path.insert(0, {scripts!r})
from test_closure_fixedpoint import BRANCH, ME, WAVE, FWorld, fx
from pathlib import Path

class Killed(FWorld):
    def run(self, cmd, repo):
        if cmd[:2] == ["make", "ci-fetch"]:
            os.kill(os.getpid(), signal.SIGKILL)       # the kernel ends the call inside the step
        return super().run(cmd, repo)

w = Killed(Path({repo!r}))
w.remote = {remote!r}
sys.exit(fx.advance(w.repo, WAVE, BRANCH, session=ME, execute=True, push=True, env={{"GITHUB_TOKEN": "x"}},
                    remote_head=w.remote_head, runner=w.run, out=lambda s: None))
"""


def killed_in_hosted_receipts(w) -> None:
    """A second process walks the order from where the first stopped and is killed (SIGKILL)
    while the command of `hosted_receipts` runs."""
    w.hosted_pending = True
    assert run(w)[0] == fx.BLOCKED                                     # up to the hosted receipts
    w.hosted_pending = False
    assert not journal(w).exists()                                     # a blocked call ended
    p = subprocess.run([sys.executable, "-B", "-c", DRIVER.format(
        tests=str(ROOT / "tests"), scripts=str(ROOT / "scripts"), repo=str(w.repo), remote=w.remote)],
        cwd=w.repo, capture_output=True, check=False)
    assert p.returncode == -signal.SIGKILL, p.stderr.decode()[-2000:]


def test_reproduction_a_killed_call_left_no_trace_and_the_walk_closed_as_if_it_had_not_been(world, monkeypatch):
    monkeypatch.setattr(fx, "record_interrupted", lambda *a, **k: None)  # the script as wave 10 left it
    killed_in_hosted_receipts(world)
    at, ledger = head(world.repo), (world.repo / LEDGER).read_bytes()
    rc, out = run(world)
    assert rc == fx.OK and "did not end" not in out
    assert events(world) == ["walk_open", "pushed_head_entry", "receipts_closed"]
    assert (world.repo / LEDGER).read_bytes().startswith(ledger) and at != head(world.repo)
    assert "Stopped calls" not in (world.repo / OUTCOME).read_text()   # a call was killed in this walk


def test_a_killed_call_is_a_row_written_by_the_next_call_and_the_outcome_names_it(world):
    repo = world.repo
    killed_in_hosted_receipts(world)
    left = json.loads(journal(world).read_text())
    assert (left["step"], left["walk"], left["session"], left["wave"]) == ("hosted_receipts", 1, ME, WAVE)
    assert fx.read_lease(repo)["session"] == ME and stops(world) == []  # the killed call wrote no row
    # a dry run and the check read it and write nothing
    assert go(world)[0] == fx.OPEN and checked(world)[0] == fx.OPEN and journal(world).exists()
    rc, out = run(world)
    assert rc == fx.OK, out
    assert f"a call of session `{ME}` entered step `hosted_receipts` of wave {WAVE}" in out
    assert "did not end; recorded: row" in out
    [stop] = stops(world)
    assert (stop["kind"], stop["step"], stop["walk"], stop["head"]) == ("interrupted", "hosted_receipts", 1, left["head"])
    assert stop["content_tree_sha256"] == left["content_tree_sha256"]
    assert any("it left uncommitted: " in x and ci.RECEIPT in x for x in stop["reason"])
    assert str(repo.resolve()) not in json.dumps(stop)                 # no path of this machine in a row
    assert events(world) == ["walk_open", "pushed_head_entry", "call_stopped", "receipts_closed"]
    made = ro.git("log", "--format=%s", "--", LEDGER, repo=repo).splitlines()
    assert any("did not end (interrupted)" in s for s in made)
    text = (repo / OUTCOME).read_text()
    assert "Calls that stopped inside a walk with no failed command: 1." in text
    assert "step `hosted_receipts`: the call did not end; found by a later call at" in text
    assert "wrote no row itself" in text and fx.render_outcome(WAVE, rows(world)) == text
    assert not journal(world).exists() and checked(world)[0] == fx.OK
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    assert run(world)[0] == fx.OK                                      # the fixed point: nothing more
    assert (head(repo), (repo / LEDGER).read_bytes(), journal(world).exists()) == (at, ledger, False)


def test_a_call_that_dies_between_a_row_and_its_commit_loses_neither_row(world, monkeypatch):
    repo = world.repo
    for _ in range(3):
        go(world, execute=True)
    literal = '{{"w7": "{}", "w10": "{}"}}'.format("a" * 40, "a" * 40)
    write(repo, fx.REGISTRY, REGISTRY_TEXT.replace("{}", literal))
    commit(repo, "results/ci: a registry typed by hand")
    real = fx.commit_paths

    def dies(*a, **k):
        raise KeyboardInterrupt                                        # after the row is appended, before its commit
    monkeypatch.setattr(fx, "commit_paths", dies)
    with pytest.raises(KeyboardInterrupt):
        run(world)
    monkeypatch.setattr(fx, "commit_paths", real)
    assert rb.dirty(repo) == [LEDGER] and journal(world).exists()
    assert [r["kind"] for r in stops(world)] == ["refused"]            # appended, on this machine only
    rc, out = run(world)                                               # the registry is still as typed
    assert rc == fx.REFUSED and "did not end; recorded: row" in out and "already in the ledger" in out
    assert [(r["kind"], r["step"]) for r in stops(world)] == [("refused", "pushed_head_entry"),
                                                              ("interrupted", "pushed_head_entry")]
    assert any(f"it left uncommitted: {LEDGER}" in x for x in stops(world)[1]["reason"])
    assert rb.committed(repo, LEDGER) == (repo / LEDGER).read_bytes() and rb.dirty(repo) == []
    assert not journal(world).exists()                                 # a refusal is an exit of the call


def test_negative_control_what_is_not_an_interrupted_row_and_says_so(world, monkeypatch):
    repo = world.repo
    # a call that dies while it opens the first walk: there is no walk for a row to be in
    real = fx.append

    def dies(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(fx, "append", dies)
    with pytest.raises(KeyboardInterrupt):
        run(world)
    monkeypatch.setattr(fx, "append", real)
    assert json.loads(journal(world).read_text())["step"] == "walk" and not (repo / LEDGER).exists()
    world.hosted_pending = True
    rc, out = run(world)
    assert rc == fx.BLOCKED and "no walk is open in the ledger, so it stopped before one and is not a row" in out
    assert stops(world) == [] and not journal(world).exists()          # blocked: the call ended, nothing is left
    # what a call left is of another wave, or does not say where: said, not made a row
    for text, said in ((json.dumps({"session": ME, "wave": "w7", "walk": 1, "step": "index", "head": "a" * 40,
                                    "content_tree_sha256": "0" * 64}), "not a row of the ledger of wave"),
                       ("{", "does not say where")):
        journal(world).write_text(text)
        rc, out = run(world)
        assert rc == fx.BLOCKED and said in out and stops(world) == [] and not journal(world).exists()
    # a refusal before a walk (the guards) and a second session leave nothing behind either
    journal(world).unlink(missing_ok=True)
    rc, out = run(world, session="integrator-b")
    assert rc == fx.REFUSED and not journal(world).exists()


# ---------------------------------------------------------------- a state that cannot be read

def test_a_refusal_while_the_state_is_read_after_a_step_ran_is_a_row(world, monkeypatch):
    repo, real, n = world.repo, fx.state, {"reads": 0, "fail_at": 1}

    def moving(*a, **k):
        n["reads"] += 1
        if n["reads"] == n["fail_at"]:
            raise fx.Refused("HEAD, the status, the registry or the ledger changed during each of 3 reads")
        return real(*a, **k)
    monkeypatch.setattr(fx, "state", moving)
    rc, out = run(world)                                               # the first read: no step of the call ran
    assert rc == fx.REFUSED and "no step of this call had run" in out
    assert not (repo / LEDGER).exists() and world.calls == [] and not journal(world).exists()
    n.update(reads=0, fail_at=4)                                       # read, walk, read, read, index, read
    rc, out = run(world)
    assert rc == fx.REFUSED and "recorded: row" in out
    [stop] = stops(world)
    assert (stop["step"], stop["kind"], stop["walk"]) == (fx.STATE_READ, "refused", 1)
    assert "the state could not be read after step `index` of this call ran" in stop["reason"][0]
    assert rb.committed(repo, LEDGER) == (repo / LEDGER).read_bytes() and rb.dirty(repo) == []
    monkeypatch.setattr(fx, "state", real)
    rc, out = run(world)
    assert rc == fx.OK, out
    text = (repo / OUTCOME).read_text()
    assert f"step `{fx.STATE_READ}`: refused at" in text and checked(world)[0] == fx.OK


# ---------------------------------------------------------------- a push that is not the push

class Short(FWorld):
    """`git push` exits 0 and origin ends one commit short of HEAD: a partial push, or an
    answer about origin that is older than the push."""

    short = False

    def run(self, cmd, repo) -> int:
        if self.short and cmd[0] == "git" and cmd[1] == "push":
            self.calls.append(PUSH)
            self.remote = ro.git("rev-parse", "HEAD~1", repo=repo)
            return 0
        return super().run(cmd, repo)


def test_a_push_that_exits_zero_and_leaves_origin_short_of_head_is_a_row_and_no_fixed_point(world):
    repo, w = world.repo, Short(world.repo)
    w.hosted_pending = True
    assert run(w)[0] == fx.BLOCKED
    w.hosted_pending, w.short = False, True
    rc, out = run(w)
    assert rc == fx.REFUSED and "step `tail_pushed` ran and still does not hold" in out
    [stop] = stops(w)
    assert (stop["step"], stop["kind"]) == ("tail_pushed", "not_holding_after_run")
    assert w.remote != head(repo) and checked(w)[0] == fx.OPEN
    files = {rel: fx.sha256((repo / rel).read_bytes()) for rel in ci.RECEIPTS}
    w.short = False
    rc, out = run(w)
    assert rc == fx.OK, out
    assert w.remote == head(repo) and checked(w)[0] == fx.OK
    assert files == {rel: fx.sha256((repo / rel).read_bytes()) for rel in files}  # no receipt run again
    text = (repo / OUTCOME).read_text()
    assert "step `tail_pushed`: ran and still did not hold at" in text
    assert "## Earlier receipt sets" in text and "the same files." in text       # redone, and said


# ---------------------------------------------------------------- a receipt replaced after it was recorded

def test_a_receipt_replaced_after_the_receipts_were_recorded_is_named_with_the_bytes_it_had(world, monkeypatch):
    repo = world.repo
    assert run(world)[0] == fx.OK
    first = rows(world)[-1]
    assert "Earlier receipt sets" not in (repo / OUTCOME).read_text()  # one set: rendered as before
    # a hosted receipt whose bytes no other file of the slot has
    rel = next(r for r in sorted(ci.ACTIONS_RECEIPTS.values())
               if list(first["files"].values()).count(first["files"][r]) == 1)
    was = fx.sha256((repo / rel).read_bytes())
    write(repo, rel, {**json.loads((repo / rel).read_text()), "fetched": "again"})
    commit(repo, "results/ci: a hosted receipt, fetched again by hand")
    assert checked(world)[0] == fx.OPEN
    with monkeypatch.context() as m:                                   # the script as wave 10 left it
        m.setattr(fx, "render_receipt_sets", NONE)
        rc, out = run(world)
        assert rc == fx.OK and checked(world)[0] == fx.OK
        assert was not in (repo / OUTCOME).read_text()                 # the first set is in no sentence
    rc, out = checked(world)
    assert rc == fx.OPEN and "is not the rendering of the ledger" in out
    rc, out = run(world)
    assert rc == fx.OK, out
    last = rows(world)[-1]
    assert [r["event"] for r in rows(world)].count("receipts_closed") == 2
    assert first["files"][rel] == was != last["files"][rel]
    text = (repo / OUTCOME).read_text()
    assert f"- row {first['seq']}, walk 1: superseded by row {last['seq']}; the same contents; 1 file replaced:" in text
    assert f"  - `{rel}`: was SHA-256 `{was}`" in text and checked(world)[0] == fx.OK


# ---------------------------------------------------------------- what was closed stays as it was

@pytest.mark.parametrize("wave", ["w9", "w10"])
def test_the_committed_ledgers_hold_under_the_new_checks_and_render_to_the_committed_bytes(wave):
    got, bad = fx.read_ledger(ROOT, wave)
    assert bad == [] and got and {r["event"] for r in got} <= set(fx.EVENTS)
    assert fx.evidence_problems(ROOT, wave, got) == []
    committed = subprocess.run(["git", "show", f"HEAD:{fx.outcome_path(wave)}"], cwd=ROOT, capture_output=True,
                               check=True).stdout.decode()
    in_head = [json.loads(x) for x in rb.committed(ROOT, fx.ledger_path(wave)).decode().splitlines()]
    assert fx.render_outcome(wave, in_head) == committed
    assert sum(r["event"] == "receipts_closed" for r in in_head) == 1 and "Earlier receipt sets" not in committed
    if subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True,
                      text=True, check=True).stdout.strip() == "false":
        assert fx.history_problems(ROOT, wave) == []


def test_the_runbook_and_the_script_say_what_is_and_is_not_a_row():
    doc = (ROOT / "docs/CLOSURE_FIXEDPOINT_RUNBOOK.md").read_text()
    for needle in ("interrupted", "state_read", "Earlier receipt sets", "is not a prefix", "D169"):
        assert needle in doc, needle
    assert fx.STOP_KINDS == ("refused", "not_holding_after_run", "interrupted")
    assert set(fx.BEFORE_WALK) == {"guards", "ledger", "report", "walk"}  # unchanged: no row there
    src = (ROOT / "results/ci/closure_fixedpoint.py").read_text()
    assert "--force" not in src and 'push", "-f' not in src and "+HEAD" not in src
