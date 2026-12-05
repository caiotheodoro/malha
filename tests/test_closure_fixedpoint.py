"""results/ci/closure_fixedpoint.py: the D107 closing order as a fixed point.

Dry-run negative controls. Every test runs in a scratch repository with the commands of
the order replaced by functions that write what the real ones write (the World of
tests/test_closure_runbook.py). They show the serialization, the ledger, the single
pushed-head entry, where the outcome can be written and that a closed head is a fixed
point of the script. They do not show that a real closing run passes at any head: no
receipt was run, fetched or committed for these tests.
"""
from __future__ import annotations

import fcntl
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import release_ordering as ro
from test_closure_runbook import ORDER as RUNBOOK_ORDER
from test_closure_runbook import World, receipt
from test_release_ordering import commit, source, write  # noqa: F401  (source: fixture)
from test_release_packaging import g

_spec = importlib.util.spec_from_file_location("closure_fixedpoint", ROOT / "results/ci/closure_fixedpoint.py")
fx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fx)

rb, ci, CI = fx.rb, fx.ci, fx.CI
WAVE, BRANCH, ME = "w15", "main", "integrator-a"
LEDGER, OUTCOME, REPORT = fx.ledger_path(WAVE), fx.outcome_path(WAVE), fx.report_path(WAVE)
REGISTRY_TEXT = '"""a stand-in for closing_record.py"""\nPUSHED_HEAD: dict[str, str] = {}\nX = 1\n'
PUSH = "push origin HEAD:refs/heads/main"
CALLS = ["make release-refresh", "make paper-preflight", "make hf-cross-gzip", "make hf-offline-proof",
         PUSH, PUSH,
         "make fresh-receipt", "make ci-fetch", "results/ci/closing_record.py --wave w15",
         "make release-close", PUSH]


def head(repo: Path) -> str:
    return ro.git("rev-parse", "HEAD", repo=repo)


class FWorld(World):
    """The World of the runbook tests, with a local run and a hosted run that can be red."""

    red_receipt = False
    failing = "t::x"
    hosted_failed = False

    def run(self, cmd, repo) -> int:
        if cmd[:2] == ["make", "fresh-receipt"] and self.red_receipt:
            self.calls.append("make fresh-receipt")
            write(repo, ci.RECEIPT, receipt(repo, "full", all_steps_passed=False, failing_tests=[self.failing],
                                            steps=[{"step": "test", "status": "failed"}],
                                            commit=self.remote))       # a fresh clone of the pushed head
            return 1
        if cmd[:2] == ["make", "ci-fetch"] and self.hosted_failed:
            self.calls.append("make ci-fetch")
            write(repo, ci.OBSERVATION, {"observed": True, "runs": [
                {"id": 7, "head_sha": self.remote, "status": "completed", "conclusion": "failure"},
                {"id": 6, "head_sha": "0" * 40, "status": "completed", "conclusion": "failure"},
                {"id": 5, "head_sha": self.remote, "status": "completed", "conclusion": "cancelled"}]})
            return 1
        return super().run(cmd, repo)


@pytest.fixture
def world(source):  # noqa: F811
    repo, _ = source
    g(repo, "config", "user.name", "t")
    g(repo, "config", "user.email", "t" + "@example.invalid")
    write(repo, fx.REGISTRY, REGISTRY_TEXT)
    write(repo, REPORT, "# report\n\n" + fx.stanza(WAVE) + "\n")
    commit(repo, "source: the report with the stanza; the registry")
    return FWorld(repo)


def go(w: World, **kw):
    lines: list[str] = []
    kw.setdefault("env", {"GITHUB_TOKEN": "x"})
    kw.setdefault("session", ME)
    rc = fx.advance(w.repo, WAVE, BRANCH, remote_head=w.remote_head, runner=w.run,
                    out=lines.append, **kw)
    return rc, "\n".join(lines)


def run(w: World, **kw):
    return go(w, execute=True, push=True, **kw)


def st(w: World) -> dict:
    return fx.state(w.repo, WAVE, BRANCH, remote_head=w.remote_head)


def rows(w: World) -> list[dict]:
    got, bad = fx.read_ledger(w.repo, WAVE)
    assert bad == [], bad
    return got


def events(w: World) -> list[str]:
    return [r["event"] for r in rows(w)]


