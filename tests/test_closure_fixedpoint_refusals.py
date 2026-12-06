"""results/ci/closure_fixedpoint.py after its first real use (the wave-9 closing run).

That run showed three things the dry-run controls of tests/test_closure_fixedpoint.py
did not: a step judged with a module older than the file the script itself had rewritten
(exit 2 at `closing_record`, "ran and still does not hold", while a fresh process read
the step as holding); `--push` given and the last two commits left on one machine; and
two refused calls that are in no row of the ledger.

Each is reproduced here in a scratch repository and then shown not to happen. A
reproduction switches the repair off (the reload, the last step of the order) and
asserts what the wave-9 run printed; it is a control that the test can see the failure.
None of this shows that a real closing run passes: no receipt was run, fetched or
committed for these tests, and the commands of the order are stand-ins, except the
closing-record command of the self-hosted repository, which is a real second process.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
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
    CALLS,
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
)
from test_release_ordering import commit, source, write  # noqa: F401  (source: fixture)
from test_release_packaging import g

rb, ci, CI = fx.rb, fx.ci, fx.CI
RECORD = rb.record_path(WAVE)
STAND_IN = '''"""a stand-in for closing_record.py: the record it renders names the entry it holds"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
WAVES = {"w17": (HERE, "HEAD", HERE / "W17_CLOSING.md")}
ARCHIVED = frozenset()
PUSHED_HEAD: dict[str, str] = {}


def moved_receipt_problems(data, repo=None):          # D190: the scratch tree holds no archive
    return []


def render(wave):
    return f"# record\\n\\npushed head: {PUSHED_HEAD.get(wave)}\\n\\n- @YES@\\n"


if __name__ == "__main__":
    WAVES["w17"][2].write_text(render("w17"))
