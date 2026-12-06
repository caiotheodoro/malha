"""D190: the slot of results/ci/ changes hands. A wave is archived, byte for byte, before a
record of a later wave exists, and a receipt the archived wave left in the slot (or a stored
receipt put back there) is never read as a receipt of the open wave.

The tree's own archive is read from git; the negative controls run on copies in tmp_path and
in a scratch repository, and write nothing in the tree."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("slot_transition_under_test", ROOT / "results/ci/slot_transition.py")
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)
ri, cr, ci = st.ri, st.cr, st.ci
NAMES = [Path(p).name for p in ci.RECEIPTS]

pytestmark = pytest.mark.skipif(
    st.git("cat-file", "-e", ri.ARCHIVE["w11"]["slot_commit"] + "^{commit}") is None,
    reason="the archived commits are not in this clone")


def sh(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


# ------------------------------------------------------------------ the tree's own transition


def test_wave_11_is_archived_byte_for_byte_from_an_unchanged_slot_before_any_later_record():
    w = st.wave_facts("w11")
    assert w["required"] and w["holds"] and w["what_does_not_hold"] == []
    assert w["every_file_is_the_blob_of_the_slot_commit"] and w["copied_in_place_from_an_unchanged_slot"]
    assert w["records_of_later_waves_in_the_tree_of_the_archive_commit"] == []
    assert w["own_record_in_the_tree_of_the_archive_commit"] and w["slot_commit_is_an_ancestor_of_it"]
    slot = ri.ARCHIVE["w11"]["slot_commit"]
    for name in ri.ARCHIVE["w11"]["files"]:                  # the same, from the working tree
        blob = subprocess.run(["git", "cat-file", "blob", f"{slot}:{ci.CI_DIR}/{name}"], cwd=ROOT,
                              capture_output=True, check=True).stdout
        assert (ROOT / ci.CI_DIR / "w11" / name).read_bytes() == blob, name
    # the record renders from the archive, against the commit the receipts were run on
    assert cr.WAVES["w11"][1] == cr.W11_RECEIPT_COMMIT and "w11" in cr.ARCHIVED
    assert (ROOT / ci.CI_DIR / "W11_CLOSING.md").read_text() == cr.render("w11")
    assert cr.branch_of("w11") == ri.ARCHIVE["w11"]["branch"] == "hillclimb/w12-integrated-malha"


def test_the_record_is_the_rendering_and_earlier_waves_are_recorded_as_they_are():
    t, texts = st.outputs()
    assert t["problems"] == [] and t["depends_on_head"] is False
    for p, text in texts.items():
        assert p.read_text() == text, p.name
    by = {w["wave"]: w for w in t["waves"]}
    assert [w for w in by if by[w]["required"]] == ["w11", "w13", "w14", "w15", "w16"]
    # wave 4 was archived by the commit that also held the wave-5 record: recorded, not repaired
    assert not by["w4"]["holds"] and "W5_CLOSING.md" in by["w4"]["records_of_later_waves_in_the_tree_of_the_archive_commit"]


def test_wave_12_has_no_slot_of_its_own_and_none_can_be_added():
    [c] = st.build()["closed_by_an_earlier_order"]
    assert c["wave"] == "w12" and c["closed_by_the_order_of"] == "w11" and c["holds"]
    assert c["integrated_head"] == ri.ARCHIVE["w11"]["integrated_head"]
    d = ROOT / ci.CI_DIR
    assert "w12" not in cr.WAVES and not (d / "W12_CLOSING.md").exists() and not (d / "w12").exists()
    assert [w for w in cr.WAVES if w not in cr.ARCHIVED] == ["w17"]
    # the header of a later record says what wave 12 is, and does not call it a wave without receipts
    assert "Wave 12 has no record of its own" in cr.render("w17")


def test_negative_control_a_wave_12_record_or_directory_is_refused(tmp_path):
    record = json.loads(st.RECORD.read_text())
    for rel in ("W12_CLOSING.md", "w12", "walks/w12.jsonl"):
        d = tmp_path / rel.replace("/", "_")
        (d / "walks").mkdir(parents=True)
        (d / rel).write_text("x") if "." in rel else (d / rel).mkdir()
        bad = st.tree_problems(d, ROOT, record)
        assert any(f"{ci.CI_DIR}/{rel} exists" in b and "no slot, ledger or record of its own" in b for b in bad), bad


# ------------------------------------------------------------------ moved contents


def test_negative_control_the_receipts_wave_11_left_in_the_slot_pass_every_hash_gate_and_are_refused(monkeypatch):
    """The reuse this entry closes, on the tree's own bytes. On a head that differs from the
    wave-11 run commit under results/ci/ only (the archive commit is one), the hash of D080
    is the hash in the archived receipts."""
    content = ci.content_tree_sha256(cr.W11_RECEIPT_COMMIT)
    archived = {n: (ROOT / ci.CI_DIR / "w11" / n).read_bytes() for n in NAMES}
    # what every gate before D190 asked: green, and about that content
    assert all(ci.receipt_problems(json.loads(b), content) == [] for b in archived.values())
    for name, data in archived.items():
        bad = cr.moved_receipt_problems(data)
        assert any(f"`{ci.CI_DIR}/w11/{name}`" in b and "not a run of the open wave" in b for b in bad), bad
        assert any("was not made after that wave was archived" in b for b in bad), bad
    # the stored run of the pushed head has the same contents and other bytes: also refused
    for name in NAMES[1:]:
        data = (ROOT / ci.CI_DIR / "final_head/w11/final_push" / name).read_bytes()
        assert ci.receipt_problems(json.loads(data), content) == []
        assert len(cr.moved_receipt_problems(data)) == 2
    # the same bytes with one field changed are in no directory; the commit they name still gives them away
    r = json.loads(archived[NAMES[0]])
    r["host"] = "edited"
    [only] = cr.moved_receipt_problems(json.dumps(r).encode())
    # the last archive is wave 16's since the wave-17 integration (D217): the commit is held to that one
    assert "does not hold the archive of w16" in only


def test_negative_control_wave_16_bytes_substituted_in_the_wave_17_slot_are_machine_typed(tmp_path):
    """The exact wave-17 boundary failure: every copied wave-16 receipt is green evidence of
    wave 16, but in the open slot it is a stale moved row of wave 17, never a pass."""
    for n in NAMES:
        shutil.copy(ROOT / ci.CI_DIR / "w16" / n, tmp_path / n)
    rows = {r["path"]: r for r in st.slot_receipt_statuses(tmp_path, ROOT)}
    assert set(rows) == set(ci.RECEIPTS)
    for row in rows.values():
        assert row["status"] == "stale_moved_archived_receipt"
        assert row["open_wave"] == "w17" and row["last_archive"] == "w16"
        assert row["provenance_status"] == "moved_archived_receipt"
        assert "byte_identical_to_stored_receipt" in row["codes"]
        assert "run_before_last_archive" in row["codes"] and "stale_content" in row["codes"]
        assert row["stored_sources"] and all(f"/w16/{Path(row['path']).name}" in p
                                            for p in row["stored_sources"])
        assert "leave the stale/moved row visible" in row["action"]
    rc, verdict = cr.check_output(tmp_path, "HEAD")
    assert rc == 1 and verdict.count("MOVED+NOT CURRENT/GREEN") == 3
    lines: list[str] = []
    # The committed tree is in exactly this boundary state after the wave-17 archive; the
    # gate must say so in machine-readable rows without hiding the refusal text.
    assert st.gate(out=lines.append) == st.REFUSED
    machine = [json.loads(ln.split("RECEIPT_STATUS ", 1)[1]) for ln in lines
               if ln.startswith("slot transition gate: RECEIPT_STATUS ")]
    assert [r["status"] for r in machine] == ["stale_moved_archived_receipt"] * 3
    assert any(ln.startswith("slot transition gate: ACTION") and "receipt commands" in ln
               for ln in lines)
    assert any("not a run of the open wave" in ln for ln in lines)


def test_negative_control_a_record_of_the_open_wave_rendered_from_moved_receipts_says_no(tmp_path, monkeypatch):
    content = ci.content_tree_sha256(cr.W11_RECEIPT_COMMIT)
    for n in (*NAMES, Path(ci.OBSERVATION).name, "fresh_clone_run.json"):
        shutil.copy(ROOT / ci.CI_DIR / "w11" / n, tmp_path / n)
    monkeypatch.setitem(cr.WAVES, "w17", (tmp_path, "HEAD", tmp_path / "W17_CLOSING.md"))
    # a head with the contents of the archived run outside results/ci/
    monkeypatch.setattr(ci, "content_tree_sha256", lambda ref: content)
    rc, lines = cr.check_output(tmp_path, "HEAD")
    assert rc == 1 and lines.count("MOVED ") == 3 and "NOT CURRENT/GREEN" not in lines and "\nok " not in lines
    text = cr.render("w17")
    assert "**no**" in text and "Every receipt green and about that content: **yes**" not in text
    # without the rule the same files render yes: the control is the rule, not the files
    monkeypatch.setattr(cr, "moved_receipt_problems", lambda data, repo=ROOT: [])
    assert cr.check_output(tmp_path, "HEAD")[0] == 0 and "**yes**" in cr.render("w17")
    # an archived record is not asked: it is rendered against its own commit
    monkeypatch.undo()
    assert cr.check_output(ROOT / ci.CI_DIR / "w11", cr.W11_RECEIPT_COMMIT)[0] == 0


def test_the_gate_refuses_the_tree_while_the_slot_holds_the_archived_wave_and_is_a_step_of_closure_verify():
    slot = {n: (ROOT / ci.CI_DIR / n) for n in NAMES}
    left = [n for n, f in slot.items() if f.is_file()
            and f.read_bytes() == (ROOT / ci.CI_DIR / "w11" / n).read_bytes()]
    bad = st.tree_problems()
    assert all(any(f"{ci.CI_DIR}/{n}: its bytes are those of" in b for b in bad) for n in left)
    lines: list[str] = []
    assert st.gate(out=lines.append) == (st.REFUSED if bad else st.OK)
    _s = importlib.util.spec_from_file_location("closure_runbook_for_slot_transition", ROOT / "results/ci/closure_runbook.py")
    rb = importlib.util.module_from_spec(_s)
    _s.loader.exec_module(rb)
    assert ["make", "slot-transition-gate"] in [list(c) for c in rb.VERIFY]
    assert "slot-transition-gate:" in (ROOT / "Makefile").read_text()
    # the runbook's receipt steps do not hold on a moved receipt that is about HEAD by its hash
    content = ci.content_tree_sha256(cr.W11_RECEIPT_COMMIT)
    for n in left:
        assert any("not a run of the open wave" in b for b in rb.receipt_ok(ROOT, f"{ci.CI_DIR}/{n}", content))


# ------------------------------------------------------------------ a scratch repository


@pytest.fixture
def scratch(tmp_path):
    """A repository with a closed wave 3 in the slot: three receipts run on one commit, the record."""
    repo = tmp_path / "repo"
    d = repo / ci.CI_DIR
    d.mkdir(parents=True)
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "config", "user.email", "t" + "@example.invalid")
    sh(repo, "config", "user.name", "t")
    (repo / "source.txt").write_text("one\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "source")
    run = sh(repo, "rev-parse", "HEAD")
    for n in NAMES:
        (d / n).write_text(json.dumps({"commit": run, "receipt": n}))
    (d / "W3_CLOSING.md").write_text("record of wave 3\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "wave 3 closed")
    table = {"w3": {"slot_commit": sh(repo, "rev-parse", "HEAD"), "files": list(NAMES)}}
    return repo, d, table


def test_archive_writes_the_blobs_of_the_slot_commit_and_not_the_working_tree(scratch):
    repo, d, table = scratch
    committed = {n: (d / n).read_bytes() for n in NAMES}
    (d / NAMES[0]).write_text("edited after the commit")          # the working tree is not the source
    out: list[str] = []
    assert st.archive("w3", d, repo, table, out.append) == st.OK
    assert {n: (d / "w3" / n).read_bytes() for n in NAMES} == committed
    assert st.archive("w3", d, repo, table, out.append) == st.OK and "0 written" in out[-1]   # again: nothing
    sh(repo, "checkout", "-q", "--", ".")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "wave 3 archived")
    w = st.wave_facts("w3", repo, table)
    assert w["holds"] and w["archive_commit"] == sh(repo, "rev-parse", "HEAD")
    assert w["copied_in_place_from_an_unchanged_slot"] and w["every_file_is_the_blob_of_the_slot_commit"]
    # the receipts left in the slot: the bytes of the archive, run on a commit before it
    for n in NAMES:
        bad = cr.moved_receipt_problems((d / n).read_bytes(), repo)
        assert len(bad) == 2 and "not a run of the open wave" in bad[0] and "archive of w3" in bad[1]
    # a run made after the archive, on a commit that holds it, is not moved
    fresh = json.dumps({"commit": sh(repo, "rev-parse", "HEAD"), "receipt": "new"}).encode()
    assert cr.moved_receipt_problems(fresh, repo) == []


def test_negative_control_a_stored_run_is_copied_only_when_committed_and_unedited(scratch):
    repo, d, table = scratch
    store = d / "final_head" / "w3"
    receipt = store / ri.FINAL_DIR / "github_actions_receipt.json"
    receipt.parent.mkdir(parents=True)
    (store / ri.FINAL_OBS).write_bytes(b"{\"observation\": true}\n")
    receipt.write_bytes(b"{\"receipt\": true}\n")
    out: list[str] = []
    assert st.archive("w3", d, repo, table, out.append) == st.REFUSED
    assert "not a blob of HEAD" in out[-1] and not (d / "w3").exists()
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "store the run")
    assert st.archive("w3", d, repo, table, out.append) == st.OK
    assert (d / "w3" / ri.FINAL_OBS).read_bytes() == (store / ri.FINAL_OBS).read_bytes()
    assert (d / "w3" / ri.FINAL_DIR / receipt.name).read_bytes() == receipt.read_bytes()
    receipt.write_bytes(b"{\"receipt\": \"edited after the commit\"}\n")
    assert st.archive("w3", d, repo, table, out.append) == st.REFUSED
    assert "differs from HEAD" in out[-1]
    assert (d / "w3" / ri.FINAL_DIR / receipt.name).read_bytes() != receipt.read_bytes()


def test_negative_control_archive_refuses_a_later_record_other_bytes_and_a_commit_without_the_record(scratch):
    repo, d, table = scratch
    out: list[str] = []
    (d / "W4_CLOSING.md").write_text("a record of the next wave, written first\n")
    assert st.archive("w3", d, repo, table, out.append) == st.REFUSED
    assert "W4_CLOSING.md exist(s)" in out[-1] and not (d / "w3").exists()
    (d / "W4_CLOSING.md").unlink()
    (d / "w3").mkdir()
    (d / "w3" / NAMES[1]).write_text("not the slot's bytes")
    assert st.archive("w3", d, repo, table, out.append) == st.REFUSED
    assert "exists with other bytes" in out[-1] and sorted(p.name for p in (d / "w3").iterdir()) == [NAMES[1]]
    shutil.rmtree(d / "w3")
    first = sh(repo, "rev-list", "--max-parents=0", "HEAD")
    assert st.archive("w3", d, repo, {"w3": {**table["w3"], "slot_commit": first}}, out.append) == st.REFUSED
    assert "holds no" in out[-1] and not (d / "w3").exists()
    assert st.archive("w9", d, repo, table, out.append) == st.REFUSED and "holds no w9" in out[-1]


def test_negative_control_an_archive_made_after_the_next_record_or_from_a_changed_slot_does_not_hold(scratch):
    repo, d, table = scratch
    # the next wave's run overwrites the slot and writes its record; the archive is reconstructed afterwards
    for n in NAMES:
        (d / n).write_text(json.dumps({"commit": sh(repo, "rev-parse", "HEAD"), "receipt": n, "wave": 4}))
    (d / "W4_CLOSING.md").write_text("record of wave 4\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "wave 4 closed over the slot")
    (d / "w3").mkdir()
    for n in NAMES:
        (d / "w3" / n).write_bytes(subprocess.run(
            ["git", "cat-file", "blob", f"{table['w3']['slot_commit']}:{ci.CI_DIR}/{n}"], cwd=repo,
            capture_output=True, check=True).stdout)
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "wave 3 archived afterwards")
    w = st.wave_facts("w3", repo, table)
    assert w["every_file_is_the_blob_of_the_slot_commit"]                 # the bytes are right
    assert not w["holds"] and not w["copied_in_place_from_an_unchanged_slot"]
    assert w["records_of_later_waves_in_the_tree_of_the_archive_commit"] == ["W4_CLOSING.md"]
    # and the tree check says the later record does not come after the archive commit
    record = {"waves": [{**w, "required": True}]}
    bad = st.tree_problems(d, repo, record)
    assert any("W4_CLOSING.md was added by" in b and "does not come after" in b for b in bad), bad


def test_negative_control_one_changed_byte_in_the_archive_is_seen(scratch):
    repo, d, table = scratch
    assert st.archive("w3", d, repo, table, lambda *_: None) == st.OK
    (d / "w3" / NAMES[2]).write_text((d / "w3" / NAMES[2]).read_text() + " ")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-q", "-m", "wave 3 archived with one byte added")
    w = st.wave_facts("w3", repo, table)
    assert not w["holds"] and not w["every_file_is_the_blob_of_the_slot_commit"]
    assert [r["file"] for r in w["rows"] if not r["archived_as_that_blob"]] == [NAMES[2]]
