"""The fresh-clone receipt (scripts/fresh_clone_receipt.py) and the three defects a
fresh clone or a shared machine exposed at the wave-4 head: `make overlay-check`
needed an ignored directory to exist, `dirty()` misread the first status line,
and two scripts wrote to names every clone on a machine shares."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    key = f"_malha_fresh_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


F = _load("fresh_clone_receipt")
ci = _load("ci_validate")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _receipt(**over) -> bytes:
    r = {"tier": "full", "commit": "a" * 40, "content_tree_sha256": "c" * 64,
         "all_steps_passed": True, "steps_not_passed": [],
         "steps": [{"step": "test", "status": "passed",
                    "tests": {"collected": 3, "passed": 2, "failed": [], "errors": [],
                              "skipped": [{"test": "t", "reason": "r"}]}}]}
    r.update(over)
    return (json.dumps(r, indent=1) + "\n").encode()


def _record(receipt: bytes, steps=None, **over) -> dict:
    steps = steps if steps is not None else [
        {"step": "bootstrap", "command": "b", "exit_code": 0, "seconds": 1},
        {"step": "ci_validate", "command": "c", "exit_code": 0, "seconds": 2}]
    rec = F.build_record(sha="a" * 40, tier="full", base_ref="origin/x", base_sha="b" * 40,
                         steps=steps, receipt_bytes=receipt, started="s", finished="f",
                         tracked_files=7, clean_after_checkout=True, tmp_private=True)
    rec.update(over)
    return rec


# ------------------------------------------------------------------ the record
def test_record_of_one_green_run_is_consistent_with_its_receipt():
    receipt = _receipt()
    rec = _record(receipt)
    assert F.record_problems(rec, receipt) == []
    assert rec["validation_invocations"] == 1
    assert rec["receipt_sha256"] == hashlib.sha256(receipt).hexdigest()
    assert rec["receipt_tests"] == {"collected": 3, "passed": 2, "failed": 0, "errors": 0,
                                    "skipped": 1}


@pytest.mark.parametrize("change, needle", [
    (lambda rec, r: (rec, r + b" "), "other bytes"),
    (lambda rec, r: ({**rec, "commit": "d" * 40}, r), "different commits"),
    (lambda rec, r: ({**rec, "tier": "validate"}, r), "different tiers"),
    (lambda rec, r: ({**rec, "validation_invocations": 2}, r), "not one"),
    (lambda rec, r: ({**rec, "receipt_all_steps_passed": False}, r), "disagree"),
    (lambda rec, r: ({**rec, "clone": {**rec["clone"], "clean_after_checkout": False}}, r),
     "not clean"),
])
def test_a_record_about_another_receipt_or_another_kind_of_run_is_named(change, needle):
    receipt = _receipt()
    rec, receipt = change(_record(receipt), receipt)
    assert any(needle in p for p in F.record_problems(rec, receipt))


def test_two_validation_runs_or_a_failed_bootstrap_are_never_one_clean_run():
    receipt = _receipt()
    twice = [{"step": "bootstrap", "exit_code": 0}, {"step": "ci_validate", "exit_code": 1},
             {"step": "ci_validate", "exit_code": 0}]
    problems = F.record_problems(_record(receipt, steps=twice), receipt)
    assert any("2 validation invocations" in p for p in problems)
    failed = [{"step": "bootstrap", "exit_code": 1}]
    problems = F.record_problems(_record(receipt, steps=failed), receipt)
    assert any("bootstrap did not exit 0" in p for p in problems)


def test_a_red_receipt_is_recorded_as_red():
    receipt = _receipt(all_steps_passed=False, steps_not_passed=["test"])
    rec = _record(receipt)
    assert rec["receipt_all_steps_passed"] is False and rec["receipt_steps_not_passed"] == ["test"]
    assert F.record_problems(rec, receipt) == []     # consistent; green is ci_validate's question


def test_no_receipt_is_recorded_as_none_not_as_a_pass():
    rec = _record(None, steps=[{"step": "bootstrap", "exit_code": 1}])
    assert rec["receipt_written"] is False and rec["receipt_all_steps_passed"] is False
    assert rec["receipt_sha256"] is None and rec["validation_invocations"] == 0


def test_step_commands_in_the_record_do_not_locate_the_run_directory(tmp_path):
    rec = F.step("x", [sys.executable, "-c", "pass", str(tmp_path / "tmp")], tmp_path, {},
                 tmp_path / "x.log")
    assert rec["exit_code"] == 0 and str(tmp_path) not in rec["command"]
    assert rec["command"].endswith("<run>/tmp")


def test_a_thread_limit_from_the_caller_is_written_down(monkeypatch):
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    monkeypatch.setenv("OMP_THREAD_LIMIT", "1")
    assert _record(_receipt())["thread_settings_from_caller"] == {"OMP_THREAD_LIMIT": "1"}
    monkeypatch.delenv("OMP_THREAD_LIMIT")
    assert _record(_receipt())["thread_settings_from_caller"] == {}


def test_the_clone_environment_drops_the_callers_tool_choices(monkeypatch, tmp_path):
    monkeypatch.setenv("VIRTUAL_ENV", "/somewhere/.venv")
    monkeypatch.setenv("MALHA_TESSERACT_CMD", "/somewhere/tesseract")
    env = F.clean_env(tmp_path)
    assert "VIRTUAL_ENV" not in env and "MALHA_TESSERACT_CMD" not in env
    assert env["TMPDIR"] == str(tmp_path)


# ------------------------------------------------------------------ the clone
def test_clone_has_history_base_and_tags_and_nothing_of_the_working_tree(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _git(src, "init", "-q")
    (src / "a.txt").write_text("1\n")
    (src / ".gitignore").write_text("ignored/\n")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "one")
    base = _git(src, "rev-parse", "HEAD")
    _git(src, "tag", "t1")
    (src / "a.txt").write_text("2\n")
    _git(src, "commit", "-q", "-am", "two")
    _git(src, "commit", "-q", "--allow-empty", "-m", "three")
    head = _git(src, "rev-parse", "HEAD")
    middle = _git(src, "rev-parse", "HEAD~1")        # no ref points here
    (src / "ignored").mkdir()
    (src / "ignored" / "left_by_an_earlier_command").write_text("x")
    (src / "untracked.txt").write_text("x")
    (src / "a.txt").write_text("uncommitted\n")

    clone = tmp_path / "clone"
    F.make_clone(clone, middle, base, None, source=src)
    assert _git(clone, "rev-parse", "HEAD") == middle != head
    assert _git(clone, "status", "--porcelain", "--untracked-files=all") == ""
    assert (clone / "a.txt").read_text() == "2\n"
    assert not (clone / "ignored").exists() and not (clone / "untracked.txt").exists()
    assert _git(clone, "rev-parse", "t1^{commit}") == base
    assert _git(clone, "rev-list", "--count", "HEAD") == "2"      # history, not depth 1
    assert _git(clone, "rev-parse", "--is-shallow-repository") == "false"


def test_committed_record_matches_the_committed_local_receipt():
    """Present together or not at all; when present, the record is about that file."""
    rp, cp = ROOT / F.RECEIPT, ROOT / F.RECORD
    if not cp.is_file():
        pytest.skip("no fresh-clone record is committed")
    assert rp.is_file()
    text = cp.read_text()
    assert str(Path.home()) not in text and "/tmp/" not in text
    assert F.record_problems(json.loads(text), rp.read_bytes()) == []


# ------------------------------------------------------------------ the defects
def test_overlay_pool_check_makes_its_ignored_scratch_parent(monkeypatch, tmp_path):
    """`make overlay-check` in a fresh clone: results/generated/ does not exist yet."""
    H = _load("v3_overlay_harness")
    pool = tmp_path / "not_there_yet" / "pool"
    monkeypatch.setattr(H, "POOL", pool)
    committed = H.load_manifest()
    seen = {}

    def fake_emit(seeds, out, workers):
        seen["out"] = Path(out)
        assert Path(out).is_dir() and Path(out).parent == pool.parent
        return [w for w in committed["worlds"] if w["seed"] in seeds]

    monkeypatch.setattr(H, "emit_pool", fake_emit)
    rc = H.cmd_generate(argparse.Namespace(check=True, sample=1, workers=1))
    assert rc == H.EXIT_OK and pool.parent.is_dir()
    assert not seen["out"].exists()                  # the scratch pool is removed afterwards


def test_dirty_reads_the_first_status_line_like_every_other():
    out = " M results/ci/validation_receipt.json\n M scripts/x.py\n?? results/ci/new.json\n"
    assert ci.porcelain_outside_ci(out) == [" M scripts/x.py"]
    assert ci.porcelain_outside_ci(" M results/ci/github_observation.json\n") == []
    assert ci.porcelain_outside_ci(" M results/cix.json\n") == [" M results/cix.json"]
    assert ci.porcelain_outside_ci("") == []


def test_run_with_tmpdir_gives_every_step_that_directory_and_says_so(monkeypatch, tmp_path):
    probe = [sys.executable, "-c", "import tempfile; print(tempfile.gettempdir())"]
    monkeypatch.setattr(ci, "TIERS", {**ci.TIERS, "validate": [("probe", probe, [])]})
    private = tmp_path / "private_tmp"
    a = argparse.Namespace(tier="validate", out=str(tmp_path / "r.json"),
                           logdir=str(tmp_path / "logs"), frozen_base="HEAD",
                           tmpdir=str(private))
    ci.cmd_run_locked(a)
    assert (tmp_path / "logs" / "probe.log").read_text().strip() == str(private.resolve())
    monkeypatch.setenv("OMP_THREAD_LIMIT", "1")
    ci.cmd_run_locked(a)
    written = json.loads((tmp_path / "r.json").read_text())
    assert written["tmpdir"].startswith("private") and written["omp_thread_limit"] == "1"
    monkeypatch.delenv("OMP_THREAD_LIMIT")
    a.tmpdir = None
    ci.cmd_run_locked(a)
    written = json.loads((tmp_path / "r.json").read_text())
    assert written["tmpdir"] == "inherited" and written["omp_thread_limit"] is None


def test_arxiv_package_default_output_is_inside_the_clone():
    P = _load("package_arxiv")
    text = (ROOT / "scripts" / "package_arxiv.py").read_text()
    assert '"/tmp/' not in text
    # two wave-5 lanes fixed this default; the integration kept the one of D106
    assert P.DEFAULT_OUT.is_relative_to(ROOT)
    ignored = subprocess.run(["git", "check-ignore", "-q", str(P.DEFAULT_OUT)],
                             cwd=ROOT, check=False).returncode
    assert ignored == 0


# -------------------------------------------------- interruption resilience
def test_source_tree_movement_is_recorded_and_makes_the_outcome_superseded_not_hidden():
    receipt = _receipt()
    before = {"head": "a" * 40, "content_tree_sha256": "c" * 64,
              "dirty_outside_results_ci_count": 0, "dirty_status_sha256": "0" * 64}
    after = {**before, "dirty_outside_results_ci_count": 1, "dirty_status_sha256": "1" * 64}
    tree = F.source_tree_record(before, after)
    rec = _record(receipt, source_tree=tree)
    assert F.record_problems(rec, receipt) == []
    assert tree["dirty_status_changed"] and tree["changed_during_run"]
    ci_only_before = {**before, "dirty_status_all_count": 0, "dirty_status_all_sha256": "0" * 64}
    ci_only_after = {**ci_only_before, "dirty_status_all_count": 1, "dirty_status_all_sha256": "1" * 64}
    assert F.source_changes(ci_only_before, ci_only_after)["dirty_status_changed"]
    assert F.validation_outcome(rec, receipt, tree["changed_during_run"]) == "green_receipt_source_moved"
    bad = {**tree, "dirty_status_changed": False}
    rec = _record(receipt, source_tree=bad)
    assert any("source_tree.dirty_status_changed" in p for p in F.record_problems(rec, receipt))
    stable = {**tree, "changed_during_run": False}
    assert F.install_allowed(True, True, stable) is True
    assert F.install_allowed(True, True, tree) is False
    assert F.install_allowed(True, False, stable) is False
    assert F.install_allowed(False, True, stable) is False


def test_a_second_fresh_validation_is_refused_before_clone_or_bootstrap(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MALHA_FRESH_VALIDATION_LOCK", str(tmp_path / "shared.lock"))
    gitdir = tmp_path / "gitdir"
    gitdir.mkdir()
    monkeypatch.setattr(F, "git", lambda *args, **kw: str(gitdir))
    holder = ci.ProcessLock(gitdir / "fresh_clone_receipt.lock", "holder")
    assert holder.acquire()

    def must_not_run(_a, _ci):
        raise AssertionError("a second fresh validation entered the locked section")

    monkeypatch.setattr(F, "cmd_run_locked", must_not_run)
    assert F.cmd_run(argparse.Namespace()) == 3
    assert "LOCKED" in capsys.readouterr().out
    holder.release()


def test_the_machine_wide_fresh_validation_lock_excludes_independent_clones(monkeypatch, tmp_path, capsys):
    shared_path = tmp_path / "shared-machine.lock"
    monkeypatch.setenv("MALHA_FRESH_VALIDATION_LOCK", str(shared_path))
    holder = ci.ProcessLock(shared_path, "another clone")
    assert holder.acquire()

    def no_git_read(*_args, **_kw):
        raise AssertionError("the source repository was read before the shared lock refusal")

    monkeypatch.setattr(F, "git", no_git_read)
    assert F.cmd_run(argparse.Namespace()) == 3
    assert "LOCKED" in capsys.readouterr().out
    holder.release()


def test_inner_validation_run_id_is_carried_or_its_absence_is_consistent():
    receipt = _receipt(validation_run_id="ci-test")
    rec = _record(receipt)
    assert rec["receipt_validation_run_id"] == "ci-test"
    assert F.record_problems(rec, receipt) == []
    rec["receipt_validation_run_id"] = "ci-other"
    assert any("validation run ids" in p for p in F.record_problems(rec, receipt))
    old_receipt = _receipt()
    assert F.record_problems(_record(old_receipt), old_receipt) == []


def _interrupted_run(tmp_path: Path) -> tuple[Path, bytes]:
    work = tmp_path / "malha-fresh-receipt-dead"
    clone = work / "malha"
    logs = clone / "results/generated/ci/logs"
    logs.mkdir(parents=True)
    commit = "a" * 40
    manifest = {"schema": "malha-fresh-validation-run/1", "run_id": "fresh-test", "pid": 999999,
                "commit": commit, "tier": "full", "started_utc": "s"}
    (work / F.RUN_MANIFEST).write_text(json.dumps(manifest) + "\n")
    rows = [
        {"event": "run_started", "run_id": "fresh-test", "time_utc": "s", "commit": commit},
        {"event": "step_started", "run_id": "fresh-test", "time_utc": "s1", "step": "ci_validate"},
        {"event": "step_finished", "run_id": "fresh-test", "time_utc": "s2", "step": "ci_validate",
         "exit_code": 1},
    ]
    (work / F.RUN_EVENTS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    (work / F.RUN_LOCK).touch()
    receipt = _receipt(commit=commit, all_steps_passed=False, steps_not_passed=["test"],
                       validation_run_id="ci-inner")
    out = clone / "results/generated/ci/validation_receipt.json"
    out.write_bytes(receipt)
    inner = [{"event": "validation_started", "run_id": "ci-inner"},
             {"event": "validation_finished", "run_id": "ci-inner", "all_steps_passed": False}]
    (logs / "validation_run_ci-inner.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in inner))
    return work, receipt


def test_a_dead_run_is_interrupted_by_lock_and_journal_not_a_partial_pass(tmp_path):
    work, _receipt_bytes = _interrupted_run(tmp_path)
    row = F.scan_run(work)
    assert row["classification"] == "interrupted_no_terminal_event"
    assert row["last_event"] == "step_finished" and row["last_step"] == "ci_validate"
    assert row["receipt"]["complete_for_harvest"] is True

    lock = ci.ProcessLock(work / F.RUN_LOCK, "still running")
    assert lock.acquire()
    try:
        assert F.scan_run(work)["classification"] == "active"
    finally:
        lock.release()
    assert F.scan_run(work)["classification"] == "interrupted_no_terminal_event"


def test_harvest_copies_only_finished_inner_evidence_and_labels_it_as_not_counted(tmp_path):
    work, receipt = _interrupted_run(tmp_path)
    row = F.scan_run(work)
    dest = tmp_path / "harvest"
    got = F.harvest_run(row, work, dest)
    assert got is not None
    out = dest / "fresh-test"
    assert (out / "validation_receipt.json").read_bytes() == receipt
    assert (out / "validation_run_ci-inner.jsonl").is_file()
    note = json.loads((out / "HARVEST.json").read_text())
    assert note["receipt_sha256"] == hashlib.sha256(receipt).hexdigest()
    assert "never a results/ci validation receipt" in note["boundary"]

    active = dict(row, classification="active")
    assert F.harvest_run(active, work, tmp_path / "active-harvest") is None


def test_harvest_scan_reports_interrupted_runs_and_writes_the_same_report_atomically(tmp_path):
    work, _receipt_bytes = _interrupted_run(tmp_path)
    report_path = tmp_path / "report.json"
    a = argparse.Namespace(parent=[str(tmp_path)], harvest_to=str(tmp_path / "harvest"),
                           out=str(report_path))
    assert F.cmd_harvest(a) == 0
    report = json.loads(report_path.read_text())
    assert report["counts"] == {"interrupted_no_terminal_event": 1}
    assert report["runs"][0]["directory_name"] == work.name
    assert report["harvested"][0]["copies"]
    assert not list(tmp_path.glob(".report.json.*.tmp"))
