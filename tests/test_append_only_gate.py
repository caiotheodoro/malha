"""The decision log, the run journal and the list of frozen bases are only ever added
to, and a program holds them to that (scripts/append_only_gate.py, D131). Before it,
"append-only" was read off `git diff --numstat` by a person at each integration."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATTERN = "hillclimb/w{wave}-integrated-malha"
LOG = "docs/DECISIONS.md"
JOURNAL = "results/journal.jsonl"
BASES = "results/bases.json"
RECORDS = [{"path": LOG, "kind": "bytes"}, {"path": JOURNAL, "kind": "bytes"},
           {"path": BASES, "kind": "json_list", "key": "bases"}]


def _load(name: str):
    key = f"_malha_append_only_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


A = _load("append_only_gate")
B = _load("frozen_base")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _commit(root: Path, msg: str) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", msg)
    return _git(root, "rev-parse", "HEAD")


def _entry(n: int, date: str, body: str = "Reversal clause: revert this.") -> str:
    return f"\n## D{n:03d} (lane `x`) — something decided ({date})\n\n{body}\n"


@pytest.fixture()
def toy(tmp_path):
    """w1 head -> w2 head -> one lane commit that appends to all three records."""
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "results").mkdir()
    _git(root, "init", "-q", "-b", "lane")
    (root / LOG).write_text("# DECISIONS\n\n**D001 — 2026-01-01 — old form.**\nText.\n"
                            + _entry(2, "2026-01-02"))
    (root / JOURNAL).write_text('{"run": 1}\n')
    w1 = _commit(root, "w1 head")
    (root / BASES).write_text(json.dumps({"bases": [{"commit": w1}]}) + "\n")
    with (root / LOG).open("a") as f:
        f.write(_entry(3, "2026-01-03"))
    with (root / JOURNAL).open("a") as f:
        f.write('{"run": 2}\n')
    w2 = _commit(root, "w2 head")
    (root / BASES).write_text(json.dumps({"bases": [{"commit": w1}, {"commit": w2}]}, indent=1) + "\n")
    with (root / LOG).open("a") as f:
        f.write(_entry(4, "2026-01-04"))
    with (root / JOURNAL).open("a") as f:
        f.write('{"run": 3}\n')
    _commit(root, "lane work")
    rec = {"integrated_ref_pattern": PATTERN,
           "bases": [{"ref": PATTERN.format(wave=1), "wave": 1, "commit": w1},
                     {"ref": PATTERN.format(wave=2), "wave": 2, "commit": w2}]}
    return root, rec


def _gate(root, rec, **kw) -> tuple[int, str]:
    lines: list[str] = []
    kw.setdefault("exceptions", {})
    rc = A.gate(rec, root=root, records=RECORDS, decisions=LOG, out=lines.append, **kw)
    return rc, "\n".join(lines)


def _edit(root: Path, path: str, old: str, new: str) -> None:
    text = (root / path).read_text()
    assert old in text
    (root / path).write_text(text.replace(old, new, 1))


# ---------------------------------------------------------------- the gate on a toy history
def test_gate_passes_on_appends_and_says_what_it_read(toy):
    root, rec = toy
    rc, out = _gate(root, rec)
    assert rc == 0, out
    assert f"{LOG}: compared with 2 base(s)" in out
    assert f"{BASES}: compared with 1 base(s)" in out          # w1 has no such file
    assert "1 commits descending from" in out and "1 new decision heading(s) checked" in out


@pytest.mark.parametrize("old, new", [
    ("old form.", "old form, reworded."),              # an entry of the first base
    ("## D003 (lane `x`)", "## D003 (lane `y`)"),      # an entry of the previous head
    ("**D001 — 2026-01-01 — old form.**\nText.\n", ""),  # an entry removed
])
def test_an_edited_or_removed_earlier_entry_fails(toy, old, new):
    root, rec = toy
    _edit(root, LOG, old, new)
    rc, out = _gate(root, rec)
    assert rc == 1 and f"REWRITTEN since {PATTERN.format(wave=2)}" in out and LOG in out, out


def test_an_uncommitted_edit_and_a_committed_one_both_fail(toy):
    root, rec = toy
    _edit(root, LOG, "old form.", "old form!")
    assert _gate(root, rec)[0] == 1
    _commit(root, "edit")
    assert _gate(root, rec)[0] == 1


def test_an_edit_that_a_later_commit_restored_still_fails(toy):
    root, rec = toy
    _edit(root, LOG, "old form.", "old form!")
    bad = _commit(root, "edit")
    _edit(root, LOG, "old form!", "old form.")
    _commit(root, "restore")
    rc, out = _gate(root, rec)
    assert rc == 1, out
    assert f"REWRITTEN after {PATTERN.format(wave=2)}: commit {bad[:12]}: {LOG}" in out
    assert "REWRITTEN since" not in out                # the bytes are back; only history shows it


def test_a_journal_row_dropped_or_changed_fails_and_a_removed_file_fails(toy):
    root, rec = toy
    _edit(root, JOURNAL, '{"run": 2}\n', "")
    rc, out = _gate(root, rec)
    assert rc == 1 and f"REWRITTEN since {PATTERN.format(wave=2)}" in out and JOURNAL in out
    assert f"REWRITTEN since {PATTERN.format(wave=1)}" not in out   # row 1 is still first
    (root / JOURNAL).unlink()
    rc, out = _gate(root, rec)
    assert rc == 1 and out.count(f"REMOVED: {JOURNAL}") == 2


def test_a_listed_base_dropped_or_changed_fails_and_reformatting_does_not(toy):
    root, rec = toy
    data = json.loads((root / BASES).read_text())
    (root / BASES).write_text(json.dumps(data))                    # other bytes, same list
    assert _gate(root, rec)[0] == 0
    data["bases"].append({"commit": "f" * 40})
    (root / BASES).write_text(json.dumps(data))
    assert _gate(root, rec)[0] == 0                                # an append
    data["bases"][0]["commit"] = "0" * 40
    (root / BASES).write_text(json.dumps(data))
    rc, out = _gate(root, rec)
    assert rc == 1 and "entry 0 of `bases` was changed or removed" in out
    (root / BASES).write_text(json.dumps({"bases": []}))
    assert _gate(root, rec)[0] == 1
    (root / BASES).write_text("not json\n")
    assert _gate(root, rec)[0] == 1


def test_a_base_that_is_absent_is_a_failure_not_a_skip(toy):
    root, rec = toy
    rec["bases"][0]["commit"] = "1" * 40
    rc, out = _gate(root, rec)
    assert rc == 1 and "ABSENT" in out and "needs full history" in out
    assert A.gate({"bases": []}, root=root, records=RECORDS, out=lambda s: None) == 1


def test_a_branch_that_forked_before_the_previous_head_is_not_read_as_a_rewrite(toy):
    """The wave-6 overlay branch was merged in wave 7: its commits never held the
    wave-6 head's decision log. What the merge left is still compared."""
    root, rec = toy
    w1 = rec["bases"][0]["commit"]
    _git(root, "checkout", "-q", "-b", "old-lane", w1)
    (root / "other.txt").write_text("x\n")
    _commit(root, "forked before w2")
    _git(root, "checkout", "-q", "lane")
    _git(root, "merge", "-q", "--no-ff", "-m", "merge old lane", "old-lane")
    rc, out = _gate(root, rec)
    assert rc == 0, out
    _edit(root, LOG, "old form.", "old form!")
    assert _gate(root, rec)[0] == 1


