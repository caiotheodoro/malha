"""The validation receipt and the Actions observation (D080) say what happened,
including when what happened is a failure, a skip or nothing at all."""
from __future__ import annotations

import hashlib
import importlib.util
import itertools
import json
import re
import subprocess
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


def test_every_workflow_job_runs_a_tier_that_holds_every_gate_of_make_validate():
    wf = (ROOT / ".github/workflows/repro.yml").read_text()
    tiers = re.findall(r"ci_validate\.py run --tier (\w+)", wf)
    # one job per committed hosted receipt, and one of them runs the widest tier
    assert sorted(tiers) == sorted(ci.ACTIONS_RECEIPTS) and ci.TIER_ORDER[-1] in tiers
    for tier in tiers:
        assert [s[0] for s in ci.TIERS[tier]][:len(ci.VALIDATE)] == [s[0] for s in ci.VALIDATE]
    continue_lines = [i for i, line in enumerate(wf.splitlines())
                      if line.strip() == "continue-on-error: true"]
    assert len(continue_lines) == 2
    for i in continue_lines:
        assert wf.splitlines()[i - 1].strip() == "uses: actions/cache@v4"
        assert "Pinned micromamba archive cache (availability only)" in wf.splitlines()[i - 2]
    for job in re.split(r"\n  (?=[\w-]+:\n    runs-on:)", wf)[1:]:
        assert "|| true" not in job.split("Job summary")[0]
        assert "fetch-depth: 0" in job   # index-rebuild tests skip in a shallow clone
        assert "if-no-files-found" in job
    names = re.findall(r"name: (validation-receipt-\S*)\$\{\{ github\.sha \}\}", wf)
    assert len(names) == len(set(names)) == len(tiers)   # artifact names are unique in a run


def test_the_full_tier_compiles_the_paper_twice_over():
    """`make arxiv-check` and `make paper-preflight-check` are the two gates that need TeX.
    Neither is in `make validate`; the full tier is the only place a receipt records them."""
    mk = (ROOT / "Makefile").read_text()
    tex = [s for s in ci.TIERS["full"] if s not in ci.TIERS["extended"]]
    assert [s[0] for s in tex] == ["arxiv_check", "paper_preflight_check"]
    for name, cmd, needs in tex:
        target = name.replace("_", "-")
        assert cmd == ["make", target] and re.search(rf"^{target}:", mk, re.MULTILINE)
        assert "pdflatex" in needs


def test_an_uploaded_receipt_is_stored_only_for_the_head_and_a_tier_a_job_runs():
    head = "a" * 40
    assert ci.receipt_destination({"commit": head, "tier": "extended"}, head) == ci.ACTIONS_RECEIPT
    full = ci.receipt_destination({"commit": head, "tier": "full"}, head)
    assert full in ci.RECEIPTS and full != ci.ACTIONS_RECEIPT
    assert ci.receipt_destination({"commit": "b" * 40, "tier": "full"}, head) is None
    assert ci.receipt_destination({"commit": head, "tier": "validate"}, head) is None
    assert ci.receipt_destination({"commit": head, "tier": "full"}, None) is None


def test_fetch_stores_one_receipt_per_job_and_names_the_one_it_did_not_get(monkeypatch, tmp_path):
    from fixed_zip import fixed_zip
    head = "a" * 40

    def zipped(tier, commit=head):
        return fixed_zip({"validation_receipt.json": json.dumps({"commit": commit, "tier": tier}),
                          "logs/lint.log": "x"})

    blobs = {1: zipped("extended"), 2: zipped("full", "b" * 40), 3: zipped("extended")}
    monkeypatch.setattr(ci, "download_artifact", lambda art_id, token: blobs[art_id])
    monkeypatch.setattr(ci, "ROOT", tmp_path)
    (tmp_path / ci.CI_DIR).mkdir(parents=True)
    arts = [{"id": i, "name": f"validation-receipt-{i}", "expired": False, "digest": f"d{i}"}
            for i in blobs]
    obs = {"branches": [{"remote_head": head, "runs_at_remote_head": [
        {"id": 7, "status": "in_progress", "artifacts": arts},
        {"id": 8, "status": "completed", "artifacts": arts}]}]}
    msg = ci.fetch_actions_receipt(obs, "t")
    assert [s["path"] for s in obs["actions_receipts"]] == [ci.ACTIONS_RECEIPT]
    assert obs["actions_receipts"][0]["run_id"] == 8
    assert obs["actions_receipts_missing"] == [ci.ACTIONS_RECEIPTS["full"]]
    assert "not stored" in msg and (tmp_path / ci.ACTIONS_RECEIPT).is_file()
    assert not (tmp_path / ci.ACTIONS_RECEIPTS["full"]).exists()


