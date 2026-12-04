"""D210 (post hoc): the audit of the wave-13 integrated head. No network, no pool."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


au = _load("scripts/w13_adversarial_audit.py", "_test_w13_adversarial_audit")
pytestmark = pytest.mark.skipif(au.blob(au.AUDITED_HEAD, au.README) is None,
                                reason="the audited head is not in this clone")
OBS = json.loads((ROOT / au.obs_path(au.AUDITED_HEAD)).read_text())
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_the_observation_holds_every_attempt_and_the_record_reads_them():
    assert OBS["commit"] == au.AUDITED_HEAD and OBS["run_id"] == au.RUN_ID
    assert [a["run_attempt"] for a in OBS["attempts"]] == list(range(1, OBS["run"]["run_attempt"] + 1))
    h = au.hosted_section(OBS)
    # the list of runs calls the run a success; an attempt before the last was not one
    assert h["run_as_listed"]["conclusion"] == "success"
    assert h["earlier_attempts_that_are_not_a_success"] == [
        a["run_attempt"] for a in OBS["attempts"][:-1] if a["conclusion"] != "success"] != []
    # a job re-used by the re-run started before the attempt it is listed under
    o = copy.deepcopy(OBS)
    for j in o["attempts"][-1]["jobs"]:
        j["started_at"] = o["attempts"][-1]["run_started_at"]
    assert au.hosted_section(o)["jobs_of_the_last_attempt_that_did_not_start_in_it"] == []
    assert h["jobs_of_the_last_attempt_that_did_not_start_in_it"] != []
    # one name, two artifacts, and the one of the attempt that was not a success holds no receipt
    for name in h["names_held_by_more_than_one_artifact"]:
        arts = h["artifacts_by_name"][name]
        assert len(arts) > 1 and sum(a["holds_a_receipt"] for a in arts) == 1
    assert all(a["digest_is_the_zip_downloaded"] for v in h["artifacts_by_name"].values() for a in v)


def test_a_stored_final_head_run_that_was_rerun_needs_its_attempts(tmp_path):
    assert au.attempts_problems() == []

    def tree(attempt: int, sha: str, held: dict | None) -> Path:
        root = tmp_path / f"t{len(list(tmp_path.iterdir()))}"
        d = root / au.LAYER / "final_head" / "wX"
        d.mkdir(parents=True)
        (d / "final_push_observation.json").write_text(json.dumps(
            {"runs": [{"id": 7, "head_sha": sha, "run_attempt": attempt, "conclusion": "success"}]}))
        if held is not None:
            (root / au.HOSTED_DIR).mkdir(parents=True)
            (root / au.obs_path(sha)).write_text(json.dumps(held))
        au.subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        au.subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        return root
    sha = "a" * 40
    assert au.attempts_problems(tree(1, sha, None)) == []
    assert len(au.attempts_problems(tree(2, sha, None))) == 1
    assert len(au.attempts_problems(tree(2, sha, {"run_id": 7, "attempts": [{}]}))) == 1
    assert len(au.attempts_problems(tree(2, sha, {"run_id": 8, "attempts": [{}, {}]}))) == 1
    assert au.attempts_problems(tree(2, sha, {"run_id": 7, "attempts": [{}, {}]})) == []


def test_the_census_does_not_read_the_layer_the_closing_order_writes():
    c = au.closure_section()
    assert c["the_census_reads_the_layer_now"] is False
    # the census of the merged tree is D205's: the layer is a prefix that is read and not counted
    # (D211); `not_read` is as it was at the audited head
    assert c["not_counted_prefix_now"] == au.LAYER + "/" and c["not_counted_prefix_at_the_audited_head"] is None
    assert au.LAYER + "/" not in c["not_read_at_the_audited_head"]
    # what the verifier found, from git: the order added prose under the layer after the record was built
    assert c["prose_files_added_under_the_layer_after_it"]
    assert all(f.startswith(au.LAYER + "/") for f in c["prose_files_added_under_the_layer_after_it"])


def test_the_tracked_receipts_are_of_a_commit_whose_programs_are_the_closed_heads():
    """Receipt ordering: the order commits a receipt after the run it reports, so the receipt
    names an earlier commit. It reports the closed head only if no program moved between."""
    rows = au.receipt_order_section()["receipts"]
    assert [r["receipt"] for r in rows] == list(au.RECEIPTS)
    for r in rows:
        assert not r["is_the_audited_head"] and r["in_the_history_of_the_audited_head"]
        assert r["paths_changed_up_to_the_audited_head"]
        assert r["outside_the_layer"] == [] and r["programs_among_them"] == []


def test_the_readme_says_the_field_of_the_slice_without_the_date_class():
    r = au.h5_section()
    assert r["at_the_audited_head"] and not r["in_the_readme_now"] and r["held_sentence_in_the_readme_now"]
    assert r["fields"]["contrasts.without_surface_form_class.decision"] == "not_resolved"
    assert "not resolved" in r["sentence_held"] and "is not cheaper" not in r["sentence_held"]


def test_the_aggregate_names_every_target_and_only_targets():
    mk = (ROOT / "Makefile").read_text()
    assert au.aggregate_problems(mk) == []
    assert au.aggregate_problems(mk.replace(f"\n{au.AGGREGATE}:", "\nother:")) == [
        f"Makefile: no target `{au.AGGREGATE}`"]
    t = au.UNAGGREGATED[0]
    line = next(ln for ln in mk.splitlines() if ln.startswith(au.AGGREGATE + ":"))
    assert any(t in b for b in au.aggregate_problems(mk.replace(line, line.replace(f" {t} ", " ", 1))))
    assert any("is not a target" in b
               for b in au.aggregate_problems(mk.replace(line, line.replace(f" {t} ", f" {t} no-such-target ", 1))))


def test_probes_a_refused_forgery_may_not_become_accepted_and_a_closed_one_is_a_note():
    now = au.probes()
    by = {p["id"]: p for p in now}
    assert by["export_one_case_failed"]["outcome"] == "refused"
    # wave 14: the tracked pool receipt must name a commit of this history
    assert by["pool_receipt_typed_no_commit"]["outcome"] == "refused"
    assert au.probe_problems(REC["probes"], now)[0] == []
    rec = copy.deepcopy(now)
    flipped = copy.deepcopy(now)
    next(p for p in flipped if p["id"] == "pool_receipt_typed_no_commit")["outcome"] = "accepted"
    bad, _ = au.probe_problems(rec, flipped)
    assert len(bad) == 1 and "accepted now" in bad[0]
    closed = copy.deepcopy(now)
    for p in closed:
        if p["kind"] == "forgery":
            p["outcome"] = "refused"
    bad, notes = au.probe_problems(rec, closed)
    assert bad == [] and len(notes) == sum(p["kind"] == "forgery" and p["outcome"] == "accepted" for p in now)
    control = copy.deepcopy(now)
    next(p for p in control if p["kind"] == "control")["outcome"] = "accepted"
    assert any("control" in b for b in au.probe_problems(rec, control)[0])
    assert any("not run now" in b for b in au.probe_problems(rec, now[1:])[0])


def test_the_tracked_pool_receipt_names_a_commit_of_this_history():
    E = au.load_script("scripts/repro_pool_env.py")
    r = json.loads((ROOT / "results/repro/pool_env/local_receipt.json").read_text())
    assert E.commit_problems(r, "local") == []
    assert E.commit_problems({**r, "git_commit": "0" * 40}, "local") != []
    assert E.commit_problems({**r, "git_commit": "0" * 40}, None) == []       # another file: not the slot
    assert E.commit_problems(r, "local", in_history=lambda c: False) != []
    forged = au.forged_pool_receipt(r, au.AUDITED_HEAD, E)
    # a statement stays a statement: every field of a typed reproduction fits, and the doc says so
    assert E.receipt_problems(forged, slot="local") == [] and forged["outcome"] == "reproduced_full"


def test_collect_reads_every_attempt_and_refuses_another_commit():
    calls = []

    def api(path):
        calls.append(path)
        if path.endswith(f"/runs/{au.RUN_ID}"):
            return {"id": au.RUN_ID, "head_sha": au.AUDITED_HEAD, "run_attempt": 3}
        return {"jobs": [], "artifacts": [], "run_attempt": int(path.rsplit("/", 1)[-1])
                if "/attempts/" in path and not path.endswith("per_page=100") else None}
    obs = au.collect(api, lambda i: b"", "T")
    assert [a["run_attempt"] for a in obs["attempts"]] == [1, 2, 3]
    assert sum("/attempts/" in c and c.endswith("jobs?per_page=100") for c in calls) == 3
    with pytest.raises(ValueError):
        au.collect(lambda p: {"head_sha": "b" * 40}, lambda i: b"", "T")
