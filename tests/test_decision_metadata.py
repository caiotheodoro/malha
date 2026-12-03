"""The number and the date of a decision heading are held to the log and to the commits
that wrote it (scripts/decision_metadata.py, D170). Before it, a new entry dated before
the latest date above it was a printed note (D135), and a date later than the commit
that carries it was compared with nothing: D163 at the wave-10 head is both."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOG = "docs/DECISIONS.md"
AUDIT = "results/provenance/decision_metadata.json"


def _load(name: str):
    key = f"_malha_decision_metadata_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("decision_metadata")


def _git(cwd: Path, *args: str, when: str | None = None) -> str:
    env = dict(os.environ)
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=cwd, capture_output=True, text=True, check=True, env=env).stdout.strip()


def _commit(root: Path, msg: str, when: str) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", msg, when=when)
    return _git(root, "rev-parse", "HEAD")


def _entry(n: int, date: str, what: str = "something decided") -> str:
    return f"\n## D{n:03d} (lane `x`) — {what} ({date})\n\nReversal clause: revert this.\n"


def _append(root: Path, text: str) -> None:
    with (root / LOG).open("a") as f:
        f.write(text)


@pytest.fixture()
def toy(tmp_path):
    """A pinned head whose log has the two faults of the real one: D003 is dated a day
    after the commit that wrote it, and D004 is dated before D003. The audit is of it."""
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "results/provenance").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "integrated")
    (root / LOG).write_text("# DECISIONS\n\n**D001 — 2026-01-01 — old form.**\nText.\n" + _entry(2, "2026-01-02"))
    _commit(root, "first", "2026-01-02T10:00:00Z")
    _append(root, _entry(3, "2026-01-04", "dated a day ahead"))
    _commit(root, "lane a", "2026-01-03T20:00:00Z")
    _append(root, _entry(4, "2026-01-03", "the integration"))
    pinned = _commit(root, "pinned head", "2026-01-03T22:00:00Z")
    rec = M.audit(root, commit=pinned, ref="integrated", path=LOG)
    (root / AUDIT).write_text(M.dump(rec))
    _commit(root, "the audit", "2026-01-05T09:00:00Z")
    return root, rec


def _gate(root: Path, today: str = "2026-01-05") -> tuple[int, str]:
    lines: list[str] = []
    rc = M.gate(root, audit_path=AUDIT, path=LOG, today=today, out=lines.append)
    return rc, "\n".join(lines)


# ---------------------------------------------------------------- the audit of a pinned commit
def test_the_audit_names_both_faults_and_the_commits_behind_them(toy):
    _, rec = toy
    got = {(f["entry"], f["kind"]) for f in rec["findings"]}
    assert got == {("D003", "dated_after_commit"), ("D004", "dated_before_above")}
    d3 = next(f for f in rec["findings"] if f["entry"] == "D003")
    assert d3["date"] == "2026-01-04" and d3["compared_with"] == "2026-01-03"
    assert d3["heading_commit_time"] == d3["first_commit_time"] == "2026-01-03T20:00:00Z"
    d4 = next(f for f in rec["findings"] if f["entry"] == "D004")
    assert (d4["latest_above"], d4["latest_above_entry"]) == ("2026-01-04", "D003")
    assert rec["latest_date"] == "2026-01-04" and rec["latest_date_first_carried_by"] == "D003"
    assert rec["entries_read"] == 4 and rec["post_hoc"] is True


def test_a_renumbered_heading_keeps_the_commit_that_first_carried_its_text(tmp_path):
    """D067: the integration writes the heading again with another number. `git blame`
    then names that commit; the lane's own commit is still found by the heading's text."""
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "integrated")
    (root / LOG).write_text("# DECISIONS\n" + _entry(1, "2026-01-01"))
    _commit(root, "first", "2026-01-01T10:00:00Z")
    _append(root, _entry(2, "2026-01-03", "typed a day ahead"))
    lane = _commit(root, "lane", "2026-01-02T20:00:00Z")
    (root / LOG).write_text((root / LOG).read_text().replace("## D002 ", "## D005 "))
    prep = _commit(root, "renumber", "2026-01-02T21:00:00Z")
    rec = M.audit(root, commit=prep, ref="integrated", path=LOG)
    f = next(f for f in rec["findings"] if f["kind"] == "dated_after_commit")
    assert f["entry"] == "D005" and f["heading_commit"] == prep and f["first_commit"] == lane


def test_the_audit_refuses_a_commit_the_clone_does_not_hold(toy):
    root, _ = toy
    with pytest.raises(SystemExit, match="needs full history"):
        M.audit(root, commit="0" * 39 + "1", path=LOG)


# ---------------------------------------------------------------- the gate on a working tree
def test_gate_passes_on_the_audited_log_and_on_an_entry_dated_on_its_commit_day(toy):
    root, _ = toy
    rc, out = _gate(root)
    assert rc == 0 and "0 entries below it" in out, out
    _append(root, _entry(5, "2026-01-05"))
    rc, out = _gate(root)                                   # not committed: today's UTC day
    assert rc == 0 and "note: D005 not committed yet" in out, out
    _commit(root, "lane b", "2026-01-05T12:00:00Z")
    rc, out = _gate(root)
    assert rc == 0 and "1 entries below it" in out and "note:" not in out, out


def test_an_earlier_day_that_is_not_before_the_latest_above_passes(toy):
    """An entry may be written a day before it is committed; it may not predate the log."""
    root, _ = toy
    _append(root, _entry(5, "2026-01-04"))
    _commit(root, "lane b", "2026-01-06T12:00:00Z")
    assert _gate(root)[0] == 0


def test_a_new_entry_dated_before_the_latest_date_above_it_fails(toy):
    """What D135 prints as a note. The late date of D003 is the floor, not D004's."""
    root, _ = toy
    _append(root, _entry(5, "2026-01-03"))
    _commit(root, "lane b", "2026-01-05T12:00:00Z")
    rc, out = _gate(root)
    assert rc == 1 and "ENTRY: D005 is dated 2026-01-03, before 2026-01-04 (D003)" in out, out


