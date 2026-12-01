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
    ci.cmd_run(a)
    assert (tmp_path / "logs" / "probe.log").read_text().strip() == str(private.resolve())
    monkeypatch.setenv("OMP_THREAD_LIMIT", "1")
    ci.cmd_run(a)
    written = json.loads((tmp_path / "r.json").read_text())
    assert written["tmpdir"].startswith("private") and written["omp_thread_limit"] == "1"
    monkeypatch.delenv("OMP_THREAD_LIMIT")
    a.tmpdir = None
    ci.cmd_run(a)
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