def checked(w: World):
    lines: list[str] = []
    return fx.check(w.repo, WAVE, BRANCH, remote_head=w.remote_head, out=lines.append), "\n".join(lines)


def registry(w: World) -> dict:
    got, bad = fx.read_registry((w.repo / fx.REGISTRY).read_text())
    assert bad == [], bad
    return got


def commits_touching(repo: Path, rel: str) -> int:
    return len(ro.git("log", "--format=%H", "--", rel, repo=repo).split())


# ---------------------------------------------------------------- the order and the fixed point

def test_the_order_closes_once_and_a_second_call_is_a_no_op(world):
    repo, start = world.repo, head(world.repo)
    assert [s["id"] for s in st(world)["steps"]] == list(fx.ORDER)
    assert [x for x in fx.ORDER if x not in fx.OWN] == RUNBOOK_ORDER   # the runbook's order, untouched
    rc, out = run(world)
    assert rc == fx.OK, out
    assert world.calls == CALLS
    assert events(world) == ["walk_open", "pushed_head_entry", "receipts_closed"]
    assert ro.status(repo)["verdict"] == "closed" and ro.check(repo) == []
    assert checked(world)[0] == fx.OK
    # every commit of the walk is one layer; the source did not move
    made = ro.git("rev-list", "--reverse", f"{start}..HEAD", repo=repo).split()
    layers = [{ro.layer_of(p) for p in ro.git("show", "--name-only", "--format=", c, repo=repo).split()}
              for c in made]
    assert layers == [{"ci"}, {"index"}, {"preflight"}, {"cross_gzip"}, {"offline_proof"}, {"ci"}, {"ci"},
                      {"ci"}]
    assert ro.source_digest(start, repo) == ro.source_digest("HEAD", repo)
    # the entry is the commit origin held after step 3b (the offline proof, D156), not the
    # commit that carries it
    entry = registry(world)[WAVE]
    assert entry == made[4] and world.remote == made[7] == head(repo)  # the tail is on origin (D155)
    assert fx.registry_at(repo, entry) == {} and fx.registry_at(repo, made[5]) == {WAVE: entry}
    # the step-5 record names the outcome and the ledger by hash
    named = json.loads((repo / ro.CLOSURE).read_text())["layer_files_sha256"]["ci"]
    assert named[OUTCOME] == fx.sha256((repo / OUTCOME).read_bytes())
    assert named[LEDGER] == fx.sha256((repo / LEDGER).read_bytes())
    assert fx.read_lease(repo) is None                                # released at the fixed point
    # the fixed point: nothing runs, no row, no commit
    before = (head(repo), (repo / LEDGER).read_bytes(), len(world.calls))
    for _ in range(2):
        rc, out = run(world)
        assert rc == fx.OK and "fixed point: a further call runs nothing" in out
    assert (head(repo), (repo / LEDGER).read_bytes(), len(world.calls)) == before
    assert rb.dirty(repo) == [] and fx.read_lease(repo) is None


def test_a_dry_run_runs_nothing_writes_nothing_and_takes_no_lease(world):
    before = (head(world.repo), rb.dirty(world.repo))
    for kw in ({}, {"push": True}, {"session": None}):
        rc, out = go(world, **kw)
        assert rc == fx.OPEN and "dry run: nothing was run" in out and "[NEXT] walk" in out
    assert world.calls == [] and (head(world.repo), rb.dirty(world.repo)) == before
    assert fx.read_lease(world.repo) is None and not (world.repo / LEDGER).exists()
    assert checked(world)[0] == fx.OPEN


def test_the_ledger_and_the_outcome_carry_no_clock_time_and_the_outcome_is_a_function_of_the_rows(world, tmp_path, monkeypatch):
    assert run(world)[0] == fx.OK
    got = rows(world)
    assert not [k for r in got for k in r if k in ("at", "time", "date", "timestamp") or k.endswith("_utc")]
    text = (world.repo / OUTCOME).read_text()
    monkeypatch.chdir(tmp_path)                                        # no repository is read; undone after the test
    assert fx.render_outcome(WAVE, got) == text == fx.render_outcome(WAVE, json.loads(json.dumps(got)))
    assert "Walks of the order: 1. Walks with a failed step: 0." in text and "None recorded." in text
    assert registry(world)[WAVE] in text


# ---------------------------------------------------------------- one integrator at a time

