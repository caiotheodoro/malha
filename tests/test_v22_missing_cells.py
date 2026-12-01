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
    assert str(M.lane_file(SUBTLE, 0, 2)) == (
        "results/v22/glm_agent_shards/v22_subtle/noisy_scan/agent_v2_fixed+glm-flash/"
        "shard-00-of-02.jsonl")
    assert (REPO / M.lane_file(FRONTIER, 0, 2)).exists()
    # D081: the resume writes under the post hoc root, never into the lane directories
    assert str(M.shard_file(SUBTLE, 0, 2)) == (
        "results/v22/missing_cells/measured/glm_agent_shards/v22_subtle/noisy_scan/"
        "agent_v2_fixed+glm-flash/shard-00-of-02.jsonl")
    assert "missing_cells/measured" in " ".join(M.runner_argv(FRONTIER, 0, 2))


def test_vlm_counts_agree_with_the_integration_rule():
    integ = _load("integrate_v22")
    prices = M.token_prices()
    for cell in (c for c in M.CELLS if c["kind"] == "vlm"):
        mine = M.vlm_cell(cell, prices, measured=False)   # the lane cache alone
        ref = integ.vlm_cache_cell(REPO / M.vlm_cache_dir(cell), cell["pool"], cell["noise"])
        assert (mine["planned"], mine["ok"]) == (ref["n_scans"], ref["n_transcripts_ok"])
        assert mine["complete"] == ref["complete"]
        assert sum(mine["worlds_with_missing_scans"].values()) == mine["missing"]


def test_frontier_cell_matches_committed_rows():
    c = M.agent_cell(FRONTIER)
    # lane rows and post hoc rows (D081, D091) are counted together, each world once
    rows = (M.read_rows(REPO / M.lane_file(FRONTIER, 0, 2))
            + M.read_rows(REPO / M.shard_file(FRONTIER, 0, 2)))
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
    assert not list(tree.glob("results/v22/**/v22_subtle/**/*.jsonl"))