def test_a_new_entry_dated_after_the_commit_that_writes_it_fails(toy):
    """The fault of D163, at the commit that makes it."""
    root, _ = toy
    _append(root, _entry(5, "2026-01-06"))
    rc, out = _gate(root, today="2026-01-05")
    assert rc == 1 and "ENTRY: D005 is dated 2026-01-06, after today's UTC day (2026-01-05)" in out, out
    sha = _commit(root, "lane b", "2026-01-05T23:59:59Z")
    rc, out = _gate(root, today="2026-01-09")               # the clock no longer matters
    assert rc == 1 and f"after commit {sha[:12]} (2026-01-05T23:59:59Z)" in out, out


def test_the_commit_day_is_read_in_utc_whatever_zone_the_commit_states(toy):
    root, _ = toy
    _append(root, _entry(5, "2026-01-06"))
    _commit(root, "lane b", "2026-01-06T03:00:00+09:00")    # 2026-01-05T18:00:00Z
    rc, out = _gate(root)
    assert rc == 1 and "(2026-01-05T18:00:00Z)" in out, out


def test_a_renumbering_commit_may_set_the_date_the_gate_refused(toy):
    root, _ = toy
    _append(root, _entry(5, "2026-01-03"))
    _commit(root, "lane b", "2026-01-05T12:00:00Z")
    assert _gate(root)[0] == 1
    text = (root / LOG).read_text()
    (root / LOG).write_text(text.replace(_entry(5, "2026-01-03"), _entry(5, "2026-01-05")))
    _commit(root, "prepare the lane for the merge: date set", "2026-01-05T13:00:00Z")
    assert _gate(root)[0] == 0


