"""Every attempt of a pinned hosted run (results/ci/run_attempts.py, D204).

The committed observation is read once unchanged and once per way of hiding an attempt
that did not end green or of counting it. Unchanged, the reading is the committed
record and the cancelled first attempt is in it and counts as nothing. Changed, the
reading has a problem, `check` fails, and `fetch` writes nothing.

No network and no token. The pinned commit is an ancestor of every head that holds
these files, so the tests ask for it and do not skip.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
from fixed_zip import fixed_zip

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load():
    key = "_malha_test_run_attempts"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / "run_attempts.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


ra = _load()
fh, ci = ra.fh, ra.ci
WAVE = "w13"
PIN = ra.PINNED[WAVE]
COMMIT, RID = PIN["commit"], PIN["run_id"]
DIR = CI / ra.STORE / WAVE
OBS = json.loads((DIR / ra.OBS).read_text())
RECEIPTS = ra.stored_receipts(OBS, DIR)
RECORD = json.loads((DIR / ra.RECORD).read_text())
NOW = "2000-01-01T00:00:00Z"


def read(obs: dict, receipts: dict | None = None) -> dict:
    return ra.reading(obs, PIN, dict(RECEIPTS if receipts is None else receipts))


def changed() -> dict:
    return copy.deepcopy(OBS)


def attempt(obs: dict, n: int) -> dict:
    return next(a for a in obs["attempts"] if a["run_attempt"] == n)


def job(obs: dict, n: int, name: str) -> dict:
    return next(j for j in attempt(obs, n)["jobs"] if j["name"] == name)


def not_green_job() -> dict:
    """The one executed job of the stored run that did not conclude success."""
    (found,) = [j for a, j in ra.executed_jobs(OBS["attempts"]) if j["conclusion"] != "success"]
    return found


def artifact_of(obs: dict, job_id: int) -> dict:
    wf = ra.workflow_jobs(COMMIT)
    (found,) = [x for x in obs["artifacts"]
                if [j["id"] for _, j in ra.uploaders(x, obs["attempts"], wf, COMMIT)] == [job_id]]
    return found


def has(problems: list[str], text: str) -> bool:
    return any(text in p for p in problems)


# ------------------------------------------------------------------ the committed record


def test_the_committed_record_is_the_reading_of_the_committed_observation():
    out = []
    assert ra.check([WAVE], out=out.append) == ra.OK, out
    e, texts = ra.outputs(WAVE)
    assert e == RECORD and e["problems"] == []
    for path, text in texts.items():
        assert path.read_text() == text


def test_every_pinned_attempt_store_is_what_run_attempts_check_reads():
    """The make target's whole committed-tree check, not only the wave-13 shard."""
    out = []
    assert ra.check(list(ra.PINNED), out=out.append) == ra.OK, out
    for wave in ra.PINNED:
        e, texts = ra.outputs(wave)
        assert e["problems"] == []
        for path, text in texts.items():
            assert path.read_text() == text


def test_the_first_attempt_is_in_the_record_and_counts_as_nothing():
    rows = {a["attempt"]: a for a in RECORD["attempts"]}
    assert sorted(rows) == list(range(1, RECORD["run"]["run_attempt"] + 1)) and len(rows) > 1
    first = rows[1]
    assert first["conclusion"] == "cancelled" and not first["counts_as_a_validation_run"]
    assert 1 not in RECORD["attempts_counted_as_validation_runs"]
    assert {"attempt": 1, "conclusion": "cancelled"} in RECORD["attempts_not_counted"]
    assert RECORD["verdict"] == "success_on_the_last_attempt_after_attempts_that_do_not_count"
    note = (DIR / ra.NOTE).read_text()
    assert "### Attempt 1: `completed`/`cancelled`" in note
    assert "Counts as a validation run: **no**" in note


def test_the_record_says_what_stopped_the_first_attempt_in_the_api_s_words():
    bad = not_green_job()
    row = next(j for a in RECORD["attempts"] for j in a["jobs"] if j["id"] == bad["id"])
    stored = [x["message"] for x in bad["annotations"] if x["annotation_level"] == "failure"]
    assert row["failure_annotations"] == stored and stored
    limit = ra.workflow_jobs(COMMIT)[bad["name"]]["timeout_minutes"]
    assert row["time_limit_minutes_in_the_workflow_file_at_the_commit"] == limit
    assert row["ran_to_the_time_limit"] == (row["seconds"] >= limit * 60)
    assert [s["conclusion"] for s in row["steps_that_did_not_succeed"]] == ["cancelled"]
    assert RECORD["steps_concluded_failure_in_any_attempt"] == 0


