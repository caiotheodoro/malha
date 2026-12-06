"""The base of the frozen gate comes from a committed record whose last entry is the
previous integrated head (scripts/frozen_base.py, D111). Before it, the hosted gate
compared with origin/v22-exploratory-snapshot at every integrated head."""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATTERN = "hillclimb/w{wave}-integrated-malha"
# the paths the gate held when D111 was written; the gate may hold more, never fewer
HELD_AT_D111 = {
    "src", "taxonomy.json", "CONTRACTS.md", "AGENTS.md", "PRE-REGISTRATION.md",
    "PRE-REGISTRATION-V2.md", "PRE-REGISTRATION-V3.md",
    "results/v22/prereg_v3_provenance.json", "results/v22/prereg_v3_contrasts.json",
    "results/v22/design", "results/v22/episodes_v22.jsonl", "results/v22/episodes_frontier.jsonl",
    "results/v2/episodes_v21.jsonl", "results/v2/episodes_api.jsonl"}


def _load(name: str):
    key = f"_malha_frozen_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


B = _load("frozen_base")
G = _load("release_gate")
ci = _load("ci_validate")
F = _load("fresh_clone_receipt")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture(autouse=True)
def _no_actions_env(monkeypatch):
    for k in ("GITHUB_REF_NAME", "GITHUB_HEAD_REF", "GITHUB_BASE_REF"):
        monkeypatch.delenv(k, raising=False)


PATHS = ["src", "taxonomy.json", "results/sealed.jsonl"]


def _commit(root: Path, msg: str) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", msg)
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture()
def toy(tmp_path):
    """snapshot -> w1 head -> w2 head -> one lane commit, on branch `lane`."""
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "results").mkdir()
    _git(root, "init", "-q", "-b", "lane")
    (root / "src/a.py").write_text("x = 1\n")
    (root / "taxonomy.json").write_text("{}\n")
    (root / "results/sealed.jsonl").write_text("{}\n")
    snap = _commit(root, "snapshot")
    (root / "doc.md").write_text("one\n")
    w1 = _commit(root, "w1 head")
    (root / "doc.md").write_text("two\n")
    w2 = _commit(root, "w2 head")
    (root / "doc.md").write_text("three\n")
    _commit(root, "lane work")
    rec = {"integrated_ref_pattern": PATTERN,
           "bases": [{"ref": "v22-exploratory-snapshot", "wave": None, "commit": snap},
                     {"ref": PATTERN.format(wave=1), "wave": 1, "commit": w1},
                     {"ref": PATTERN.format(wave=2), "wave": 2, "commit": w2}]}
    return root, rec


def _gate(root, rec, **kw) -> tuple[int, str]:
    lines: list[str] = []
    rc = B.gate(rec, root=root, paths=PATHS, out=lines.append, **kw)
    return rc, "\n".join(lines)


# ---------------------------------------------------------------- the gate on a toy history
def test_gate_passes_and_names_the_previous_integrated_head(toy):
    root, rec = toy
    rc, out = _gate(root, rec)
    assert rc == 0, out
    assert out.count("identical to") == 3
    assert f"previous integrated head {PATTERN.format(wave=2)} at {rec['bases'][-1]['commit'][:12]}" in out


def test_a_changed_frozen_or_sealed_path_fails_against_every_base(toy):
    root, rec = toy
    for path in ("src/a.py", "taxonomy.json", "results/sealed.jsonl"):
        old = (root / path).read_text()
        (root / path).write_text(old + "changed\n")
        rc, out = _gate(root, rec)
        assert rc == 1 and f"UNCOMMITTED: M {path}" in out             # uncommitted
        _commit(root, f"touch {path}")
        rc, out = _gate(root, rec)
        assert rc == 1 and out.count(f"): {path}") == 3                # committed, all three bases
        (root / path).write_text(old)
        _commit(root, f"restore {path}")


def test_a_change_that_was_reverted_after_the_previous_head_still_fails(toy):
    # an end-to-end diff is empty here; the single-base gate before D111 passed this
    root, rec = toy
    (root / "src/a.py").write_text("x = 2\n")
    touched = _commit(root, "edit frozen")
    (root / "src/a.py").write_text("x = 1\n")
    _commit(root, "put it back")
    assert B.compare(rec["bases"][-1]["commit"], PATHS, root) == []
    rc, out = _gate(root, rec)
    assert rc == 1 and f"TOUCHED after {PATTERN.format(wave=2)}: commit {touched[:12]}" in out


