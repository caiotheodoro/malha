"""The missing-cells ledger and its budget guard (docs/DECISIONS.md D066).

No test makes a model call. `run` is exercised against a stub launcher that
appends rows the way the real runner does, in a temporary tree."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


M = _load("v22_missing_cells")
SUBTLE = next(c for c in M.CELLS if c["id"].endswith("v22_subtle/noisy_scan/agent_v2_fixed+glm-flash"))
FRONTIER = next(c for c in M.CELLS if c["id"].endswith("agent_v2_ledger+deepseek"))


def test_committed_plan_is_current():
    plan = M.build_plan()
    assert json.loads((REPO / M.PLAN).read_text()) == json.loads(json.dumps(plan))
    assert (REPO / M.DOC).read_text() == M.render_doc(plan)


def test_shard_partition_and_arguments_match_the_runner():
    runner = _load("run_v2_ablation")
    seeds = list(range(601, 661))
    for n in (1, 2, 3, 4):
        for i in range(n):
            assert M.shard_seeds(seeds, i, n) == runner.shard_seeds(seeds, (i, n))
    assert (M.EXIT_QUOTA, M.EXIT_LOCKED, M.EXIT_ERRORS) == (
        runner.EXIT_QUOTA, runner.EXIT_LANE_LOCKED, runner.EXIT_ERRORS_REMAIN)
    # the runner accepts the argv and resolves the same lane, without running it
    a = runner._parser().parse_args(M.runner_argv(SUBTLE, 0, 2)[1:])
    cfg = runner.config_from_args(a)
    assert cfg.lane_seeds() == M.shard_seeds(list(range(701, 731)), 0, 2)
    assert a.quota_breaker == 2 and a.family == "glm-flash" and a.episodes == 1
    # same output layout as the committed launchers
    assert str(M.shard_file(SUBTLE, 0, 2)) == (
        "results/v22/glm_agent_shards/v22_subtle/noisy_scan/agent_v2_fixed+glm-flash/"
        "shard-00-of-02.jsonl")
    assert (REPO / M.shard_file(FRONTIER, 0, 2)).exists()


def test_vlm_counts_agree_with_the_integration_rule():
    integ = _load("integrate_v22")
    prices = M.token_prices()
    for cell in (c for c in M.CELLS if c["kind"] == "vlm"):
        mine = M.vlm_cell(cell, prices)
        ref = integ.vlm_cache_cell(REPO / M.vlm_cache_dir(cell), cell["pool"], cell["noise"])
        assert (mine["planned"], mine["ok"]) == (ref["n_scans"], ref["n_transcripts_ok"])
        assert mine["complete"] == ref["complete"]
        assert sum(mine["worlds_with_missing_scans"].values()) == mine["missing"]


def test_frontier_cell_matches_committed_rows():
    c = M.agent_cell(FRONTIER)
    rows = M.read_rows(REPO / M.shard_file(FRONTIER, 0, 2))
    ok = {r["seed"] for r in rows if not M.is_error(r)}
    assert c["ok"] == len(ok) and c["missing"] == 30 - len(ok)
    st = c["shards"][0]
    assert len(st["pending_after_provider_error"]) + st["never_started"] == c["missing"]
    assert c["estimate"]["list_price_usd_mean"] is None  # unpriced family: no invented cost
    assert c["estimate"]["unpriced_reason"]


def test_estimates_come_from_reference_rows():
    c = M.agent_cell(SUBTLE)
    ref = c["reference"]
    rows = [r for f in sorted((REPO / ref["source"]).glob("shard-*.jsonl"))
            if not f.name.endswith(".runs.jsonl") for r in M.read_rows(f) if not M.is_error(r)]
    assert len(rows) == ref["n_ok_rows"] == 60
    mean = sum(r["cost_usd"] for r in rows) / len(rows)
    assert c["estimate"]["list_price_usd_mean"] == round(c["missing"] * round(mean, 6), 4)
    assert c["estimate"]["list_price_usd_worst"] >= c["estimate"]["list_price_usd_mean"]


# ----------------------------------------------------------------- temp tree
@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPO", tmp_path)
    ref = tmp_path / M.REFERENCE_SHARDS[SUBTLE["reference"]]
    ref.mkdir(parents=True)
    (ref / "shard-00-of-01.jsonl").write_text("".join(
        json.dumps({"seed": 601 + i, "episode": 0, "prompt_tokens": 900, "completion_tokens": 100,
                    "cost_usd": 0.10, "model": "m", "api_base_url": "http://x"}) + "\n"
        for i in range(3)))
    (tmp_path / "results/v22/pool/subtle/noisy_scan/seed701").mkdir(parents=True)
    return tmp_path


def _args(**kw):
    base = {"cells": SUBTLE["id"], "max_usd": None, "max_tokens": None, "batch": 4, "workers": 1,
            "dry_run": False, "no_probe": True, "retry_nonprovider": False}
    return argparse.Namespace(**{**base, **kw})


def _stub(rows_for, rc_for=lambda n: 0):
    """A launcher that behaves like the runner: appends one row per pending job
    of the batch to --out, in seed order, skipping successful cells."""
    calls = []

    def launch(argv):
        out = M.REPO / argv[argv.index("--out") + 1]
        i, n = (int(x) for x in argv[argv.index("--shard") + 1].split("/"))
        batch = int(argv[argv.index("--max-jobs") + 1])
        done = {r["seed"] for r in M.read_rows(out) if not M.is_error(r)}
        todo = [s for s in M.shard_seeds(list(range(701, 731)), i, n) if s not in done][:batch]
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a") as f:
            for s in todo:
                f.write(json.dumps({"seed": s, "episode": 0, **rows_for(s, len(calls))}) + "\n")
        calls.append(argv)
        return rc_for(len(calls))
    return launch, calls


OK = {"prompt_tokens": 900, "completion_tokens": 100, "cost_usd": 0.10, "family": "glm-flash"}


def test_error_rows_and_torn_lines_are_not_done(tree):
    p = tree / M.shard_file(SUBTLE, 0, 2)
    p.parent.mkdir(parents=True)
    p.write_text(
        json.dumps({"seed": 701, "episode": 0, "error": "429", "error_kind": "quota"}) + "\n"
        + json.dumps({"seed": 701, "episode": 0, **OK}) + "\n"
        + json.dumps({"seed": 703, "episode": 0, "error": "x", "error_kind": "quota"}) + "\n"
        + json.dumps({"seed": 705, "episode": 0, "error": "boom", "error_kind": "fatal"}) + "\n"
        + '{"seed": 707, "episode": 0, "prompt_tok')  # torn final line
    st = M.shard_status(SUBTLE, 0, 2)
    assert st["ok"] == 1 and len(st["pending"]) == 14
    assert st["ok_after_error"] == [[701, 0]]
    assert st["pending_after_provider_error"] == [[703, 0]]
    assert st["pending_after_non_provider_error"] == [[705, 0]]
    assert st["never_started"] == 12
    assert st["error_rows_by_kind"] == {"fatal": 1, "quota": 2}


def test_run_refuses_without_budget_credential_or_pool(tree, monkeypatch):
    launch, calls = _stub(lambda s, k: OK)
    monkeypatch.delenv(M.KEY_ENV, raising=False)
    assert M.cmd_run(_args(), launch) == M.EXIT_USAGE            # no budget
    assert M.cmd_run(_args(max_usd=5), launch) == M.EXIT_USAGE   # no credential
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    (tree / "results/v22/pool/subtle/noisy_scan/seed701").rmdir()
    assert M.cmd_run(_args(max_usd=5), launch) == M.EXIT_USAGE   # no pool
    assert not calls and not (tree / M.JOURNAL).exists()
    assert not (tree / M.shard_file(SUBTLE, 0, 2)).exists()


def test_budget_stops_before_the_cap_and_resume_skips_done(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, calls = _stub(lambda s, k: OK)
    # worst case 0.10/episode, batches of 4 = 0.40: two batches fit under 1.0, a third does not
    assert M.cmd_run(_args(max_usd=1.0), launch) == M.EXIT_BUDGET
    assert len(calls) == 2
    st = M.shard_status(SUBTLE, 0, 2)
    assert st["ok"] == 8
    jr = M.read_rows(tree / M.JOURNAL)
    assert jr[-1]["spent_usd"] == pytest.approx(0.8) and jr[-1]["spent_usd"] <= 1.0
    # a rerun with a larger budget finishes both shards and repeats no world
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    for i in (0, 1):
        rows = M.read_rows(tree / M.shard_file(SUBTLE, i, 2))
        assert sorted(r["seed"] for r in rows) == M.shard_seeds(list(range(701, 731)), i, 2)
    assert M.agent_cell(SUBTLE)["complete"]


def test_token_cap_applies_too(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, calls = _stub(lambda s, k: OK)
    assert M.cmd_run(_args(max_tokens=4500), launch) == M.EXIT_BUDGET
    assert len(calls) == 1  # 4 x 1000 fits, the next 4000 would pass 4500


def test_quota_exit_stops_everything_without_retry(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    q = {"error": "429 usage limit", "error_kind": "quota"}
    launch, calls = _stub(lambda s, k: q, rc_for=lambda n: M.EXIT_QUOTA)
    assert M.cmd_run(_args(max_usd=10), launch) == M.EXIT_QUOTA
    assert len(calls) == 1
    st = M.shard_status(SUBTLE, 0, 2)
    assert st["ok"] == 0 and len(st["pending"]) == 15  # error rows are never done
    # a failed probe stops before any launch
    assert M.cmd_run(_args(max_usd=10, no_probe=False), launch, lambda m, u: 429) == M.EXIT_QUOTA
    assert len(calls) == 1


def test_non_provider_error_is_not_retried_silently(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    bad = {"error": "ValidationError", "error_kind": "fatal"}
    launch, _ = _stub(lambda s, k: bad if s == 701 and k == 0 else OK,
                          rc_for=lambda n: M.EXIT_ERRORS if n == 1 else 0)
    assert M.cmd_run(_args(max_usd=10), launch) == M.EXIT_ERRORS
    rows0 = M.read_rows(tree / M.shard_file(SUBTLE, 0, 2))
    assert sum(1 for r in rows0 if r["seed"] == 701) == 1  # shard 0 stopped, 701 not redrawn
    assert M.agent_cell(SUBTLE)["shards"][1]["pending"] == []  # the other shard still ran
    # the disclosed retry completes the cell and stays visible in the history
    assert M.cmd_run(_args(max_usd=10, retry_nonprovider=True), launch) == M.EXIT_OK
    st = M.shard_status(SUBTLE, 0, 2)
    assert st["pending"] == [] and st["ok_after_error"] == [[701, 0]]
    assert any(j.get("retry_nonprovider") for j in M.read_rows(tree / M.JOURNAL))


def test_dry_run_writes_nothing(tree, monkeypatch, capsys):
    monkeypatch.delenv(M.KEY_ENV, raising=False)
    launch, calls = _stub(lambda s, k: OK)
    assert M.cmd_run(_args(max_usd=1, dry_run=True), launch) == M.EXIT_OK
    assert "DRY-RUN" in capsys.readouterr().out
    assert not calls and not (tree / M.JOURNAL).exists()


def test_dry_run_reports_what_the_caps_admit_and_spends_nothing(tree, monkeypatch, capsys):
    monkeypatch.delenv(M.KEY_ENV, raising=False)
    launch, calls = _stub(lambda s, k: OK)
    # reference max is 0.10 USD and 1000 tokens per episode; 2 shards of 15
    assert M.cmd_run(_args(max_usd=1, dry_run=True), launch) == M.EXIT_OK
    out = capsys.readouterr().out
    assert "admit 8 of 15 episodes in 2 launches" in out   # 0.8 spent, a third batch would be 1.2
    assert "admit 0 of 15 episodes in 0 launches" in out   # the cap is shared across shards
    assert "dry_run:cap_admits_8_of_15" in out and "dry_run_charged_at_reference_max" in out
    assert M.cmd_run(_args(max_usd=100, max_tokens=30_000, dry_run=True), launch) == M.EXIT_OK
    out = capsys.readouterr().out
    assert out.count("admit 15 of 15 episodes in 4 launches") == 2
    assert M.cmd_run(_args(max_tokens=5_000, dry_run=True), launch) == M.EXIT_OK
    assert "admit 4 of 15 episodes in 1 launches" in capsys.readouterr().out
    assert not calls and not (tree / M.JOURNAL).exists()
    assert not list(tree.glob("results/v22/glm_agent_shards/v22_subtle/**/*.jsonl"))
