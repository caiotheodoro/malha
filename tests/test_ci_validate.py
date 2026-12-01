"""The validation receipt and the Actions observation (D080) say what happened,
including when what happened is a failure, a skip or nothing at all."""
from __future__ import annotations

import importlib.util
import itertools
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ci_validate", ROOT / "scripts/ci_validate.py")
ci = importlib.util.module_from_spec(spec)
sys.modules["ci_validate"] = ci
spec.loader.exec_module(ci)

JUNIT = """<?xml version="1.0"?><testsuites><testsuite name="pytest" tests="4">
<testcase classname="tests.test_a" name="test_ok"/>
<testcase classname="tests.test_a" name="test_bad"><failure message="boom">x</failure></testcase>
<testcase classname="tests.test_b" name="test_err"><error message="setup">x</error></testcase>
<testcase classname="tests.test_b" name="test_skip"><skipped message="shallow clone"/></testcase>
</testsuite></testsuites>"""


def receipt(**over):
    base = {"tier": "validate", "commit": "0" * 40, "content_tree_sha256": "abc",
            "tree_clean_before": True, "tree_clean_after": True, "failing_tests": [],
            "steps": [{"step": "lint", "status": "passed"}, {"step": "test", "status": "passed"}],
            "all_steps_passed": True}
    base.update(over)
    return base


def test_junit_names_every_test_that_did_not_pass(tmp_path):
    p = tmp_path / "junit.xml"
    p.write_text(JUNIT)
    t = ci.parse_junit(p)
    assert (t["collected"], t["passed"]) == (4, 1)
    assert t["failed"] == ["tests.test_a::test_bad"]
    assert t["errors"] == ["tests.test_b::test_err"]
    assert t["messages"] == {"tests.test_a::test_bad": "boom", "tests.test_b::test_err": "setup"}
    assert t["skipped"] == [{"test": "tests.test_b::test_skip", "reason": "shallow clone"}]


def test_validate_tier_is_exactly_the_prerequisites_of_make_validate():
    """A gate added to `make validate` must be added to the receipt, and the
    receipt must not claim a gate `make validate` lacks."""
    mk = (ROOT / "Makefile").read_text()
    prereqs = re.search(r"^validate:([^#\n]*)", mk, re.MULTILINE).group(1).split()
    assert [name.replace("_", "-") for name, _, _ in ci.VALIDATE] == prereqs
    for name, cmd, _ in ci.VALIDATE:
        if cmd is not None:
            assert cmd == ["make", name.replace("_", "-")]
    # the test step is the recipe of `make test` plus a report file, nothing removed
    assert re.search(r"^test:\n\tuv run pytest\n", mk, re.MULTILINE)


def test_wider_tiers_only_add_steps():
    names = [[s[0] for s in ci.TIERS[t]] for t in ci.TIER_ORDER]
    assert set(ci.TIER_ORDER) == set(ci.TIERS)
    for narrow, wide in itertools.pairwise(names):
        assert wide[:len(narrow)] == narrow and len(wide) > len(narrow)


def test_the_workflow_runs_a_tier_that_holds_every_gate_of_make_validate():
    wf = (ROOT / ".github/workflows/repro.yml").read_text()
    tier = re.search(r"ci_validate\.py run --tier (\w+)", wf).group(1)
    assert [s[0] for s in ci.TIERS[tier]][:len(ci.VALIDATE)] == [s[0] for s in ci.VALIDATE]
    assert "continue-on-error" not in wf and "|| true" not in wf.split("Job summary")[0]
    assert "fetch-depth: 0" in wf        # index-rebuild tests skip in a shallow clone


def test_a_green_receipt_for_this_tree_has_no_problem():
    assert ci.receipt_problems(receipt(), "abc") == []


@pytest.mark.parametrize("over, needle", [
    ({"content_tree_sha256": "other"}, "stale"),
    ({"tree_clean_after": False}, "not clean"),
    ({"tree_clean_before": False}, "not clean"),
    ({"steps": [{"step": "test", "status": "failed"}]}, "step test is failed"),
    ({"steps": [{"step": "arxiv_check", "status": "not_run"}]}, "step arxiv_check is not_run"),
    ({"failing_tests": ["tests.test_a::test_bad"]}, "failing test"),
    ({"all_steps_passed": False}, "all_steps_passed false"),
])
def test_a_receipt_that_is_stale_dirty_failed_or_partial_is_never_a_pass(over, needle):
    problems = ci.receipt_problems(receipt(**over), "abc")
    assert any(needle in p for p in problems), problems


def test_a_step_with_a_missing_tool_is_recorded_as_not_run_not_as_passed(tmp_path):
    rec = ci.run_step("x", ["true"], ["no-such-tool-malha"], {}, tmp_path)
    assert rec["status"] == "not_run" and rec["exit_code"] is None
    assert "no-such-tool-malha" in rec["reason"]