def test_negative_control_a_writing_call_needs_a_session_name(world):
    for name in (None, "", "A", "has space", "x" * 41):
        rc, out = run(world, session=name)
        assert rc == fx.REFUSED and "--session NAME" in out
    assert world.calls == [] and fx.read_lease(world.repo) is None and rb.dirty(world.repo) == []


def test_negative_control_a_second_session_is_refused_while_the_first_holds_the_lease(world):
    world.hosted_pending = True
    rc, out = run(world)
    assert rc == fx.BLOCKED                                           # the walk is under way
    assert fx.read_lease(world.repo)["session"] == ME
    n, at, left = len(world.calls), head(world.repo), rb.dirty(world.repo)
    rc, out = run(world, session="integrator-b")
    assert rc == fx.REFUSED and f"held by session `{ME}`" in out and "--take-over" in out
    assert len(world.calls) == n and head(world.repo) == at and rb.dirty(world.repo) == left
    # naming the wrong holder takes nothing over
    rc, out = run(world, session="integrator-b", take_over="someone-else")
    assert rc == fx.REFUSED and fx.read_lease(world.repo)["session"] == ME
    # the same name from another worktree of the clone is another integrator
    lease = fx.common_dir(world.repo) / fx.LEASE
    kept = lease.read_text()
    lease.write_text(json.dumps({**json.loads(kept), "worktree": "/elsewhere"}))
    rc, out = run(world)
    assert rc == fx.REFUSED and "/elsewhere" in out and len(world.calls) == n
    lease.write_text(kept)
    # the first session goes on
    world.hosted_pending = False
    assert run(world)[0] == fx.OK


def test_a_take_over_names_the_holder_and_is_a_row_of_the_ledger(world):
    world.hosted_pending = True
    assert run(world)[0] == fx.BLOCKED                                 # the local receipt is in the tree
    world.hosted_pending = False
    rc, out = run(world, session="integrator-b", take_over=ME)
    assert rc == fx.OK, out
    took = [r for r in rows(world) if r["event"] == "lease_taken_over"]
    assert [(r["session"], r["from_session"]) for r in took] == [("integrator-b", ME)]
    assert f"session `integrator-b` took the lease over from `{ME}`" in (world.repo / OUTCOME).read_text()
    assert checked(world)[0] == fx.OK


def test_negative_control_two_calls_do_not_run_at_once(world):
    fd = os.open(fx.common_dir(world.repo) / fx.MUTEX, os.O_CREAT | os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)                                 # a call that is running
        rc, out = run(world)
        assert rc == fx.REFUSED and "another call of this script is running" in out
        assert world.calls == [] and fx.read_lease(world.repo) is None
    finally:
        os.close(fd)
    assert run(world)[0] == fx.OK


def test_negative_control_a_stash_in_the_clone_stops_the_walk_before_anything_runs(world):
    write(world.repo, "docs/x.md", "another session's edit\n")
    g(world.repo, "stash")
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `guards`" in out and "1 stash entry" in out
    assert world.calls == [] and not (world.repo / LEDGER).exists()
    assert "stash" in checked(world)[1]
    g(world.repo, "stash", "drop")
    assert run(world)[0] == fx.OK


def test_negative_control_a_head_rewound_under_the_lease_is_refused(world):
    world.hosted_pending = True
    assert run(world)[0] == fx.BLOCKED
    g(world.repo, "reset", "-q", "--hard", "HEAD~2")
    rc, out = run(world)
    assert rc == fx.REFUSED and "does not descend from" in out


def test_negative_control_an_origin_this_checkout_does_not_contain_is_refused(world):
    at = head(world.repo)
    write(world.repo, "docs/x.md", "pushed by another integrator\n")
    theirs = commit(world.repo, "theirs")
    g(world.repo, "reset", "-q", "--hard", at)
    world.remote = theirs                                              # in the clone, not in HEAD's history
    rc, out = run(world)
    assert rc == fx.REFUSED and "diverged" in out and "never forces a push" in out and world.calls == []
    world.remote = "f" * 40                                            # not in the clone at all
    rc, out = run(world)
    assert rc == fx.REFUSED and "another integrator pushed; fetch" in out and world.calls == []


# ---------------------------------------------------------------- failed walks are kept