@pytest.mark.parametrize("heading, says", [
    ("\n## D005 — no date at the end\n\nReversal: none.\n", "D005: the heading does not end with its date"),
    ("\n## D005 — an impossible day (2026-02-30)\n\nReversal: none.\n", "D005: the date is not a day of the calendar"),
    ("\n## D007 — a gap (2026-01-05)\n\nReversal: none.\n", "D007 follows D004"),
])
def test_a_new_heading_without_a_day_or_out_of_sequence_fails(toy, heading, says):
    root, _ = toy
    _append(root, heading)
    _commit(root, "lane b", "2026-01-05T12:00:00Z")
    rc, out = _gate(root)
    assert rc == 1 and says in out, out


def test_an_edit_above_the_audited_length_fails_without_git(toy):
    root, _ = toy
    text = (root / LOG).read_text()
    (root / LOG).write_text(text.replace("(2026-01-04)", "(2026-01-03)", 1))   # "repair" D003 in place
    rc, out = _gate(root)
    assert rc == 1 and "does not begin with the" in out, out


@pytest.mark.parametrize("change", ["drop", "add"])
def test_the_known_findings_are_exactly_the_logs(toy, change):
    """A finding cannot be struck from the record, and none can be added to excuse one."""
    root, rec = toy
    if change == "drop":
        rec["findings"] = [f for f in rec["findings"] if f["kind"] != "dated_before_above"]
        says = "D004 (line"
    else:
        rec["findings"].append({"entry": "D002", "line": 6, "kind": "undated"})
        says = "lists D002"
    (root / AUDIT).write_text(M.dump(rec))
    rc, out = _gate(root)
    assert rc == 1 and "AUDIT:" in out and says in out, out


def test_no_audit_and_no_history_are_failures_not_skips(toy, tmp_path):
    root, rec = toy
    _append(root, _entry(5, "2026-01-05"))
    bare = tmp_path / "copy"
    (bare / "docs").mkdir(parents=True)
    (bare / "results/provenance").mkdir(parents=True)
    (bare / LOG).write_text((root / LOG).read_text())
    (bare / AUDIT).write_text(M.dump(rec))
    rc, out = _gate(bare)
    assert rc == 1 and "HISTORY:" in out, out
    (root / AUDIT).unlink()
    rc, out = _gate(root)
    assert rc == 1 and "no readable audit" in out, out


# ---------------------------------------------------------------- an order of merges
def test_order_sorts_lanes_by_date_and_names_one_no_order_can_place(toy):
    root, _ = toy
    for name, date in (("late", "2026-01-06"), ("early", "2026-01-04"), ("stale", "2026-01-03")):
        _git(root, "checkout", "-q", "-b", name, "integrated")
        _append(root, _entry(5, date))
        _commit(root, name, "2026-01-06T12:00:00Z")
    _git(root, "checkout", "-q", "integrated")
    lines: list[str] = []
    assert M.order(["late", "early"], root=root, path=LOG, out=lines.append) == 0
    assert [ln.split()[1] for ln in lines] == ["early", "late"]
    lines = []
    assert M.order(["late", "stale", "early"], root=root, path=LOG, out=lines.append) == 1
    assert [ln.split()[1] for ln in lines] == ["stale", "early", "late"]
    assert "before 2026-01-04 (D003) at HEAD: no order places it" in lines[0]


# ---------------------------------------------------------------- the committed tree, no history read
def _committed() -> dict:
    return json.loads((ROOT / AUDIT).read_text())


