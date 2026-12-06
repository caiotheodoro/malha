"""Which commit the evidence of a closed head is about (results/ci/evidence_atomicity.py, D178).

A closed head is built in a scratch repository, commit by commit, the way the D107 order
leaves one: a source commit, the commit that carries the pushed-head entry, the commit of
the receipts, the commit of the step-5 record. Each attack changes one thing about the
order of those and names the rule that has to refuse it. Then the heads this repository
closed are read from their git objects. No network, no token, no test run.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_test_evidence_atomicity_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


ea = _load("evidence_atomicity")
ci, ro, fc = ea.ci, ea.ro, ea.fc
WAVE = "w90"
BRANCH = ea.branch_of(WAVE)
RUN_ID = 7


def g(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def put(repo: Path, rel: str, data) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, (dict, list)):
        data = json.dumps(data, indent=1) + "\n"
    p.write_bytes(data.encode() if isinstance(data, str) else data)


def commit(repo: Path, msg: str) -> str:
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "--allow-empty", "-m", msg)
    return g(repo, "rev-parse", "HEAD")


def sha(repo: Path, rel: str) -> str:
    return hashlib.sha256((repo / rel).read_bytes()).hexdigest()


def receipt(repo: Path, run: str, tier: str) -> dict:
    return {"commit": run, "tier": tier, "content_tree_sha256": ro.content_digest(run, repo),
            "tree_clean_before": True, "tree_clean_after": True, "steps": [], "all_steps_passed": True}


def source(tmp_path: Path) -> tuple[Path, str, str]:
    """A repository up to the commit the receipts are run on: (repo, entry, run commit)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    g(repo, "init", "-q", "-b", BRANCH)
    g(repo, "config", "user.name", "t")
    g(repo, "config", "user.email", "t" + "@example.invalid")
    g(repo, "config", "commit.gpgsign", "false")
    put(repo, "src.txt", "source\n")
    put(repo, "results/ci/closing_record.py", "PUSHED_HEAD = {}\n")
    put(repo, "results/ci/skip_profile/README.md", "the archived receipts\n")
    put(repo, "results/ci/slot_guard/probe.json", {"opened": []})
    put(repo, "results/ci/w89/validation_receipt.json", {"commit": "0" * 40})
    put(repo, ea.ledger_path(WAVE), "")
    entry = commit(repo, "source: what origin holds after step 3")
    put(repo, "results/ci/closing_record.py", f'PUSHED_HEAD = {{"{WAVE}": "{entry}"}}\n')
    run = commit(repo, "the pushed-head entry")
    return repo, entry, run


