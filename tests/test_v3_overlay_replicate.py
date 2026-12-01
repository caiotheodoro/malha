"""The second-episode extension of the v3 overlay harness (docs/DECISIONS.md D088).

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


H = _load("v3_overlay_harness")
R = _load("v3_overlay_replicate")


# ---------------------------------------------------------------- committed artifacts
def test_protocol_and_plan_are_what_the_script_writes_and_name_the_d078_protocol():
    proto = json.loads((REPO / R.OUT / "PROTOCOL.json").read_text())
    assert proto == H.jsonable(R.build_protocol())
    assert proto["extends"]["protocol_sha256"] == H.sha256(REPO / H.OUT / "PROTOCOL.json")
    assert proto["readings"]["replication"]["verdict"] == \
        json.loads((REPO / H.OUT / "PROTOCOL.json").read_text())["primary"]["verdict"]
    plan = R.build_plan()
    assert json.loads((REPO / R.OUT / "PLAN.json").read_text()) == H.jsonable(plan)
    assert (REPO / R.OUT / "PLAN.md").read_text() == R.render_plan(plan)


def test_committed_shards_begin_with_the_d078_bytes_and_add_only_episode_1():
    for c in R.CONDITIONS:
        assert R.prefix_problem(c) is None
        assert R.shard_file(c) != H.shard_file(c)
        assert {r.get("episode") for r in R.new_rows(c)} <= {R.EPISODE}
        assert R.ok_rows(c, 0) == H.ok_rows(c)


def test_committed_analysis_is_current_and_counts_only_rows_that_exist():
    a = json.loads((REPO / R.OUT / "ANALYSIS.json").read_text())
    built = R.build_analysis()
    assert a == H.jsonable(built)
    assert (REPO / R.OUT / "REPORT.md").read_text() == R.render_report(built)
    assert not a["problems"]
    n1 = {c: len(R.ok_rows(c)) for c in R.CONDITIONS}
    assert a["seeds"]["episode_1_pairs"] <= min(n1.values())
    assert a["replication"]["fp"].get("n", 0) == a["seeds"]["episode_1_pairs"]
    if a["seeds"]["episode_1_pairs"] < H.MIN_PAIRS:
        assert a["replication"]["verdict"] == "not_evaluated"


def test_d078_outputs_are_not_changed_by_the_extension():
    an = H.build_analysis()
    assert json.loads((REPO / H.OUT / "ANALYSIS.json").read_text()) == H.jsonable(an)


# ---------------------------------------------------------------- temporary tree
SEEDS = [801, 802, 803, 804]


def _row(cond, seed, episode, fp=0, **kw):
    return {"arm": H.ARM, "noise": H.NOISE, "seed": seed, "episode": episode,
            "pool": H.CONDITIONS[cond]["pool"], "gen_version": H.CONDITIONS[cond]["gen_version"],
            "world_signature": f"sig-{cond}-{seed}", "findings": [], "defects": [],
            "receita_bruta": "1000000.00", "tp": 0, "fp": fp, "fn": 0,
            "prompt_tokens": 900, "completion_tokens": 100, "cost_usd": 0.05, **kw}


def _append(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """Four eligible pairs with a complete episode 0 in the D078 shard files."""
    monkeypatch.setattr(H, "api_client_installed", lambda: True)
    monkeypatch.setattr(H, "REPO", tmp_path)
    monkeypatch.setattr(R, "REPO", tmp_path)
    (tmp_path / H.OUT).mkdir(parents=True)
    worlds = [{"condition": c, "seed": s, "world_hash": f"h-{c}-{s}", "signature": f"sig-{c}-{s}",
               "gen_version": H.CONDITIONS[c]["gen_version"], "oracle_agreement": 1.0,
               "floors": {a: {"tp": 1, "fp": 0, "fn": 0} for a in H.FLOORS}}
              for s in SEEDS for c in H.CONDITIONS]
    (tmp_path / H.OUT / "POOL_MANIFEST.json").write_text(json.dumps({
        "design_sha256": "d", "generator_sha256": "g", "worlds": worlds,
        "pairs": [{"seed": s, "eligible": True, "reasons": []} for s in SEEDS],
        "summary": {"seeds": 4, "eligible_pairs": 4, "ineligible_pairs": []}}))
    (tmp_path / H.OUT / "PROTOCOL.json").write_text((REPO / H.OUT / "PROTOCOL.json").read_text())
    (tmp_path / R.OUT).mkdir(parents=True)
    (tmp_path / R.OUT / "PROTOCOL.json").write_text("{}")
    for c in H.CONDITIONS:
        for s in SEEDS:
            _append(tmp_path / H.shard_file(c), _row(c, s, 0, fp=3 if c == "control" else 1))
    ref = {"n_ok_rows": 3, "tokens_per_episode": {"max": 1000, "mean": 800},
           "list_price_usd_per_episode": {"max": 0.10, "mean": 0.08},
           "price_usd_per_1m_tokens_in_out": [1, 1]}
    monkeypatch.setattr(H, "reference_usage", lambda: ref)
    monkeypatch.setattr(H, "pool_drift", lambda m, seeds: [])
    monkeypatch.setenv(H.KEY_ENV, "not-a-key")
    return tmp_path


def _stub(tree, calls, fail=None, fp=None):
    def launch(argvs):
        calls.append({c: argv[argv.index("--seeds") + 1] for c, argv in argvs.items()})
        for c, argv in argvs.items():
            assert argv[argv.index("--episodes") + 1] == "2"
            assert argv[argv.index("--out") + 1] == str(R.shard_file(c))
            for s in argv[argv.index("--seeds") + 1].split(","):
                if fail and (c, int(s)) in fail:
                    _append(tree / R.shard_file(c), {"arm": H.ARM, "noise": H.NOISE, "seed": int(s),
                                                     "episode": 1, "pool": H.CONDITIONS[c]["pool"],
                                                     "error": "x", "error_kind": fail[(c, int(s))]})
                else:
                    _append(tree / R.shard_file(c), _row(c, int(s), 1, fp=(fp or {}).get((c, int(s)), 0)))
        return {c: 0 for c in argvs}
    return launch


def _args(**kw):
    base = {"max_usd": None, "max_tokens": None, "pairs": None, "block": 2, "workers": 2,
            "dry_run": False, "no_probe": True}
    return argparse.Namespace(**{**base, **kw})


FROZEN = (lambda: (True, "abc"))


def test_seed_copies_bytes_once_and_a_changed_prefix_is_refused(tree):
    assert R.prefix_problem("control") and R.cmd_run(_args(max_usd=5), frozen_fn=FROZEN) == H.EXIT_USAGE
    assert R.cmd_seed(None) == H.EXIT_OK
    for c in R.CONDITIONS:
        assert (tree / R.shard_file(c)).read_bytes() == (tree / H.shard_file(c)).read_bytes()
    _append(tree / R.shard_file("control"), _row("control", 801, 1))
    assert R.cmd_seed(None) == H.EXIT_OK                      # kept, appended row survives
    assert len(R.new_rows("control")) == 1
    p = tree / R.shard_file("overlay")
    p.write_text(p.read_text().replace('"fp": 1', '"fp": 0', 1))
    assert "does not begin" in R.prefix_problem("overlay")
    assert R.cmd_seed(None) == H.EXIT_FAIL
    calls = []
    assert R.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_USAGE
    assert calls == []


def test_frozen_check_refuses_an_uncommitted_protocol(tree):
    R.cmd_seed(None)
    ok, why = R.protocol_is_frozen()
    assert not ok and "PROTOCOL.json" in why
    calls = []
    assert R.cmd_run(_args(max_usd=5), _stub(tree, calls)) == H.EXIT_USAGE and calls == []


def test_run_adds_episode_1_only_resumes_and_leaves_d078_alone(tree):
    R.cmd_seed(None)
    before = {c: (tree / H.shard_file(c)).read_bytes() for c in H.CONDITIONS}
    calls = []
    fail = {("overlay", 803): "transient"}
    assert R.cmd_run(_args(max_usd=5), _stub(tree, calls, fail), frozen_fn=FROZEN) == H.EXIT_ERRORS
    assert calls == [{"control": "801,802", "overlay": "801,802"}, {"control": "803,804", "overlay": "803,804"}]
    assert R.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_OK
    assert calls[2:] == [{"overlay": "803"}]                  # only the missing row
    assert R.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_OK
    assert len(calls) == 3
    for c in H.CONDITIONS:
        assert (tree / H.shard_file(c)).read_bytes() == before[c]
        assert R.prefix_problem(c) is None
        assert sorted(R.ok_rows(c)) == SEEDS and sorted(R.ok_rows(c, 0)) == SEEDS
    journal = [json.loads(x) for x in (tree / R.OUT / "run_journal.jsonl").read_text().splitlines()]
    assert all(j["protocol_commit"] == "abc" for j in journal)
    assert not (tree / H.OUT / "run_journal.jsonl").exists()
    assert H.shard_file("control") != R.shard_file("control")  # the harness is restored


def test_budget_counts_the_copied_rows(tree):
    R.cmd_seed(None)                                          # 8 rows at 0.05 = 0.40 already recorded
    calls = []
    assert R.cmd_run(_args(max_usd=0.70), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_BUDGET
    assert calls == []                                        # a block of 4 at the 0.10 worst case does not fit
    assert R.cmd_run(_args(max_usd=0.80), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_BUDGET
    assert len(calls) == 1


def test_readings_use_only_rows_that_exist(tree, monkeypatch):
    monkeypatch.setattr(H, "BOOTSTRAP_REPS", 400)
    monkeypatch.setattr(H, "MIN_PAIRS", 3)
    R.cmd_seed(None)
    a = R.build_analysis()
    assert a["seeds"]["episode_1_pairs"] == 0 and a["replication"]["verdict"] == "not_evaluated"
    assert "none exists" in R.render_report(a)
    fp = {("control", s): 4 for s in SEEDS} | {("overlay", s): 1 for s in SEEDS}
    R.cmd_run(_args(max_usd=5), _stub(tree, [], {("control", 804): "transient"}, fp), frozen_fn=FROZEN)
    a = R.build_analysis()
    assert a["seeds"]["episode_1_pairs"] == 3 and a["seeds"]["episode_1_incomplete"] == [804]
    assert a["seeds"]["interim"] and a["seeds"]["all_four_rows"] == 3
    assert a["replication"]["fp"]["mean_difference"] == -3 and a["replication"]["fp"]["n"] == 3
    assert a["replication"]["verdict"] == "fewer_false_positives_on_overlay"
    assert a["episode_0_on_same_seeds"]["fp"]["mean_difference"] == -2
    assert a["retest"]["control"]["fp"]["mean_difference"] == 1      # 4 - 3, three seeds
    assert a["retest"]["control"]["seeds"] == 3 and a["retest"]["overlay"]["seeds"] == 4
    assert a["retest"]["overlay"]["fp"]["mean_difference"] == 0
    assert a["retest"]["control"]["verdict"] == "shift_between_episodes"
    assert a["retest"]["overlay"]["verdict"] == "no_shift_detected"
    assert a["pooled"]["fp"]["mean_difference"] == -2.5
    assert a["stability"]["fp"]["mean_difference"] == -1
    assert a["stability"]["verdict"] == "effect_differs_between_episodes"
    assert a["inputs"]["shard_control"]["new_error_rows"] == 1
    assert "**interim**" in R.render_report(a)