# ------------------------------------------------------ exact closure fetch (D272)


def test_exact_closure_job_tier_and_artifact_binding_is_the_workflows():
    """The pairing the wave-19 verifier saw reversed in prose is machine-pinned:
    `fresh-clone` is extended, `fresh-clone-tex` is full, and each artifact name
    ends in the exact run commit."""
    wf = (ROOT / ".github/workflows/repro.yml").read_text()
    assert sorted(ci.HOSTED_JOB_BY_TIER) == sorted(ci.ACTIONS_RECEIPTS)
    for tier, job in ci.HOSTED_JOB_BY_TIER.items():
        block = re.search(rf"\n  {re.escape(job)}:\n(.*?)(?=\n  [A-Za-z0-9_-]+:\n    runs-on:|\Z)",
                          wf, re.DOTALL)
        assert block, job
        text = block.group(1)
        assert f"ci_validate.py run --tier {tier}" in text
        prefix = ci.HOSTED_ARTIFACT_TEMPLATE[tier].format(head="")
        assert "name: " + prefix + "${{ github.sha }}" in text


def _hosted_zip(tier: str, head: str, **over):
    from fixed_zip import fixed_zip
    r = receipt(tier=tier, commit=head, runner="github-actions", content_tree_sha256="abc")
    r.update(over)
    data = (json.dumps(r, indent=1) + "\n").encode()
    blob = fixed_zip({"validation_receipt.json": data, "logs/lint.log": "x"})
    return data, blob


def _exact_obs(head: str, artifact_rows: list[dict], *, run_id=7, conclusion="success"):
    jobs = [{"name": name, "status": "completed", "conclusion": "success"}
            for name in ci.HOSTED_JOB_BY_TIER.values()]
    run = {"id": run_id, "name": "repro", "path": ci.WORKFLOW_FILE,
           "status": "completed", "conclusion": conclusion,
           "jobs": jobs, "artifacts": artifact_rows}
    return {"branches": [{"branch": "b", "remote_head": head, "runs_at_remote_head": [run]}]}


def _artifact_row(art_id: int, name: str, blob: bytes, *, digest=None, expired=False):
    return {"id": art_id, "name": name, "expired": expired,
            "digest": digest if digest is not None else "sha256:" + hashlib.sha256(blob).hexdigest()}


def _exact_fetch_obs(head: str, *, extended_over=None, full_over=None, names=None):
    edata, ezip = _hosted_zip("extended", head, **(extended_over or {}))
    fdata, fzip = _hosted_zip("full", head, **(full_over or {}))
    expected = ci.expected_hosted_artifacts(head)
    names = names or {}
    arts = [_artifact_row(1, names.get("extended", expected["extended"]["artifact"]), ezip),
            _artifact_row(2, names.get("full", expected["full"]["artifact"]), fzip)]
    return _exact_obs(head, arts), {"extended": edata, "full": fdata},
                                   # row order is deliberately workflow order above


def test_exact_closure_fetch_installs_both_real_artifact_bytes_transactionally(monkeypatch, tmp_path):
    head = "a" * 40
    obs, data, *_ = _exact_fetch_obs(head)
    blobs = {1: None, 2: None}
    # recover the zip bytes from the artifact rows through the same digest helper: the
    # test's download double is keyed by artifact id, so rebuild fixed zips directly
    from fixed_zip import fixed_zip
    for tier, art_id, receipt_data in (("extended", 1, data["extended"]), ("full", 2, data["full"])):
        blobs[art_id] = fixed_zip({"validation_receipt.json": receipt_data, "logs/lint.log": "x"})
    monkeypatch.setattr(ci, "download_artifact", lambda art_id, token: blobs[art_id])
    (tmp_path / ci.CI_DIR).mkdir(parents=True)
    msg, result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head=head,
                                                  head_content="abc", write=True)
    assert result["problems"] == [], msg
    assert result["exact_head_bound"] is True and result["run_id"] == 7
    assert result["workflow_path"] == ci.WORKFLOW_FILE
    for tier, rel in ci.ACTIONS_RECEIPTS.items():
        assert (tmp_path / rel).read_bytes() == data[tier]
    assert not (tmp_path / ci.RECEIPT).exists(), "a hosted artifact never fabricates the local receipt"
    assert obs["actions_receipts_missing"] == []