# ---------------------------------------------------------------- new entries
@pytest.mark.parametrize("tail, needle", [
    (_entry(6, "2026-01-05"), "D006 follows D004"),
    (_entry(4, "2026-01-05"), "D004 follows D004"),
    ("\n## D005 — no date at the end\n\nReversal: none.\n", "does not end with its date"),
    (_entry(5, "2026-01-05", body="Nothing about undoing it."), "states no reversal"),
    (_entry(5, "2026-01-03"), "D005 is dated 2026-01-03, before 2026-01-04"),
    ("\n## Notes\n\nReversal: none.\n", "not an entry"),
])
def test_a_malformed_new_entry_fails(toy, tail, needle):
    root, rec = toy
    with (root / LOG).open("a") as f:
        f.write(tail)
    rc, out = _gate(root, rec)
    assert rc == 1 and needle in out, out


def test_a_declared_date_exception_is_a_note_and_only_for_that_entry(toy):
    root, rec = toy
    with (root / LOG).open("a") as f:
        f.write(_entry(5, "2026-01-03") + _entry(6, "2026-01-04"))
    rc, out = _gate(root, rec, exceptions={"D005": "D006"})
    assert rc == 0 and "note: D005 is dated 2026-01-03, before 2026-01-04" in out, out
    assert _gate(root, rec, exceptions={"D007": "D006"})[0] == 1
    # the exception does not lower the bar for the entry after it
    with (root / LOG).open("a") as f:
        f.write(_entry(7, "2026-01-03"))
    rc, out = _gate(root, rec, exceptions={"D005": "D006"})
    assert rc == 1 and "D007 is dated 2026-01-03" in out