def test_a_failed_local_run_is_failed_evidence_and_the_next_walk_closes_beside_it(world):
    repo = world.repo
    world.red_receipt = True
    rc, out = run(world)
    assert rc == fx.REFUSED and "exited 1" in out and "walk 1 failed at `local_receipt`" in out
    fail = rows(world)[-1]
    assert (fail["event"], fail["step"], fail["exit_code"], fail["walk"]) == ("step_failed", "local_receipt", 1, 1)
    assert fail["command"] == ["make", "fresh-receipt", "CI_TIER=full"]
    assert fail["completion_evidence"] == "red_receipt_evidence"
    [ev] = fail["evidence"]
    copy = repo / ev["copy"]
    assert ev["path"] == ci.RECEIPT and ev["copy"].startswith(f"{CI}walks/w15/walk-1/failed-local_receipt/")
    assert copy.read_bytes() == (repo / ci.RECEIPT).read_bytes() and fx.sha256(copy.read_bytes()) == ev["sha256"]
    # the copy and the row are committed; the red receipt is not committed in the slot
    assert rb.committed(repo, ev["copy"]) == copy.read_bytes() and rb.committed(repo, ci.RECEIPT) is None
    assert rb.dirty(repo) == [ci.RECEIPT]                              # and nothing was reverted
    assert json.loads(copy.read_text())["all_steps_passed"] is False
    assert ro.status(repo)["verdict"] == "open" and checked(world)[0] == fx.OPEN
    # the same failure again adds no row; no later step ran
    n = len(rows(world))
    rc, out = run(world)
    assert rc == fx.REFUSED and "already in the ledger" in out and len(rows(world)) == n
    assert "make ci-fetch" not in world.calls
    # a failed run that leaves other bytes is another run: its own row and its own copy,
    # and the committed copy of the first is not overwritten
    world.failing = "t::y"
    rc, out = run(world)
    again = rows(world)[-1]
    assert rc == fx.REFUSED and len(rows(world)) == n + 1 and again["event"] == "step_failed"
    [ev2] = again["evidence"]
    assert ev2["copy"] != ev["copy"] and ev2["sha256"] != ev["sha256"]
    assert fx.sha256(rb.committed(repo, ev["copy"])) == ev["sha256"]
    assert fx.sha256(rb.committed(repo, ev2["copy"])) == ev2["sha256"]
    assert json.loads((repo / ev2["copy"]).read_text())["failing_tests"] == ["t::y"]
    # the source is repaired; the slot file the failed command wrote has to be put back by hand
    write(repo, "docs/x.md", "source, repaired\n")
    g(repo, "add", "docs/x.md")
    g(repo, "commit", "-qm", "source: the repair")
    rc, out = run(world)
    assert rc == fx.REFUSED and "git checkout -- <path>" in out
    (repo / ci.RECEIPT).unlink()
    world.red_receipt = False
    first_entry = registry(world)[WAVE]
    rc, out = run(world)
    assert rc == fx.OK, out
    assert events(world) == ["walk_open", "pushed_head_entry", "step_failed", "step_failed",
                             "walk_open", "pushed_head_entry", "receipts_closed"]
    second = rows(world)[4]
    assert (second["walk"], second["previous_walk_state"]) == (2, "failed")
    # one entry: the second walk replaced the first, and says so
    entry = rows(world)[5]
    assert registry(world) == {WAVE: entry["entry"]} and entry["replaced"] == first_entry != entry["entry"]
    text = (repo / OUTCOME).read_text()
    assert "Walks of the order: 2. Walks with a failed step: 1 (1)." in text
    assert "| 1 |" in text and "failed; superseded by walk 2" in text and "| receipts closed |" in text
    assert ev["copy"] in text and ev["sha256"] in text and "Not a receipt of any head." in text
    assert f"it replaced `{first_entry[:12]}`" in text
    # the failed evidence is still there, unchanged, at the closed head
    assert fx.sha256(rb.committed(repo, ev["copy"])) == ev["sha256"] and ev2["copy"] in text
    assert ro.check(repo) == [] and checked(world)[0] == fx.OK