def test_a_base_that_is_absent_or_outside_the_history_is_a_failure_not_a_skip(toy):
    root, rec = toy
    gone = json.loads(json.dumps(rec))
    gone["bases"][-1]["commit"] = "0" * 39 + "1"
    rc, out = _gate(root, gone)
    assert rc == 1 and "ABSENT" in out and "SKIPPED" not in out
    # a commit the clone has, on a branch that was never merged
    _git(root, "checkout", "-q", "-b", "side", rec["bases"][1]["commit"])
    side = _commit(root, "side")
    _git(root, "checkout", "-q", "lane")
    off = json.loads(json.dumps(rec))
    off["bases"][-1]["commit"] = side
    rc, out = _gate(root, off)
    assert rc == 1 and "NOT AN ANCESTOR" in out
    # entries out of order are not a chain
    swapped = json.loads(json.dumps(rec))
    swapped["bases"][1]["commit"], swapped["bases"][2]["commit"] = (
        rec["bases"][2]["commit"], rec["bases"][1]["commit"])
    rc, out = _gate(root, swapped)
    assert rc == 1 and "NOT A CHAIN" in out


def test_a_later_integrated_head_in_the_history_makes_the_record_stale(toy):
    root, rec = toy
    w3 = _commit(root, "w3 head")
    _commit(root, "next lane")
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=3)}", w3)
    rc, out = _gate(root, rec)
    assert rc == 1 and "STALE" in out and "wave 3" in out
    # advancing the record closes it, by appending
    new = B.advance(rec, f"origin/{PATTERN.format(wave=3)}", root)
    assert new["bases"][:-1] == rec["bases"]
    assert new["bases"][-1] == {"ref": PATTERN.format(wave=3), "wave": 3, "commit": w3}
    rc, out = _gate(root, new)
    assert rc == 0, out
    assert "1 integrated-head refs" in out


def test_the_branch_being_built_is_not_a_previous_head(toy, monkeypatch):
    root, rec = toy
    # the integrated branch of the next wave, pushed once and then extended locally
    pushed = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-q", "-b", PATTERN.format(wave=3))
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=3)}", pushed)
    _commit(root, "second integration commit")
    assert _gate(root, rec)[0] == 0
    # a lane built on that branch by the hosted job of a pull request into it
    _git(root, "checkout", "-q", "-b", "lane2")
    assert _gate(root, rec)[0] == 1
    monkeypatch.setenv("GITHUB_BASE_REF", PATTERN.format(wave=3))
    assert _gate(root, rec)[0] == 0


def test_a_listed_ref_that_moved_is_seen(toy):
    root, rec = toy
    w2 = rec["bases"][-1]["commit"]
    later = _git(root, "rev-parse", "HEAD")
    _commit(root, "more")
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=2)}", later)
    rc, out = _gate(root, rec)
    assert rc == 1 and "STALE" in out and "moved" in out
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=2)}", w2)
    assert _gate(root, rec)[0] == 0
    # a ref of a listed wave that does not contain the listed commit
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=2)}",
         rec["bases"][1]["commit"])
    rc, out = _gate(root, rec)
    assert rc == 1 and "does not contain the listed" in out


def test_an_explicit_base_is_compared_as_well_never_instead(toy):
    root, rec = toy
    rc, out = _gate(root, rec, extra_base="HEAD~1")
    assert rc == 0 and out.count("identical to") == 4
    rc, out = _gate(root, rec, extra_base="no-such-ref")
    assert rc == 1 and "ABSENT: explicit base no-such-ref" in out
    # the record still decides when the explicit base agrees with HEAD
    (root / "taxonomy.json").write_text('{"x": 1}\n')
    _commit(root, "touch frozen")
    rc, out = _gate(root, rec, extra_base="HEAD")
    assert rc == 1 and "identical to HEAD" in out and out.count("): taxonomy.json") == 3


