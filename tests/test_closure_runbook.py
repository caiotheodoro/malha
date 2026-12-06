"""results/ci/closure_runbook.py: the D107 closing order as a resumable program (D133).

Every test runs in a scratch repository with the commands replaced by functions that
write what the real ones write. They show the order, the refusals and the resumption.
They do not show that a real closing run passes: that is the run itself, at the head.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import release_ordering as ro
from test_release_ordering import STEPS, commit, proof_receipt, source, write  # noqa: F401  (source: fixture)
from test_release_packaging import g

_spec = importlib.util.spec_from_file_location("closure_runbook", ROOT / "results/ci/closure_runbook.py")
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)

ci, HF, GH, CI = ro.ci, ro.HF_INDEX, ro.GH_INDEX, rb.CI
WAVE, BRANCH = "w17", "main"
RECORD = rb.record_path(WAVE)
ORDER = ["index", "preflight", "cross_gzip", "offline_proof", "slot", "pushed", "local_receipt",
         "hosted_receipts", "closing_record", "commit_receipts", "release_close"]


def head(repo: Path) -> str:
    return ro.git("rev-parse", "HEAD", repo=repo)


def src_of(repo: Path) -> str:
    return json.loads((repo / HF / "MANIFEST.json").read_text())["source"]["commit"]


def receipt(repo: Path, tier: str, **over) -> dict:
    return {"commit": head(repo), "tier": tier, "content_tree_sha256": ro.content_digest("HEAD", repo),
            "tree_clean_before": True, "tree_clean_after": True, "failing_tests": [],
            "all_steps_passed": True, "steps": [{"step": "lint", "status": "passed"}], **over}


class World:
    """What the commands of the runbook do, written by hand, and what was called."""

    def __init__(self, repo: Path):
        self.repo, self.calls, self.remote = repo, [], None
        self.red: set[str] = set()       # commands that exit 1
        self.stray: set[str] = set()     # commands that also write a source path
        self.hosted_pending = False
        self.verdict_yes = True

    def remote_head(self, repo, branch):
        return self.remote

    def run(self, cmd, repo) -> int:
        key = " ".join(cmd[-3:] if cmd[0] != "make" else cmd[:2])
        self.calls.append(key)
        if key in self.red:
            return 1
        if key in self.stray:
            write(repo, "docs/x.md", "a command wrote here\n")
        if cmd[:2] == ["make", "release-refresh"]:
            src = head(repo)
            write(repo, f"{HF}/MANIFEST.json", {"source": {"commit": src}})
            write(repo, f"{GH}/RELEASE.json", {"source": {"commit": src}})
            write(repo, f"{HF}/UPLOAD_PLAN.json", {
                "source_commit": src, "blockers": [],
                "manifest_sha256": ro.sha256((repo / HF / "MANIFEST.json").read_bytes())})
        elif cmd[:2] == ["make", "paper-preflight"]:
            write(repo, ro.hf.PREFLIGHT_REPORT, {"checks": [{
                "check": "release indexes: files under paper/ that differ",
                "detail": {i: {"source_commit": src_of(repo), "paper_changed_since": []}
                           for i in ro.INDEXES}}]})
            write(repo, "docs/PAPER_PREFLIGHT.md", "rendered\n")
        elif cmd[:2] == ["make", "hf-cross-gzip"]:
            write(repo, ro.cg.RECEIPT, {"source": {"commit": src_of(repo)},
                                        "committed_index_when_measured": {
                                            "same_commit": True, "commit_invariant_equal": True}})
            write(repo, ro.cg.NOTE, "rendered\n")
        elif cmd[:2] == ["make", "hf-offline-proof"]:
            write(repo, ro.OFFLINE_PROOF, proof_receipt(src_of(repo)))
            write(repo, ro.OFFLINE_PROOF_NOTE, "rendered\n")
        elif cmd[0] == "git" and cmd[1] == "push":
            self.remote = head(repo)
        elif cmd[:2] == ["make", "fresh-receipt"]:
            write(repo, ci.RECEIPT, receipt(repo, "full"))
            b = (repo / ci.RECEIPT).read_bytes()
            write(repo, rb.fc.RECORD, {
                "commit": head(repo), "tier": "full", "validation_invocations": 1,
                "steps": [{"step": "bootstrap", "exit_code": 0}, {"step": "ci_validate"}],
                "clone": {"clean_after_checkout": True}, "receipt_all_steps_passed": True,
                "receipt_sha256": hashlib.sha256(b).hexdigest()})
        elif cmd[:2] == ["make", "ci-fetch"]:
            write(repo, ci.OBSERVATION, {"observed": True})
            if self.hosted_pending:
                return 1
            for tier, rel in ci.ACTIONS_RECEIPTS.items():
                write(repo, rel, receipt(repo, tier))
        elif "results/ci/closing_record.py" in cmd:
            write(repo, RECORD, f"# record\n\n- {rb.YES if self.verdict_yes else 'no'}\n")
        elif cmd[:2] == ["make", "release-close"]:
            s = ro.status(repo)
            rec = ro.determined(repo, {**s, "verdict": "closed"})
            rec["publish_dry_run"] = ro.dry_run(repo, s["source_commit"], offline=True)
            (repo / ro.CLOSURE).write_bytes(ro.dumps(rec))
            (repo / ro.CLOSURE_NOTE).write_text(ro.render_record(rec))
        return 0


@pytest.fixture
def world(source):  # noqa: F811
    repo, _ = source
    # the runbook commits with the identity git finds, as it does in a real closing run;
    # the helpers of the other tests pass one in the environment of each call. A hosted
    # runner has none, so the scratch repository carries its own (D143).
    g(repo, "config", "user.name", "t")
    g(repo, "config", "user.email", "t" + "@example.invalid")
    return World(repo)


def go(w: World, **kw):
    lines: list[str] = []
    kw.setdefault("env", {"GITHUB_TOKEN": "x"})
    rc = rb.advance(w.repo, WAVE, BRANCH, remote_head=w.remote_head, runner=w.run,
                    out=lines.append, **kw)
    return rc, "\n".join(lines)


def state(w: World) -> dict:
    p = rb.plan(w.repo, WAVE, BRANCH, remote_head=w.remote_head)
    return {"next": p["next"], "done": [s["id"] for s in p["steps"] if s["done"]]}


def test_the_whole_order_runs_once_and_each_commit_holds_only_its_layer(world):
    start = head(world.repo)
    assert [s["id"] for s in rb.plan(world.repo, WAVE, BRANCH, remote_head=world.remote_head)["steps"]] == ORDER
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.OK, out
    assert world.calls == ["make release-refresh", "make paper-preflight", "make hf-cross-gzip",
                           "make hf-offline-proof", "push origin HEAD:refs/heads/main", "make fresh-receipt", "make ci-fetch",
                           "results/ci/closing_record.py --wave w17", "make release-close"]
    assert state(world) == {"next": None, "done": ORDER}
    assert ro.status(world.repo)["verdict"] == "closed" and ro.check(world.repo) == []
    commits = ro.git("rev-list", "--reverse", f"{start}..HEAD", repo=world.repo).split()
    layers = [{ro.layer_of(p) for p in ro.git("show", "--name-only", "--format=", c,
                                              repo=world.repo).split()} for c in commits]
    assert layers == [{"index"}, {"preflight"}, {"cross_gzip"}, {"offline_proof"}, {"ci"}, {"ci"}]
    assert ro.source_digest(start, world.repo) == ro.source_digest("HEAD", world.repo)
    # a closed head: calling again runs nothing
    n = len(world.calls)
    assert go(world, execute=True, push=True)[0] == rb.OK and len(world.calls) == n


def test_a_dry_run_runs_nothing_writes_nothing_and_commits_nothing(world):
    before = (head(world.repo), rb.dirty(world.repo))
    for cmd in ({}, {"once": True}, {"push": True}):
        rc, out = go(world, **cmd)
        assert rc == rb.OPEN and "dry run: nothing was run" in out and "would run: make release-refresh" in out
    assert world.calls == [] and (head(world.repo), rb.dirty(world.repo)) == before
    assert not rb.log_path(world.repo).exists()


def test_next_runs_one_step_and_a_later_call_resumes_where_it_stopped(world):
    seen = []
    for _ in range(len(ORDER) + 2):
        rc, _out = go(world, execute=True, once=True, push=True)
        seen.append(state(world)["next"])
        if rc == rb.OK:
            break
    # `slot` has no command and holds from the start, so it never is the next step
    assert seen == ["preflight", "cross_gzip", "offline_proof", "pushed", "local_receipt", "hosted_receipts",
                    "closing_record", "commit_receipts", "release_close", None]
    assert len(world.calls) == 9 and len(set(world.calls)) == 9      # nothing ran twice


def test_resuming_after_an_interruption_commits_what_was_written_without_running_it_again(world):
    go(world, execute=True, push=True)
    repo = world.repo
    # undo the last two commits but keep the files: the state of a run killed before its commits
    g(repo, "reset", "-q", "--soft", "HEAD~2")
    g(repo, "reset", "-q")
    assert state(world)["next"] == "commit_receipts"
    world.calls.clear()
    rc, out = go(world, execute=True)
    assert rc == rb.OK, out
    assert world.calls == []                                         # both steps were commit-only
    assert ro.check(repo) == [] and rb.dirty(repo) == []


def test_negative_control_no_push_without_the_flag(world):
    for name in ro.LAYER_NAMES[:-1]:
        STEPS[name](world.repo, src_of(world.repo) if name != "index" else head(world.repo))
    rc, out = go(world, execute=True)
    assert rc == rb.BLOCKED and "--push" in out and world.calls == []
    world.remote = head(world.repo)                                  # someone pushed it
    assert state(world)["next"] == "local_receipt"


def test_negative_control_no_token_blocks_before_anything_runs_and_names_no_value(world):
    rc, out = go(world, execute=True, push=True, env={})
    assert rc == rb.BLOCKED and "GITHUB_TOKEN" in out
    assert world.calls[-1] == "make fresh-receipt" and "make ci-fetch" not in world.calls
    assert state(world)["next"] == "hosted_receipts"
    rc, out = go(world, execute=True, push=True, env={"GH_TOKEN": "ghp_" + "a" * 36})
    assert rc == rb.OK and "ghp_" not in out
    assert "ghp_" not in rb.log_path(world.repo).read_text()


def test_negative_control_a_pending_hosted_run_blocks_and_commits_nothing(world):
    world.hosted_pending = True
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.BLOCKED and "call again" in out
    assert ro.status(world.repo)["verdict"] == "open"
    assert ro.git("log", "--format=%s", "--", CI, repo=world.repo) == ""   # no receipt committed
    world.hosted_pending = False
    world.calls.clear()
    assert go(world, execute=True, push=True)[0] == rb.OK
    assert world.calls[0] == "make ci-fetch" and "make fresh-receipt" not in world.calls


@pytest.mark.parametrize("cmd", ["make release-refresh", "make hf-cross-gzip", "make hf-offline-proof",
                                 "make fresh-receipt",
                                 "make release-close"])
def test_negative_control_a_failed_command_stops_the_order_and_commits_nothing(world, cmd):
    world.red.add(cmd)
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.REFUSED and "exited 1" in out and world.calls[-1] == cmd
    assert ro.check(world.repo) != []                                # no closed head with a record
    assert not [ln for ln in ro.git("log", "--format=%s", repo=world.repo).splitlines()
                if cmd in ln]


@pytest.mark.parametrize("cmd", ["make paper-preflight", "make ci-fetch", "make release-close"])
def test_negative_control_a_command_that_writes_outside_its_layer_is_not_committed(world, cmd):
    world.stray.add(cmd)
    start = head(world.repo)
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.REFUSED and "left changes outside" in out and "docs/x.md" in out
    assert "docs/x.md" in rb.dirty(world.repo)                       # and it is not reverted
    assert "docs/x.md" not in ro.git("log", "--name-only", "--format=", f"{start}..HEAD",
                                     repo=world.repo)
    n = len(world.calls)
    rc, out = go(world, execute=True, push=True)                     # nor is the next call fooled
    assert rc == rb.REFUSED and "uncommitted paths outside" in out and len(world.calls) == n


def test_negative_control_an_index_that_does_not_hold_is_not_committed_and_the_source_stays(world):
    """D149. The second walk of wave 8 committed step `index` three times in a row: the
    plan carried a blocker (the source commit was not on the remote), the step was committed
    all the same, and the next call indexed that commit."""
    real, blocked, before = world.run, {"on": True}, head(world.repo)

    def run(cmd, repo):
        rc = real(cmd, repo)
        if blocked["on"] and cmd[:2] == ["make", "release-refresh"]:
            plan = json.loads((repo / HF / "UPLOAD_PLAN.json").read_text())
            write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "blockers": ["source commit not pushed"]})
        return rc

    world.run = run
    for _ in range(3):  # however often it is called again, HEAD does not move
        rc, out = go(world, execute=True, once=True)
        assert rc == rb.REFUSED and "does not hold" in out and "nothing committed" in out
        assert head(world.repo) == before
    assert world.calls == ["make release-refresh"] * 3
    assert src_of(world.repo) == before  # the written index still names the source commit
    blocked["on"] = False  # the cause removed: the same call indexes the same commit
    rc, _ = go(world, execute=True, once=True)
    assert rc == rb.OPEN and state(world)["done"] == ["index"]
    assert src_of(world.repo) == before and ro.git("rev-parse", "HEAD~1", repo=world.repo) == before


def test_negative_control_a_source_change_sends_the_order_back_to_step_one(world):
    assert go(world, execute=True, push=True)[0] == rb.OK
    write(world.repo, "docs/x.md", "source, edited\n")
    commit(world.repo, "source moves")
    st = state(world)
    assert st == {"next": "index", "done": []}                        # no receipt survives it
    rc, out = go(world)
    assert rc == rb.OPEN and "source paths changed" in out and "docs/x.md" in out


def test_negative_control_a_record_that_says_no_is_left_uncommitted(world):
    world.verdict_yes = False
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.REFUSED and "verdict line is not yes" in out
    assert RECORD in rb.dirty(world.repo)
    assert ro.git("log", "--format=%s", "--", CI, repo=world.repo) == ""


def test_negative_control_red_or_stale_receipts_are_never_committed_as_a_closing_set(world):
    for name in ro.LAYER_NAMES[:-1]:
        STEPS[name](world.repo, src_of(world.repo) if name != "index" else head(world.repo))
    world.remote = head(world.repo)
    world.run(["make", "fresh-receipt", "CI_TIER=full"], world.repo)
    world.run(["make", "ci-fetch"], world.repo)
    world.run(["x", "results/ci/closing_record.py"], world.repo)
    assert state(world)["next"] == "commit_receipts"
    rel = ci.ACTIONS_RECEIPTS["full"]
    for over in ({"steps": [{"step": "test", "status": "failed"}], "all_steps_passed": False},
                 {"content_tree_sha256": "0" * 64}, {"failing_tests": ["t"]},
                 {"tree_clean_after": False}):
        write(world.repo, rel, receipt(world.repo, "full", **over))
        assert state(world)["next"] == "hosted_receipts", over
    (world.repo / rel).unlink()
    assert state(world)["next"] == "hosted_receipts"


def test_negative_control_an_unarchived_slot_is_not_overwritten(world):
    repo = world.repo
    old = receipt(repo, "full", content_tree_sha256="1" * 64)         # an earlier wave's receipt
    write(repo, ci.RECEIPT, old)
    commit(repo, "a receipt of an earlier head, in the slot, in no archive directory")
    for name in ro.LAYER_NAMES[:-1]:
        STEPS[name](repo, src_of(repo) if name != "index" else head(repo))
    world.remote = head(repo)
    assert state(world)["next"] == "slot"
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.REFUSED and "in no archive directory" in out and world.calls == []
    assert json.loads((repo / ci.RECEIPT).read_text()) == old
    write(repo, f"{CI}w7/validation_receipt.json", old)               # archived byte for byte
    commit(repo, "archive the slot")
    world.remote = head(repo)
    assert state(world)["next"] == "local_receipt"


def test_negative_control_wave_and_branch_are_checked_before_anything_is_read(world, monkeypatch):
    for wave, branch, said in (("w99", BRANCH, "holds no wave"), ("w5", BRANCH, "archived"),
                               (WAVE, None, f"not on `{rb.branch_of(WAVE)}`")):
        lines = []
        rc = rb.advance(world.repo, wave, branch, execute=True, runner=world.run, out=lines.append)
        assert rc == rb.REFUSED and said in "\n".join(lines) and world.calls == []
    # an earlier open wave whose record exists owns the slot until it is archived. Wave 7
    # is archived in the committed script (D141); it is opened again here for the control
    monkeypatch.setitem(rb.cr.WAVES, "w7", (rb.cr.HERE, "HEAD", rb.cr.HERE / "W7_CLOSING.md"))
    monkeypatch.setattr(rb.cr, "ARCHIVED", rb.cr.ARCHIVED - {"w7"})
    write(world.repo, rb.record_path("w7"), "x\n")
    commit(world.repo, "w7 record")
    rc, out = go(world, execute=True, push=True)
    assert rc == rb.REFUSED and "W7_CLOSING.md exists and wave w7 is not archived" in out


def test_the_first_dirty_path_is_read_whole(world):
    """`git status --porcelain` begins a modified path with a space; a stripped output
    shifted the first path by one character (as scripts/ci_validate.py found before)."""
    write(world.repo, "docs/x.md", "edited\n")
    assert rb.dirty(world.repo) == ["docs/x.md"] == ro.dirty(world.repo)


def test_this_branch_holds_the_runbook_where_it_changes_no_content_hash():
    assert ro.layer_of("results/ci/closure_runbook.py") == "ci"
    # wave 7 was closed and archived at the wave-8 integration (D141), wave 8 at the wave-9 one (D154),
    # wave 9 at the wave-10 one (D165), wave 10 at the wave-11 one (D176); wave 11 is the open one
    # wave 11 by the wave-13 lane of D190; wave 12 has no slot of its own; wave 13 at the wave-14 integration
    # in the order D203 prints (D211); wave 14 at the wave-15 integration in the order D217 prints;
    # wave 15 at the wave-16 integration in the order D217 prints;
    # wave 16 at the wave-17 integration in the order D217 prints;
    # wave 17 is the open one
    assert rb.open_waves() == ["w17"] and {"w7", "w8", "w9", "w10", "w11", "w13", "w14", "w15", "w16"} <= rb.cr.ARCHIVED
    assert "w12" not in rb.cr.WAVES and rb.cr.CLOSED_BY_EARLIER_ORDER == {"w12": "w11"}
    text = (ROOT / "docs/RELEASE_ORDERING.md").read_text() + (ROOT / "Makefile").read_text()
    for cmd in ("closure-plan", "closure-run", "closure-verify"):
        assert cmd in text
    p = rb.plan(ROOT, "w17", ro.git("rev-parse", "--abbrev-ref", "HEAD"), remote_head=lambda *_: None)
    assert [s["id"] for s in p["steps"]] == ORDER and p["schema"] == "malha-closure-runbook/1"


def test_the_record_of_an_open_wave_names_the_earlier_waves_that_have_none(monkeypatch, tmp_path):
    cr = rb.cr
    obs = {"observed_at_utc": "t", "branches": []}
    (tmp_path / "github_observation.json").write_text(json.dumps(obs))
    monkeypatch.setitem(cr.WAVES, "w17", (tmp_path, "HEAD", tmp_path / "W17_CLOSING.md"))
    # wave 7 is archived in the committed script (D141); first as it was while still open
    archived = cr.ARCHIVED
    monkeypatch.setattr(cr, "ARCHIVED", archived - {"w7"})
    text = cr.render("w17")
    assert text.startswith("# Wave-17 closing record") and "hillclimb/w17-integrated-malha" in text
    assert "No record exists for waves 6 and 7" in text and "**no**" in text and rb.YES not in text
    # D190: wave 12 is not a wave pushed without receipts; its head is the end of wave 11's order
    assert "Wave 12 has no record of its own" in text and "waves 6 and 7 and 12" not in text
    assert "MISSING results/ci/validation_receipt.json" in text
    monkeypatch.setattr(cr, "ARCHIVED", archived)
    assert "w7" in archived and "No record exists for wave 6:" in cr.render("w17")