def test_a_local_receipt_command_that_stops_before_receipt_evidence_is_not_a_completed_red_row(world):
    world.red.add("make fresh-receipt")                         # exits before writing any slot file
    rc, out = run(world)
    assert rc == fx.REFUSED and "walk 1 failed at `local_receipt`" in out
    fail = rows(world)[-1]
    assert (fail["event"], fail["step"], fail["evidence"]) == ("step_failed", "local_receipt", [])
    assert fail["completion_evidence"] == "no_receipt_evidence"
    text = fx.render_outcome(WAVE, rows(world))
    assert "completion evidence `no_receipt_evidence`" in text
    assert "no positive evidence of a completed red validation run" in text


def test_a_hosted_run_that_completed_without_success_fails_the_walk_and_a_pending_one_only_blocks(world):
    world.hosted_pending = True
    rc, out = run(world)
    assert rc == fx.BLOCKED and "call again" in out and "step_failed" not in events(world)
    world.hosted_pending, world.hosted_failed = False, True
    rc, out = run(world)
    assert rc == fx.REFUSED and "completed without success (7)" in out and "Waiting will not help" in out
    fail = rows(world)[-1]
    assert fail["event"] == "step_failed" and fail["step"] == "hosted_receipts" and fail["evidence"] == []
    assert fail["completion_evidence"] == "not_a_receipt_step"
    assert fail["hosted_runs"] == [{"id": 7, "head_sha": world.remote, "conclusion": "failure"}]
    n = len(rows(world))
    rc, out = run(world)                                               # the same red run, read again
    assert rc == fx.REFUSED and "Already in the ledger" in out and len(rows(world)) == n
    assert not [p for p in ro.git("ls-files", "--", CI, repo=world.repo).split()
                if p in ci.ACTIONS_RECEIPTS.values()]                  # no hosted receipt committed


@pytest.mark.parametrize("cmd,step", [("make release-refresh", "index"), ("make hf-cross-gzip", "cross_gzip"),
                                      ("make hf-offline-proof", "offline_proof"),
                                      ("make release-close", "release_close")])
def test_any_failed_command_of_the_order_is_a_row_and_closes_nothing(world, cmd, step):
    world.red.add(cmd)
    rc, _out = run(world)
    assert rc == fx.REFUSED and world.calls[-1] == cmd
    fail = rows(world)[-1]
    assert (fail["event"], fail["step"], fail["exit_code"], fail["evidence"]) == ("step_failed", step, 1, [])
    assert checked(world)[0] == fx.OPEN
    world.red.clear()
    assert run(world)[0] == fx.OK                                      # a retry on the same source: one walk
    assert events(world).count("walk_open") == 1
    assert "Walks with a failed step: 1 (1)." in (world.repo / OUTCOME).read_text()


# ---------------------------------------------------------------- one pushed-head entry

def test_the_entry_is_made_once_and_is_pushed_before_any_receipt_is_run(world):
    for name in ("index", "preflight", "cross_gzip", "offline_proof"):
        assert go(world, execute=True)[0] in (fx.BLOCKED, fx.OPEN)     # no --push: stops at `pushed`
    assert st(world)["next"] == "pushed" and world.calls[-1] == "make hf-offline-proof"
    world.remote = pushed = head(world.repo)                           # someone pushed it
    rc, out = go(world, execute=True)
    assert rc == fx.BLOCKED and "blocked at `entry_pushed`" in out and "red on a head without it" in out
    assert registry(world) == {WAVE: pushed} and "make fresh-receipt" not in world.calls
    assert commits_touching(world.repo, fx.REGISTRY) == 2              # the source commit and the entry
    for _ in range(2):                                                 # again: no second entry
        assert go(world, execute=True)[0] == fx.BLOCKED
    assert commits_touching(world.repo, fx.REGISTRY) == 2 and events(world).count("pushed_head_entry") == 1
    assert run(world)[0] == fx.OK
    assert commits_touching(world.repo, fx.REGISTRY) == 2 and registry(world) == {WAVE: pushed}


@pytest.mark.parametrize("literal,said", [
    ('{{"w15": "{}", "w15": "{}"}}'.format("a" * 40, "b" * 40), "holds wave w15 2 times"),
    ('{{"w7": "{}", "w15": "{}"}}'.format("a" * 40, "a" * 40), "name one commit"),
    ('{"w15": "abc"}', "not a full commit id"),
    ("dict(w15=1)", "not exactly one one-line literal"),
])
def test_negative_control_a_registry_with_a_duplicate_or_a_malformed_entry_is_refused(world, literal, said):
    write(world.repo, fx.REGISTRY, REGISTRY_TEXT.replace("{}", literal))
    commit(world.repo, "source: a registry typed by hand")
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `pushed_head_entry`" in out and said in out
    assert "make fresh-receipt" not in world.calls and "pushed_head_entry" not in events(world)
    assert (world.repo / fx.REGISTRY).read_text() == REGISTRY_TEXT.replace("{}", literal)


