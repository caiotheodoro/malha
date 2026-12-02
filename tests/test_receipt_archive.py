"""The archived closing receipts under results/ci/ (results/ci/receipt_index.py, D112).

A closing record is about one commit. These tests hold that reading in place: a record's
verdict does not move when HEAD or the top-level slot does, an archived file is the blob
history has, an absent receipt is never shown as a pass or as a failure, and the labels
are a rendering of the files."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_archive_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


ri = _load("receipt_index")
cr = ri.cr
ci = ri.ci


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _has(commit: str) -> bool:
    return ri.git_ok("cat-file", "-e", f"{commit}^{{commit}}") is not None


COMMITS = sorted({c for a in ri.ARCHIVE.values() for c in (a["integrated_head"], a["slot_commit"])}
                 | {ref for _, ref, _ in cr.WAVES.values()})
needs_history = pytest.mark.skipif(not all(_has(c) for c in COMMITS),
                                   reason="the archived commits are not in this clone")


@pytest.fixture(scope="module")
def idx() -> dict:
    return ri.build()


# ------------------------------------------------------------ the committed archive


@needs_history
def test_the_committed_index_and_labels_are_the_rendering_and_the_archive_is_intact(idx):
    assert idx["problems"] == []
    for path, text in ri.outputs(idx).items():
        assert path.read_text() == text, path
    assert idx["depends_on_head"] is False


@needs_history
def test_every_archived_file_is_the_blob_history_has(idx):
    for w in idx["waves"]:
        a = ri.ARCHIVE[w["wave"]]
        assert [Path(f["path"]).name for f in w["files"]] == a["files"]
        for f in [*w["files"], w["record"]]:
            commit, path = f["byte_identical_to"].split(":", 1)
            assert commit == a["slot_commit"]
            assert _git(ROOT, "rev-parse", f"{commit}:{path}") == ri.blob_of_file(ROOT / f["path"])
        assert w["record"]["equals_rendering_of_archived_receipts"]


@needs_history
def test_wave_4_is_an_absent_receipt_and_neither_a_failure_nor_a_pass(idx):
    w4 = next(w for w in idx["waves"] if w["wave"] == "w4")
    assert w4["state"] == "not_closed_receipt_absent"
    assert w4["receipts_absent"] == ["validation_receipt.json"]
    assert w4["record"]["verdict_line"] == "no"
    assert w4["steps_recorded_not_passed"] == 0 and w4["tests_recorded_failed_or_errored"] == 0
    assert all(r["problems"] == [] for r in w4["receipts"] if r["present"])
    assert not (CI / "w4" / "validation_receipt.json").exists()   # none is added afterwards
    text = (CI / "w4/README.md").read_text()
    assert "not that a run failed" in text and "It is not a pass either" in text
    assert "never written" in text and "This does not change" in text


@needs_history
def test_wave_5_is_closed_for_its_own_commit_and_says_which(idx):
    w5 = next(w for w in idx["waves"] if w["wave"] == "w5")
    assert w5["state"] == "closed" and w5["record"]["verdict_line"] == "yes"
    assert w5["receipts_present"] == w5["receipts_expected"] == len(ci.RECEIPTS)
    assert {r["commit"] for r in w5["receipts"]} == {cr.W5_RECEIPT_COMMIT}
    assert w5["integrated_head_has_the_same_contents_outside_results_ci"]
    assert next(w for w in idx["waves"] if w["wave"] == "w4")["gap_closed_at_next_wave"] is True
    text = (CI / "w5/README.md").read_text()
    assert "not about the tree this file is read in" in text
    assert "archived, not about the tree you are reading" in text.splitlines()[0]


@needs_history
def test_the_run_on_the_pushed_wave_5_head_is_stored_and_kept_apart_from_the_record(idx):
    w5 = next(w for w in idx["waves"] if w["wave"] == "w5")
    fo = w5["final_push_observation"]
    head = ri.ARCHIVE["w5"]["integrated_head"]
    obs = json.loads((CI / "w5" / ri.FINAL_OBS).read_text())
    assert obs["commit"] == head and obs["runs"]
    assert {r["head_sha"] for r in obs["runs"]} == {head}          # no run of another commit
    assert fo["state"] == "green_with_both_receipts"
    assert {r["tier"] for r in fo["receipts"]} == set(ci.ACTIONS_RECEIPTS)
    for r in fo["receipts"]:
        assert r["commit"] == head and r["about_the_wave_contents"] and r["problems"] == []
        assert r["path"].startswith(f"{ci.CI_DIR}/w5/{ri.FINAL_DIR}/")
        assert ri.sha256((ROOT / r["path"]).read_bytes()) == r["sha256"]
    # a second run, never one of the three receipts the record was rendered from
    assert not {r["sha256"] for r in fo["receipts"]} & {f["sha256"] for f in w5["files"]}
    assert not re.search(r"gh[pousr]_[A-Za-z0-9]{20,}|Bearer ", (CI / "w5" / ri.FINAL_OBS).read_text())


def test_no_archived_record_is_rendered_against_head_or_from_the_slot(monkeypatch):
    assert cr.ARCHIVED == set(ri.ARCHIVE)
    for wave, (src, ref, out) in cr.WAVES.items():
        if wave not in cr.ARCHIVED:
            # the wave whose receipts are the top-level slot (D120): about HEAD, from the slot,
            # and in no archive directory until a later wave archives it
            assert ref == "HEAD" and src == CI and out.parent == CI
            assert not (CI / wave).exists()
            continue
        assert wave in ri.ARCHIVE
        assert re.fullmatch(r"[0-9a-f]{40}", ref), "an archived record names a commit, not HEAD"
        assert src == CI / wave and out.parent == CI
    if not all(_has(c) for c in COMMITS):
        return
    seen: list[str] = []
    real = ci.content_tree_sha256
    monkeypatch.setattr(ci, "content_tree_sha256", lambda ref="HEAD": seen.append(ref) or real(ref))
    ri.build()
    assert seen and "HEAD" not in seen


# ------------------------------------------------------------ the rules, on synthetic input


def _r(present=True, problems=()):
    return {"receipt": "x.json", "job": "j", "present": present, "problems": list(problems)}


def test_state_never_reads_an_absent_receipt_as_green_or_a_red_one_as_absent():
    assert ri.state_of([_r(), _r(), _r()]) == "closed"
    assert ri.state_of([_r(present=False), _r(), _r()]) == "not_closed_receipt_absent"
    assert ri.state_of([_r(present=False)] * 3) == "not_closed_receipt_absent"
    assert ri.state_of([_r(present=False), _r(problems=["step test is failed"]), _r()]) \
        == "not_closed_receipt_not_green"
    assert ri.state_of([_r(problems=["stale"]), _r(), _r()]) == "not_closed_receipt_not_green"
    assert set(ri.STATE_MEANING) == {"closed", "not_closed_receipt_absent",
                                     "not_closed_receipt_not_green"}


def test_a_wave_whose_commits_are_missing_claims_nothing():
    lines = ri.wave_section({"wave": "w9", "state": "unverifiable_in_this_clone",
                             "integrated_head": "0" * 40})
    assert "Nothing is claimed" in " ".join(lines) and "closed" not in " ".join(lines)


# ------------------------------------------------------------ in a clone that has moved on


@pytest.fixture(scope="module")
def later(tmp_path_factory) -> Path:
    """A clone whose HEAD has other contents than any archived wave and whose slot holds
    something else: results/ci/ and the one script it imports, as they are in the working
    tree, on top of HEAD, plus one commit that changes a file outside results/ci/."""
    if not all(_has(c) for c in COMMITS):
        pytest.skip("the archived commits are not in this clone")
    d = tmp_path_factory.mktemp("later") / "clone"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(d)], check=True)
    _git(d, "sparse-checkout", "set", "--no-cone", "/results/ci/", "/scripts/ci_validate.py")
    _git(d, "checkout", "-q", "--detach", _git(ROOT, "rev-parse", "HEAD"))
    shutil.rmtree(d / "results/ci")
    shutil.copytree(CI, d / "results/ci", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "scripts/ci_validate.py", d / "scripts/ci_validate.py")
    (d / "scripts/later_work.txt").write_text("a later wave changed the tree\n")
    _git(d, "add", "-A", "--sparse", "results/ci", "scripts")
    _git(d, "commit", "-q", "-m", "later work")
    return d


def _run(d: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=d, capture_output=True, text=True, check=False)


def test_at_a_later_head_the_records_and_the_index_still_check_and_the_slot_does_not(later):
    for args in (["results/ci/closing_record.py", "--check"],
                 ["results/ci/closing_record.py", "--wave", "w4", "--check"],
                 ["results/ci/receipt_index.py", "--check"]):
        p = _run(later, *args)
        assert p.returncode == 0, p.stdout + p.stderr
    slot = _run(later, "scripts/ci_validate.py", "check", "--require-all")
    assert slot.returncode == 1                       # the gate, not the archive, says so
    status = _run(later, "results/ci/receipt_index.py", "status")
    assert "\n  ok results/ci/" not in status.stdout and "w5: closed" in status.stdout


def test_the_slot_can_be_overwritten_or_emptied_without_moving_an_archived_verdict(later):
    before = {p: p.read_bytes() for p in (later / "results/ci").glob("*.json")
              if p.name in ri.build()["slot"]["files"]}
    try:
        for p in before:
            p.unlink()
        (later / "results/ci/validation_receipt.json").write_text('{"steps": [], "commit": "x"}\n')
        for args in (["results/ci/closing_record.py", "--check"],
                     ["results/ci/closing_record.py", "--wave", "w4", "--check"],
                     ["results/ci/receipt_index.py", "--check"]):
            p = _run(later, *args)
            assert p.returncode == 0, p.stdout + p.stderr
    finally:
        for p, data in before.items():
            p.write_bytes(data)


def test_an_archived_record_is_not_rewritten(later):
    for wave in ("w4", "w5"):
        out = later / "results/ci" / f"{wave.upper()}_CLOSING.md"
        data = out.read_bytes()
        p = _run(later, "results/ci/closing_record.py", "--wave", wave)
        assert p.returncode == 2 and "archived" in p.stdout
        assert out.read_bytes() == data
    # a wave the script does not know (w7 was that name until wave 7 took the open slot, D130)
    assert _run(later, "results/ci/closing_record.py", "--wave", "w99").returncode == 2


@pytest.mark.parametrize("victim, how", [
    ("w4/github_actions_receipt.json", "edit"),
    ("w5/validation_receipt.json", "delete"),
    ("W4_CLOSING.md", "edit"),
    ("w5/final_push/github_actions_receipt.json", "edit"),
    ("w4/README.md", "edit"),
])
def test_a_changed_or_missing_archived_file_fails_the_check(later, victim, how):
    f = later / "results/ci" / victim
    data = f.read_bytes()
    try:
        if how == "delete":
            f.unlink()
        else:
            f.write_bytes(data.replace(b"passed", b"failed", 1) if b"passed" in data
                          else data + b"\nedited\n")
        p = _run(later, "results/ci/receipt_index.py", "--check")
        assert p.returncode == 1 and ("PROBLEM" in p.stdout or "STALE" in p.stdout), p.stdout
    finally:
        f.write_bytes(data)
    assert _run(later, "results/ci/receipt_index.py", "--check").returncode == 0


def test_a_local_receipt_added_to_wave_4_afterwards_does_not_close_it(later):
    """The missing receipt cannot be supplied later: the files of a wave are a fixed list
    and the record must stay the bytes history has."""
    f = later / "results/ci/w4/validation_receipt.json"
    f.write_bytes((later / "results/ci/w4/github_actions_full_receipt.json").read_bytes())
    try:
        p = _run(later, "results/ci/receipt_index.py", "--check")
        assert p.returncode == 1 and "W4_CLOSING.md is not the rendering" in p.stdout
    finally:
        f.unlink()