def write_slot(repo: Path, entry: str, runs: dict[str, str], *, remote_head: str | None = None) -> None:
    """Steps 4: the receipts, the fresh-clone record, the observation, the record, the ledger row."""
    tiers = {ci.RECEIPT: "full", **{p: t for t, p in ci.ACTIONS_RECEIPTS.items()}}
    for p in ci.RECEIPTS:
        put(repo, p, receipt(repo, runs[p], tiers[p]))
    put(repo, fc.RECORD, {"commit": runs[ci.RECEIPT], "tier": "full", "receipt_sha256": sha(repo, ci.RECEIPT)})
    hosted = runs[ea.HOSTED[0]]
    put(repo, ci.OBSERVATION, {
        "branches": [{"branch": BRANCH, "remote_head": remote_head or hosted,
                      "runs_at_remote_head": [{"id": RUN_ID, "status": "completed", "conclusion": "success"}]}],
        "actions_receipts": [{"path": p, "run_id": RUN_ID, "sha256": sha(repo, p),
                              "artifact": f"validation-receipt-{runs[p]}"} for p in ea.HOSTED]})
    put(repo, ea.record_path(WAVE), "Every receipt green and about that content: **yes**.\n")
    rows = [{"event": "walk_open", "walk": 1},
            {"event": "pushed_head_entry", "walk": 1, "entry": entry},
            {"event": "receipts_closed", "walk": 1, "content_tree_sha256": ro.content_digest("HEAD", repo),
             "files": {p: sha(repo, p) for p in (*ci.RECEIPTS, ea.record_path(WAVE))}}]
    put(repo, ea.ledger_path(WAVE), "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    put(repo, ea.outcome_path(WAVE), "rendered from the ledger\n")


def write_closure(repo: Path) -> None:
    """Step 5: the record that names every file under results/ci/ but itself."""
    files = [p for p in g(repo, "ls-files", "--", "results/ci/").splitlines()
             if p not in (ro.CLOSURE, ro.CLOSURE_NOTE)]
    put(repo, ro.CLOSURE, {"verdict": "closed", "layer_files_sha256": {"ci": {p: sha(repo, p) for p in files}}})
    put(repo, ro.CLOSURE_NOTE, "closed\n")


def close(repo: Path, entry: str, run: str, **kw) -> str:
    write_slot(repo, entry, {p: run for p in ci.RECEIPTS}, **kw)
    commit(repo, "step commit_receipts")
    write_closure(repo)
    return commit(repo, "step release_close")


def rules(repo: Path, rev: str = "HEAD") -> list[str]:
    return ea.read(repo, rev, WAVE)["rules_not_held"]


# ------------------------------------------------------------ the order as it is walked


def test_a_head_closed_in_order_is_atomic(tmp_path):
    repo, entry, run = source(tmp_path)
    head = close(repo, entry, run)
    f = ea.read(repo, "HEAD", WAVE)
    assert f["verdict"] == "atomic" and f["problems"] == []
    assert f["head"] == head and set(f["run_commits"].values()) == {run} and f["pushed_head_entry"] == entry
    after = f["commits_after_each_run_commit"][run]
    assert [r["parents"] for r in after] == [1, 1] and after[-1]["commit"] == head
    assert all(ea.is_closing_write(p, WAVE) for p in f["paths_changed_after_the_earliest_run"])
    # read from the objects: the working tree is not consulted
    put(repo, ci.RECEIPT, {"commit": "f" * 40})
    assert ea.read(repo, head, WAVE) == f


def test_run_commits_that_differ_in_a_closing_write_are_reported_and_held(tmp_path):
    """A ledger row written between the push and the local run moves HEAD, not origin."""
    repo, entry, run = source(tmp_path)
    put(repo, ea.ledger_path(WAVE), json.dumps({"event": "call_stopped", "walk": 1}) + "\n")
    local = commit(repo, "a stopped call, as a row")
    write_slot(repo, entry, {ci.RECEIPT: local, **{p: run for p in ea.HOSTED}})
    commit(repo, "step commit_receipts")
    write_closure(repo)
    commit(repo, "step release_close")
    f = ea.read(repo, "HEAD", WAVE)
    assert f["verdict"] == "atomic", f["problems"]
    assert f["distinct_run_commits"] == 2 and len(f["commits_after_each_run_commit"][run]) == 3


def test_failed_evidence_of_the_wave_is_a_closing_write(tmp_path):
    repo, entry, run = source(tmp_path)
    put(repo, f"results/ci/walks/{WAVE}/walk-1/failed-local_receipt/validation_receipt.json", {"red": True})
    commit(repo, "a failed step, its receipt kept as failed evidence")
    close(repo, entry, run)
    assert rules(repo) == []


# ------------------------------------------------------------ evidence of another commit


def test_run_commit_known_refuses_a_commit_the_repository_does_not_hold(tmp_path):
    repo, entry, run = source(tmp_path)
    write_slot(repo, entry, {p: run for p in ci.RECEIPTS})
    r = json.loads((repo / ci.RECEIPT).read_text())
    put(repo, ci.RECEIPT, {**r, "commit": "ab" * 20})
    commit(repo, "step commit_receipts")
    assert "run_commit_known" in rules(repo)
    put(repo, ci.RECEIPT, {k: v for k, v in r.items() if k != "commit"})
    commit(repo, "a receipt that names nothing")
    assert "run_commit_known" in rules(repo)


def test_run_commit_on_history_refuses_a_commit_of_another_line_with_equal_contents(tmp_path):
    """The hash gate's blind spot: equal contents outside results/ci/, and not an ancestor."""
    repo, entry, run = source(tmp_path)
    g(repo, "checkout", "-q", "-b", "side", entry)
    put(repo, "results/ci/closing_record.py", "PUSHED_HEAD = {}  # another program\n")
    side = commit(repo, "same contents outside results/ci/, another results/ci/")
    g(repo, "checkout", "-q", BRANCH)
    assert ro.content_digest(side, repo) == ro.content_digest(run, repo)
    write_slot(repo, entry, {ci.RECEIPT: run, **{p: side for p in ea.HOSTED}})
    commit(repo, "step commit_receipts")
    write_closure(repo)
    commit(repo, "step release_close")
    # every receipt is green and states the head's hash: what the closing gates compare
    head_content = ro.content_digest("HEAD", repo)
    assert all(ci.receipt_problems(json.loads((repo / p).read_text()), head_content) == [] for p in ci.RECEIPTS)
    f = ea.read(repo, "HEAD", WAVE)
    assert "run_commit_on_history" in f["rules_not_held"]
    assert any(side[:12] in b["problem"] for b in f["problems"])


def test_receipt_hash_is_of_its_commit_refuses_a_hash_written_for_another_commit(tmp_path):
    """A receipt that names an old commit and states the head's hash."""
    repo, entry, _ = source(tmp_path)
    old = g(repo, "rev-parse", "HEAD~1")
    put(repo, "src.txt", "source, changed after the entry\n")
    run2 = commit(repo, "a source change")
    write_slot(repo, entry, {p: run2 for p in ci.RECEIPTS})
    r = json.loads((repo / ci.RECEIPT).read_text())
    put(repo, ci.RECEIPT, {**r, "commit": old})
    put(repo, fc.RECORD, {"commit": old, "tier": "full", "receipt_sha256": sha(repo, ci.RECEIPT)})
    commit(repo, "step commit_receipts")
    assert ci.receipt_problems(json.loads((repo / ci.RECEIPT).read_text()), ro.content_digest("HEAD", repo)) == []
    got = rules(repo)
    assert "receipt_hash_is_of_its_commit" in got and "closing_writes_only" in got


def test_receipt_hash_is_of_its_commit_refuses_a_stale_receipt(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run)
    put(repo, "src.txt", "source of the next wave\n")
    commit(repo, "a source change after the head was closed")
    got = rules(repo)
    assert "receipt_hash_is_of_its_commit" in got and "closing_writes_only" in got


def test_slot_receipt_not_moved_refuses_a_byte_copy_substituted_from_an_archive(tmp_path):
    """A moved-receipt substitution can satisfy every hash comparison: the tracked tree
    outside results/ci/ is unchanged. Atomicity must still refuse the bytes because a
    stored wave archive already contains exactly them."""
    repo, entry, run = source(tmp_path)
    copied = json.dumps(receipt(repo, run, "full"), indent=1) + "\n"
    put(repo, "results/ci/w89/validation_receipt.json", copied)
    commit(repo, "the same bytes stored under an earlier wave")
    close(repo, entry, run)
    head_content = ro.content_digest("HEAD", repo)
    # the blind spot is real: freshness, cleanliness and step status all say yes
    assert ci.receipt_problems(json.loads((repo / ci.RECEIPT).read_text()), head_content) == []
    f = ea.read(repo, "HEAD", WAVE)
    assert "slot_receipt_not_moved" in f["rules_not_held"]
    assert any("stored receipt moved or left in the slot" in b["problem"]
               for b in f["problems"] if b["rule"] == "slot_receipt_not_moved")
    prov = f["slot_receipt_provenance"][ci.RECEIPT]
    assert prov["status"] == "moved_archived_receipt"
    assert prov["stored_sources"] == ["results/ci/w89/validation_receipt.json"]
    assert "byte_identical_to_stored_receipt" in prov["codes"]


# ------------------------------------------------------------ what was committed in between

BETWEEN = {
    "the skip-profile rendering": ("results/ci/skip_profile/README.md", "rendered again\n"),
    "a slot-guard record": ("results/ci/slot_guard/probe.json", '{"opened": ["x"]}\n'),
    "a program under results/ci/": ("results/ci/closing_record.py", "PUSHED_HEAD = {}\n"),
    "an archived receipt": ("results/ci/w89/validation_receipt.json", "{}\n"),
    "the ledger of another wave": ("results/ci/walks/w89.jsonl", "{}\n"),
    "a new file under results/ci/": ("results/ci/final_head_tests/w89/FINAL_HEAD_TESTS.json", "{}\n"),
}


@pytest.mark.parametrize("what", sorted(BETWEEN))
def test_closing_writes_only_refuses_a_commit_between_the_run_and_the_head(tmp_path, what):
    """Each is under results/ci/, so the content hash of the head is the receipts' hash."""
    repo, entry, run = source(tmp_path)
    rel, text = BETWEEN[what]
    put(repo, rel, text)
    mid = commit(repo, f"after the receipts ran: {what}")
    assert ro.content_digest(mid, repo) == ro.content_digest(run, repo)
    close(repo, entry, run)
    f = ea.read(repo, "HEAD", WAVE)
    want = ["closing_writes_only"]
    if what == "an archived receipt":
        # Changing the latest archive after the run also means the run commit does not
        # hold that archive as the head does; the provenance rule names the same attack.
        want.append("slot_receipt_not_moved")
    assert f["rules_not_held"] == sorted(want), f["problems"]
    assert any(rel in b["problem"] and mid[:12] in b["problem"] for b in f["problems"])


def test_closing_writes_only_refuses_a_change_that_was_changed_back(tmp_path):
    """Per commit, not as a difference of two trees: the head equals the run commit there."""
    repo, entry, run = source(tmp_path)
    rel = "results/ci/skip_profile/README.md"
    before = (repo / rel).read_bytes()
    put(repo, rel, "rendered against the new slot\n")
    commit(repo, "the rendering moves")
    put(repo, rel, before)
    commit(repo, "the rendering moves back")
    close(repo, entry, run)
    assert g(repo, "diff", "--name-only", run, "HEAD", "--", rel) == ""
    assert rules(repo) == ["closing_writes_only"]


def test_closing_writes_only_refuses_the_same_change_in_the_commit_of_the_receipts(tmp_path):
    """What the wave-5 closing commit did: a program and an archive beside the receipts."""
    repo, entry, run = source(tmp_path)
    write_slot(repo, entry, {p: run for p in ci.RECEIPTS})
    put(repo, "results/ci/skip_profile/README.md", "rendered in the closing commit\n")
    commit(repo, "step commit_receipts, and a rendering")
    write_closure(repo)
    commit(repo, "step release_close")
    assert rules(repo) == ["closing_writes_only"]


def test_closing_writes_only_refuses_a_merge_after_the_run(tmp_path):
    repo, entry, run = source(tmp_path)
    g(repo, "checkout", "-q", "-b", "lane", entry)
    put(repo, ea.ledger_path(WAVE), json.dumps({"event": "call_stopped", "walk": 1}) + "\n")
    commit(repo, "a row written on another line")
    g(repo, "checkout", "-q", BRANCH)
    g(repo, "merge", "-q", "--no-ff", "-m", "merge", "lane")
    close(repo, entry, run)
    f = ea.read(repo, "HEAD", WAVE)
    assert f["rules_not_held"] == ["closing_writes_only"]
    assert any("2 parents" in b["problem"] for b in f["problems"])


def test_closing_writes_are_what_the_order_may_commit_after_the_receipts():
    """The list is typed in one place; this holds it to the programs that walk the order."""
    rb, fx = _load("closure_runbook"), _load("closure_fixedpoint")
    exact, prefixes = ea.closing_writes("w11")
    assert set(exact) == {*ci.RECEIPTS, *rb.SLOT_OTHER, rb.record_path("w11"), fx.outcome_path("w11"),
                          fx.ledger_path("w11"), ro.CLOSURE, ro.CLOSURE_NOTE}
    assert fx.evidence_dir("w11", 1, "local_receipt").startswith(prefixes[0])
    assert all(p.startswith(rb.CI) for p in (*exact, *prefixes))
    assert ea.branch_of("w11") == rb.branch_of("w11")
    for p in ("results/ci/closing_record.py", "results/ci/skip_profile/README.md", "results/ci/README.md",
              "results/ci/INDEX.json", "results/ci/walks/w10.jsonl", "results/ci/w10/validation_receipt.json",
              ea.RECORD, "docs/DECISIONS.md"):
        assert not ea.is_closing_write(p, "w11"), p


# ------------------------------------------------------------ the pieces about each other


def test_fresh_run_binds_local_refuses_a_receipt_replaced_after_the_record(tmp_path):
    repo, entry, run = source(tmp_path)
    write_slot(repo, entry, {p: run for p in ci.RECEIPTS})
    r = json.loads((repo / ci.RECEIPT).read_text())
    put(repo, ci.RECEIPT, {**r, "steps": [{"step": "test", "status": "passed"}]})
    commit(repo, "step commit_receipts")
    assert "fresh_run_binds_local" in rules(repo)


def test_observation_binds_hosted_refuses_a_branch_head_that_is_not_the_run_commit(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run, remote_head=entry)
    assert rules(repo) == ["observation_binds_hosted"]


@pytest.mark.parametrize("change", ["bytes", "artifact", "run", "branch"])
def test_observation_binds_hosted_refuses(tmp_path, change):
    repo, entry, run = source(tmp_path)
    write_slot(repo, entry, {p: run for p in ci.RECEIPTS})
    obs = json.loads((repo / ci.OBSERVATION).read_text())
    if change == "bytes":
        obs["actions_receipts"][0]["sha256"] = "0" * 64
    elif change == "artifact":
        obs["actions_receipts"][0]["artifact"] = f"validation-receipt-{entry}"
    elif change == "run":
        obs["branches"][0]["runs_at_remote_head"][0]["conclusion"] = "failure"
    else:
        obs["branches"][0]["branch"] = "hillclimb/w89-integrated-malha"
    put(repo, ci.OBSERVATION, obs)
    commit(repo, "step commit_receipts")
    write_closure(repo)
    commit(repo, "step release_close")
    assert rules(repo) == ["observation_binds_hosted"]


def test_ledger_binds_slot_refuses_a_receipt_replaced_after_the_row(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run)
    r = json.loads((repo / ea.HOSTED[0]).read_text())
    put(repo, ea.HOSTED[0], {**r, "steps": [{"step": "lint", "status": "passed"}]})
    commit(repo, "a receipt fetched again after the row")
    got = rules(repo)
    assert "ledger_binds_slot" in got and "closure_names_evidence" in got and "observation_binds_hosted" in got
    assert "closing_writes_only" not in got  # the path is a closing write: the bytes are what moved


def test_ledger_binds_slot_refuses_a_row_after_receipts_closed(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run)
    with (repo / ea.ledger_path(WAVE)).open("a") as f:
        f.write(json.dumps({"event": "call_stopped", "walk": 1}) + "\n")
    commit(repo, "a stop after the receipts were closed")
    got = rules(repo)
    assert "ledger_binds_slot" in got and "closure_names_evidence" in got


def test_entry_precedes_runs_refuses_receipts_run_before_the_entry_was_carried(tmp_path):
    repo, entry, _ = source(tmp_path)
    close(repo, entry, entry)   # run on the commit origin held after step 3, not on its child
    f = ea.read(repo, "HEAD", WAVE)
    assert "entry_precedes_runs" in f["rules_not_held"]
    # and the commit that wrote the entry is then between the run and the head
    assert "closing_writes_only" in f["rules_not_held"]


def test_entry_precedes_runs_refuses_an_entry_with_other_contents(tmp_path):
    repo, entry, _ = source(tmp_path)
    put(repo, "src.txt", "source, changed after the entry\n")
    run2 = commit(repo, "a source change after the entry")
    close(repo, entry, run2)
    assert rules(repo) == ["entry_precedes_runs"]


def test_closure_names_evidence_refuses_a_record_written_before_the_evidence(tmp_path):
    """Step 5 before step 4: the record names the bytes of an earlier slot."""
    repo, entry, run = source(tmp_path)
    write_closure(repo)
    commit(repo, "step release_close, first")
    write_slot(repo, entry, {p: run for p in ci.RECEIPTS})
    commit(repo, "step commit_receipts, after")
    assert rules(repo) == ["closure_names_evidence"]


def test_closure_names_evidence_refuses_a_record_that_does_not_say_closed(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run)
    c = json.loads((repo / ro.CLOSURE).read_text())
    put(repo, ro.CLOSURE, {**c, "verdict": "open"})
    commit(repo, "step release_close, open")
    assert rules(repo) == ["closure_names_evidence"]


def test_evidence_present_refuses_a_head_without_a_piece(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run)
    for rel in (fc.RECORD, ea.outcome_path(WAVE), ro.CLOSURE):
        g(repo, "rm", "-q", rel)
        commit(repo, f"without {rel}")
        assert "evidence_present" in rules(repo), rel
    assert "evidence_present" in ea.read(repo, g(repo, "rev-list", "--max-parents=0", "HEAD"), WAVE)["rules_not_held"]


# ------------------------------------------------------------ the gate


def test_the_gate_reads_the_commit_and_refuses_a_changed_working_tree(tmp_path):
    repo, entry, run = source(tmp_path)
    close(repo, entry, run)
    lines: list[str] = []
    assert ea.gate(repo, WAVE, out=lines.append) == 0 and "ok" in lines[-1] and run[:12] in lines[-1]
    put(repo, ci.RECEIPT, {})
    assert ea.gate(repo, WAVE, out=lines.append) == 2 and "working tree" in lines[-1]
    g(repo, "checkout", "-q", "--", ci.RECEIPT)
    put(repo, "results/ci/skip_profile/README.md", "rendered again\n")
    commit(repo, "after the head was closed")
    lines.clear()
    assert ea.gate(repo, WAVE, out=lines.append) == 2
    assert any("closing_writes_only" in ln for ln in lines) and "NOT ATOMIC" in lines[0]


def test_the_gate_is_a_gate_of_closure_verify_before_the_run_of_the_suite():
    rb = _load("closure_runbook")
    cmds = [list(c) for c in rb.VERIFY]
    assert ["make", "evidence-atomicity-gate"] in cmds
    assert cmds.index(["make", "evidence-atomicity-gate"]) < cmds.index(["make", "final-head-tests-gate"])
    mk = (ROOT / "Makefile").read_text()
    assert re.search(r"^evidence-atomicity-gate:.*\n\t@?uv run python results/ci/evidence_atomicity\.py gate", mk, re.MULTILINE)
    assert re.search(r"^evidence-atomicity-check:.*\n\t@?uv run python results/ci/evidence_atomicity\.py --check", mk, re.MULTILINE)


# ------------------------------------------------------------ the graph


def test_the_graph_holds_and_follows_the_order():
    fx = _load("closure_fixedpoint")
    assert ea.graph_problems(fx.ORDER) == []
    assert ea.graph_problems() == []


def test_the_graph_refuses_a_dependency_on_a_later_step_a_cycle_and_a_missing_holder(monkeypatch):
    fx = _load("closure_fixedpoint")
    order = list(fx.ORDER)
    i, j = order.index("local_receipt"), order.index("release_close")
    order[i], order[j] = order[j], order[i]
    assert any("later step" in b for b in ea.graph_problems(tuple(order)))
    monkeypatch.setattr(ea, "GRAPH", (*ea.GRAPH, ("local_receipt", "closure_record", "SHA-256", "ledger_binds_slot")))
    bad = ea.graph_problems(fx.ORDER)
    assert any("cycle" in b for b in bad) and any("later step" in b for b in bad)
    monkeypatch.setattr(ea, "GRAPH", (("outcome", "ledger_row", "x", "results/ci/closure_fixedpoint.py:no_such"),
                                      ("fresh_clone_run", "local_receipt", "x", "no_such_rule")))
    bad = ea.graph_problems(fx.ORDER)
    assert any("does not exist" in b for b in bad) and any("is no rule" in b for b in bad)
    assert any("holds no edge" in b for b in bad)


def test_every_rule_has_a_refusal_in_this_file():
    names = [n for n in globals() if n.startswith("test_")]
    for rule in ea.RULES:
        assert any(n.startswith(f"test_{rule}_refuses") for n in names), rule


# ------------------------------------------------------------ this repository


def test_the_record_is_what_git_gives_here():
    assert ea.check(ROOT) == []
    rec = json.loads((ROOT / ea.RECORD).read_text())
    idx = {w["wave"]: w for w in json.loads((ROOT / ea.INDEX).read_text())["waves"]}
    assert [w["wave"] for w in rec["waves"]] == [w["wave"] for w in ea.archived_closed(ROOT)]
    for w in rec["waves"]:
        assert w["head"] == idx[w["wave"]]["integrated_head"]
        if w["verdict"] == "not_read":
            continue
        assert (w["verdict"] == "atomic") == (w["problems"] == [])
        runs = {c for c in w["run_commits"].values()}
        assert runs == {idx[w["wave"]]["receipts_about_commit"]}
        # a wave the index calls closed and this record calls not atomic is disclosed, not hidden
        assert w["rules_not_held"] == sorted({b["rule"] for b in w["problems"]})


def test_the_heads_the_fixed_point_closed_are_atomic_here():
    """Waves whose ledger is in their head were closed by closure_fixedpoint.py (D148)."""
    rec = json.loads((ROOT / ea.RECORD).read_text())
    with_ledger = [w for w in rec["waves"] if w.get("ledger_at_the_head")]
    assert with_ledger, "no archived wave with a ledger: the control is empty"
    for w in with_ledger:
        assert w["verdict"] == "atomic", (w["wave"], w["problems"])
        assert w["pushed_head_entry"] and w["rules_not_applicable"] == []


def test_the_rendering_at_the_wave_10_head_would_have_been_refused_in_the_order():
    """f9c7bba09 re-rendered results/ci/skip_profile/README.md on top of the closed wave-10
    head (D166). As a commit of the order it is not a closing write: a head that carried it
    after its receipts would not be atomic."""
    assert not ea.is_closing_write("results/ci/skip_profile/README.md", "w10")
    rec = json.loads((ROOT / ea.RECORD).read_text())
    w10 = next((w for w in rec["waves"] if w["wave"] == "w10"), None)
    if w10 is None or not ro.has_commit(w10["head"], ROOT):
        pytest.fail("the wave-10 head is not in the record or not in this clone")
    kids = [ln.split()[0] for ln in g(ROOT, "rev-list", "--parents", "--all").splitlines()
            if w10["head"] in ln.split()[1:]]
    touched = [k for k in kids  # children that change results/ci/ only: the hash gates pass on them
               if "results/ci/skip_profile/README.md" in g(ROOT, "diff-tree", "--no-commit-id", "--name-only", "-r", k).splitlines()
               and ro.content_digest(k, ROOT) == w10["content_tree_sha256"]]
    for k in touched:
        f = ea.read(ROOT, k, "w10")
        assert f["rules_not_held"] == ["closing_writes_only"], f["problems"]