def test_negative_control_two_literals_are_not_edited_by_a_program(world):
    write(world.repo, fx.REGISTRY, REGISTRY_TEXT + "PUSHED_HEAD: dict[str, str] = {}\n")
    commit(world.repo, "source: two literals")
    rc, out = run(world)
    assert rc == fx.REFUSED and "(2 found)" in out


def test_an_entry_typed_by_hand_that_holds_is_adopted_and_not_written_again(world):
    for _ in range(3):
        go(world, execute=True)
    world.remote = pushed = head(world.repo)
    write(world.repo, fx.REGISTRY, fx.write_registry(REGISTRY_TEXT, {WAVE: pushed}))
    commit(world.repo, "results/ci: the entry, by hand")
    n = commits_touching(world.repo, fx.REGISTRY)
    rc, out = run(world)
    assert rc == fx.OK, out
    [row] = [r for r in rows(world) if r["event"] == "pushed_head_entry"]
    assert row["adopted"] is True and row["entry"] == pushed and row["replaced"] is None
    assert commits_touching(world.repo, fx.REGISTRY) == n and "found in the script and adopted" in \
        (world.repo / OUTCOME).read_text()


def test_negative_control_a_commit_that_carries_an_entry_is_not_entered_as_a_pushed_head(world):
    world.hosted_pending = True
    assert run(world)[0] == fx.BLOCKED                                 # origin is at the entry commit
    g(world.repo, "clean", "-fdq", CI)                                 # what the blocked call left
    entry = registry(world)[WAVE]
    # the literal loses its entry on a later commit (a bad merge of results/ci/)
    write(world.repo, fx.REGISTRY, REGISTRY_TEXT)
    commit(world.repo, "results/ci: the entry lost")
    rc, out = run(world)
    assert rc == fx.REFUSED and "already carries the entry" in out and "second entry for one pushed head" in out
    assert registry(world) == {} and entry == fx.registry_at(world.repo, world.remote)[WAVE]


def test_negative_control_a_ledger_that_enters_one_commit_twice_or_was_rewritten_is_refused(world):
    assert run(world)[0] == fx.OK
    repo, p = world.repo, world.repo / LEDGER
    kept = p.read_bytes()
    got = rows(world)
    again = {**got[1], "seq": len(got) + 1, "prev": fx.sha256(fx.canonical(got[-1]).encode())}
    p.write_bytes(kept + (fx.canonical(again) + "\n").encode())
    assert any("a second time" in x for x in fx.read_ledger(repo, WAVE)[1])
    for tampered, said in ((kept.replace(b'"walk":1', b'"walk":3', 1), "not a prefix"),
                           (b"".join(kept.splitlines(keepends=True)[1:]), "not a prefix"),
                           (kept + b'{"b": 1, "a": 2}\n', "not in canonical form"),
                           (kept + b"{}\n", "breaks the chain"), (kept + b"not json\n", "not JSON"),
                           (kept + kept.splitlines(keepends=True)[-1], "breaks the chain")):
        p.write_bytes(tampered)
        bad = fx.read_ledger(repo, WAVE)[1]
        assert any(said in x for x in bad), (said, bad)
        rc, out = checked(world)
        assert rc == fx.OPEN and "`ledger`" in out
        n = len(world.calls)
        rc, out = run(world)
        assert rc == fx.REFUSED and "refused at `ledger`" in out and len(world.calls) == n
    p.write_bytes(kept)
    assert checked(world)[0] == fx.OK


# ---------------------------------------------------------------- where the outcome can be written

def test_negative_control_no_walk_opens_without_the_stanza_in_the_committed_report(world):
    repo = world.repo
    write(repo, REPORT, "# report\n\nThe head is closed.\n")
    commit(repo, "source: a report that types its outcome")
    rc, out = run(world)
    assert rc == fx.REFUSED and "refused at `report`" in out and "stanza" in out
    assert world.calls == [] and not (repo / LEDGER).exists()
    g(repo, "rm", "-q", REPORT)
    commit(repo, "source: no report")
    rc, out = run(world)
    assert rc == fx.REFUSED and "is not committed" in out and world.calls == []
    write(repo, REPORT, fx.stanza(WAVE) + "\n")                        # in the tree, not committed
    assert st(world)["next"] == "report"