# ------------------------------------------------- D081: overshoot, journal, prepare
def test_guard_charge_follows_the_largest_unit_seen_in_this_run(tree, monkeypatch):
    """Reference maximum is 0.10 USD / 1000 tokens. The first batch costs three
    times that per episode. Charged at the reference alone, a cap of 2.0 would
    admit a second batch (1.2 + 0.4) and end at 2.4; charged at the largest
    unit seen (1.2 + 1.2) the run stops at 1.2."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    big = {"prompt_tokens": 2700, "completion_tokens": 300, "cost_usd": 0.30, "family": "glm-flash"}
    launch, calls = _stub(lambda s, k: big)
    assert M.cmd_run(_args(max_usd=2.0), launch) == M.EXIT_BUDGET
    assert len(calls) == 1
    jr = M.read_rows(tree / M.JOURNAL)
    batch = next(j for j in jr if j.get("batch"))
    assert batch["charged_usd"] == pytest.approx(0.4) and batch["batch_usd"] == pytest.approx(1.2)
    assert jr[-1]["spent_usd"] == pytest.approx(1.2) and jr[-1]["spent_usd"] <= 2.0
    # the same holds for a token cap
    for f in tree.glob("results/v22/missing_cells/measured/**/*.jsonl"):
        f.unlink()
    assert M.cmd_run(_args(max_tokens=20_000), launch) == M.EXIT_BUDGET
    assert len(calls) == 2  # 12000 measured; 12000 more would pass 20000


def test_headroom_scales_the_charge_and_is_never_below_one(tree, monkeypatch, capsys):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, calls = _stub(lambda s, k: OK)
    assert M.cmd_run(_args(max_usd=1.0, headroom=0.5), launch) == M.EXIT_USAGE
    assert not calls and not (tree / M.JOURNAL).exists()
    # 4 x 0.10 x 2.0 = 0.8 per batch: one batch fits under 1.0 (0.4 measured), a second does not
    assert M.cmd_run(_args(max_usd=1.0, headroom=2.0), launch) == M.EXIT_BUDGET
    assert len(calls) == 1
    capsys.readouterr()
    assert M.cmd_run(_args(max_usd=1.0, headroom=2.0, dry_run=True), launch) == M.EXIT_OK
    assert "admit 4 of 11 episodes in 1 launches" in capsys.readouterr().out


def test_journal_brackets_a_run_and_is_enough_to_resume(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, _ = _stub(lambda s, k: OK)
    assert M.cmd_run(_args(max_usd=1.0), launch) == M.EXIT_BUDGET
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    jr = M.read_rows(tree / M.JOURNAL)
    runs = sorted({j["run_id"] for j in jr}, key=[j["run_id"] for j in jr].index)
    assert all("run_id" in j and "ts_utc" in j for j in jr)
    first = [j for j in jr if j["run_id"] == runs[0]]
    assert first[0]["event"] == "start" and first[-1]["event"] == "end"
    assert first[0]["max_usd"] == 1.0 and first[0]["open_before"] == {SUBTLE["id"]: 30}
    assert first[-1]["exit"] == M.EXIT_BUDGET and first[-1]["open_after"] == {SUBTLE["id"]: 22}
    assert first[-1]["outcomes"] == {SUBTLE["id"]: "budget"}
    last = [j for j in jr if j["run_id"] != runs[0]]
    assert last[0]["open_before"] == {SUBTLE["id"]: 22}  # the second run starts where the first ended
    assert last[-1]["open_after"] == {SUBTLE["id"]: 0} and last[-1]["exit"] == M.EXIT_OK
    # per batch: what was charged before the launch and what it measured after
    for j in jr:
        if j.get("batch"):
            assert j["charged_usd"] >= j["batch_usd"] and "pending_after" in j
    # no journal line carries a credential-shaped field
    assert "test-not-a-key" not in (tree / M.JOURNAL).read_text()


def test_a_run_killed_mid_batch_resumes_without_repeating_a_world(tree, monkeypatch):
    """The runner is killed after writing two rows of a batch and half of a
    third line. The next invocation counts the two, ignores the torn line and
    draws every remaining world exactly once."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, _calls = _stub(lambda s, k: OK)

    def killed(argv):
        out = M.REPO / argv[argv.index("--out") + 1]
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a") as f:
            for s in (701, 703):
                f.write(json.dumps({"seed": s, "episode": 0, **OK}) + "\n")
            f.write('{"seed": 705, "episode": 0, "prompt_to')
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        M.cmd_run(_args(max_usd=10.0), killed)
    jr = M.read_rows(tree / M.JOURNAL)
    assert jr[-1]["event"] == "start"  # no end row: the journal shows the run did not finish
    assert M.shard_status(SUBTLE, 0, 2)["ok"] == 2
    # the stub, like the runner, starts its append on a fresh line after a torn one
    p = tree / M.shard_file(SUBTLE, 0, 2)
    p.write_text(p.read_text() + "\n")
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    for i in (0, 1):
        ok = [r["seed"] for r in M.read_rows(tree / M.shard_file(SUBTLE, i, 2))]
        assert sorted(ok) == M.shard_seeds(list(range(701, 731)), i, 2)
    assert M.read_rows(tree / M.JOURNAL)[-1]["open_after"] == {SUBTLE["id"]: 0}