def test_the_last_attempt_did_not_run_every_tier_and_the_record_says_so():
    last = RECORD["attempts"][-1]
    assert last["counts_as_a_validation_run"]
    assert last["jobs_carried_from_an_earlier_attempt"] and not RECORD["last_attempt_ran_every_job"]
    for t in RECORD["tiers"]:
        held = t["held_by_the_last_attempt_as"]
        assert (held == "carried") == (t["tier"] in last["tiers_carried_from_an_earlier_attempt"])
        assert (held == "carried") == (t["job_ran_in_attempt"] < last["attempt"])
        assert t["job_conclusion"] == "success"
    carried = RECORD["tiers_whose_job_ran_in_an_attempt_that_is_not_counted"]
    assert carried == last["tiers_carried_from_an_earlier_attempt"]
    assert "did not run that tier again" in (DIR / ra.NOTE).read_text()


def test_the_artifact_of_the_cancelled_job_is_listed_and_never_counted():
    bad = not_green_job()
    mine = [x for x in RECORD["artifacts"] if (x["uploaded_by"] or {}).get("job_id") == bad["id"]]
    assert len(mine) == 1 and not mine[0]["counted"] and not mine[0]["holds_a_receipt"]
    tier = next(t for t in RECORD["tiers"] if mine[0]["id"] in t["artifacts_of_the_tier"])
    assert mine[0]["id"] in tier["artifacts_not_counted"]
    assert tier["counted_artifact"] != mine[0]["id"]
    twins = [x for x in RECORD["artifacts"] if x["name"] == mine[0]["name"]]
    assert len(twins) == 2, "the run holds two artifacts of one name; a reader by name alone picks one"


def test_the_workflow_file_at_the_commit_names_a_job_per_hosted_tier():
    wf = ra.workflow_jobs(COMMIT)
    assert sorted(j["artifact_prefix"] for j in wf.values()) == sorted(fh.ARTIFACT_PREFIX.values())
    assert all(isinstance(j["timeout_minutes"], int) for j in wf.values())
    assert {j["name"] for a in OBS["attempts"] for j in a["jobs"]} == set(wf)


def test_no_actor_is_stored():
    text = (DIR / ra.OBS).read_text() + (DIR / ra.RECORD).read_text()
    for key in ("actor", "login", "runner_name"):
        assert f'"{key}' not in text


# ------------------------------------------------------------------ hiding an attempt


def test_an_attempt_left_out_is_a_problem():
    obs = changed()
    obs["attempts"] = [a for a in obs["attempts"] if a["run_attempt"] != 1]
    e = read(obs)
    assert has(e["problems"], "every attempt from 1 to") and e["verdict"] == "inconsistent"


def test_a_run_renumbered_to_one_attempt_is_a_problem():
    obs = changed()
    obs["run"]["run_attempt"] = 1
    assert has(read(obs)["problems"], "the run is at attempt 1 and the attempts stored are")
    obs["attempts"] = obs["attempts"][-1:]
    obs["attempts"][0]["run_attempt"] = 1
    e = read(obs)
    assert e["problems"], "the last attempt alone, renumbered, must not read as a first green run"
    assert has(e["problems"], "is recorded under attempt 1 and is of attempt")


def test_the_cancelled_job_left_out_is_a_problem():
    obs = changed()
    first = attempt(obs, 1)
    first["jobs"] = [j for j in first["jobs"] if j["conclusion"] == "success"]
    e = read(obs)
    assert has(e["problems"], "no job stored for it says why")


def test_the_artifact_of_the_cancelled_job_left_out_is_a_problem():
    obs = changed()
    gone = artifact_of(obs, not_green_job()["id"])
    obs["artifacts"] = [x for x in obs["artifacts"] if x["id"] != gone["id"]]
    assert has(read(obs)["problems"], "an artifact was left out")


def test_an_attempt_that_had_not_ended_is_a_problem():
    obs = changed()
    attempt(obs, 1).update(status="in_progress", conclusion=None)
    assert has(read(obs)["problems"], "is in_progress, not completed")


def test_an_attempt_of_another_commit_is_stale():
    obs = changed()
    attempt(obs, 1)["head_sha"] = "0" * 40
    assert has(read(obs)["problems"], "stale: attempt 1")


# ------------------------------------------------------------------ counting an attempt


