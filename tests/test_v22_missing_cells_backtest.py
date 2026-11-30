"""The estimator backtest is generated from committed measured rows only."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load(name):
    s = importlib.util.spec_from_file_location(f"_t_{name}", REPO / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


B = _load("v22_missing_cells_backtest")


def test_committed_backtest_is_current():
    b = B.build()
    assert json.loads((REPO / B.OUT).read_text()) == json.loads(json.dumps(b))
    assert (REPO / B.DOC).read_text() == B.render(b)
    assert B.main(["--check"]) == 0


def test_compare_arithmetic():
    ref = [{"tokens": 100, "usd": 0.1}, {"tokens": 300, "usd": 0.3}]
    tgt = [{"tokens": 250, "usd": 0.2}, {"tokens": 350, "usd": 0.5}, {"tokens": 100, "usd": 0.1}]
    c = B.compare(ref, tgt, batch=2)
    t = c["tokens"]
    assert (t["predicted_total_at_reference_mean"], t["predicted_total_at_reference_max"],
            t["measured_total"]) == (600, 900, 700)
    assert t["measured_over_predicted_mean"] == round(700 / 600, 4)
    assert t["measured_within_reference_max_total"] and t["target_units_above_reference_max"] == 1
    g = c["guard_replay"]
    assert (g["batches"], g["batches_above_guard_charge"], g["largest_overshoot_tokens"]) == (2, 0, 0)
    assert B.guard_replay(ref, [{"tokens": 400}, {"tokens": 350}], 2)["largest_overshoot_tokens"] == 150
    # an unpriced family yields no dollar figure
    assert B.compare([{"tokens": 1, "usd": None}], [{"tokens": 1, "usd": None}])["usd"] is None


def test_backtest_reads_measured_rows_and_keeps_the_unflattering_ones():
    b = B.build()
    for t in b["backtests"]:
        assert t["n_reference_units"] > 0 and t["n_target_units"] > 0
    cp = next(t for t in b["backtests"] if t["pattern"] == "cross_pool")
    rows = [r for f in sorted((REPO / cp["target"]).glob("shard-*.jsonl"))
            if not f.name.endswith(".runs.jsonl") for r in B.M.read_rows(f) if not B.M.is_error(r)]
    assert cp["tokens"]["measured_total"] == sum(
        r["prompt_tokens"] + r["completion_tokens"] for r in rows)
    # every open cell of the plan is listed; the one without an analogue says so
    open_ids = {c["id"] for c in B.M.plan_cells() if not c["complete"]}
    assert {c["id"] for c in b["open_cells"]} == open_ids
    assert any(c["pattern"] is None and c["not_backtested"] for c in b["open_cells"])
    # unpriced open cells get no dollar range
    for c in b["open_cells"]:
        if c["plan_list_price_usd_mean"] is None:
            assert "list_price_usd_at_backtest_ratio_range" not in c