def test_prepare_links_only_a_pool_that_matched_the_committed_hashes(tree, capsys):
    pool = tree / "results/v22/pool/subtle/noisy_scan"
    (pool / "seed701").rmdir()
    pool.rmdir()
    seen = []

    def verify(rc):
        def f(slice_name, noise, scratch, workers):
            seen.append((slice_name, noise))
            (scratch / slice_name / noise / "seed701").mkdir(parents=True, exist_ok=True)
            return rc
        return f

    a = argparse.Namespace(cells=SUBTLE["id"], workers=1)
    assert M.cmd_prepare(a, verify(1)) == M.EXIT_ERRORS  # a mismatch links nothing
    assert not pool.exists() and seen == [("subtle", "noisy_scan")]
    assert M.cmd_prepare(a, verify(0)) == M.EXIT_OK
    assert pool.is_symlink() and (pool / "seed701").is_dir()
    assert M.SCRATCH_POOL.as_posix() in str(pool.resolve().as_posix())
    assert M.cmd_prepare(a, verify(1)) == M.EXIT_OK and len(seen) == 2  # present: not rebuilt
    # the legacy pool has no generator here: reported, never fabricated
    legacy = next(c for c in M.CELLS if c["pool"] == "legacy_v2")
    assert M.cmd_prepare(argparse.Namespace(cells=legacy["id"], workers=1), verify(0)) == M.EXIT_USAGE
    assert "not regenerable" in capsys.readouterr().err and len(seen) == 2


def test_cloud_wrapper_refuses_without_the_credential_and_never_prints_it(tmp_path):
    import os
    import subprocess
    sh = REPO / "scripts" / "v22_missing_cells_cloud.sh"
    text = sh.read_text()
    env = {k: v for k, v in os.environ.items() if k != M.KEY_ENV}
    r = subprocess.run(["bash", str(sh), "--cells", SUBTLE["id"], "--max-usd", "1"],
                       env=env, capture_output=True, text=True, check=False, cwd=tmp_path)
    assert r.returncode == 2 and "nothing run" in r.stderr and r.stdout == ""
    # the wrapper names the variable and never expands it into a command, a log or a file
    assert f"KEY_ENV={M.KEY_ENV}" in text
    assert "$OPENCODE_API_KEY" not in text and "${OPENCODE_API_KEY" not in text
    assert "set -x" not in text and "git push" not in text and "git commit" not in text
    for step in ("prepare", "run --dry-run", "v22_missing_cells.py run \"$@\"", "plan"):
        assert step in text


def test_resume_of_a_started_lane_copies_it_and_leaves_the_lane_untouched(tree, monkeypatch):
    """A cell the lane had started: its rows are copied to the post hoc file
    once, the runner continues there, the lane file keeps its bytes, and the
    count uses each row once."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    lane = tree / M.lane_file(SUBTLE, 0, 2)
    lane.parent.mkdir(parents=True)
    lane.write_text(json.dumps({"seed": 701, "episode": 0, **OK}) + "\n"
                    + json.dumps({"seed": 703, "episode": 0, "error": "429",
                                  "error_kind": "quota"}) + "\n")
    before = lane.read_bytes()
    assert M.shard_status(SUBTLE, 0, 2)["ok"] == 1
    launch, _calls = _stub(lambda s, k: OK)
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    assert lane.read_bytes() == before
    rows = M.read_rows(tree / M.shard_file(SUBTLE, 0, 2))
    assert rows[:2] == M.read_rows(lane)
    assert sorted(r["seed"] for r in rows if not M.is_error(r)) == M.shard_seeds(
        list(range(701, 731)), 0, 2)                       # 701 was not drawn again
    st = M.shard_status(SUBTLE, 0, 2)
    assert st["ok"] == 15 and st["error_rows_by_kind"] == {"quota": 1}
    assert sum(1 for j in M.read_rows(tree / M.JOURNAL) if j.get("seeded_from_lane")) == 1


# ------------------------------------------------------------------- D091
def test_canary_bounds_the_reference_only_launch_to_one_unit(tree, monkeypatch):
    """Reference maximum 0.10 USD. Every unit really costs 0.30. Without the
    canary the first launch is four units charged 0.40 that measure 1.20
    (previous test). With it the first launch is one unit charged 0.10 that
    measures 0.30, and every later batch is charged at 0.30 per unit."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    big = {"prompt_tokens": 2700, "completion_tokens": 300, "cost_usd": 0.30, "family": "glm-flash"}
    launch, _calls = _stub(lambda s, k: big)
    assert M.cmd_run(_args(max_usd=2.0, canary=True), launch) == M.EXIT_BUDGET
    batches = [j for j in M.read_rows(tree / M.JOURNAL) if j.get("batch")]
    assert [b["batch"] for b in batches] == [1, 4]
    assert batches[0]["charged_usd"] == pytest.approx(0.1)
    assert batches[0]["batch_usd"] == pytest.approx(0.3)
    assert batches[1]["charged_usd"] == pytest.approx(1.2) == pytest.approx(batches[1]["batch_usd"])
    end = M.read_rows(tree / M.JOURNAL)[-1]
    assert end["spent_usd"] == pytest.approx(1.5) and end["overshoot_usd"] == 0
    start = M.read_rows(tree / M.JOURNAL)[0]
    assert start["event"] == "start" and start["canary"] is True