@pytest.mark.parametrize("conclusion", ["cancelled", "failure", "timed_out", "skipped",
                                        "action_required", "neutral", "stale", None])
def test_only_a_success_counts(conclusion):
    a = copy.deepcopy(attempt(OBS, len(OBS["attempts"])))
    assert ra.attempt_counts(a) == (True, None)
    a["conclusion"] = conclusion
    assert ra.attempt_counts(a)[0] is False
    b = copy.deepcopy(attempt(OBS, len(OBS["attempts"])))
    b["jobs"][0]["conclusion"] = conclusion
    assert ra.attempt_counts(b)[0] is False


def test_an_attempt_without_jobs_or_not_completed_does_not_count():
    a = copy.deepcopy(attempt(OBS, len(OBS["attempts"])))
    assert ra.attempt_counts({**a, "jobs": []})[0] is False
    assert ra.attempt_counts({**a, "status": "in_progress"})[0] is False


def test_the_cancelled_attempt_relabelled_success_is_a_problem():
    obs = changed()
    attempt(obs, 1)["conclusion"] = "success"
    e = read(obs)
    assert has(e["problems"], "attempt 1 is stored as success and holds a job that did not")
    assert not next(a for a in e["attempts"] if a["attempt"] == 1)["counts_as_a_validation_run"]


def test_a_receipt_in_the_artifact_of_the_cancelled_job_is_not_counted():
    """The cancelled job's artifact given a green receipt of the commit: listed, not
    counted, and the tier still has the one receipt of the job that succeeded."""
    obs = changed()
    bad = artifact_of(obs, not_green_job()["id"])
    good = next(x for x in obs["artifacts"] if x["name"] == bad["name"] and x["id"] != bad["id"])
    bad["receipt"] = {**good["receipt"], "stored_as": ra.logical(
        WAVE, f"{ra.RECEIPT_DIR}/{bad['id']}.json")}
    bad["members"] = good["members"]
    e = read(obs, {**RECEIPTS, bad["id"]: RECEIPTS[good["id"]]})
    row = next(x for x in e["artifacts"] if x["id"] == bad["id"])
    assert row["receipt"]["green_and_about_the_commit_contents"] and not row["counted"]
    assert "which concluded cancelled" in row["why_not_counted"]
    tier = next(t for t in e["tiers"] if bad["id"] in t["artifacts_of_the_tier"])
    assert tier["counted_artifact"] == good["id"] and e["problems"] == []


def test_the_only_receipt_of_a_tier_credited_to_the_cancelled_job_leaves_the_tier_unvalidated():
    """The good artifact dated inside the cancelled job's span, the cancelled job's own
    artifact gone: the receipt is then the cancelled job's, and a green run without a
    counted receipt for the tier is a problem, not a validation."""
    obs = changed()
    bad_job = not_green_job()
    bad = artifact_of(obs, bad_job["id"])
    good = next(x for x in obs["artifacts"] if x["name"] == bad["name"] and x["id"] != bad["id"])
    good["created_at"] = bad["created_at"]
    obs["artifacts"] = [x for x in obs["artifacts"] if x["id"] != bad["id"]]
    e = read(obs)
    row = next(x for x in e["artifacts"] if x["id"] == good["id"])
    assert row["uploaded_by"]["job_id"] == bad_job["id"] and not row["counted"]
    assert has(e["problems"], "has 0 counted receipt(s)")


def test_a_carried_job_passed_off_as_run_again_is_a_problem():
    """The carried job given times inside the last attempt: no artifact was made in that
    span, so the tier has no receipt from a job the last attempt ran."""
    obs = changed()
    last = len(obs["attempts"])
    name = RECORD["attempts"][-1]["jobs_carried_from_an_earlier_attempt"][0]
    ran = next(j for j in attempt(obs, last)["jobs"] if j["name"] != name)
    job(obs, last, name).update(started_at=ran["started_at"], completed_at=ran["completed_at"])
    e = read(obs)
    assert has(e["problems"], "has 0 counted receipt(s)")


def test_a_carried_job_without_an_origin_is_a_problem():
    obs = changed()
    last = len(obs["attempts"])
    name = RECORD["attempts"][-1]["jobs_carried_from_an_earlier_attempt"][0]
    job(obs, last, name)["runner_id"] = -1
    assert has(read(obs)["problems"], "one is needed to say where it ran")