def test_negative_control_an_outcome_typed_into_the_report_after_the_receipts_restarts_the_order(world):
    assert run(world)[0] == fx.OK
    repo = world.repo
    with (repo / REPORT).open("a") as fh:
        fh.write("\nClosed: every receipt green.\n")
    commit(repo, "docs: the outcome, typed into the report")
    assert ro.status(repo)["verdict"] == "stale" and ro.check(repo) != []
    s = st(world)
    assert s["next"] == "walk" and not next(x for x in s["steps"] if x["id"] == "index")["done"]
    assert checked(world)[0] == fx.OPEN


def test_negative_control_anything_written_under_results_ci_after_step_five_unmakes_step_five(world):
    assert run(world)[0] == fx.OK
    repo = world.repo
    write(repo, f"{CI}W8_FINAL_NOTE.md", "closed, as the integrator saw it\n")
    commit(repo, "results/ci: an outcome written after the closure record")
    assert ro.status(repo)["verdict"] == "closed"                      # the receipts still hold
    assert any("is not what HEAD gives" in x for x in ro.check(repo))  # the record is about another tree
    rc, out = checked(world)
    assert rc == fx.OPEN and "`release_close`" in out
    n = len(world.calls)
    world.remote_before = world.remote
    assert run(world)[0] == fx.OK                                      # the script redoes step 5 and only it
    assert world.calls[n:] == ["make release-close", PUSH] and ro.check(repo) == []
    assert world.remote == head(repo)                                  # and pushes what it committed
    assert events(world).count("receipts_closed") == 1


def test_negative_control_an_outcome_that_is_not_the_rendering_or_is_about_other_contents_fails_the_check(world):
    assert run(world)[0] == fx.OK
    repo, p = world.repo, world.repo / OUTCOME
    kept = p.read_text()
    p.write_text(kept.replace("Walks of the order: 1", "Walks of the order: 0"))
    rc, out = checked(world)
    assert rc == fx.OPEN and "is not the rendering of the ledger" in out
    p.write_text(kept)
    assert checked(world)[0] == fx.OK
    (repo / rb.record_path(WAVE)).write_text("# another record\n")
    assert any("names other receipt files" in x for x in fx.outcome_problems(repo, WAVE, rows(world)))


def test_a_head_closed_by_the_runbook_alone_is_not_a_fixed_point_and_says_why(world):
    """The wave-8 head was closed this way: every step of D133 holds, and there is no
    ledger, no derived entry row and no outcome."""
    for _ in range(3):
        go(world, execute=True)                                        # the walk row and steps 1 to 3
    lines: list[str] = []
    assert rb.advance(world.repo, WAVE, BRANCH, execute=True, push=True, remote_head=world.remote_head,
                      runner=world.run, env={"GITHUB_TOKEN": "x"}, out=lines.append) == rb.OK
    assert ro.check(world.repo) == []
    rc, out = checked(world)
    assert rc == fx.OPEN and "`pushed_head_entry`: PUSHED_HEAD has no entry" in out and "`outcome`" in out


# ---------------------------------------------------------------- branch/ref ergonomics

def test_negative_control_a_differently_named_verifier_branch_is_refused_with_the_exact_fix(world):
    """Wave-15 verifier N5 in scratch: the refusal stays strict and now says which local
    branch and which origin ref the check is about, and how a fresh clone gets there."""
    want = fx.rb.branch_of(WAVE)
    assert want != BRANCH                                           # the scratch checkout is the wrong name
    lines: list[str] = []
    rc = fx.check(world.repo, WAVE, remote_head=world.remote_head, out=lines.append)
    out = "\n".join(lines)
    assert rc == fx.OPEN
    assert f"HEAD is on `{BRANCH}`, not on `{want}`" in out
    assert "the same commit checked out under another local name is not this verification" in out
    assert f"local branch `{want}` checked out here" in out
    assert f"origin ref `refs/heads/{want}`" in out
    assert (f"fresh-clone verifier action 1: `git fetch origin refs/heads/{want}:"
            f"refs/remotes/origin/{want}`") in out
    assert f"git switch -c {want} --track origin/{want}" in out
    assert f"make closure-fixedpoint-check CLOSURE_WAVE={WAVE}" in out
    assert "`--branch` is not a verifier workaround" in out
    assert world.calls == [] and not (world.repo / LEDGER).exists()