def test_advance_appends_and_refuses_what_is_not_the_next_head(toy):
    root, rec = toy
    head = _git(root, "rev-parse", "HEAD")
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=3)}", head)
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=2)}", head)
    _git(root, "update-ref", "refs/remotes/origin/some-branch", head)
    _git(root, "update-ref", f"refs/remotes/origin/{PATTERN.format(wave=4)}", rec["bases"][1]["commit"])
    with pytest.raises(SystemExit, match="not after the last listed wave"):
        B.advance(rec, f"origin/{PATTERN.format(wave=2)}", root)
    with pytest.raises(SystemExit, match="not named like"):
        B.advance(rec, "origin/some-branch", root)
    with pytest.raises(SystemExit, match="does not descend"):
        B.advance(rec, f"origin/{PATTERN.format(wave=4)}", root)
    with pytest.raises(SystemExit, match="not in this clone"):
        B.advance(rec, "origin/nothing", root)
    before = json.dumps(rec)
    new = B.advance(rec, f"origin/{PATTERN.format(wave=3)}", root)
    assert json.dumps(rec) == before and len(new["bases"]) == len(rec["bases"]) + 1
    assert B.record_problems(new) == []


@pytest.mark.parametrize("edit, needle", [
    (lambda r: r.update(bases=[]), "lists no base"),
    (lambda r: r["bases"][-1].update(commit="abc123"), "not a full commit id"),
    (lambda r: r["bases"][-1].update(ref="main"), "not the pattern"),
    (lambda r: r["bases"][-1].update(wave=1), "not strictly increasing"),
    (lambda r: r["bases"][-1].update(wave=None), "only the first entry"),
    (lambda r: r["bases"][-1].update(commit=r["bases"][0]["commit"]), "listed twice"),
    (lambda r: r.update(bases=r["bases"][:1]), "no integrated head"),
    (lambda r: r.update(integrated_ref_pattern="x"), "no {wave}"),
])
def test_a_malformed_record_fails_the_gate(toy, edit, needle):
    root, rec = toy
    assert B.record_problems(rec) == []
    edit(rec)
    assert any(needle in p for p in B.record_problems(rec))
    rc, out = _gate(root, rec)
    assert rc == 1 and "malformed" in out


# ---------------------------------------------------------------- the committed record
def test_committed_record_is_well_formed_and_ends_at_an_integrated_head():
    rec = B.load()
    assert B.record_problems(rec) == []
    assert rec["bases"][0]["ref"] == "v22-exploratory-snapshot"       # the base used before D111 stays
    waves = [b["wave"] for b in rec["bases"][1:]]
    assert waves == list(range(1, len(waves) + 1))                    # no integrated head left out
    d = B.describe(rec)
    assert d["role"] == B.ROLE_PREVIOUS and d["source"] == B.RECORD
    assert (d["ref"], d["commit"]) == (rec["bases"][-1]["ref"], rec["bases"][-1]["commit"])
    assert d["ref"] == PATTERN.format(wave=waves[-1])
    assert [c["commit"] for c in d["chain"]] == [b["commit"] for b in rec["bases"]]
    assert d["source_sha256"] == B.record_sha256()


def test_committed_record_against_this_clone():
    """History only, so that an uncommitted edit under way does not fail the test step;
    the content comparison is the frozen_gate step."""
    rec = B.load()
    if any(B.resolve(b["commit"]) is None for b in rec["bases"]):
        pytest.skip("shallow clone: a listed base is absent (the frozen_gate step fails there)")
    prev = None
    for b in rec["bases"]:
        assert B.is_ancestor(b["commit"], "HEAD"), b["ref"]
        assert prev is None or B.is_ancestor(prev, b["commit"]), b["ref"]
        prev = b["commit"]
    problems, _ = B.staleness(rec)
    assert problems == []
    # where the clone holds the remote branch of a listed head, it contains that commit
    for b in rec["bases"]:
        tip = B.resolve(f"refs/remotes/origin/{b['ref']}")
        if tip is not None:
            assert B.is_ancestor(b["commit"], tip), b["ref"]


def test_the_gate_holds_every_path_it_held_before():
    paths = B.gated_paths()
    assert paths == G.FROZEN_PATHS + G.SEALED_PATHS
    assert HELD_AT_D111 <= set(paths)