def test_a_receipt_that_is_not_green_or_not_of_the_commit_is_not_counted():
    good = next(x for x in OBS["artifacts"] if x["receipt"])
    for edit in ({"commit": "0" * 40}, {"content_tree_sha256": "0" * 64},
                 {"failing_tests": ["tests/x.py::t"]}):
        data = (json.dumps({**json.loads(RECEIPTS[good["id"]]), **edit}) + "\n").encode()
        obs = changed()
        next(x for x in obs["artifacts"] if x["id"] == good["id"])["receipt"]["sha256"] = \
            ra.sha256(data)
        e = read(obs, {**RECEIPTS, good["id"]: data})
        row = next(x for x in e["artifacts"] if x["id"] == good["id"])
        assert not row["counted"] and has(e["problems"], "has 0 counted receipt(s)")


def test_a_stored_byte_moved_is_a_problem():
    good = next(x for x in OBS["artifacts"] if x["receipt"])
    e = read(OBS, {**RECEIPTS, good["id"]: RECEIPTS[good["id"]] + b" "})
    assert has(e["problems"], "is not the bytes the observation stored")
    assert has(read(OBS, {**RECEIPTS, good["id"]: None})["problems"], "is absent")
    obs = changed()
    next(x for x in obs["artifacts"] if x["id"] == good["id"])["zip_sha256"] = "0" * 64
    assert has(read(obs)["problems"], "were not the digest the API gives")


# ------------------------------------------------------------------ check on a copy


def _copy(tmp_path: Path) -> Path:
    shutil.copytree(CI / ra.STORE, tmp_path / ra.STORE)
    return tmp_path


def test_check_fails_on_a_rendering_that_drops_the_cancelled_attempt(tmp_path):
    d = _copy(tmp_path)
    assert ra.check([WAVE], d, out=lambda _: None, relation=False) == ra.OK
    note = d / ra.STORE / WAVE / ra.NOTE
    text = note.read_text()
    start, end = text.index("### Attempt 1"), text.index("### Attempt 2")
    note.write_text(text[:start] + text[end:])
    out = []
    assert ra.check([WAVE], d, out=out.append, relation=False) == 1
    assert any("STALE" in line and ra.NOTE in line for line in out)


def test_check_fails_on_a_record_edited_to_count_the_cancelled_attempt(tmp_path):
    d = _copy(tmp_path)
    f = d / ra.STORE / WAVE / ra.RECORD
    e = json.loads(f.read_text())
    e["attempts_counted_as_validation_runs"] = [1, 2]
    e["attempts_not_counted"] = []
    f.write_text(json.dumps(e, indent=1) + "\n")
    out = []
    assert ra.check([WAVE], d, out=out.append, relation=False) == 1
    assert any("STALE" in line and ra.RECORD in line for line in out)


def test_check_fails_on_an_observation_without_the_first_attempt_and_on_a_stray_receipt(tmp_path):
    d = _copy(tmp_path)
    f = d / ra.STORE / WAVE / ra.OBS
    obs = json.loads(f.read_text())
    obs["attempts"] = obs["attempts"][1:]
    f.write_text(json.dumps(obs, indent=1) + "\n")
    out = []
    assert ra.check([WAVE], d, out=out.append, relation=False) == 1
    assert any("every attempt from 1 to" in line for line in out)
    d2 = _copy(tmp_path / "second")
    (d2 / ra.STORE / WAVE / ra.RECEIPT_DIR / "1.json").write_text("{}\n")
    out = []
    assert ra.check([WAVE], d2, out=out.append, relation=False) == 1
    assert any("is in no entry of the observation" in line for line in out)


def test_a_wave_that_is_not_stored_fails(tmp_path):
    out = []
    assert ra.check([WAVE], tmp_path, out=out.append, relation=False) == 1
    assert any("the attempts were not stored" in line for line in out)


# ------------------------------------------------------------------ the replay of fetch