def test_a_failing_step_keeps_its_exit_code_and_a_scrubbed_log_tail(tmp_path):
    import os
    cmd = [sys.executable, "-c", f"print({str(ROOT)!r} + '/x'); raise SystemExit(3)"]
    rec = ci.run_step("x", cmd, [], dict(os.environ), tmp_path)
    assert (rec["status"], rec["exit_code"]) == ("failed", 3)
    assert rec["log_tail"] == ["<repo>/x"]


def test_summary_names_failures_skips_and_steps_not_run():
    r = receipt(runner="local", all_steps_passed=False, changed_by_validation=[], steps=[
        {"step": "test", "status": "failed", "exit_code": 1, "seconds": 2, "tests": {
            "collected": 3, "passed": 1, "failed": ["tests.test_a::test_bad"], "errors": [],
            "skipped": [{"test": "tests.test_b::test_skip", "reason": "shallow clone"}]}},
        {"step": "arxiv_check", "status": "not_run", "exit_code": None, "seconds": 0,
         "reason": "missing tool(s): pdflatex"}])
    text = ci.render_summary(r)
    assert "all steps passed: **false**" in text
    assert "FAILED `tests.test_a::test_bad`" in text
    assert "skipped `tests.test_b::test_skip`: shallow clone" in text
    assert "not run `arxiv_check`: missing tool(s): pdflatex" in text


def test_content_hash_ignores_only_the_receipt_directory():
    assert ci.CI_DIR == "results/ci"
    assert re.fullmatch(r"[0-9a-f]{64}", ci.content_tree_sha256("HEAD"))


def test_observation_without_a_token_claims_nothing():
    obs = ci.observe(None, ["main"], "2000-01-01T00:00:00Z")
    assert obs["observed"] is False and "runs" not in obs and "branches" not in obs


def test_observation_verdicts(monkeypatch):
    head = "a" * 40
    runs = {"total_count": 3, "workflow_runs": [
        {"id": 1, "head_branch": "b-green", "head_sha": head, "status": "completed",
         "conclusion": "success", "event": "push", "html_url": "u1"},
        {"id": 2, "head_branch": "b-red", "head_sha": head, "status": "completed",
         "conclusion": "failure", "event": "push", "html_url": "u2"},
        {"id": 3, "head_branch": "b-old", "head_sha": "b" * 40, "status": "completed",
         "conclusion": "success", "event": "push", "html_url": "u3"}]}
    monkeypatch.setattr(ci, "api", lambda path, token: runs)
    monkeypatch.setattr(ci, "run_detail", lambda run_id, token: {"jobs": [], "artifacts": []})

    class P:
        def __init__(self, out):
            self.stdout = out

    def fake_run(cmd, **kw):
        branch = cmd[-1].removeprefix("refs/heads/")
        return P("" if branch == "b-gone" else f"{head}\trefs/heads/{branch}\n")

    monkeypatch.setattr(ci.subprocess, "run", fake_run)
    obs = ci.observe("t", ["b-green", "b-red", "b-old", "b-none", "b-gone"], "now")
    verdicts = {b["branch"]: b["verdict"] for b in obs["branches"]}
    assert verdicts == {"b-green": "green_at_head", "b-red": "not_green_at_head",
                        "b-old": "no_run_observed_at_head",      # a run on an older commit
                        "b-none": "no_run_observed_at_head",
                        "b-gone": "branch_absent_on_remote"}
    assert "Bearer" not in json.dumps(obs)


def test_committed_receipts_and_observation_are_well_formed_and_carry_no_token():
    """Whatever the committed files say, they say it in the shape `check` reads.
    A red or stale receipt is allowed to exist: it is reported, not hidden."""
    for rel in ci.RECEIPTS:
        rp = ROOT / rel
        if not rp.is_file():
            continue
        r = json.loads(rp.read_text())
        assert r["tier"] in ci.TIERS and re.fullmatch(r"[0-9a-f]{40}", r["commit"])
        assert [s["step"] for s in r["steps"]] == [s[0] for s in ci.TIERS[r["tier"]]]
        assert r["all_steps_passed"] == (all(s["status"] == "passed" for s in r["steps"])
                                         and r["tree_clean_before"] and r["tree_clean_after"])
        assert str(Path.home()) not in rp.read_text()
    op = ROOT / ci.OBSERVATION
    if op.is_file():
        text = op.read_text()
        assert not re.search(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_", text)
        o = json.loads(text)
        assert o["observed"] in (True, False)
        if o["observed"]:
            assert o["runs_listed"] == len(o["runs"])