def test_exact_closure_fetch_rolls_back_the_first_slot_if_the_second_write_fails(monkeypatch, tmp_path):
    head = "a" * 40
    obs, data, *_ = _exact_fetch_obs(head)
    from fixed_zip import fixed_zip
    zips = {art_id: fixed_zip({"validation_receipt.json": data[tier], "logs/lint.log": "x"})
            for tier, art_id in (("extended", 1), ("full", 2))}
    monkeypatch.setattr(ci, "download_artifact", lambda art_id, token: zips[art_id])
    first = tmp_path / ci.ACTIONS_RECEIPT
    second = tmp_path / ci.ACTIONS_RECEIPTS["full"]
    first.parent.mkdir(parents=True)
    stale = receipt(tier="extended", commit=head, runner="github-actions", content_tree_sha256="old")
    stale_bytes = (json.dumps(stale) + "\n").encode()
    first.write_bytes(stale_bytes)
    real_replace = ci.os.replace

    def fail_second_replace(src, dst):
        if Path(dst) == second:
            raise OSError("simulated second-write failure")
        return real_replace(src, dst)

    monkeypatch.setattr(ci.os, "replace", fail_second_replace)
    msg, result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head=head,
                                                  head_content="abc", write=True)
    assert "transactional receipt write failed" in msg
    assert result["problems"]
    assert first.read_bytes() == stale_bytes
    assert not second.exists()


def test_exact_closure_fetch_refuses_a_head_mismatch_and_downloads_nothing(monkeypatch, tmp_path):
    head = "a" * 40
    obs, _data, *_ = _exact_fetch_obs(head)
    monkeypatch.setattr(ci, "download_artifact",
                        lambda *_: (_ for _ in ()).throw(AssertionError("downloaded")))
    msg, result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head="b" * 40,
                                                  head_content="abc", write=True)
    assert "not local HEAD" in msg
    assert result["problems"] and not (tmp_path / ci.ACTIONS_RECEIPT).exists()
    assert obs["actions_receipts_missing"] == sorted(ci.ACTIONS_RECEIPTS.values())


def test_exact_closure_fetch_requires_both_artifacts_in_one_successful_run(monkeypatch, tmp_path):
    head = "a" * 40
    obs, _data, *_ = _exact_fetch_obs(head)
    first, second = obs["branches"][0]["runs_at_remote_head"][0]["artifacts"]
    run = obs["branches"][0]["runs_at_remote_head"][0]
    run["artifacts"] = [first]
    other = dict(run, id=8, artifacts=[second])
    obs["branches"][0]["runs_at_remote_head"].append(other)
    monkeypatch.setattr(ci, "download_artifact",
                        lambda *_: (_ for _ in ()).throw(AssertionError("downloaded")))
    msg, result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head=head,
                                                  head_content="abc", write=True)
    assert "no one completed successful run" in msg
    assert len(result["candidate_rejections"]) == 2


def test_exact_closure_fetch_refuses_a_run_of_another_workflow(monkeypatch, tmp_path):
    head = "a" * 40
    obs, _data, *_ = _exact_fetch_obs(head)
    obs["branches"][0]["runs_at_remote_head"][0]["path"] = ".github/workflows/repro-pool-container.yml"
    monkeypatch.setattr(ci, "download_artifact",
                        lambda *_: (_ for _ in ()).throw(AssertionError("downloaded")))
    msg, result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head=head,
                                                  head_content="abc", write=True)
    assert "no one completed successful run" in msg
    assert any("run workflow path" in p for p in result["candidate_rejections"][0]["problems"])


def test_exact_closure_fetch_checks_the_zip_digest_before_installing(monkeypatch, tmp_path):
    head = "a" * 40
    obs, _data, *_ = _exact_fetch_obs(head)
    obs["branches"][0]["runs_at_remote_head"][0]["artifacts"][0]["digest"] = "sha256:" + "0" * 64
    monkeypatch.setattr(ci, "download_artifact", lambda art_id, token: b"not the artifact")
    msg, _result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head=head,
                                                   head_content="abc", write=True)
    assert "not the SHA-256 of the downloaded zip bytes" in msg
    assert not (tmp_path / ci.ACTIONS_RECEIPT).exists()