class Hosted:
    """What the REST API answered, rebuilt from the committed observation; a test edits
    `obs` before the replay. The zips are rebuilt, so their digests are the double's."""

    def __init__(self):
        self.obs = changed()
        self.calls: list[str] = []
        self.zips = {}
        for x in self.obs["artifacts"]:
            members = {m: "log\n" for m in x["members"]}
            if x["receipt"]:
                members[x["receipt"]["member"]] = RECEIPTS[x["id"]]
            self.zips[x["id"]] = fixed_zip(members)
            x["digest"] = "sha256:" + ra.sha256(self.zips[x["id"]])

    def api(self, path: str):
        self.calls.append(path)
        base = f"/repos/{ci.REPO}"
        if path.startswith(f"{base}/check-runs/"):
            jid = int(path.split("/check-runs/")[1].split("/")[0])
            return next(j["annotations"] for a in self.obs["attempts"] for j in a["jobs"]
                        if j["id"] == jid)
        tail = path.split(f"{base}/actions/runs/{RID}", 1)[1]
        if tail == "":
            return {**self.obs["run"], "actor": {"login": "someone"}}
        if tail.startswith("/artifacts"):
            return {"artifacts": [{k: x[k] for k in ra.ARTIFACT_KEYS}
                                  for x in reversed(self.obs["artifacts"])]}
        n = int(tail.split("/attempts/")[1].split("/")[0])
        a = attempt(self.obs, n)
        if tail.endswith("/jobs?per_page=100"):
            return {"jobs": [{**{k: v for k, v in j.items() if k != "annotations"},
                              "labels": [j["runner_os_label"]], "runner_name": "a runner"}
                             for j in a["jobs"]]}
        return {**{k: v for k, v in a.items() if k != "jobs"},
                "triggering_actor": {"login": "someone"}}

    def download(self, artifact_id: int) -> bytes:
        return self.zips[artifact_id]


def test_the_replay_of_fetch_stores_the_committed_observation(tmp_path):
    h = Hosted()
    out = []
    remote = OBS["remote_head_of_branch_at_observation"]
    assert ra.fetch(WAVE, h.api, h.download, remote, tmp_path, OBS["observed_at_utc"],
                    out.append) == ra.OK, out
    d = tmp_path / ra.STORE / WAVE
    got = json.loads((d / ra.OBS).read_text())
    for x, y in zip(got["artifacts"], OBS["artifacts"], strict=True):
        assert x["zip_sha256"] == x["digest"].split(":")[1]
        x.update(digest=y["digest"], zip_sha256=y["zip_sha256"])
    assert got == OBS
    assert {int(p.stem): p.read_bytes() for p in (d / ra.RECEIPT_DIR).iterdir()} == RECEIPTS
    assert [c for c in h.calls if "/attempts/1" in c], "every attempt is asked for, not the last"
    # an observation is made once
    assert ra.fetch(WAVE, h.api, h.download, remote, tmp_path, NOW, out.append) == ra.REFUSED
    assert json.loads((d / ra.OBS).read_text())["observed_at_utc"] == OBS["observed_at_utc"]


def test_fetch_refuses_and_writes_nothing(tmp_path):
    h = Hosted()
    attempt(h.obs, 1).update(status="in_progress", conclusion=None)
    out = []
    assert ra.fetch(WAVE, h.api, h.download, COMMIT, tmp_path, NOW, out.append) == ra.REFUSED
    assert not (tmp_path / ra.STORE).exists() and any("REFUSED" in line for line in out)
    h = Hosted()
    bad = artifact_of(h.obs, not_green_job()["id"])
    h.zips[bad["id"]] += b"\0"
    assert ra.fetch(WAVE, h.api, h.download, COMMIT, tmp_path, NOW, out.append) == ra.REFUSED
    assert not (tmp_path / ra.STORE).exists()


def test_the_dry_run_writes_nothing(tmp_path):
    h = Hosted()
    out = []
    assert ra.fetch(WAVE, h.api, h.download, COMMIT, tmp_path, NOW, out.append, dry=True) == ra.OK
    assert not (tmp_path / ra.STORE).exists() and "nothing was written" in out[-1]


# ------------------------------------------------------------------ beside D145 and D168


def _d145(digest_of: dict, attempt_number: int | None = None, run_id: int = RID) -> dict:
    """A D145 observation of the pinned run that stored, per tier, the artifact given."""
    by_id = {x["id"]: x for x in OBS["artifacts"]}
    receipts = []
    for tier, aid in digest_of.items():
        x = by_id[aid]
        name = Path(ci.ACTIONS_RECEIPTS[tier]).name
        receipts.append({"path": fh.logical(WAVE, name), "run_id": run_id, "artifact": x["name"],
                         "artifact_zip_digest": x["digest"],
                         "sha256": (x["receipt"] or {}).get("sha256")})
    n = OBS["run"]["run_attempt"] if attempt_number is None else attempt_number
    return {WAVE: [{"store": "final_head", "commit": COMMIT, "run_id": run_id,
                    "observation": {"runs": [{"id": run_id, "run_attempt": n}],
                                    "receipts": receipts}}]}


def _counted() -> dict:
    return {t["tier"]: t["counted_artifact"] for t in RECORD["tiers"]}


