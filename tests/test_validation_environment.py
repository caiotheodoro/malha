"""The Tesseract environment receipt and its readings (D376).

Offline: every binary is a shell script written into tmp_path, every validation
receipt but the tracked ones is invented here. Nothing is validated."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validation_environment.py"


def _load():
    spec = importlib.util.spec_from_file_location("validation_environment_t", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V = _load()


def test_every_class_but_the_locked_install_has_a_control(tmp_path):
    cases = V.control_cases(tmp_path)
    assert {want for _n, _e, want in cases} == set(V.CLASSES) - {"locked_install"}
    for name, env, want in cases:
        assert V.probe(env)["environment_class"] == want, name


def test_the_distribution_build_is_never_pinned_version_evidence(tmp_path):
    _name, env, _ = V.control_cases(tmp_path)[1]
    p = V.probe(env)
    assert p["observation"]["version"] == "4.1.1"
    assert p["observation"]["lock_pin"] == V.P.lock_pin() != "4.1.1"
    assert p["may_be_cited_as_pinned_version_evidence"] is False
    assert p["is_locked_install"] is False
    assert "NOT pinned-version evidence" in V.one_line(p)


def test_a_banner_alone_is_not_the_locked_install(tmp_path):
    _name, env, _ = V.control_cases(tmp_path)[-1]
    p = V.probe(env)
    assert p["matches_pinned_version"] is True and p["is_locked_install"] is False


def test_the_locked_install_is_the_only_class_that_is_locked():
    obs = {"binary": "<clone>/.tools/tesseract5/bin/tesseract", "source": "pinned_install",
           "version": "5.5.5", "lock_pin": "5.5.5", "languages": ["por"]}
    assert V.classify(obs) == "locked_install"
    assert V.classify({**obs, "source": "path"}) == "pinned_version_other_install"
    assert V.classify({**obs, "version": "4.1.1"}) == "other_version"
    assert V.classify({**obs, "lock_pin": None}) == "other_version"
    assert V.classify({**obs, "languages": ["eng"]}) == "unusable"
    assert [c for c, (_m, locked, _r) in V.CLASSES.items() if locked] == ["locked_install"]


@pytest.mark.parametrize("key,value", [
    ("may_be_cited_as_pinned_version_evidence", True),
    ("matches_pinned_version", True),
    ("is_locked_install", True),
    ("environment_class", "locked_install"),
    ("is_validation_evidence", True),
    ("extends_to_other_environments", True),
    ("extends_to_later_commits", True),
    ("not_evidence", ""),
    ("schema", "x"),
])
def test_a_receipt_that_claims_more_than_it_observed_is_refused(tmp_path, key, value):
    _name, env, _ = V.control_cases(tmp_path)[1]
    r = V.build_receipt(V.probe(env), env, "test")
    assert V.receipt_problems(r) == []
    assert V.receipt_problems({**r, key: value})


def test_the_receipt_holds_no_absolute_home_path(tmp_path):
    out = tmp_path / "r.json"
    r = V.write_receipt(out, context="test")
    assert json.loads(out.read_text()) == r
    assert V.receipt_problems(r) == []
    assert str(Path.home()) not in out.read_text() or str(tmp_path).startswith(str(Path.home()))
    assert r["is_validation_evidence"] is False


def test_check_and_require_pinned_exit_codes(tmp_path):
    _name, env, _ = V.control_cases(tmp_path)[1]
    out = tmp_path / "r.json"
    V.write_receipt(out, env, "test")
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a],
                                    capture_output=True, text=True, check=False, cwd=ROOT)
    assert run("check", "--receipt", str(out)).returncode == 0
    assert run("check", "--receipt", str(out), "--require-pinned").returncode == V.EXIT_NOT_PINNED
    forged = json.loads(out.read_text())
    forged["may_be_cited_as_pinned_version_evidence"] = True
    out.write_text(json.dumps(forged))
    assert run("check", "--receipt", str(out)).returncode == 1
    assert run("controls").returncode == 0


def test_a_validation_receipt_is_read_by_its_own_banner_and_runner():
    pin = V.P.lock_pin()
    local4 = V.classify_validation_receipt({"tools": {"tesseract": "tesseract 4.1.1"},
                                            "runner": "local", "all_steps_passed": True})
    assert local4["tesseract_class"] == "other_version"
    assert local4["may_be_cited_as_pinned_version_evidence"] is False
    assert local4["may_be_cited_as_hosted_pinned_evidence"] is False
    local5 = V.classify_validation_receipt({"tools": {"tesseract": f"tesseract {pin}"},
                                            "runner": "local"})
    assert local5["may_be_cited_as_pinned_version_evidence"] is True
    assert local5["may_be_cited_as_hosted_pinned_evidence"] is False
    hosted5 = V.classify_validation_receipt({"tools": {"tesseract": f"tesseract {pin}"},
                                             "runner": "github-actions"})
    assert hosted5["may_be_cited_as_hosted_pinned_evidence"] is True
    none = V.classify_validation_receipt({"tools": {"tesseract": None}, "runner": "local"})
    assert none["tesseract_class"] == "no_tesseract_recorded"
    assert none["may_be_cited_as_pinned_version_evidence"] is False


def test_the_active_slot_receipts_name_the_pinned_version():
    """The slots are read, never written: whatever wave they hold, a receipt in a
    slot that was not recorded on the pinned version would be a finding."""
    for rel in ("results/ci/validation_receipt.json", "results/ci/github_actions_receipt.json",
                "results/ci/github_actions_full_receipt.json"):
        path = ROOT / rel
        if not path.is_file():
            continue
        c = V.classify_validation_receipt(json.loads(path.read_text()))
        assert c["may_be_cited_as_pinned_version_evidence"] is True, rel


def test_the_session_hook_writes_what_the_script_writes():
    text = (ROOT / "tests" / "conftest.py").read_text()
    assert "write_receipt(mod.DEFAULT_OUT" in text and "pytest_terminal_summary" in text
    assert V.DEFAULT_OUT.relative_to(ROOT).parts[:2] == ("results", "generated")