def test_negative_control_a_custom_branch_refusal_says_it_is_not_the_canonical_verification(world):
    want = fx.rb.branch_of(WAVE)
    lines: list[str] = []
    rc = fx.check(world.repo, WAVE, branch="elsewhere", remote_head=world.remote_head,
                  out=lines.append)
    out = "\n".join(lines)
    assert rc == fx.OPEN
    assert "exact requirement for this invocation: local branch `elsewhere`" in out
    assert "origin ref `refs/heads/elsewhere`" in out
    assert f"this invocation passed `--branch elsewhere`; the wave's recorded closing branch is `{want}`" in out
    assert "reruns without `--branch` on that branch" in out
    assert world.calls == []


def test_scratch_control_the_exactly_named_branch_passes_the_branch_guard(world):
    want = fx.rb.branch_of(WAVE)
    g(world.repo, "branch", "-m", want)
    assert fx.wave_problems(world.repo, WAVE, None) == []


def test_the_fresh_clone_verifier_docs_and_cli_help_state_the_exact_branch_ref_rule():
    doc = (ROOT / "docs/CLOSURE_FIXEDPOINT_RUNBOOK.md").read_text()
    for needle in ("## For a fresh-clone verifier", "branch/ref exact", "refs/heads/<branch>",
                   "git switch -c <branch> --track origin/<branch>",
                   "not a verifier workaround", "not a red receipt"):
        assert needle in doc
    src = (ROOT / "results/ci/closure_fixedpoint.py").read_text()
    assert "the closing branch closing_record.py gives the wave" in src
    assert "choosing another ref" in src and "changes what is inspected" in src
    assert "exact requirement for this invocation" in src
    assert "fresh-clone verifier action 3" in src


# ---------------------------------------------------------------- this branch

def test_this_branch_holds_the_script_where_it_moves_no_content_hash_and_names_it_in_the_runbook():
    assert ro.layer_of("results/ci/closure_fixedpoint.py") == "ci"
    assert ro.layer_of(fx.ledger_path("w9")) == "ci" and ro.layer_of(fx.outcome_path("w9")) == "ci"
    assert ro.layer_of(fx.evidence_dir("w9", 1, "local_receipt") + "validation_receipt.json") == "ci"
    assert ro.layer_of(fx.report_path("w9")) is None                   # the report is source
    text = (ROOT / "Makefile").read_text()
    doc = (ROOT / "docs/CLOSURE_FIXEDPOINT_RUNBOOK.md").read_text()
    for cmd in ("closure-fixedpoint-plan", "closure-fixedpoint-run", "closure-fixedpoint-check",
                "closure-fixedpoint-stanza"):
        assert cmd in text and cmd in doc
    assert "CLOSURE_FIXEDPOINT_RUNBOOK.md" in (ROOT / "docs/RELEASE_ORDERING.md").read_text()
    # the committed registry is a literal this script can read: one line, no wave twice
    entries, bad = fx.read_registry((ROOT / fx.REGISTRY).read_text())
    assert bad == [] and all(fx.SHA.fullmatch(v) for v in entries.values())
    assert fx.write_registry((ROOT / fx.REGISTRY).read_text(), entries).count("PUSHED_HEAD: dict") == 1
    # the script changes nothing in the runbook it wraps, and runs each of its steps through it
    src = (ROOT / "results/ci/closure_fixedpoint.py").read_text()
    assert "rb.run_step(" in src and "rb.plan(" in src and "--force" not in src and "push\", \"-f" not in src


def test_the_stanza_names_the_generated_files_and_types_no_outcome():
    s = fx.stanza("w9")
    assert s.startswith(fx.BEGIN) and s.endswith(fx.END)
    for needle in ("results/ci/W9_CLOSING_OUTCOME.md", "results/ci/walks/w9.jsonl",
                   "make closure-fixedpoint-check CLOSURE_WAVE=w9", "claims none"):
        assert needle in s
    assert fx.stanza("w9") != fx.stanza("w8")
