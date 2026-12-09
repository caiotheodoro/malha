"""Lane `workerbranch-redcancelled-evidence-cascade` controls.

The tests pin the harvested wave-28 worker-branch `repro` rows (nine red tips,
eight cancelled runs, none green), the worker-head versus integrated-head
boundary, the stored receipt bytes, the successor-document lint and the
byte-exact generated outputs. They run no episode, world, model, provider,
network or validation tier.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("w28_worker_redcancelled_evidence")


@pytest.fixture(scope="module")
def ledger() -> dict:
    return json.loads(M.LEDGER.read_text())


@pytest.fixture(scope="module")
def observation() -> dict:
    return json.loads(M.OBSERVATION.read_text())


def _runs(ledger: dict) -> list[dict]:
    return [r for b in ledger["branches"] for r in b["repro_runs"]]


def test_committed_outputs_are_what_the_program_writes_now():
    assert M.check_problems() == []


def test_split_is_nine_red_tips_eight_cancelled_and_no_green(ledger):
    s = ledger["summary"]
    assert s["worker_branch_count"] == 10
    assert s["worker_repro_run_count"] == 17
    assert s["completed_red_count"] == 9
    assert s["cancelled_incomplete_count"] == 8
    assert s["completed_green_count"] == 0
    assert s["unclassified_count"] == 0
    assert s["worker_tips_with_completed_red_repro"] == 9
    assert s["worker_tips_without_any_repro_run"] == 1
    assert s["worker_heads_validated"] == 0
    assert all(b["worker_head_validated"] is False for b in ledger["branches"])


def test_every_red_run_is_at_its_branch_tip_with_receipts_of_that_commit(ledger):
    red = [r for r in _runs(ledger) if r["classification"] == M.RED]
    assert sorted(r["id"] for r in red) == sorted(M.EXPECTED_TIP_FAILURE_RUN_IDS.values())
    for run in red:
        assert run["conclusion"] == "failure" and run["head_is_observed_branch_tip"]
        assert run["receipt_count"] == 2
        assert {x["tier"] for x in run["receipts"]} == {"extended", "full"}
        assert all(x["receipt_commit_equals_run_head"] for x in run["receipts"])
        assert all(x["artifact_digest_matches_zip_bytes"] for x in run["receipts"])
        assert run["failed_test_union"] or run["error_test_union"]


def test_cancelled_runs_are_incomplete_never_red_or_green(ledger):
    cancelled = [r for r in _runs(ledger) if r["conclusion"] == "cancelled"]
    want = sorted(i for ids in M.EXPECTED_CANCELLED_RUN_IDS.values() for i in ids)
    assert sorted(r["id"] for r in cancelled) == want
    for run in cancelled:
        assert run["classification"] == M.INCOMPLETE
        assert run["head_is_observed_branch_tip"] is False
        assert run["receipt_count"] == 0
        assert run["validation_step_reached_in_any_job"] is False
        assert all(j["conclusion"] == "cancelled" for j in run["jobs"])


def test_container_tip_has_no_repro_run_and_its_other_workflow_is_not_hidden(ledger):
    row = next(b for b in ledger["branches"] if b["branch"] == M.CONTAINER_BRANCH)
    assert row["tip_commit_skip_ci_marker"] is True
    assert row["tip_repro_state"] == "no_repro_run_at_tip"
    assert [r["id"] for r in row["repro_runs"]] == [48219549231]
    assert row["repro_runs"][0]["later_repro_run_ids_on_same_branch"] == []
    others = row["other_workflow_runs_listed_not_classified_here"]
    assert [o["id"] for o in others] == [48219549373]
    assert others[0]["is_repro_validation_of_a_worker_head"] is False


def test_receipt_of_a_cancelled_job_is_marked_incomplete(ledger):
    marked = [(r["id"], x["tier"]) for r in _runs(ledger) for x in r["receipts"]
              if x["receipt_of_a_cancelled_job_is_incomplete"]]
    assert marked == [(48224441044, "extended")]
    assert ledger["summary"]["red_runs_with_a_cancelled_sibling_job"] == 1


def test_worker_rows_are_kept_apart_from_integrated_head_rows(ledger):
    b = ledger["integrated_head_boundary"]
    assert b["wave28_integrated_head"] == M.INTEGRATED_HEAD
    assert b["worker_run_heads_disjoint_from_integrated_branch_run_heads"] is True
    assert b["no_worker_run_head_is_the_integrated_head"] is True
    assert b["integrated_branch_rows_are_not_harvested_or_ledgered_by_this_lane"] is True
    integrated_ids = {r["id"] for r in b["integrated_branch_run_rows_listed_only"]}
    assert integrated_ids.isdisjoint(r["id"] for r in _runs(ledger))
    counts = ledger["counts_as"]
    assert counts["red_or_incomplete_worker_branch_hosted_evidence"] is True
    assert not any(v for k, v in counts.items() if k != "red_or_incomplete_worker_branch_hosted_evidence")


def test_observation_holds_no_email_or_home_path():
    text = M.OBSERVATION.read_text()
    assert not M.EMAIL_RE.search(text)
    assert not M.W27.HOME_PATH_RE.search(text)
    assert M.receipt_file_problems(json.loads(text)) == []


def test_reclassifying_a_cancelled_run_is_caught(observation):
    obs = copy.deepcopy(observation)
    for row in obs["branches"]:
        for run in row["runs"]:
            if run["id"] == 48222730395:
                run["conclusion"] = "failure"
    assert any("run ids differ" in p or "not at the observed tip" in p for p in M.semantic_problems(obs))
    obs = copy.deepcopy(observation)
    for row in obs["branches"]:
        for run in row["runs"]:
            if run["id"] == 48223507399:
                run["conclusion"] = "success"
    assert M.semantic_problems(obs)


def test_successor_lint_accepts_the_generated_document_and_refuses_overclaims():
    doc = M.DOC.read_text()
    assert M.validate_successor_document(doc) == {"holds": True, "problems": []}
    controls = M.negative_controls(doc)
    assert controls["holds"] is True and len(controls["refused"]) == 6
    assert M.main(["validate-doc", "--document", str(M.DOC)]) == 0


def test_collect_refuses_to_refresh_the_observation_in_place():
    with pytest.raises(RuntimeError, match="not refreshed in place"):
        M.collect_observation()