def test_exact_closure_fetch_never_overwrites_current_red_evidence(monkeypatch, tmp_path):
    head = "a" * 40
    obs, data, *_ = _exact_fetch_obs(head)
    from fixed_zip import fixed_zip
    zips = {}
    for tier, art_id in (("extended", 1), ("full", 2)):
        zips[art_id] = fixed_zip({"validation_receipt.json": data[tier], "logs/lint.log": "x"})
    monkeypatch.setattr(ci, "download_artifact", lambda art_id, token: zips[art_id])
    red = receipt(tier="extended", commit=head, runner="github-actions", content_tree_sha256="abc",
                  steps=[{"step": "test", "status": "failed"}], all_steps_passed=False)
    red_bytes = (json.dumps(red) + "\n").encode()
    dest = tmp_path / ci.ACTIONS_RECEIPT
    dest.parent.mkdir(parents=True)
    dest.write_bytes(red_bytes)
    msg, _result = ci.strict_fetch_actions_receipt(obs, "t", tmp_path, local_head=head,
                                                   head_content="abc", write=True)
    assert "current but red or incomplete" in msg
    assert dest.read_bytes() == red_bytes
    assert not (tmp_path / ci.ACTIONS_RECEIPTS["full"]).exists()


def test_check_require_all_fails_when_a_receipt_is_absent(monkeypatch, tmp_path, capsys):
    import argparse
    monkeypatch.setattr(ci, "ROOT", tmp_path)
    monkeypatch.setattr(ci, "content_tree_sha256", lambda ref="HEAD": "abc")
    monkeypatch.setattr(ci, "dirty", list)
    (tmp_path / ci.CI_DIR).mkdir(parents=True)
    (tmp_path / ci.RECEIPT).write_text(json.dumps(receipt()))
    assert ci.cmd_check(argparse.Namespace(receipt=None, require_all=False)) == 0
    assert ci.cmd_check(argparse.Namespace(receipt=None, require_all=True)) == 1
    assert f"MISSING ({ci.ACTIONS_RECEIPTS['full']})" in capsys.readouterr().out
    for rel in ci.ACTIONS_RECEIPTS.values():
        (tmp_path / rel).write_text(json.dumps(receipt()))
    assert ci.cmd_check(argparse.Namespace(receipt=None, require_all=True)) == 0
    (tmp_path / ci.ACTIONS_RECEIPT).write_text(json.dumps(receipt(content_tree_sha256="old")))
    assert ci.cmd_check(argparse.Namespace(receipt=None, require_all=True)) == 1


def test_a_byte_copy_of_an_archived_green_receipt_is_moved_not_a_pass(monkeypatch, tmp_path, capsys):
    """The cross-wave substitution the hash alone cannot see: green bytes, current content,
    but exactly the file already stored as an earlier wave's receipt."""
    repo = tmp_path / "repo"
    (repo / ci.CI_DIR / "w1").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t" + "@example.invalid"], cwd=repo, check=True)
    (repo / "src.txt").write_text("source\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "source"], cwd=repo, check=True)
    run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True,
                         text=True, check=True).stdout.strip()
    data = json.dumps(receipt(commit=run)).encode()
    (repo / ci.CI_DIR / "w1" / Path(ci.RECEIPT).name).write_bytes(data)
    (repo / ci.RECEIPT).write_bytes(data)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "archive and slot"], cwd=repo, check=True)
    monkeypatch.setattr(ci, "ROOT", repo)
    monkeypatch.setattr(ci, "content_tree_sha256", lambda ref="HEAD": "abc")
    monkeypatch.setattr(ci, "dirty", list)
    import argparse
    assert ci.cmd_check(argparse.Namespace(receipt=ci.RECEIPT, require_all=False)) == 1
    out = capsys.readouterr().out
    assert "ci receipt: MOVED" in out and "ci receipt: ok" not in out
    line = next(ln for ln in out.splitlines() if ln.startswith("ci receipt: RECEIPT_STATUS "))
    row = json.loads(line.removeprefix("ci receipt: RECEIPT_STATUS "))
    assert row["status"] == "moved_archived_receipt"
    assert "byte_identical_to_stored_receipt" in row["codes"]
    assert row["stored_sources"] == [f"{ci.CI_DIR}/w1/{Path(ci.RECEIPT).name}"]
    assert "leave the stale/moved row visible" in row["action"]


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