def test_a_d145_store_of_the_counted_artifacts_agrees():
    lines, problems = ra.relation_problems(None, stores=_d145(_counted()))
    assert problems == [] and any("stores the same run" in x for x in lines)


def test_a_d145_store_that_took_the_artifact_of_the_cancelled_job_is_a_problem():
    took = _counted()
    bad = next(x for x in RECORD["artifacts"] if not x["counted"])
    tier = next(t["tier"] for t in RECORD["tiers"] if bad["id"] in t["artifacts_of_the_tier"])
    took[tier] = bad["id"]
    _, problems = ra.relation_problems(None, stores=_d145(took))
    assert has(problems, "the store took another artifact of the run")


def test_a_d145_store_that_read_another_attempt_or_another_run_is_a_problem():
    _, problems = ra.relation_problems(None, stores=_d145(_counted(), attempt_number=1))
    assert has(problems, "read the run at attempt 1")
    _, problems = ra.relation_problems(None, stores=_d145(_counted(), run_id=RID + 1))
    assert has(problems, f"pins run {RID + 1}")


def test_a_stored_run_at_a_later_attempt_without_a_record_here_is_a_problem():
    stores = _d145(_counted())
    _, problems = ra.relation_problems(None, stores={"w99": stores[WAVE]}, records={})
    assert has(problems, "the earlier attempt(s) are in no file")
    first = _d145(_counted(), attempt_number=1)
    assert ra.relation_problems(None, stores={"w99": first[WAVE]}, records={})[1] == []


def test_the_stores_of_this_tree_hold_no_run_whose_attempts_are_in_no_file():
    _, problems = ra.relation_problems(None)
    assert problems == [], problems
    for wave, rows in ra.other_stores().items():
        for s in rows:
            if s["observation"] is None or wave in ra.PINNED:
                continue
            run = next(r for r in s["observation"]["runs"] if r["id"] == s["run_id"])
            assert run["run_attempt"] == 1


def test_a_d168_red_store_of_the_uncounted_failed_run_artifacts_agrees():
    """The wave-17 red store is failure evidence, not a counted validation receipt."""
    w = "w17"
    pin = ra.PINNED[w]
    obs = json.loads((CI / "final_head_tests" / w / fh.FINAL_OBS).read_text())
    stores = {w: [{"store": "final_head_tests", "commit": pin["commit"],
                   "run_id": pin["run_id"], "observation": obs}]}
    lines, problems = ra.relation_problems(w, stores=stores, records={w: ra.record(w)})
    assert problems == [] and any("final_head_tests stores the same run" in x for x in lines)


def test_a_d168_red_store_is_still_held_to_the_uncounted_artifact_bytes():
    w = "w17"
    pin = ra.PINNED[w]
    obs = json.loads((CI / "final_head_tests" / w / fh.FINAL_OBS).read_text())
    obs = copy.deepcopy(obs)
    obs["receipts"][0]["sha256"] = "0" * 64
    stores = {w: [{"store": "final_head_tests", "commit": pin["commit"],
                   "run_id": pin["run_id"], "observation": obs}]}
    _, problems = ra.relation_problems(w, stores=stores, records={w: ra.record(w)})
    assert has(problems, "red evidence of tier")
    stores[w][0]["store"] = "final_head"
    _, problems = ra.relation_problems(w, stores=stores, records={w: ra.record(w)})
    assert has(problems, "no artifact of")


def test_the_make_targets_run_this_script():
    make = (ROOT / "Makefile").read_text()
    phony = make.split(".PHONY:", 1)[1].split("\n\n", 1)[0].split()
    for target, needle in (("run-attempts-check", "run_attempts.py check"),
                           ("run-attempts", "run_attempts.py fetch --wave"),
                           ("run-attempts-dry-run", "--dry-run")):
        block = make.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]
        assert needle in block and target in phony


def test_the_wave18_red_attempt_is_stored_and_counts_as_no_validation_run():
    w = "w18"
    pin = ra.PINNED[w]
    assert pin["commit"] == "911a404e1a251889a5eb555436d31235933eef99"
    assert pin["run_id"] == 47623270817
    rec = ra.record(w)
    assert rec["verdict"] == "not_success"
    assert rec["attempts_counted_as_validation_runs"] == []
    assert rec["attempts_not_counted"] == [{"attempt": 1, "conclusion": "failure"}]
    assert rec["last_attempt_ran_every_job"] is True
    assert all(not x["counted"] for x in rec["artifacts"])
    assert all(t["counted_artifact"] is None for t in rec["tiers"])
