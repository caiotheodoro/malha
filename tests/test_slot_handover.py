"""The hand-over of the slot and of the final-head rows, planned and rehearsed (results/ci/slot_handover.py, D203).

The committed record is read as it is and held to the tree. The carry is walked in
scratch repositories: a bundle leaves a clone under a ref, with no commit, and is read
and stored in a clone that never held it. No network, no token, and no test is run.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_test_slot_handover_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


sh = _load("slot_handover")
fx, ft, st, ri, cr = sh.fx, sh.ft, sh.st, sh.ri, sh.cr
ID = ["-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid"]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *ID, *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def _made(tmp: Path) -> tuple[Path, Path]:
    """(a repository with one green local run at HEAD, the exported bundle)."""
    repo = tmp / "repo"
    (repo / "results/ci").mkdir(parents=True)
    (repo / "a.txt").write_text("a\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "one")

    def runner(cmd, _repo):
        junit = Path(next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)[1])
        junit.write_text('<testsuites><testsuite><testcase classname="tests.t" name="t0"/>'
                         "</testsuite></testsuites>")
        return 0
    ft.run(repo, runner=runner, out=lambda _: None)
    dest = tmp / "bundle.json"
    assert fx.export(repo=repo, dest=dest, out=lambda _: None) == fx.OK
    return repo, dest


def test_the_committed_record_is_of_the_typed_head_and_everything_came_out_as_expected():
    rec = json.loads(sh.RECORD.read_text())
    wave = rec["wave"]
    head = sh.HANDOVER[wave]["pushed_head"]
    assert rec["schema"] == sh.SCHEMA and rec["depends_on_head"] is False
    assert rec["pushed_head"] == head and rec["all_as_expected"] is True
    a = rec["archive"]
    assert a["at"] == head and a["table_entry"] == sh.proposed(wave)["entry"]
    assert all(s["as_expected"] for s in a["steps"])
    assert sum(s["expected_exit"] == sh.REFUSED for s in a["steps"]) == 4
    assert a["in_order"]["holds"] is True and a["in_order"]["archive_commit_changes_results_ci_only"]
    assert a["reconstructed_after_the_slot_was_overwritten"]["holds"] is False
    assert a["placed_after_the_record_of_the_next_wave"]["holds"] is False
    assert all(a["receipts_left_in_the_slot_are_refused_as_the_next_wave_s"].values())
    assert a["gate_of_the_scratch_tree_refuses"] is True
    # every bundle the tree stores for that head was carried, and no other
    stored = [p for p in fx.stored_files() if f"/{head}/" in p]
    assert stored and [c["bundle"] for c in rec["carried_bundles"]] == stored
    for c in rec["carried_bundles"]:
        assert c["sha256"] == fx.sha256((ROOT / c["bundle"]).read_bytes())
        assert c["all_as_expected"] and c["remote_holds"] == {"refs": 2, "branches": 0}
    assert sh.NOTE.read_text() == sh.render(rec)


def test_the_proposed_table_entry_is_read_from_git_and_is_the_entry_the_integration_typed():
    # the wave-13 lane planned the hand-over and archived nothing; the wave-14 integration
    # walked the six steps (D211), so the entry this script reads from git is held to the
    # one typed in the table, and every step of the plan reads as done
    wave = "w13"
    assert sh.open_wave() != wave and wave in cr.ARCHIVED
    pr = sh.proposed(wave)
    assert pr["problems"] == [] and pr["pushed_head_differs_from_it_under_results_ci_only"]
    assert pr["receipts_were_run_on"] != pr["entry"]["integrated_head"]
    assert pr["entry"]["branch"] == cr.branch_of(wave)
    assert set(pr["entry"]) == set(ri.ARCHIVE["w11"])
    assert ri.ARCHIVE[wave] == pr["entry"] and (CI / wave).is_dir()
    p = sh.plan(wave)
    assert p["problems"] == [] and [s["n"] for s in p["steps"]] == [1, 2, 3, 4, 5, 6]
    done = {s["n"]: s["done"] for s in p["steps"]}
    assert all(done[n] is True for n in (1, 2, 4, 5, 6))
    # step 3 is the order: the archive is committed while no record of a later wave exists. It
    # held at the archive commit and stops reading as done once the closing order of the next
    # wave has written its record (the first walk of wave 14 closed a head where this test
    # asserted it still held, and the suite of that head was red on it: D211)
    later = [n.name for n in CI.iterdir() if re.fullmatch(r"W(\d+)_CLOSING\.md", n.name)
             and int(n.name[1:].split("_")[0]) > int(wave[1:])]
    assert done[3] is (not later)


def test_the_wave14_rehearsal_is_of_the_typed_head_and_the_plan_shows_what_integration_owes():
    wave = "w14"
    record, note = sh.record_paths(wave)
    rec = json.loads(record.read_text())
    head = sh.HANDOVER[wave]["pushed_head"]
    assert rec["wave"] == wave and rec["pushed_head"] == head
    assert rec["schema"] == sh.SCHEMA and rec["all_as_expected"] is True
    assert rec["archive"]["table_entry"] == sh.proposed(wave)["entry"]
    fixture = rec["archive"]["hosted_row_copy_fixture"]
    assert fixture["files"] and all(x["copied_byte_for_byte"] for x in fixture["files"].values())
    assert len(rec["carried_bundles"]) == 1
    carried = rec["carried_bundles"][0]
    assert carried["commit"] == head and carried["all_as_expected"] is True
    assert carried["sha256"] == fx.sha256((ROOT / carried["bundle"]).read_bytes())
    assert note.read_text() == sh.render(rec)
    p = sh.plan(wave)
    assert p["problems"] == [] and p["pushed_head"] == head
    done = {s["n"]: s["done"] for s in p["steps"]}
    assert done[2] is True and p["steps"][1]["local_row_stored"] is True
    if wave in cr.ARCHIVED:
        assert all(done[n] is True for n in (1, 2, 4, 5, 6))
    else:
        assert done[1] is False and p["next"] == 1   # the hosted row is the integration's first commit
        assert all(done[n] is False for n in (4, 5, 6))


def test_what_was_named_and_is_held_by_no_file_is_said_and_not_stored():
    rec = json.loads(sh.RECORD.read_text())
    names = {Path(p).stem for p in fx.stored_files()}
    assert rec["named_and_held_by_no_file"]
    for x in rec["named_and_held_by_no_file"]:
        assert x["held_now"] == (x["sha256_16"] in names)
        assert (f"{x['commit']}.{x['sha256_16']}.json" in sh.NOTE.read_text())
    two = sh.plan(rec["wave"])["steps"][1]
    assert two["named_and_held_by_no_file"] == [
        f"{x['commit'][:12]}.{x['sha256_16']}" for x in rec["named_and_held_by_no_file"]
        if not x["held_now"]]
    # the plan says whether any stored row of the head is a local run
    local = any("local" in {r.get("source") for r in fx.parse_rows(
        json.loads((ROOT / p).read_text())["rows_file"]["text"])}
        for p in fx.stored_files() if f"/{rec['pushed_head']}/" in p)
    assert two["local_row_stored"] is local


def test_a_bundle_leaves_a_clone_under_a_ref_without_a_commit_and_is_stored_elsewhere(tmp_path):
    repo, bundle = _made(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")
    lines: list[str] = []
    assert sh.carry_out(bundle, repo, out=lines.append) == sh.OK, lines
    ref = sh.ref_of(bundle.read_bytes(), head)
    assert _git(repo, "rev-parse", "HEAD") == head and _git(repo, "status", "--porcelain") == ""
    assert sh.carry_out(bundle, repo, out=lines.append) == sh.OK        # the same bytes again
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(repo, "push", "-q", str(remote), ref)
    assert _git(remote, "for-each-ref", "refs/heads/") == ""             # no branch moved or made
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(repo), str(other))
    assert sh.carry_in(other, out=lines.append) == sh.OK and "holds no ref" in lines[-1]
    _git(other, "remote", "add", "carrier", str(remote))
    assert sh.carry_in(other, store=True, fetch=True, remote="carrier", out=lines.append) == sh.OK, lines
    assert any("no branch moved" in x for x in lines)
    stored = other / fx.stored_path(bundle.read_bytes(), head)
    assert stored.read_bytes() == bundle.read_bytes()
    assert ft.rows_of(head, other) == [] and ft.gate_problems(other)[0]   # no row, gate shut


def test_negative_control_a_ref_that_is_not_its_name_or_not_a_bundle_is_refused(tmp_path):
    repo, bundle = _made(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")
    data = bundle.read_bytes()
    edited = tmp_path / "edited.json"
    edited.write_bytes(json.dumps({**json.loads(data), "content_tree_sha256": "0" * 64}).encode())
    lines: list[str] = []
    assert sh.carry_out(edited, repo, out=lines.append) == sh.REFUSED     # not consistent
    assert sh.carried(repo) == []
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo, input=data + b" ",
                          capture_output=True, check=True).stdout.decode().strip()
    good = sh.ref_of(data, head)
    _git(repo, "update-ref", good, blob)                    # other bytes under the name
    _git(repo, "update-ref", f"{sh.REF_PREFIX}/{head}/{'0' * 16}", head)    # not a blob
    said = {e["ref"]: e["problems"] for e in sh.carried(repo)}
    assert any("not the bytes the ref is named by" in p for p in said[good])
    assert any("not at a blob" in p for p in said[f"{sh.REF_PREFIX}/{head}/{'0' * 16}"])
    assert sh.carry_in(repo, store=True, out=lines.append) == sh.REFUSED
    assert fx.stored_files(repo) == []
    assert sh.carry_out(bundle, repo, out=lines.append) == sh.REFUSED     # a ref is not replaced
    assert "not replaced" in lines[-1]


def test_this_script_writes_no_row_archives_nothing_and_is_in_no_gate():
    text = (CI / "slot_handover.py").read_text()
    assert "append_row" not in text and ".archive(wave, HERE" not in text
    for name in ("final_head_tests.py", "slot_transition.py", "closing_record.py",
                 "closure_runbook.py"):
        assert "slot_handover" not in (CI / name).read_text()