def test_the_committed_audit_is_of_the_log_this_tree_begins_with():
    rec, raw = _committed(), (ROOT / LOG).read_bytes()
    a = rec["as_of"]
    assert a["commit"] == M.AS_OF_COMMIT and a["ref"] == M.AS_OF_REF and rec["post_hoc"] is True
    head = raw[:a["log_bytes"]]
    assert hashlib.sha256(head).hexdigest() == a["log_sha256"] and head.count(b"\n") == a["log_lines"]
    entries = M.parse(head.decode())
    assert len(entries) == rec["entries_read"] == len(rec["entries"])
    assert [(e["entry"], e["line"], e["date"]) for e in entries] == [
        (e["entry"], e["line"], e["date"]) for e in rec["entries"]]
    # the findings that need no history are recomputed here; the one kind that needs
    # it is `make decision-metadata-check`
    want = {M._key(f) for f in M.text_findings(entries)}
    assert {M._key(f) for f in rec["findings"] if f["kind"] in M.TEXT_KINDS} == want
    assert rec["finding_counts"] == {
        k: sum(1 for f in rec["findings"] if f["kind"] == k) for k in (*M.TEXT_KINDS, M.GIT_KIND)}


def test_the_committed_audit_says_what_the_inversion_is():
    """D163 is the one entry dated after the commits that carry it; D164 and D165 are
    dated before it and not after theirs. The record says so; no entry was edited."""
    f = {(x["entry"], x["kind"]): x for x in _committed()["findings"]}
    late = [e for e, k in f if k == M.GIT_KIND]
    assert late == ["D163"]
    d163 = f[("D163", M.GIT_KIND)]
    assert d163["date"] > d163["heading_commit_time"][:10] and d163["date"] > d163["first_commit_time"][:10]
    assert d163["first_commit_time"] < d163["heading_commit_time"]      # the lane, then the renumbering
    for e in ("D164", "D165"):
        x = f[(e, "dated_before_above")]
        assert x["latest_above_entry"] == "D163" and x["latest_above"] == d163["date"]
        assert x["date"] == x["heading_commit_time"][:10] == x["first_commit_time"][:10]
    assert _committed()["latest_date_first_carried_by"] == "D163"


def test_the_rendering_is_generated_and_types_no_figure():
    rec = _committed()
    assert (ROOT / M.RENDERING).read_text() == M.render(rec)
    assert (ROOT / AUDIT).read_text() == M.dump(rec)


def test_new_entries_of_this_tree_hold_the_rules_that_need_no_history():
    rec = _committed()
    entries = M.parse((ROOT / LOG).read_text())
    n = rec["as_of"]["log_lines"]
    assert [f for f in M.text_findings(entries) if f["line"] > n] == []
    assert len([e for e in entries if e["line"] > n]) >= 1                # this lane's entry


def test_the_entry_of_this_gate_states_what_it_found_and_edits_nothing():
    n = _committed()["as_of"]["log_bytes"]
    text = (ROOT / LOG).read_bytes()[n:].decode()
    own = [b for b in re.split(r"(?m)^(?=## D\d{3}\b)", text) if f"lane `{M.LANE}`" in b.split("\n")[0]]
    assert len(own) == 1
    body = own[0]
    assert "POST HOC" in body.split("\n")[0] and "reversal clause" in body.lower()
    for needle in ("D163", "D164", "D165", "D125", "D135", "D067", "scripts/decision_metadata.py",
                   AUDIT, M.RENDERING, "make decision-metadata-gate"):
        assert needle in body, needle


def test_the_frozen_gate_target_runs_this_gate_and_the_check():
    mk = (ROOT / "Makefile").read_text()
    frozen = mk.split("\nfrozen-gate:")[1].split("\n\n")[0]
    own = mk.split("\ndecision-metadata-gate:")[1].split("\n\n")[0]
    for block in (frozen, own):
        assert "scripts/decision_metadata.py gate" in block and "scripts/decision_metadata.py check" in block
    assert "scripts/append_only_gate.py gate" in frozen                  # D135 still runs
    for target in ("decision-metadata", "decision-metadata-check", "decision-metadata-gate", "decision-merge-order"):
        assert re.search(rf"^\.PHONY:.*(?:\\\n.*)*\b{target}\b", mk, re.MULTILINE), target