'''.replace("@YES@", rb.YES)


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


def digest(path: Path) -> str:
    return fx.sha256(path.read_bytes())


# ---------------------------------------------------------------- the stale read

class HWorld(FWorld):
    """The closing-record command is a real second process, as it is in a closing run."""

    def run(self, cmd, repo) -> int:
        if "results/ci/closing_record.py" in cmd:
            self.calls.append(" ".join(cmd[-3:]))
            return subprocess.run([sys.executable, "-B", *cmd[1:]], cwd=repo, check=False).returncode
        return super().run(cmd, repo)


def load(repo: Path, monkeypatch):
    """The copy of the script in `repo`, as a process started there would have it."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)             # no __pycache__ in the scratch tree
    kept = list(sys.path)
    try:
        spec = importlib.util.spec_from_file_location("closure_fixedpoint_scratch",
                                                      repo / "results/ci/closure_fixedpoint.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = kept
    assert mod.ROOT == repo.resolve() and mod.rb.ROOT == repo.resolve()
    return mod


@pytest.fixture
def hosted(source, monkeypatch):  # noqa: F811
    """A scratch repository that holds the two scripts and a registry that renders: the
    runbook compares the record with the rendering only in the repository it runs from."""
    repo, _ = source
    g(repo, "config", "user.name", "t")
    g(repo, "config", "user.email", "t" + "@example.invalid")
    for name in ("closure_fixedpoint.py", "closure_runbook.py"):
        (repo / CI).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "results/ci" / name, repo / CI / name)
    write(repo, fx.REGISTRY, STAND_IN)
    write(repo, REPORT, "# report\n\n" + fx.stanza(WAVE) + "\n")
    commit(repo, "source: the report with the stanza; the scripts and a registry that renders")
    return load(repo, monkeypatch), HWorld(repo)


def hrun(mod, w, **kw):
    lines: list[str] = []
    rc = mod.advance(w.repo, WAVE, BRANCH, session=ME, execute=True, push=True, env={"GITHUB_TOKEN": "x"},
                     remote_head=w.remote_head, runner=w.run, out=lines.append, **kw)
    return rc, "\n".join(lines)


def test_the_record_is_judged_with_the_registry_on_disk_and_the_order_closes_in_one_call(hosted):
    mod, w = hosted
    rc, out = hrun(mod, w)
    assert rc == mod.OK, out
    assert w.calls == CALLS and w.remote == head(w.repo)
    entry = mod.read_registry((w.repo / mod.REGISTRY).read_text())[0][WAVE]
    assert f"pushed head: {entry}" in (w.repo / RECORD).read_text()   # rendered by the second process
    assert [r["event"] for r in mod.read_ledger(w.repo, WAVE)[0]] == [
        "walk_open", "pushed_head_entry", "receipts_closed"]
    assert mod.check(w.repo, WAVE, BRANCH, remote_head=w.remote_head, out=lambda _x: None) == mod.OK


def test_reproduction_without_the_reload_the_wave_9_false_refusal_returns_and_a_new_process_disagrees(hosted, monkeypatch):
    mod, w = hosted
    with monkeypatch.context() as m:
        m.setattr(mod, "fresh_registry_module", lambda: False)        # the script as it was in wave 9
        rc, out = hrun(mod, w)
        assert rc == mod.REFUSED
        assert "refused: step `closing_record` ran and still does not hold" in out
        assert f"{RECORD} is not what the receipts render" in out
        assert w.calls[-1] == "results/ci/closing_record.py --wave w17" and "make release-close" not in w.calls
        # the module in the process is older than the file the process wrote
        assert mod.rb.cr.PUSHED_HEAD == {} and mod.read_registry((w.repo / mod.REGISTRY).read_text())[0] != {}
        # a new process, reading the same tree, says the step holds (what the integrator saw)
        new = load(w.repo, m)
        s = new.state(w.repo, WAVE, BRANCH, remote_head=w.remote_head)
        assert next(x for x in s["steps"] if x["id"] == "closing_record")["done"] and s["next"] == "outcome"
    # the stop is a row now (in wave 9 it was in no row), committed, and it names the step
    got = mod.read_ledger(w.repo, WAVE)[0]
    assert (got[-1]["event"], got[-1]["kind"], got[-1]["step"]) == ("call_stopped", "not_holding_after_run", "closing_record")
    assert "recorded: row 3" in out and rb.committed(w.repo, LEDGER) == (w.repo / LEDGER).read_bytes()
    receipt_before = digest(w.repo / ci.RECEIPT)
    # with the reload, the same process goes on from where it stopped; no receipt is run again
    rc, out = hrun(mod, w)
    assert rc == mod.OK, out
    assert w.calls.count("make fresh-receipt") == 1 and w.calls.count("make ci-fetch") == 1
    assert w.calls.count("results/ci/closing_record.py --wave w17") == 1
    assert digest(w.repo / ci.RECEIPT) == receipt_before
    text = (w.repo / OUTCOME).read_text()
    assert "Walks of the order: 1. Walks with a failed step: 0. Calls that stopped inside a walk with no failed command: 1." in text
    assert "## Stopped calls" in text and "step `closing_record`: ran and still did not hold" in text
    assert mod.check(w.repo, WAVE, BRANCH, remote_head=w.remote_head, out=lambda _x: None) == mod.OK


def test_negative_control_a_program_file_that_changed_on_disk_is_refused_before_anything_runs(world, monkeypatch):
    path = next(p for p in fx.PROGRAM if p.endswith("closure_runbook.py"))
    monkeypatch.setitem(fx.PROGRAM, path, "0" * 64)                    # the process loaded other bytes
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `guards`" in out
    assert "closure_runbook.py changed on disk after this process loaded it" in out
    assert world.calls == [] and not (world.repo / LEDGER).exists() and rb.dirty(world.repo) == []
    rc, out = checked(world)
    assert rc == fx.OPEN and "changed on disk" in out
    monkeypatch.undo()
    assert fx.program_problems() == [] and run(world)[0] == fx.OK


def test_negative_control_a_registry_that_does_not_load_is_judged_by_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(fx, "HERE", tmp_path)
    monkeypatch.setattr(fx, "_CR", {"sha256": None})
    kept = fx.rb.cr
    with pytest.raises(fx.Refused, match="cannot be read"):
        fx.fresh_registry_module()
    (tmp_path / "closing_record.py").write_text("PUSHED_HEAD: dict[str, str] = {\n")
    with pytest.raises(fx.Refused, match="does not load"):
        fx.fresh_registry_module()
    assert fx.rb.cr is kept and fx._CR["sha256"] is None               # the old module is not kept as fresh
    (tmp_path / "closing_record.py").write_text("PUSHED_HEAD: dict[str, str] = {}\nX = 2\n")
    try:
        assert fx.fresh_registry_module() is True and fx.rb.cr.X == 2
        assert fx.fresh_registry_module() is False                    # same bytes: not loaded twice
    finally:
        fx.rb.cr = kept


def test_one_read_of_the_state_asks_origin_once_and_is_made_again_when_the_clone_moves_under_it(world):
    asked: list[str] = []
    world.hosted_pending = True
    assert run(world)[0] == fx.BLOCKED                                 # a walk under way, origin set

    def counting(repo, branch):
        asked.append(branch)
        return world.remote
    s = fx.state(world.repo, WAVE, BRANCH, remote_head=counting)
    assert asked == [BRANCH] and s["next"] == "hosted_receipts"       # every step judged on one answer

    moved: list[str] = []

    def moving_once(repo, branch):
        if not moved:
            g(repo, "commit", "-q", "--allow-empty", "-m", "another process commits during the read")
            moved.append(head(repo))
        return world.remote
    s = fx.state(world.repo, WAVE, BRANCH, remote_head=moving_once)
    assert s["head"] == moved[0] == head(world.repo)                   # the state of the tree as it is now


def test_negative_control_a_clone_that_keeps_moving_is_refused_and_nothing_runs(world):
    def moving(repo, branch):
        g(repo, "commit", "-q", "--allow-empty", "-m", "another process commits during the read")
        return world.remote
    with pytest.raises(fx.Refused, match="changed during each of 3 reads"):
        fx.state(world.repo, WAVE, BRANCH, remote_head=moving)
    lines: list[str] = []
    assert fx.check(world.repo, WAVE, BRANCH, remote_head=moving, out=lines.append) == fx.OPEN
    assert "something else is writing in this clone" in "\n".join(lines)
    lines.clear()
    for kw in ({}, {"execute": True, "push": True, "session": ME}):
        rc = fx.advance(world.repo, WAVE, BRANCH, remote_head=moving, runner=world.run,
                        env={"GITHUB_TOKEN": "x"}, out=lines.append, **kw)
        assert rc == fx.REFUSED
    assert world.calls == [] and not (world.repo / LEDGER).exists()


# ---------------------------------------------------------------- the push tail

def test_reproduction_without_the_last_step_the_order_ends_with_two_commits_on_one_machine(world, monkeypatch):
    repo = world.repo
    with monkeypatch.context() as m:
        m.setattr(fx, "ORDER", fx.ORDER[:-1])                         # the order as it was in wave 9
        rc, out = run(world)
        assert rc == fx.OK and "fixed point: a further call runs nothing" in out
        assert world.calls == CALLS[:-1] and world.remote != head(repo)
        assert len(ro.git("rev-list", f"{world.remote}..HEAD", repo=repo).split()) == 2
        assert checked(world)[0] == fx.OK                             # and the check of wave 9 passed there
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    # the same head under the order as it is now: not the fixed point, and it says what is where
    rc, out = checked(world)
    assert rc == fx.OPEN and "`tail_pushed`" in out and "is 2 commits ahead of it" in out
    assert f"which change {CI} only" in out and "on this machine only" in out
    rc, out = go(world)
    assert rc == fx.OPEN and "[NEXT] tail_pushed" in out and "dry run: nothing was run" in out
    # without --push nothing is pushed and the call does not end as if it had been
    rc, out = go(world, execute=True)
    assert rc == fx.BLOCKED and "blocked at `tail_pushed`" in out and "pass --push" in out
    assert "blocked is not refused" in out and world.remote != head(repo)
    assert fx.read_lease(repo)["session"] == ME                        # the walk is not over
    assert (head(repo), (repo / LEDGER).read_bytes(), rb.dirty(repo)) == (at, ledger, [])
    rc, out = run(world)
    assert rc == fx.OK, out
    assert world.calls == CALLS and world.remote == head(repo) == at   # one push; no commit, no row
    assert (repo / LEDGER).read_bytes() == ledger and fx.read_lease(repo) is None
    rc, out = checked(world)
    assert rc == fx.OK and f"HEAD {at[:12]}, which origin holds as `{BRANCH}`" in out


def test_a_tail_push_that_origin_rejects_is_a_row_and_no_receipt_is_run_again(world):
    repo = world.repo
    world.hosted_pending = True
    assert run(world)[0] == fx.BLOCKED                                 # both earlier pushes are made
    world.hosted_pending = False
    world.red.add(PUSH)
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `tail_pushed`" in out and "exited 1; nothing was forced" in out
    [stop] = stops(world)
    assert (stop["step"], stop["kind"], stop["walk"]) == ("tail_pushed", "refused", 1)
    assert rows(world)[-1] == stop and rb.committed(repo, LEDGER) == (repo / LEDGER).read_bytes()
    assert "recorded: row" in out and world.remote != head(repo)
    rc, out = checked(world)
    assert rc == fx.OPEN and "`outcome`" in out                        # the outcome is not about this ledger yet
    files = {rel: digest(repo / rel) for rel in (*ci.RECEIPTS, RECORD)}
    ran = [world.calls.count(c) for c in ("make fresh-receipt", "make ci-fetch", "results/ci/closing_record.py --wave w17")]
    # again, still rejected: the outcome and steps 4 (commit) and 5 are redone, the stop is one row
    rc, out = run(world)
    assert rc == fx.REFUSED and "already in the ledger" in out and len(stops(world)) == 1
    assert events(world)[-2:] == ["call_stopped", "receipts_closed"]
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    rc, out = run(world)                                               # and again: nothing left to redo
    assert rc == fx.REFUSED and (head(repo), (repo / LEDGER).read_bytes(), rb.dirty(repo)) == (at, ledger, [])
    world.red.clear()
    rc, out = run(world)
    assert rc == fx.OK, out
    assert world.remote == head(repo) == at and checked(world)[0] == fx.OK
    assert ran == [world.calls.count(c) for c in ("make fresh-receipt", "make ci-fetch",
                                                  "results/ci/closing_record.py --wave w17")]
    assert files == {rel: digest(repo / rel) for rel in files}         # no receipt was rewritten
    closed = [r for r in rows(world) if r["event"] == "receipts_closed"]
    assert len(closed) == 2 and closed[0]["files"] == closed[1]["files"]
    text = (repo / OUTCOME).read_text()
    assert "Calls that stopped inside a walk with no failed command: 1." in text
    assert "step `tail_pushed`: refused at" in text and "| receipts closed |" in text


# ---------------------------------------------------------------- refusals are rows

def test_a_refusal_inside_a_walk_is_one_committed_row_and_the_outcome_names_it(world):
    repo = world.repo
    for _ in range(3):
        go(world, execute=True)                                        # the walk row and steps 1 to 3
    literal = '{{"w7": "{}", "w17": "{}"}}'.format("a" * 40, "a" * 40)
    write(repo, fx.REGISTRY, REGISTRY_TEXT.replace("{}", literal))
    commit(repo, "results/ci: a registry typed by hand")
    n = len(rows(world))
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `pushed_head_entry`" in out and "recorded: row" in out
    [stop] = stops(world)
    assert (stop["step"], stop["kind"], stop["walk"], stop["seq"]) == ("pushed_head_entry", "refused", 1, n + 1)
    assert any("name one commit" in x for x in stop["reason"]) and stop["session"] == ME
    assert stop["content_tree_sha256"] == ro.content_digest("HEAD", repo)
    assert str(repo.resolve()) not in json.dumps(stop)                 # no path of this machine in a row
    assert rb.committed(repo, LEDGER) == (repo / LEDGER).read_bytes() and rb.dirty(repo) == []
    made = ro.git("show", "--name-only", "--format=", "HEAD", repo=repo).split()
    assert made == [LEDGER]                                            # the commit holds the ledger alone
    # the same refusal again, at the head the row's commit made: no row, no commit
    at = head(repo)
    rc, out = run(world)
    assert rc == fx.REFUSED and "already in the ledger" in out
    assert len(stops(world)) == 1 and head(repo) == at and "make fresh-receipt" not in world.calls
    # the cause removed: the walk closes, and the outcome says a call was refused in it
    write(repo, fx.REGISTRY, REGISTRY_TEXT)
    commit(repo, "results/ci: the registry, repaired")
    rc, out = run(world)
    assert rc == fx.OK, out
    assert events(world) == ["walk_open", "call_stopped", "pushed_head_entry", "receipts_closed"]
    text = (repo / OUTCOME).read_text()
    assert "Walks of the order: 1. Walks with a failed step: 0. Calls that stopped inside a walk with no failed command: 1." in text
    assert "step `pushed_head_entry`: refused at" in text and "name one commit" in text
    assert "| receipts closed |" in text and checked(world)[0] == fx.OK
    assert fx.render_outcome(WAVE, rows(world)) == text


def test_negative_control_a_stop_before_a_walk_a_blocked_call_and_a_failed_command_are_not_stop_rows(world):
    repo = world.repo
    write(repo, "docs/x.md", "another session's edit\n")
    g(repo, "stash")
    rc, out = run(world)                                               # before a walk: nothing is written
    assert rc == fx.REFUSED and "not a ledger row: the call stopped before a walk was entered" in out
    assert not (repo / LEDGER).exists() and rb.dirty(repo) == []
    g(repo, "stash", "drop")
    world.hosted_pending = True
    rc, out = run(world)                                               # blocked: waiting is not a refusal
    assert rc == fx.BLOCKED and "blocked is not refused" in out and stops(world) == []
    world.hosted_pending, world.red = False, {"make release-close"}
    rc, out = run(world)                                               # a failed command is `step_failed`, once
    assert rc == fx.REFUSED and stops(world) == [] and events(world)[-1] == "step_failed"
    assert out.count("recorded") == 1 and "recorded in the ledger" in out
    # a second session that is refused the lease writes nothing either
    at, ledger = head(repo), (repo / LEDGER).read_bytes()
    rc, out = run(world, session="integrator-b")
    assert rc == fx.REFUSED and (head(repo), (repo / LEDGER).read_bytes()) == (at, ledger)


def test_negative_control_a_stop_row_that_does_not_say_what_stopped_breaks_the_ledger(world):
    assert run(world)[0] == fx.OK
    repo, p = world.repo, world.repo / LEDGER
    kept, got = p.read_bytes(), rows(world)
    base = {"schema": fx.SCHEMA, "seq": len(got) + 1, "prev": fx.sha256(fx.canonical(got[-1]).encode()),
            "wave": WAVE, "event": "call_stopped", "walk": 1, "session": ME, "step": "outcome",
            "kind": "refused", "reason": ["x"], "reason_key_sha256": "0" * 64, "head": head(repo),
            "content_tree_sha256": "0" * 64}
    p.write_bytes(kept + (fx.canonical(base) + "\n").encode())
    assert fx.read_ledger(repo, WAVE)[1] == []                         # a well-formed row is a row
    for over in ({"kind": "blocked"}, {"reason": "typed"}, {"step": None}, {"walk": 2}):
        p.write_bytes(kept + (fx.canonical({**base, **over}) + "\n").encode())
        bad = fx.read_ledger(repo, WAVE)[1]
        assert bad and checked(world)[0] == fx.OPEN, over
    p.write_bytes(kept)
    assert checked(world)[0] == fx.OK


# ---------------------------------------------------------------- what was closed stays as it was

def test_a_ledger_with_no_stop_row_renders_to_the_bytes_it_rendered_to_before_stop_rows_existed():
    """The wave-9 outcome was rendered by the script as it was. It is named, by hash, in the
    wave-9 step-5 record, so the rendering of its ledger must not move."""
    ledger, outcome = ROOT / fx.ledger_path("w9"), ROOT / fx.outcome_path("w9")
    got = [json.loads(x) for x in ledger.read_text().splitlines()]
    assert [r["event"] for r in got] == ["walk_open", "pushed_head_entry", "receipts_closed"]
    assert fx.render_outcome("w9", got) == outcome.read_text()
    assert "Stopped calls" not in outcome.read_text()


def test_the_order_ends_with_the_tail_and_the_script_still_forces_nothing():
    assert fx.ORDER[-1] == "tail_pushed" and "tail_pushed" in fx.OWN
    assert set(fx.BEFORE_WALK) == {"guards", "ledger", "report", "walk"}
    src = (ROOT / "results/ci/closure_fixedpoint.py").read_text()
    assert "--force" not in src and 'push", "-f' not in src and "+HEAD" not in src
    doc = (ROOT / "docs/CLOSURE_FIXEDPOINT_RUNBOOK.md").read_text()
    for needle in ("tail_pushed", "call_stopped", "D155"):
        assert needle in doc


# ---------------------------------------------------------------- wave 9, post hoc

def test_the_post_hoc_record_of_the_wave_9_stops_is_well_formed_and_refuses_what_it_cannot_derive(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("closure_stopped_calls_posthoc",
                                                  ROOT / "scripts/closure_stopped_calls_posthoc.py")
    ph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ph)
    rec = json.loads((ROOT / ph.OUT).read_text())
    assert ph.problems(rec) == [] and rec["post_hoc"] is True and rec["stops_in_the_ledger"] == 0
    assert ph.main(["check"]) == 0 and "were not read" in capsys.readouterr().out
    # the record is beside the ledger it names and is no part of the receipts layer
    assert rec["ledger"]["sha256"] == digest(ROOT / fx.ledger_path("w9")) and ro.layer_of(ph.OUT) is None
    stopped = [c for c in rec["calls"] if c["stopped"]]
    assert len(stopped) == rec["calls_that_stopped"] and all(c["exit_code"] == 2 for c in stopped)
    assert {(c["stopped"]["step"], c["stopped"]["kind"]) for c in stopped} == {
        ("index", "refused"), ("closing_record", "not_holding_after_run")}
    # negative controls: a record that was edited, captures that are not the captures, no captures
    for over, said in (({"calls_that_stopped": 0}, "counts"),
                       ({"calls": [{**rec["calls"][0], "log_sha256": "typed"}, *rec["calls"][1:]]}, "SHA-256"),
                       ({"calls": [{**rec["calls"][0], "printed_when_it_stopped": ["at /" + "home/x/y"]}, *rec["calls"][1:]]}, "path of a machine"),
                       ({"ledger": {**rec["ledger"], "sha256": "0" * 64}}, "not the ledger")):
        assert any(said in x for x in ph.problems({**rec, **over})), said
    (tmp_path / "fp-run-1.log").write_text("closure fixed point: refused at `index`\nwhy\nFP_RC=2\n")
    assert ph.main(["check", "--logs", str(tmp_path)]) == 1
    assert "do not derive the committed record" in capsys.readouterr().out
    got = ph.read_call(tmp_path / "fp-run-1.log")
    assert (got["exit_code"], got["stopped"], got["would_be_a_row_now"]) == (2, {"step": "index", "kind": "refused"}, True)
    assert ph.main(["write"]) == 2 and ph.main(["write", "--logs", str(tmp_path / "absent")]) == 2