def test_entries_of_the_wave_may_be_rewritten_before_its_head_is_listed(toy):
    """The integration renumbers a lane's entry (D067); only what a base holds is fixed."""
    root, rec = toy
    _edit(root, LOG, "## D004 (lane `x`) — something decided", "## D004 (lane `x`) — reworded")
    _commit(root, "reword the wave's own entry")
    assert _gate(root, rec)[0] == 0


# ---------------------------------------------------------------- the committed tree
def test_the_gate_names_the_three_records_and_reads_the_frozen_gates_bases():
    assert [r["path"] for r in A.RECORDS] == [
        "docs/DECISIONS.md", "results/v22/missing_cells/run_journal.jsonl", B.RECORD]
    assert A.BASES == B.RECORD
    for r in A.RECORDS:
        assert (ROOT / r["path"]).is_file(), r["path"]
    assert (ROOT / A.DECISIONS).read_text().startswith("# DECISIONS — append-only")


def test_committed_log_is_well_formed_without_reading_history():
    """No git here, so a shallow clone runs it; the comparison with the bases is the
    gate step (`make frozen-gate` runs both gates and fails without history)."""
    text = (ROOT / A.DECISIONS).read_text()
    # from D110 on: numbered without a gap, dated, with a reversal. The earlier part is
    # held as it is (two early numbers head two sections each, and the first entries
    # are not `##` headings); the gate fixes its bytes and does not judge its form
    start = text.index("\n## D110 ")
    problems, notes = A.new_entry_problems(text[start:], 109, None)
    assert problems == [], problems
    # each declared exception is used, and the entry it points to exists
    assert {n.split()[0] for n in notes} == set(A.DATE_EXCEPTIONS)
    for why in A.DATE_EXCEPTIONS.values():
        assert re.search(rf"^## {why}\b", text, re.MULTILINE), why


def test_the_frozen_gate_target_runs_this_gate_too():
    mk = (ROOT / "Makefile").read_text()
    frozen = mk.split("\nfrozen-gate:")[1].split("\n\n")[0]
    own = mk.split("\nappend-only-gate:")[1].split("\n\n")[0]
    assert "scripts/frozen_base.py gate" in frozen and "scripts/append_only_gate.py gate" in frozen
    assert "scripts/append_only_gate.py gate" in own
    assert re.search(r"^\.PHONY:.*(?:\\\n.*)*\bappend-only-gate\b", mk, re.MULTILINE)