def test_canary_repeats_until_a_unit_succeeds_and_is_per_cell(tree, monkeypatch):
    """An error row carries no usage: it does not end the canary phase."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    err = {"error": "boom 503", "error_kind": "transient"}
    launch, calls = _stub(lambda s, k: err if k == 0 else OK)
    assert M.cmd_run(_args(max_usd=10.0, canary=True), launch) == M.EXIT_OK
    sizes = [int(c[c.index("--max-jobs") + 1]) for c in calls]
    assert sizes[:3] == [1, 1, 4]
    # the second shard is the same cell in the same invocation: no second canary
    second = [int(c[c.index("--max-jobs") + 1]) for c in calls
              if c[c.index("--shard") + 1] == "1/2"]
    assert second[0] == 4
    assert M.agent_cell(SUBTLE)["complete"]


def test_end_row_states_the_measured_overshoot(tree, monkeypatch):
    """One batch that costs three times its charge passes a cap of 1.0 by 0.2;
    the journal says so instead of leaving it to be recomputed."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    big = {"prompt_tokens": 2700, "completion_tokens": 300, "cost_usd": 0.30, "family": "glm-flash"}
    launch, _ = _stub(lambda s, k: big)
    assert M.cmd_run(_args(max_usd=1.0, max_tokens=50_000), launch) == M.EXIT_BUDGET
    end = M.read_rows(tree / M.JOURNAL)[-1]
    assert end["event"] == "end" and end["overshoot_usd"] == pytest.approx(0.2)
    assert end["overshoot_tokens"] == 0
    (run,) = M.journal_summary(M.read_rows(tree / M.JOURNAL))
    assert run["finished"] and run["overshoot_usd"] == pytest.approx(0.2)
    assert run["launches"] == 1 and run["launches_over_their_charge"] == 1
    assert M.cmd_journal(argparse.Namespace(check=True)) == 1
    assert M.cmd_journal(argparse.Namespace(check=False)) == M.EXIT_OK


def test_journal_summary_shows_a_killed_run_and_what_it_had_spent(tree, monkeypatch, capsys):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, calls = _stub(lambda s, k: OK)

    def killed_on_second(argv):
        if len(calls) == 1:
            raise KeyboardInterrupt
        return launch(argv)

    with pytest.raises(KeyboardInterrupt):
        M.cmd_run(_args(max_usd=10.0), killed_on_second)
    (run,) = M.journal_summary(M.read_rows(tree / M.JOURNAL))
    assert not run["finished"] and run["exit"] is None
    assert run["launches"] == 1 and run["new_ok"] == 4
    assert run["spent_usd"] == pytest.approx(0.4)  # from the last batch row, not an end row
    assert M.cmd_journal(argparse.Namespace(check=True)) == 1
    assert "unfinished" in capsys.readouterr().err
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    runs = M.journal_summary(M.read_rows(tree / M.JOURNAL))
    assert [r["finished"] for r in runs] == [False, True]
    assert runs[1]["new_ok"] == 26


