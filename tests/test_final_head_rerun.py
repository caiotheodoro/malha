"""A pinned hosted run that was run again (results/ci/final_head_evidence.py, D211).

The API lists the steps of a re-run job as not completed after the job concluded
success, and holds one artifact name once per attempt. The rules of D145 are kept: these
tests hold that the stored record of every attempt (D204) is the only thing that lets
such a step list or such a name through, and that nothing else gets through with it.

No network and no token; the replay of the committed wave-8 observation is the one of
tests/test_final_head_evidence.py, with one thing changed per test.
"""
from __future__ import annotations

import copy
import json

import pytest
from test_final_head_evidence import CI, FINAL, PIN, RID, WAVE, Hosted, _fetch, _files, fh

JOB = "fresh-clone-tex"


def _run(steps, conclusion="success", attempt=2):
    ok = [{"name": "Set up job", "status": "completed", "conclusion": "success"}]
    return {"id": RID, "head_sha": FINAL, "head_branch": PIN["branch"], "path": fh.ci.WORKFLOW_FILE,
            "status": "completed", "conclusion": "success", "run_attempt": attempt,
            "jobs": [{"name": "fresh-clone", "conclusion": "success", "steps": ok},
                     {"name": JOB, "conclusion": conclusion, "steps": ok + steps}]}


def _record(attempt=2, job=JOB, job_id=7, steps=14, passed=14, conclusion="success"):
    return {"problems": [], "commit": FINAL, "run_id": RID, "run": {"run_attempt": attempt},
            "jobs_concluded_success_whose_step_list_is_not_final": [
                {"attempt": attempt, "job": job, "job_id": job_id, "steps_not_listed_as_completed": 2}],
            "tiers": [{"tier": "full", "job": job, "job_id": job_id, "job_conclusion": conclusion,
                       "steps": steps, "steps_passed": passed, "counted_artifact": 2}]}


OPEN = [{"name": "every step", "status": "in_progress", "conclusion": None},
        {"name": "upload", "status": "pending", "conclusion": None}]
REFUSAL = f"job {JOB} of run {RID} has a workflow step that did not succeed"


def test_a_step_list_that_is_not_final_is_refused_without_the_record_of_the_attempts():
    assert fh.run_problems(_run(OPEN), PIN) == [REFUSAL]
    assert fh.run_problems(_run(OPEN), PIN, None) == [REFUSAL]


def test_it_is_read_as_the_job_and_its_receipt_when_the_record_holds_the_job():
    assert fh.run_problems(_run(OPEN), PIN, _record()) == []


@pytest.mark.parametrize("record", [
    _record(attempt=1),                       # the record is of another attempt than the run is at
    _record(job="fresh-clone"),               # another job
    _record(passed=13),                       # the receipt counted for the tier has a step that did not pass
    _record(steps=0, passed=0),               # no receipt steps at all
    _record(conclusion="cancelled"),          # the job that uploaded the counted receipt did not succeed
    {**_record(), "tiers": []},               # no receipt is counted for the job
    {**_record(), "jobs_concluded_success_whose_step_list_is_not_final": []},
])
def test_a_record_that_does_not_hold_this_job_at_this_attempt_opens_nothing(record):
    assert fh.run_problems(_run(OPEN), PIN, record) == [REFUSAL]


@pytest.mark.parametrize("step", [
    {"name": "x", "status": "completed", "conclusion": "failure"},
    {"name": "x", "status": "completed", "conclusion": "cancelled"},
    {"name": "x", "status": "completed", "conclusion": None},
    {"name": "x", "status": "in_progress", "conclusion": "failure"},
])
def test_a_step_that_ended_otherwise_is_refused_with_the_record(step):
    assert fh.run_problems(_run(OPEN + [step]), PIN, _record()) == [REFUSAL]


def test_a_job_that_did_not_succeed_is_refused_with_the_record():
    bad = fh.run_problems(_run(OPEN, conclusion="cancelled"), PIN, _record())
    assert f"job {JOB} of run {RID} concluded cancelled" in bad and REFUSAL in bad


def test_a_record_with_a_problem_or_of_another_run_is_not_read(tmp_path):
    d = tmp_path / fh.ATTEMPTS / WAVE
    d.mkdir(parents=True)
    f = d / fh.ATTEMPTS_RECORD
    assert fh.attempts_record(WAVE, PIN, tmp_path) is None            # absent
    f.write_text(json.dumps(_record()))
    assert fh.attempts_record(WAVE, PIN, tmp_path) == _record()
    for edit in ({"problems": ["x"]}, {"commit": "0" * 40}, {"run_id": RID + 1}):
        f.write_text(json.dumps({**_record(), **edit}))
        assert fh.attempts_record(WAVE, PIN, tmp_path) is None, edit
    f.write_text("{")
    assert fh.attempts_record(WAVE, PIN, tmp_path) is None


def _twice(h: Hosted) -> tuple[int, int]:
    """The full-tier artifact name held twice, the copy listed first; (first id, second id)."""
    arts = h.run()["artifacts"]
    full = next(a for a in arts if a["name"].startswith(fh.ARTIFACT_PREFIX["full"]))
    dup = {**copy.deepcopy(full), "id": full["id"] + 10**9}
    arts.insert(0, dup)
    return dup["id"], full["id"]


def test_a_name_held_twice_is_refused_without_the_record_and_nothing_is_written(tmp_path):
    h = Hosted()
    _twice(h)
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.REFUSED and _files(tmp_path) == []
    assert any("holds 2 artifacts named" in ln for ln in lines), lines


def test_with_the_record_the_counted_artifact_is_the_one_read(tmp_path, monkeypatch):
    h = Hosted()
    first, second = _twice(h)
    rec = {"tiers": [{"tier": "full", "job_conclusion": "success", "counted_artifact": second}]}
    monkeypatch.setattr(fh, "attempts_record", lambda *a, **k: rec)
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.OK, lines
    assert second in h.downloads and first not in h.downloads
    obs = json.loads((tmp_path / fh.STORE / WAVE / fh.FINAL_OBS).read_text())
    row = next(r for r in obs["receipts"] if r["artifact"].startswith(fh.ARTIFACT_PREFIX["full"]))
    assert row["artifact_id"] == second and row["artifacts_of_that_name"] == 2


def test_a_record_that_counts_an_artifact_the_run_does_not_hold_is_refused(tmp_path, monkeypatch):
    h = Hosted()
    _twice(h)
    rec = {"tiers": [{"tier": "full", "job_conclusion": "success", "counted_artifact": 1}]}
    monkeypatch.setattr(fh, "attempts_record", lambda *a, **k: rec)
    assert _fetch(h, tmp_path)[0] == fh.REFUSED and _files(tmp_path) == []


def test_the_wave_this_was_written_for_is_stored_with_its_record():
    """Wave 13: the stored run is at attempt 2 and the record of its attempts is beside it."""
    obs = CI / fh.STORE / "w13" / fh.FINAL_OBS
    if not obs.is_file():
        pytest.fail("the hosted run of the wave-13 head is pinned and not stored")
    pin = fh.FINAL_HEADS["w13"]
    run = next(r for r in json.loads(obs.read_text())["runs"] if r["id"] == pin["run_id"])
    rec = fh.attempts_record("w13", pin)
    assert run["run_attempt"] > 1 and rec is not None
    assert fh.run_problems(run, pin) != [] and fh.run_problems(run, pin, rec) == []