def _tier_steps_at(commit: str, tier: str, tmp: Path) -> list[str]:
    """The step names of a tier in scripts/ci_validate.py as committed at `commit`: the
    list the run that wrote a receipt had. A receipt in the slot is of an earlier commit
    until the closing run replaces it, and a tier may have gained a step since (D157).
    A commit that is not in this clone has no list to read, and the list of this tree
    is required, as it was for every receipt before D157."""
    blob = subprocess.run(["git", "show", f"{commit}:scripts/ci_validate.py"], cwd=ROOT,
                          capture_output=True, check=False)
    if blob.returncode != 0:
        return [s[0] for s in ci.TIERS[tier]]
    path = tmp / f"ci_validate_{commit[:12]}" / "scripts" / "ci_validate.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob.stdout)
    spec = importlib.util.spec_from_file_location(f"_ci_validate_at_{commit[:12]}", path)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    return [s[0] for s in old.TIERS[tier]]


def test_a_receipt_of_an_earlier_step_list_is_held_to_the_list_of_its_own_commit(tmp_path):
    """The rule above can fail: the list read at a commit is that commit's, not this
    tree's, and a receipt with a step more or fewer than its own commit had differs."""
    final = "105bd1d23a34f2f1c70e3432e164fea6f81a737d"      # the wave-8 pushed head
    then = _tier_steps_at(final, "extended", tmp_path)
    now = [s[0] for s in ci.TIERS["extended"]]
    assert "ci_final_head_check" in now and "ci_final_head_check" not in then
    assert _tier_steps_at("1" * 40, "extended", tmp_path) == now


def test_committed_receipts_and_observation_are_well_formed_and_carry_no_token(tmp_path):
    """Whatever the committed files say, they say it in the shape `check` reads.
    A red or stale receipt is allowed to exist: it is reported, not hidden."""
    for rel in ci.RECEIPTS:
        rp = ROOT / rel
        if not rp.is_file():
            continue
        r = json.loads(rp.read_text())
        assert r["tier"] in ci.TIERS and re.fullmatch(r"[0-9a-f]{40}", r["commit"])
        steps = [s["step"] for s in r["steps"]]
        assert steps == _tier_steps_at(r["commit"], r["tier"], tmp_path), rel
        if r["content_tree_sha256"] == ci.content_tree_sha256("HEAD"):
            # a receipt about this tree was written by this step list
            assert steps == [s[0] for s in ci.TIERS[r["tier"]]], rel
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


def test_process_lock_is_exclusive_and_process_death_safe_by_design(tmp_path):
    first = ci.ProcessLock(tmp_path / "validation.lock", "first")
    second = ci.ProcessLock(tmp_path / "validation.lock", "second")
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()


def test_a_second_validation_is_refused_before_it_can_merge_or_overwrite(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ci, "validation_lock_path", lambda root=ci.ROOT: tmp_path / "ci.lock")
    holder = ci.ProcessLock(tmp_path / "ci.lock", "holder")
    assert holder.acquire()

    def must_not_run(_a):
        raise AssertionError("a second validation entered the locked section")

    monkeypatch.setattr(ci, "cmd_run_locked", must_not_run)
    assert ci.cmd_run(None) == 3
    assert "LOCKED" in capsys.readouterr().out
    holder.release()


def test_run_writes_one_atomic_receipt_and_a_durable_step_journal(monkeypatch, tmp_path):
    import argparse
    monkeypatch.setattr(ci, "validation_lock_path", lambda root=ci.ROOT: tmp_path / "ci.lock")
    monkeypatch.setattr(ci, "dirty", list)
    probe = [sys.executable, "-c", "print('probe')"]
    monkeypatch.setattr(ci, "TIERS", {**ci.TIERS, "validate": [("probe", probe, [])]})
    out, logdir = tmp_path / "receipt.json", tmp_path / "logs"
    a = argparse.Namespace(tier="validate", out=str(out), logdir=str(logdir), frozen_base="HEAD",
                           tmpdir=str(tmp_path / "private_tmp"))
    assert ci.cmd_run(a) == 0
    data = out.read_bytes()
    receipt = json.loads(data)
    run_id = receipt["validation_run_id"]
    assert run_id.startswith("ci-")
    journals = sorted(logdir.glob("validation_run_*.jsonl"))
    assert len(journals) == 1
    rows = [json.loads(ln) for ln in journals[0].read_text().splitlines()]
    events = [r["event"] for r in rows]
    assert events == ["validation_started", "step_started", "step_finished",
                      "receipt_written", "validation_finished"]
    assert rows[0]["run_id"] == run_id and rows[-1]["all_steps_passed"] is True
    written = next(r for r in rows if r["event"] == "receipt_written")
    import hashlib
    assert written["sha256"] == hashlib.sha256(data).hexdigest()
    assert not list(tmp_path.glob("*.tmp")) and not list(logdir.glob("*.tmp"))