# ---------------------------------------------------------------- wiring
def test_no_default_names_a_remote_branch():
    assert ci.DEFAULT_FROZEN_BASE is None and F.DEFAULT_FROZEN_BASE is None
    mk = (ROOT / "Makefile").read_text()
    assert re.search(r"^FROZEN_BASE \?=\s*$", mk, re.MULTILINE) and re.search(r"^BASE \?=\s*$", mk, re.MULTILINE)
    target = mk.split("\nfrozen-gate:")[1].split("\n\n")[0]
    assert "scripts/frozen_base.py gate" in target and "release_gate.py frozen" not in target


def test_workflow_jobs_use_the_record_and_fetch_the_history_it_needs():
    wf = (ROOT / ".github/workflows/repro.yml").read_text()
    jobs = wf.split("\njobs:\n")[1]
    runs = re.findall(r"scripts/ci_validate\.py run --tier (\w+)([^\n]*(?:\n\s+--[^\n]*)*)", jobs)
    assert sorted(t for t, _ in runs) == ["extended", "full"]
    for tier, rest in runs:
        assert "--frozen-base" not in rest, tier                      # the default: the record
        assert "frozen_gate" in [n for n, _, _ in ci.TIERS[tier]]
    assert "FROZEN_BASE" not in wf and "v22-exploratory-snapshot" not in wf
    assert jobs.count("fetch-depth: 0") == jobs.count("actions/checkout@") == 2


def test_run_step_command_and_receipt_field(monkeypatch, tmp_path):
    seen = []

    def fake_step(name, cmd, needs, env, logdir):
        seen.append(cmd)
        return {"step": name, "command": " ".join(cmd), "status": "passed", "exit_code": 0,
                "seconds": 0}

    monkeypatch.setattr(ci, "run_step", fake_step)
    monkeypatch.setattr(ci, "TIERS", {**ci.TIERS, "validate": [("frozen_gate", None, [])]})
    rec = B.load()
    a = argparse.Namespace(tier="validate", out=str(tmp_path / "r.json"),
                           logdir=str(tmp_path / "logs"), frozen_base=None, tmpdir=None)
    ci.cmd_run_locked(a)
    fb = json.loads((tmp_path / "r.json").read_text())["frozen_base"]
    assert seen[-1] == ["make", "frozen-gate"]
    assert fb == B.describe(rec) and "also" not in fb
    assert fb["commit"] == rec["bases"][-1]["commit"] and fb["role"] == "previous_integrated_head"
    a.frozen_base = "HEAD"
    ci.cmd_run_locked(a)
    fb = json.loads((tmp_path / "r.json").read_text())["frozen_base"]
    assert seen[-1] == ["make", "frozen-gate", "BASE=HEAD"]
    assert fb["commit"] == rec["bases"][-1]["commit"]                 # still the record's head
    assert fb["also"] == {"ref": "HEAD", "commit": ci.git("rev-parse", "HEAD")}
    a.frozen_base = "no-such-ref"
    ci.cmd_run_locked(a)
    r = json.loads((tmp_path / "r.json").read_text())
    assert r["steps"][0]["status"] == "not_run" and not r["all_steps_passed"]
    assert r["frozen_base"]["also"] == {"ref": "no-such-ref", "commit": None}


def test_a_current_committed_receipt_names_the_previous_integrated_head():
    """A receipt about this tree was written by this gate, so it names the record. A
    receipt about an older tree is stale by `make ci-receipt-check` and is not read here."""
    head = ci.content_tree_sha256("HEAD")
    rec = B.load()
    for p in ci.RECEIPTS:
        f = ROOT / p
        if not f.is_file():
            continue
        r = json.loads(f.read_text())
        if r.get("content_tree_sha256") != head:
            continue
        fb = r["frozen_base"]
        assert fb.get("role") == B.ROLE_PREVIOUS, p
        assert fb["commit"] == rec["bases"][-1]["commit"], p
        assert fb["source_sha256"] == B.record_sha256(), p
        assert "v22-exploratory-snapshot" not in fb["ref"], p
        step = next(s for s in r["steps"] if s["step"] == "frozen_gate")
        assert step["status"] == "passed" and step["command"].startswith("make frozen-gate"), p
