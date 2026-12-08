"""The test tier at the last commit of a wave (results/ci/final_head_tests.py, D168).

The gate is run in scratch repositories with a runner that writes a JUnit report. The
store is replayed with the committed wave-8 observation and receipts, once as they are
(green: refused) and once with a failing test written into them (red: stored), and
once per way of not being a run of the pinned commit. No network and no token.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fixed_zip import fixed_zip

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_test_final_head_tests_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


ft = _load("final_head_tests")
fe, ci = ft.fe, ft.ci
WAVE = "w8"                                    # a stored run to replay; green as committed
PIN = {**fe.FINAL_HEADS[WAVE], "disclosed_in": "D900"}
FINAL, RID = PIN["final_head"], PIN["run_id"]
OBS = json.loads((CI / fe.STORE / WAVE / fe.FINAL_OBS).read_text())
STORED = {Path(p).name: (CI / fe.STORE / WAVE / fe.FINAL_DIR / Path(p).name).read_bytes()
          for p in ci.ACTIONS_RECEIPTS.values()}
TIER_OF = {Path(p).name: t for t, p in ci.ACTIONS_RECEIPTS.items()}
FAILING = "tests.test_example::test_reads_the_slot"
NOW = "2000-01-01T00:00:00Z"
ENTRY = f"## D900 — the pushed head {FINAL[:9]} of the wave ran red (2000-01-01)\n\nbody\n"


def _red(data: bytes) -> bytes:
    """The receipt with one test failed: what a job writes when the suite is red."""
    r = json.loads(data)
    step = next(s for s in r["steps"] if s["step"] == "test")
    step.update(status="failed", exit_code=1)
    step["tests"]["failed"] = [FAILING]
    step["tests"]["passed"] -= 1
    r.update(failing_tests=[FAILING], steps_not_passed=["test"], all_steps_passed=False)
    return json.dumps(r, indent=1).encode() + b"\n"


def _zip(data: bytes) -> bytes:
    return fixed_zip({"results/ci/validation_receipt.json": data})


class Hosted:
    """The REST answers of the pinned run, built from the committed observation."""

    def __init__(self, red: bool = True, others: list[dict] | None = None, **over):
        self.run = copy.deepcopy(next(r for r in OBS["runs"] if r["id"] == RID))
        self.others = copy.deepcopy(others or [])
        self.receipts = {n: (_red(b) if red else b) for n, b in STORED.items()}
        if red:
            self.run["conclusion"] = "failure"
            for j in self.run["jobs"]:
                j["conclusion"] = "failure"
        self.run.update(over)
        self.zips = {a["id"]: _zip(self.receipts[Path(ci.ACTIONS_RECEIPTS[t]).name])
                     for t in ci.ACTIONS_RECEIPTS for a in self.run["artifacts"]
                     if a["name"] == fe.ARTIFACT_PREFIX[t] + FINAL}
        self.downloads = []

    def _top(self, run: dict) -> dict:
        return {k: run.get(k) for k in ci.RUN_KEYS}

    def _run(self, run_id: int) -> dict:
        if run_id == RID:
            return self.run
        return next(r for r in self.others if r["id"] == run_id)

    def api(self, path: str) -> dict:
        top = self._top(self.run)
        if path.endswith(f"/actions/runs/{RID}"):
            return top
        if "head_sha=" in path:
            return {"workflow_runs": [top] + [self._top(r) for r in self.others]}
        m = re.search(r"/actions/runs/(\d+)/(jobs|artifacts)\?per_page=100$", path)
        if m:
            run = self._run(int(m.group(1)))
            if m.group(2) == "jobs":
                return {"jobs": [{**j, "labels": [j.get("runner_os_label")]} for j in run.get("jobs", [])]}
            return {"artifacts": [{**a, "digest": None} for a in run.get("artifacts", [])]}
        raise AssertionError(path)

    def download(self, artifact_id: int) -> bytes:
        self.downloads.append(artifact_id)
        return self.zips[artifact_id]


@pytest.fixture
def red_pin(monkeypatch):
    monkeypatch.setattr(ft, "RED_FINAL_HEADS", {WAVE: PIN})


def _files(d: Path) -> list[str]:
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())


def _fetch(h: Hosted, tmp: Path, remote=FINAL, **kw):
    lines: list[str] = []
    rc = ft.fetch(WAVE, h.api, h.download, remote, ci_dir=tmp, now=NOW, out=lines.append, **kw)
    return rc, lines


# ------------------------------------------------------------ this tree


def test_the_gate_holds_here():
    """Every pin of this tree: green and stored by D145, or red and stored or pending."""
    lines: list[str] = []
    assert ft.check(out=lines.append) == 0, lines
    assert ft.coverage_problems() == [] and fe.coverage_problems() == []
    for wave in ft.RED_FINAL_HEADS:
        assert wave not in fe.FINAL_HEADS
        assert ft.disclosure_problems(wave) == []
        where, problems = ft.placement(wave)
        assert problems == [], problems
        if where["stored"]:
            e, texts = ft.outputs(wave)
            assert e["verdict"] == "final_head_run_red_stored" and e["depends_on_head"] is False
            assert all(p.read_text() == t for p, t in texts.items())
        else:
            assert not where["archived"] and any("NOT stored" in x and wave in x for x in lines)


def test_the_check_runs_where_the_tiers_run_and_closure_verify_asks_the_gate():
    mk = (ROOT / "Makefile").read_text()
    recipe = re.search(r"^ci-final-head-check:.*\n((?:\t.*\n)+)", mk, re.MULTILINE).group(1)
    assert "results/ci/final_head_tests.py check" in recipe and "|| true" not in recipe
    assert ("ci_final_head_check", ["make", "ci-final-head-check"], []) in ci.TIERS["extended"]
    gate = re.search(r"^final-head-tests-gate:.*\n\t(.*)$", mk, re.MULTILINE).group(1)
    assert gate.endswith("final_head_tests.py gate")
    rb = (CI / "closure_runbook.py").read_text()
    # an entry of VERIFY; on the merged tree of wave 11 `slot-tier` (D167) follows it
    verify = re.search(r"^VERIFY = \((.*?)^\s*\[\"make\", \"final-head-tests-gate\"\][,)]", rb,
                       re.MULTILINE | re.DOTALL)
    assert verify, "closure-verify does not ask for a run of the suite at HEAD"
    assert tuple(ft.PYTEST) == ("uv", "run", "pytest")
    assert 'cmd = ["uv", "run", "pytest", f"--junitxml={junit}"]' in (
        ROOT / "scripts/ci_validate.py").read_text()      # the command of the `test` step


# ------------------------------------------------------------ run and gate


JUNIT = ('<testsuites><testsuite>{}</testsuite></testsuites>')
CASE = '<testcase classname="tests.t" name="{}">{}</testcase>'


def _repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    (repo / "results/ci").mkdir(parents=True)
    (repo / "a.txt").write_text("a\n")
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid", "commit", "-qm", "one"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    return repo


def _runner(failed: int = 0, n: int = 3, touch: str | None = None, rc: int | None = None):
    def runner(cmd, repo):
        junit = Path(next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)[1])
        cases = [CASE.format(f"t{i}", '<failure message="no"/>' if i < failed else "")
                 for i in range(n)]
        junit.write_text(JUNIT.format("".join(cases)))
        if touch:
            (Path(repo) / touch).write_text("changed\n")
        return (1 if failed else 0) if rc is None else rc
    return runner


def _run(repo, **kw):
    lines: list[str] = []
    return ft.run(repo, out=lines.append, **kw), lines


def _gate(repo):
    lines: list[str] = []
    return ft.gate(repo, out=lines.append), lines


def test_without_a_run_of_head_the_gate_refuses_and_a_green_run_opens_it(tmp_path):
    repo = _repo(tmp_path)
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "no full run of the test tier" in lines[0]
    assert _run(repo, runner=_runner())[0] == ft.OK
    assert ft.status_lines(repo) == []                    # the row is in no tree
    rc, lines = _gate(repo)
    assert rc == ft.OK, lines
    row = ft.rows_of(ft.head_of(repo)[0], repo)[-1]
    assert row["full"] and row["verdict"] == "green" and row["commit"] == ft.head_of(repo)[0]
    assert row["tests"] == {"collected": 3, "passed": 3, "failed": [], "errors": [], "skipped": 0}


def test_a_red_run_closes_the_gate_and_names_what_failed(tmp_path):
    repo = _repo(tmp_path)
    rc, lines = _run(repo, runner=_runner(failed=2))
    assert rc == ft.RED and sum("FAILED tests.t::" in x for x in lines) == 2
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "is RED: 2 test(s)" in lines[0] and "tests.t::t0" in lines[0]
    # a later green run of the same commit is the last row; the red one is kept and said
    assert _run(repo, runner=_runner())[0] == ft.OK
    rc, lines = _gate(repo)
    assert rc == ft.OK and any("1 earlier full run(s) of this commit were red" in x for x in lines)


@pytest.mark.parametrize("kw, expected", [
    ({"runner": _runner(rc=0, failed=1)}, "is RED"),               # exit 0 with a failure
    ({"runner": _runner(n=0)}, "is RED"),                          # nothing collected
    ({"runner": lambda cmd, repo: 0}, "is RED"),                   # no JUnit report
    ({"runner": _runner(touch="a.txt")}, "differ from HEAD"),      # the run changed the tree
    ({"runner": _runner(), "extra": ("tests/test_one.py",)}, "no full run"),
    ({"runner": _runner(), "pytest_cmd": ("python", "-m", "pytest")}, "no full run"),
])
def test_what_is_not_a_green_full_run_of_the_commit_does_not_open_the_gate(tmp_path, kw, expected):
    repo = _repo(tmp_path)
    _run(repo, **kw)
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and any(expected in x for x in lines), lines


def test_a_tree_that_is_not_head_is_not_run_and_a_row_of_another_commit_is_not_read(tmp_path):
    repo = _repo(tmp_path)
    (repo / "results/ci/slot.json").write_text("{}\n")       # results/ci/ counts here
    rc, lines = _run(repo, runner=lambda *a: pytest.fail("the suite was run"))
    assert rc == ft.REFUSED and "results/ci/slot.json" in lines[0]
    (repo / "results/ci/slot.json").unlink()
    assert _run(repo, runner=_runner())[0] == ft.OK and _gate(repo)[0] == ft.OK
    # a commit that changes results/ci/ only: same content hash, another head, no run
    before = ft.content_tree_sha256("HEAD", repo)
    (repo / "results/ci/slot.json").write_text("{}\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid", "commit",
                    "-qm", "slot"], cwd=repo, check=True, capture_output=True)
    assert ft.content_tree_sha256("HEAD", repo) == before
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "no full run of the test tier" in lines[0]


def test_a_run_that_collected_another_number_than_the_slot_receipt_is_refused(tmp_path):
    repo = _repo(tmp_path)
    content = ft.content_tree_sha256("HEAD", repo)
    receipt = {"content_tree_sha256": content,
               "steps": [{"step": "test", "tests": {"collected": 5, "passed": 5}}]}
    (repo / ci.RECEIPT).write_text(json.dumps(receipt))
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid", "commit",
                    "-qm", "receipt"], cwd=repo, check=True, capture_output=True)
    assert _run(repo, runner=_runner(n=3))[0] == ft.OK
    rc, lines = _gate(repo)
    assert rc == ft.REFUSED and "not the same suite" in lines[0]
    assert _run(repo, runner=_runner(n=5))[0] == ft.OK and _gate(repo)[0] == ft.OK


# ------------------------------------------------------------ the store of a red head


def test_a_red_run_of_the_pinned_commit_is_stored_as_red(red_pin, tmp_path):
    h = Hosted()
    rc, lines = _fetch(h, tmp_path, dry_run=True)
    assert rc == ft.OK and _files(tmp_path) == [] and "nothing was written" in lines[-1]
    rc, lines = _fetch(h, tmp_path)
    assert rc == ft.OK, lines
    d = f"{ft.STORE}/{WAVE}"
    assert _files(tmp_path) == sorted([f"{d}/{ft.EVIDENCE}", f"{d}/{ft.EVIDENCE_NOTE}",
                                       f"{d}/{ft.FINAL_OBS}",
                                       *(f"{d}/{ft.FINAL_DIR}/{n}" for n in STORED)])
    for n, data in h.receipts.items():
        assert (tmp_path / d / ft.FINAL_DIR / n).read_bytes() == data
    e = ft.evidence(WAVE, tmp_path)
    assert e["verdict"] == "final_head_run_red_stored" and e["problems"] == []
    assert e["tests_verdict"] == "red" and e["failing_tests"] == [FAILING]
    assert e["run_conclusion"] == "failure" and e["depends_on_head"] is False
    assert all(t["commit"] == FINAL and t["steps_not_passed"] == ["test"] for t in e["tiers"])
    # the slot at that commit is green by the content hash, and is shown beside the red run
    assert e["slot_at_the_final_head"]["receipts_green_and_about_the_final_head_contents_by_hash"]
    note = (tmp_path / d / ft.EVIDENCE_NOTE).read_text()
    assert "did not end green" in note and f"`{FAILING}`" in note
    # the names D145 and the index use, so a byte copy in the archive is read as not green
    obs = json.loads((tmp_path / d / ft.FINAL_OBS).read_text())
    assert obs["commit"] == FINAL and obs["runs"][0]["conclusion"] == "failure"
    # made once
    rc, lines = _fetch(h, tmp_path)
    assert rc == ft.REFUSED and "not replaced" in lines[0]


@pytest.mark.parametrize("make, remote, expected", [
    (lambda: Hosted(red=False), FINAL, "are green"),
    (lambda: Hosted(), "1" * 40, "stale: the remote head"),
    (lambda: Hosted(head_sha="2" * 40), FINAL, "stale: run"),
    (lambda: Hosted(status="in_progress", conclusion=None), FINAL, "not completed"),
    (lambda: Hosted(path=".github/workflows/other.yml"), FINAL, "was started by"),
    (lambda: Hosted(head_branch="hillclimb/other"), FINAL, "is of branch"),
])
def test_what_is_not_a_red_run_of_the_pinned_commit_is_refused_and_nothing_written(
        red_pin, tmp_path, make, remote, expected):
    rc, lines = _fetch(make(), tmp_path, remote=remote)
    assert rc == ft.REFUSED and _files(tmp_path) == [], lines
    assert any(expected in x for x in lines) and "nothing was written" in lines[-1]


def test_a_receipt_of_another_commit_is_not_a_receipt_of_the_final_head(red_pin, tmp_path):
    h = Hosted()
    name = next(iter(STORED))
    r = json.loads(h.receipts[name])
    r["commit"] = "3" * 40                       # same contents by the hash, another commit
    aid = next(a["id"] for a in h.run["artifacts"]
               if a["name"] == fe.ARTIFACT_PREFIX[TIER_OF[name]] + FINAL)
    h.zips[aid] = _zip(json.dumps(r).encode())
    rc, lines = _fetch(h, tmp_path)
    assert rc == ft.REFUSED and _files(tmp_path) == []
    assert any("names commit " + "3" * 40 in x for x in lines), lines


def test_a_stored_byte_that_moved_and_a_store_that_turned_green_fail_the_check(red_pin, tmp_path):
    assert _fetch(Hosted(), tmp_path)[0] == ft.OK
    d = tmp_path / ft.STORE / WAVE
    name = next(iter(STORED))
    red = (d / ft.FINAL_DIR / name).read_bytes()
    (d / ft.FINAL_DIR / name).write_bytes(STORED[name])          # the green receipt put in
    assert any("not the bytes the observation stored" in p
               for p in ft.evidence(WAVE, tmp_path)["problems"])
    (d / ft.FINAL_DIR / name).write_bytes(red)
    assert ft.evidence(WAVE, tmp_path)["problems"] == []
    (d / ft.EVIDENCE_NOTE).write_text((d / ft.EVIDENCE_NOTE).read_text().replace("failure", "success"))
    _, texts = ft.outputs(WAVE, tmp_path)
    assert any(p.read_text() != t for p, t in texts.items())     # the rendering is held


# ------------------------------------------------------------ one state per wave


ARCHIVED = {WAVE: {"branch": PIN["branch"], "integrated_head": FINAL}}


def _placement(tmp, **kw):
    kw = {"archive": ARCHIVED, "frozen": FINAL, "green_pins": {}, "decisions": ENTRY, **kw}
    return ft.placement(WAVE, tmp, **kw)[1]


def test_an_archived_red_head_is_stored_disclosed_and_in_one_table_only(red_pin, tmp_path):
    assert any("is archived and the red run of its pushed head is not stored" in p
               for p in _placement(tmp_path))
    assert ft.placement(WAVE, tmp_path, archive={}, frozen=FINAL, green_pins={},
                        decisions=ENTRY)[1] == []                # open and not stored: pending
    assert _fetch(Hosted(), tmp_path)[0] == ft.OK
    assert _placement(tmp_path) == []
    assert any("one or the other" in p for p in _placement(tmp_path, green_pins=fe.FINAL_HEADS))
    assert any("has no entry D900" in p for p in _placement(tmp_path, decisions="## D1 x\n"))
    assert any("does not name the commit" in p
               for p in _placement(tmp_path, decisions=ENTRY.replace(FINAL[:9], "another")))
    assert any("does not say" in p
               for p in _placement(tmp_path, decisions=ENTRY.replace("ran red", "ran")))
    assert any("names " + "4" * 40 in p for p in _placement(tmp_path, frozen="4" * 40))
    moved = {WAVE: {**ARCHIVED[WAVE], "integrated_head": "5" * 40}}
    assert any("as its integrated head" in p for p in _placement(tmp_path, archive=moved))


def test_the_archive_directory_holds_the_stored_bytes(red_pin, tmp_path):
    assert _fetch(Hosted(), tmp_path)[0] == ft.OK
    store, arch = tmp_path / ft.STORE / WAVE, tmp_path / WAVE
    (arch / ft.FINAL_DIR).mkdir(parents=True)
    assert any("holds no copy" in p for p in ft.archive_copy_problems(WAVE, tmp_path))
    (arch / ft.FINAL_OBS).write_bytes((store / ft.FINAL_OBS).read_bytes())
    for n in STORED:
        (arch / ft.FINAL_DIR / n).write_bytes((store / ft.FINAL_DIR / n).read_bytes())
    assert ft.archive_copy_problems(WAVE, tmp_path) == []
    (arch / ft.FINAL_DIR / next(iter(STORED))).write_bytes(STORED[next(iter(STORED))])
    assert any("is not the bytes stored" in p for p in ft.archive_copy_problems(WAVE, tmp_path))


def test_an_archived_wave_in_neither_table_fails_both_checks(monkeypatch):
    archive = {**fe.archived_waves(), "w99": {"branch": "b", "integrated_head": "6" * 40}}
    assert any("w99" in p and "neither" in p for p in ft.coverage_problems(archive))
    assert any("w99" in p for p in fe.coverage_problems(archive))
    # a red pin is a pin for D157's rule; that it is stored is this script's check
    # the tree's own red pins stay in the table: wave 10 is archived with one since D176
    assert fe.coverage_problems(archive, red={**fe.red_pins(), "w99": {}}) == []
    monkeypatch.setattr(ft, "RED_FINAL_HEADS", {**ft.RED_FINAL_HEADS, "w99": {}})
    assert ft.coverage_problems(archive) == []
    early = {"w7": {"branch": "b", "integrated_head": "7" * 40}}
    assert ft.coverage_problems(early) == []                 # before the first stored run


def test_other_run_classification_is_job_aware_and_legacy_empty_jobs_are_not_misnamed():
    pinned = {"id": RID, "head_sha": FINAL, "status": "completed", "conclusion": "failure",
              "jobs": [{"name": "fresh-clone", "conclusion": "failure"}]}
    legacy_success = {"id": RID + 1, "head_sha": FINAL, "status": "completed",
                      "conclusion": "success", "jobs": []}
    detailed_success = {"id": RID + 2, "head_sha": FINAL, "status": "completed",
                        "conclusion": "success", "jobs_observed": True,
                        "jobs": [{"name": "container", "conclusion": "success"}]}
    detailed_failure = {"id": RID + 3, "head_sha": FINAL, "status": "completed",
                        "conclusion": "success", "jobs_observed": True,
                        "jobs": [{"name": "container", "conclusion": "failure"}]}
    j = ft.judge([pinned, legacy_success, detailed_success, detailed_failure], {}, PIN, "0" * 64)
    assert j["other_runs_of_the_commit_not_green"] == [RID + 3]
    assert j["other_runs_of_the_commit_jobs_unobserved"] == [RID + 1]
    assert j["other_runs_of_the_commit_not_shown_green"] == sorted([RID + 1, RID + 3])
    assert j["other_runs_of_the_commit_green"] == [RID + 2]
    assert RID + 1 not in j["other_runs_of_the_commit_not_green"]


def test_fresh_collect_observes_the_jobs_of_other_runs_of_the_commit():
    other = copy.deepcopy(next(r for r in OBS["runs"] if r["id"] == RID))
    other.update(id=RID + 10, path=".github/workflows/repro-pool-container.yml",
                 conclusion="success", artifacts=[])
    other["jobs"] = [{"name": "hosted-container", "status": "completed", "conclusion": "success",
                      "started_at": None, "completed_at": None, "runner_os_label": "ubuntu-24.04",
                      "steps": []}]
    h = Hosted(others=[other])
    obs, _files = ft.collect(PIN, h.api, h.download, FINAL, NOW, WAVE)
    got = next(r for r in obs["runs"] if r["id"] == RID + 10)
    assert got["jobs_observed"] is True
    assert [j["name"] for j in got["jobs"]] == ["hosted-container"]
    j = ft.judge(obs["runs"], _files, PIN, ci.content_tree_sha256(FINAL))
    assert j["other_runs_of_the_commit_green"] == [RID + 10]
    assert j["other_runs_of_the_commit_not_green"] == []


def test_the_wave18_exact_head_red_run_is_stored_and_disclosed_as_failure_evidence():
    pin = ft.RED_FINAL_HEADS["w18"]
    assert pin["final_head"] == "911a404e1a251889a5eb555436d31235933eef99"
    assert pin["run_id"] == 47623270817
    assert ft.disclosure_problems("w18") == []
    e = ft.evidence("w18")
    assert e["verdict"] == "final_head_run_red_stored"
    assert e["run_conclusion"] == "failure" and e["tests_verdict"] == "red"
    assert set(e["failing_tests"]) == {
        "tests.test_arxiv_package::test_committed_manifest_matches_the_paper_sources",
        "tests.test_hf_offline_proof::test_check_refuses_a_forged_receipt_stale_builders_and_a_dropped_residual",
        "tests.test_hf_offline_proof::test_committed_receipt_holds_and_its_rows_are_the_ones_this_checkout_gives",
        "tests.test_paper_preflight::test_committed_report_carries_the_static_checks_as_they_come_out_now",
        "tests.test_paper_preflight::test_static_preflight_has_no_failure",
    }
    assert all(t["receipt_stored"] for t in e["tiers"])


def test_the_wave21_exact_head_red_run_is_completed_failure_evidence_not_a_green_or_live_run():
    pin = ft.RED_FINAL_HEADS["w21"]
    assert pin["final_head"] == "16671503b1ac61336ab27584fafa1973010d8dcc"
    assert pin["run_id"] == 47710382492
    assert ft.disclosure_problems("w21") == []
    e = ft.evidence("w21")
    assert e["verdict"] == "final_head_run_red_stored"
    assert e["run"]["status"] == "completed"
    assert e["run_conclusion"] == "failure"
    assert e["run_conclusion"] != "cancelled" and e["tests_verdict"] == "red"
    assert set(e["failing_tests"]) == {
        "tests.test_skip_reconciliation::test_the_committed_reconciliation_is_the_rendering_and_has_no_problem",
        "tests.test_skip_reconciliation::test_the_gate_holds_here_slot_included",
        "tests.test_w19_ready_verifier_audit::test_the_committed_record_is_current_and_is_its_rendering",
        "tests.test_w19_ready_verifier_audit::test_the_record_is_wholly_compared_not_rendering_only",
    }
    assert all(t["receipt_stored"] and t["commit"] == pin["final_head"] for t in e["tiers"])


def test_the_wave23_exact_head_red_run_is_completed_failure_evidence_for_the_verified_two_defects():
    pin = ft.RED_FINAL_HEADS["w23"]
    assert pin["final_head"] == "811a912bd6594648034bf5be738e4c2973ff6bb4"
    assert pin["run_id"] == 47789911563
    assert ft.disclosure_problems("w23") == []
    e = ft.evidence("w23")
    assert e["verdict"] == "final_head_run_red_stored"
    assert e["run"]["status"] == "completed" and e["run"]["run_attempt"] == 1
    assert e["run_conclusion"] == "failure" and e["tests_verdict"] == "red"
    assert e["jobs_not_succeeded"] == ["fresh-clone-tex", "fresh-clone"]
    assert e["failing_tests"] == [
        "tests.test_final_head_transport::test_the_committed_pin_scope_and_red_final_head_rows_hold",
        "tests.test_lane_closedwave_debt::test_the_record_proves_non_applicability_without_turning_it_into_experiment_evidence",
    ]
    tiers = {t["tier"]: t for t in e["tiers"]}
    assert tiers["full"]["tests"]["collected"] == 3140
    assert tiers["full"]["tests"]["passed"] == 3138
    assert len(tiers["full"]["tests"]["failed"]) == 2 and tiers["full"]["tests"]["skipped"] == 0
    assert tiers["extended"]["tests"]["collected"] == 3140
    assert tiers["extended"]["tests"]["passed"] == 3136
    assert len(tiers["extended"]["tests"]["failed"]) == 2 and tiers["extended"]["tests"]["skipped"] == 2
    assert all(t["receipt_stored"] and t["commit"] == pin["final_head"] for t in e["tiers"])


def test_the_wave24_exact_head_red_run_is_completed_failure_evidence_for_the_verified_five_tests():
    pin = ft.RED_FINAL_HEADS["w24"]
    assert pin["final_head"] == "b19087098e62f84b787a640edf77c242f09b812b"
    assert pin["run_id"] == 48014244814
    assert ft.disclosure_problems("w24") == []
    e = ft.evidence("w24")
    assert e["verdict"] == "final_head_run_red_stored"
    assert e["run"]["status"] == "completed" and e["run"]["run_attempt"] == 1
    assert e["run_conclusion"] == "failure" and e["tests_verdict"] == "red"
    assert e["jobs_not_succeeded"] == ["fresh-clone-tex", "fresh-clone"]
    assert e["failing_tests"] == [
        "tests.test_final_head_export::test_the_committed_store_holds_and_its_rehearsal_is_about_it",
        "tests.test_thirdparty_execution_proof::test_check_cli_is_offline_green",
        "tests.test_thirdparty_execution_proof::test_committed_proof_contract_is_deterministic_and_never_execution_evidence",
        "tests.test_thirdparty_execution_proof::test_stale_or_overclaiming_committed_artifact_is_rejected",
        "tests.test_v22_missing_cells_quota::test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once",
    ]
    tiers = {t["tier"]: t for t in e["tiers"]}
    assert tiers["full"]["tests"]["collected"] == 3184
    assert tiers["full"]["tests"]["passed"] == 3179
    assert len(tiers["full"]["tests"]["failed"]) == 5 and tiers["full"]["tests"]["skipped"] == 0
    assert tiers["extended"]["tests"]["collected"] == 3184
    assert tiers["extended"]["tests"]["passed"] == 3177
    assert len(tiers["extended"]["tests"]["failed"]) == 5 and tiers["extended"]["tests"]["skipped"] == 2
    assert all(t["receipt_stored"] and t["commit"] == pin["final_head"] for t in e["tiers"])