# ------------------------------------------------------------------- D104
class _Clock:
    """A clock the stub launcher advances: no test sleeps."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _timed_stub(clock, seconds, rows_for=lambda s, k: OK):
    inner, calls = _stub(rows_for)

    def launch(argv):
        clock.t += seconds
        return inner(argv)
    return launch, calls


def test_wall_limit_stops_between_launches_and_keeps_every_row(tree, monkeypatch):
    """Launches take 60 s. A 2.5 minute limit admits the first (elapsed 0),
    the second (60 + 60 <= 150) and refuses the third (120 + 60 > 150): the
    stop comes before a launch, never inside one."""
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    clock = _Clock()
    launch, calls = _timed_stub(clock, 60.0)
    assert M.cmd_run(_args(max_usd=10.0, max_wall_min=2.5, clock=clock), launch) == M.EXIT_STOP
    assert len(calls) == 2 and M.shard_status(SUBTLE, 0, 2)["ok"] == 8
    jr = M.read_rows(tree / M.JOURNAL)
    assert jr[0]["max_wall_min"] == 2.5
    assert [b["launch_wall_s"] for b in jr if "batch" in b] == [60.0, 60.0]
    end = jr[-1]
    assert end["event"] == "end" and end["exit"] == M.EXIT_STOP
    assert end["outcomes"] == {SUBTLE["id"]: "wall"} and end["wall_s"] == 120.0
    # every row the launches wrote is in the measured spend of the end row
    assert end["spent_usd"] == pytest.approx(0.8)
    assert M.journal_summary(jr)[0]["finished"]
    # the same command without the limit finishes and repeats no world
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    for i in (0, 1):
        rows = M.read_rows(tree / M.shard_file(SUBTLE, i, 2))
        assert sorted(r["seed"] for r in rows) == M.shard_seeds(list(range(701, 731)), i, 2)


def test_stop_file_stops_before_the_next_launch_and_is_left_alone(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    stop = tree / M.STOP_FILE
    inner, calls = _stub(lambda s, k: OK)

    def launch(argv):
        rc = inner(argv)
        if len(calls) == 1:  # the operator asks for a stop while the first launch runs
            stop.parent.mkdir(parents=True, exist_ok=True)
            stop.write_text("")
        return rc
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_STOP
    assert len(calls) == 1 and M.shard_status(SUBTLE, 0, 2)["ok"] == 4
    end = M.read_rows(tree / M.JOURNAL)[-1]
    assert end["outcomes"] == {SUBTLE["id"]: "stop_file"} and end["spent_usd"] == pytest.approx(0.4)
    # the file is the operator's: the guard neither removes it nor runs past it
    assert stop.exists()
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_STOP and len(calls) == 1
    stop.unlink()
    assert M.cmd_run(_args(max_usd=10.0), launch) == M.EXIT_OK
    assert M.agent_cell(SUBTLE)["complete"]


def test_wall_limit_must_be_positive_and_writes_nothing(tree, monkeypatch, capsys):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, calls = _stub(lambda s, k: OK)
    assert M.cmd_run(_args(max_usd=10.0, max_wall_min=0), launch) == M.EXIT_USAGE
    assert not calls and not (tree / M.JOURNAL).exists()


def test_committed_journal_has_no_unfinished_run_and_no_passed_cap():
    """The runs that produced the committed post hoc rows: every invocation has
    its `end` row and none measured more than a cap it was given."""
    runs = M.journal_summary(M.read_rows(REPO / M.JOURNAL))
    assert runs
    for r in runs:
        assert r["run_id"] and r["finished"], r["run_id"]
        assert not r["overshoot_usd"] and not r["overshoot_tokens"], r["run_id"]
        assert r["max_usd"] is not None or r["max_tokens"] is not None


# ------------------------------------------------- provider window (D110)
WEEKLY = ("RateLimitError: Error code: 429 - OpenCode Go usage limit reached (weekly, resets in "
          "5d 17h). To keep going now, turn on Extra Usage at https://x/console/acct-ACCOUNTID/go.")
FIVE_H = "Error code: 429 - OpenCode Go usage limit reached (5-hour, resets in 2h 41m). More."
OVERLOADED = "RateLimitError: Error code: 429 - The inference service is overloaded. Please try again later."


def test_reset_statement_is_parsed_and_nothing_else_is_kept():
    w = M.parse_reset_hint(WEEKLY)
    assert w == {"window": "weekly", "resets_in": "5d 17h", "resets_in_s": 5 * 86400 + 17 * 3600,
                 "resolution_s": 3600}
    assert "ACCOUNTID" not in json.dumps(w)
    h = M.parse_reset_hint(FIVE_H)
    assert (h["window"], h["resets_in_s"], h["resolution_s"]) == ("5-hour", 2 * 3600 + 41 * 60, 60)
    for text in (OVERLOADED, "", None, "usage limit reached (weekly, resets in soon)"):
        assert M.parse_reset_hint(text) is None


def test_a_429_is_a_closed_window_only_when_the_provider_says_so():
    assert M.classify_probe(200, "") == ("ok", None)
    kind, hint = M.classify_probe(429, WEEKLY)
    assert kind == "usage_window" and hint["window"] == "weekly"
    assert M.classify_probe(429, "usage limit reached") == ("usage_window", None)
    assert M.classify_probe(429, OVERLOADED) == ("overloaded", None)
    assert M.classify_probe(429, "slow down") == ("rate_limited", None)
    assert M.classify_probe(500, WEEKLY) == ("http_error", None)
    assert M.classify_probe(0, "") == ("transport", None)


def test_probe_never_retries_a_closed_window_and_bounds_every_other_retry():
    def run(answers, **kw):
        calls, sleeps = [], []

        def once(model, url):
            calls.append(model)
            return answers[min(len(calls), len(answers)) - 1]
        res = M.probe_detail("m", "http://x", once=once, sleep=sleeps.append, **kw)
        return res, len(calls), sleeps
    res, n, sleeps = run([(429, WEEKLY)])
    assert n == 1 and not sleeps and res["kind"] == "usage_window" and res["attempts"] == 1
    assert res["reset_hint"]["resets_in"] == "5d 17h" and "ACCOUNTID" not in json.dumps(res)
    res, n, sleeps = run([(429, OVERLOADED)])
    assert n == 3 and len(sleeps) == 2 and res == {"http": 429, "kind": "overloaded",
                                                   "reset_hint": None, "attempts": 3}
    res, n, sleeps = run([(429, OVERLOADED), (200, "")])
    assert n == 2 and res["kind"] == "ok" and res["http"] == 200
    res, n, sleeps = run([(0, "")], retries=0)
    assert n == 1 and not sleeps and res["kind"] == "transport"
    res, n, sleeps = run([(401, "no")])
    assert n == 1 and res["kind"] == "http_error"


def _write_shard(tree, rows):
    f = tree / M.shard_file(FRONTIER, 0, 2)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_window_state_is_the_last_statement_and_is_superseded_by_a_later_success(tree):
    assert M.window_state()["state"] == "no_statement"
    assert M.window_verdict(M.window_state(), 0) == "open_unknown"
    q = {"episode": 0, "error_kind": "quota"}
    _write_shard(tree, [
        {"seed": 601, "episode": 0, "ts_utc": "2026-01-01T00:00:00Z", **OK},
        {"seed": 603, **q, "error": FIVE_H, "ts_utc": "2026-01-01T01:00:00Z"},
        {"seed": 603, "episode": 0, "ts_utc": "2026-01-02T00:00:00Z", **OK},
        {"seed": 605, **q, "error": WEEKLY, "ts_utc": "2026-01-02T03:00:00Z"},
        {"seed": 607, **q, "error": OVERLOADED, "ts_utc": "2026-01-02T03:00:01Z"},
    ])
    st = M.window_state()
    assert st["state"] == "closed_as_of_last_statement" and st["statements"] == 2
    assert st["quota_rows_without_a_reset_statement"] == 1
    assert set(st["by_window"]) == {"5-hour", "weekly"}
    ls = st["last_statement"]
    assert (ls["window"], ls["ts_utc"]) == ("weekly", "2026-01-02T03:00:00Z")
    # 03:00 + 5d 17h = 2026-01-07T20:00, give or take the smallest unit shown
    assert ls["reset_earliest_utc"] == "2026-01-07T19:00:00Z"
    assert ls["reset_latest_utc"] == "2026-01-07T21:00:00Z"
    assert "ACCOUNTID" not in json.dumps(st)
    v = lambda ts: M.window_verdict(st, M._epoch(ts))
    assert v("2026-01-07T18:59:59Z") == "closed_per_statement"
    assert v("2026-01-07T19:00:00Z") == "statement_expiring"
    assert v("2026-01-07T21:00:00Z") == "statement_expired"
    # a journalled probe is a statement too, and a later 200 supersedes it
    (tree / M.JOURNAL).parent.mkdir(parents=True, exist_ok=True)
    (tree / M.JOURNAL).write_text(json.dumps(
        {"event": "window_probe", "ts_utc": "2026-01-03T00:00:00Z", "probe_http": 429,
         "probe_reset_hint": M.parse_reset_hint(FIVE_H)}) + "\n")
    st = M.window_state()
    assert st["last_statement"]["window"] == "5-hour" and st["statements"] == 3
    with (tree / M.JOURNAL).open("a") as f:
        f.write(json.dumps({"ts_utc": "2026-01-03T04:00:00Z", "probe_http": 200}) + "\n")
    st = M.window_state()
    assert st["state"] == "succeeded_after_last_statement"
    assert M.window_verdict(st, M._epoch("2026-01-03T04:00:01Z")) == "open_unknown"


def _wargs(**kw):
    return argparse.Namespace(**{"cells": FRONTIER["id"], "probe": False, "now": None, **kw})


def test_window_without_probe_reads_the_tree_and_writes_nothing(tree, capsys):
    _write_shard(tree, [{"seed": 605, "episode": 0, "error_kind": "quota", "error": WEEKLY,
                         "ts_utc": "2026-01-02T03:00:00Z"}])
    before = sorted(str(p) for p in tree.rglob("*"))
    assert M.cmd_window(_wargs(now="2026-01-03T00:00:00Z")) == M.EXIT_QUOTA
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "closed_per_statement" and out["as_of_utc"] == "2026-01-03T00:00:00Z"
    assert M.cmd_window(_wargs(now="2026-01-08T00:00:00Z")) == M.EXIT_OK
    assert json.loads(capsys.readouterr().out)["verdict"] == "statement_expired"
    assert M.cmd_window(_wargs(cells="nope")) == M.EXIT_USAGE
    assert sorted(str(p) for p in tree.rglob("*")) == before


def test_window_probe_journals_the_statement_and_never_the_body(tree, monkeypatch, capsys):
    lane = tree / M.lane_file(FRONTIER, 0, 2)  # the cell's reference is its own lane rows
    lane.parent.mkdir(parents=True)
    lane.write_text(json.dumps({"seed": 601, "episode": 0, "ts_utc": "2026-01-01T00:00:00Z",
                                "model": "prov/model-a", "api_base_url": "http://x", **OK}) + "\n")
    monkeypatch.delenv(M.KEY_ENV, raising=False)
    assert M.cmd_window(_wargs(probe=True), lambda m, u: 1 / 0) == M.EXIT_USAGE
    assert not (tree / M.JOURNAL).exists()
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    asked = []

    def closed(model, url):
        asked.append((model, url))
        return M.probe_detail(model, url, once=lambda m, u: (429, WEEKLY))
    assert M.cmd_window(_wargs(probe=True), closed) == M.EXIT_QUOTA
    assert asked == [("prov/model-a", "http://x")]
    rows = M.read_rows(tree / M.JOURNAL)
    assert len(rows) == 1 and rows[0]["event"] == "window_probe"
    assert rows[0]["probe_http"] == 429 and rows[0]["probe_kind"] == "usage_window"
    assert rows[0]["probe_reset_hint"]["resets_in"] == "5d 17h"
    assert rows[0]["cells"] == [FRONTIER["id"]] and "run_id" not in rows[0]
    text = (tree / M.JOURNAL).read_text() + capsys.readouterr().out
    assert "ACCOUNTID" not in text and "test-not-a-key" not in text
    # the probe is a statement the ledger reads, and it is not an invocation
    assert M.window_state()["last_statement"]["source"] == str(M.JOURNAL)
    assert M.journal_summary(rows) == []
    assert M.cmd_journal(argparse.Namespace(check=True)) == M.EXIT_OK
    assert M.cmd_window(_wargs(probe=True), lambda m, u: {
        "http": 200, "kind": "ok", "reset_hint": None, "attempts": 1}) == M.EXIT_OK
    assert M.cmd_window(_wargs(probe=True), lambda m, u: {
        "http": 500, "kind": "http_error", "reset_hint": None, "attempts": 1}) == M.EXIT_ERRORS
    assert M.window_state()["state"] == "closed_as_of_last_statement"  # clock of the rows, not ours


def test_run_probe_records_why_it_stopped(tree, monkeypatch):
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    launch, calls = _stub(lambda s, k: OK)
    res = {"http": 429, "kind": "overloaded", "reset_hint": None, "attempts": 3}
    assert M.cmd_run(_args(max_usd=10, no_probe=False), launch, lambda m, u: res) == M.EXIT_QUOTA
    assert not calls
    row = next(r for r in M.read_rows(tree / M.JOURNAL) if "probe_http" in r)
    assert row["probe_kind"] == "overloaded" and row["probe_attempts"] == 3
    assert row["probe_reset_hint"] is None and row["run_id"]


def test_trajectory_digests_are_recorded_per_successful_row(tree, monkeypatch):
    import hashlib
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    inner, _calls = _stub(lambda s, k: OK if s != 705 else
                          {"error": "429 usage limit", "error_kind": "quota"})

    def launch(argv):
        td = M.REPO / argv[argv.index("--traj-dir") + 1]
        td.mkdir(parents=True, exist_ok=True)
        arm = f"{SUBTLE['variant']}+{SUBTLE['family']}"
        for s in (701, 705):  # 703 succeeds and leaves no trajectory file
            (td / f"{s}_noisy_scan_{arm}_ep0.jsonl").write_text(f"traj of {s}\n")
        return inner(argv)
    a = _args(max_usd=10, batch=3)
    assert M.run_agent_shard(SUBTLE, 0, 2, None, M.reference_usage(SUBTLE["reference"]), a,
                             M.Budget(10, None), M.token_prices(),
                             lambda argv: (launch(argv), M.EXIT_QUOTA)[1]) == "quota"
    side = tree / M.traj_digest_file(SUBTLE, 0, 2)
    rows = M.read_rows(side)
    assert [r["seed"] for r in rows] == [701, 703]  # the error row has no entry
    assert rows[0]["sha256"] == hashlib.sha256(b"traj of 701\n").hexdigest()
    assert rows[0]["bytes"] == len(b"traj of 701\n")
    assert rows[1]["sha256"] is None and rows[1]["bytes"] is None
    assert all(r["traj_file"].startswith("results/v22/traj/") for r in rows)
    batch = next(r for r in M.read_rows(tree / M.JOURNAL) if "batch" in r)
    assert batch["traj_digests"] == 1 and batch["new_ok"] == 2
    # the sidecar is not a shard: the count of the cell is unchanged by it
    assert M.shard_status(SUBTLE, 0, 2)["ok"] == 2
    assert not side.name.startswith("shard-")
