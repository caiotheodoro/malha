"""The v3 overlay agent harness (docs/DECISIONS.md D078).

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


# ---------------------------------------------------------------- committed artifacts
def test_design_is_the_confirmatory_design_on_unused_seeds():
    design = json.loads((REPO / H.OUT / "design_801_860.json").read_text())
    assert design == H.build_design()
    g = _load("generate_v22_pool")
    registered = json.loads(g.design_path("confirmatory").read_text())["worlds"]
    assert [w["defect_classes"] for w in design["worlds"]] == [w["defect_classes"] for w in registered]
    seeds = {w["seed"] for w in design["worlds"]}
    assert seeds == set(H.SEEDS)
    for s in g.SLICES.values():
        assert not seeds & set(s["seeds"])


def test_protocol_and_plan_are_what_the_script_writes():
    assert json.loads((REPO / H.OUT / "PROTOCOL.json").read_text()) == H.jsonable(H.build_protocol())
    plan = H.build_plan()
    assert json.loads((REPO / H.OUT / "PLAN.json").read_text()) == H.jsonable(plan)
    assert (REPO / H.OUT / "PLAN.md").read_text() == H.render_plan(plan)


def test_manifest_matches_design_generator_and_gate():
    m = H.load_manifest()
    assert m["design_sha256"] == H.build_design()["design_sha256"]
    assert m["generator_sha256"] == H.generator_sha256()
    assert len(m["worlds"]) == 2 * len(H.SEEDS)
    for p in m["pairs"]:
        ws = [w for w in m["worlds"] if w["seed"] == p["seed"]]
        ok = all("build_error" not in w and w["oracle_agreement"] == 1.0 for w in ws)
        assert p["eligible"] == ok and (p["eligible"] or p["reasons"])
    for w in m["worlds"]:
        if "build_error" not in w:
            assert w["gen_version"] == H.CONDITIONS[w["condition"]]["gen_version"]
    assert m["summary"]["eligible_pairs"] == len(H.eligible_seeds(m))


def test_committed_analysis_is_current_and_counts_only_rows_that_exist():
    a = H.build_analysis()
    assert json.loads((REPO / H.OUT / "ANALYSIS.json").read_text()) == H.jsonable(a)
    assert (REPO / H.OUT / "REPORT.md").read_text() == H.render_report(a)
    assert not a["problems"]
    for c in H.CONDITIONS:
        assert a["pairs"]["complete"] <= len(H.ok_rows(c))
    assert (a["verdict"] == "not_evaluated") == (a["pairs"]["complete"] < H.MIN_PAIRS)


# ---------------------------------------------------------------- worlds
@pytest.fixture(scope="module")
def rebuilt(tmp_path_factory):
    """Two seeds, both conditions, built twice into two different directories."""
    seeds = [H.SEEDS[0], H.SEEDS[7]]
    a = H.emit_pool(seeds, tmp_path_factory.mktemp("a"), 1)
    b = H.emit_pool(seeds, tmp_path_factory.mktemp("b"), 1)
    return a, b


def test_generation_is_deterministic_and_matches_the_committed_hashes(rebuilt):
    a, b = rebuilt
    assert a == b
    want = {(w["condition"], w["seed"]): w for w in H.load_manifest()["worlds"]}
    for r in a:
        assert H.jsonable(r) == want[(r["condition"], r["seed"])]


def test_overlay_worlds_are_marked_and_the_generator_is_restored(rebuilt):
    from malha import forge
    from malha.forge import generator
    from malha.forge.generator import build_world
    inject, simulate = generator.inject, generator.simulate
    before = build_world(H.SEEDS[0], defect_classes=["unbalanced_entry"])
    with H.overlay_condition():
        inside = build_world(H.SEEDS[0], defect_classes=["unbalanced_entry"])
        assert forge.GEN_VERSION == H.OVERLAY_GEN_VERSION
    assert (generator.inject, generator.simulate, forge.GEN_VERSION) == (inject, simulate, "2.2")
    after = build_world(H.SEEDS[0], defect_classes=["unbalanced_entry"])
    assert inside["gen_version"] == H.OVERLAY_GEN_VERSION != "2.2"
    assert H.jsonable(before["lctos"]) == H.jsonable(after["lctos"]) and after["gen_version"] == "2.2"
    assert H.jsonable(before["lctos"]) != H.jsonable(inside["lctos"])
    a, _ = rebuilt
    assert {r["gen_version"] for r in a if r["condition"] == "overlay"} == {H.OVERLAY_GEN_VERSION}
    assert {r["gen_version"] for r in a if r["condition"] == "control"} == {"2.2"}


def test_the_unchanged_runner_refuses_an_overlay_world_as_2_2(tmp_path):
    runner = _load("run_v2_ablation")
    H.emit_pool([H.SEEDS[0]], tmp_path, 1)
    for cond, expect, accepted in (("overlay", "2.2", False), ("overlay", H.OVERLAY_GEN_VERSION, True),
                                   ("control", "2.2", True), ("control", H.OVERLAY_GEN_VERSION, False)):
        d = H.world_dir(cond, H.SEEDS[0], tmp_path)
        cfg = runner.RunConfig(root=tmp_path, pool_root=tmp_path, pool_label="x",
                               seeds=[H.SEEDS[0]], noises=["clean"], extended=True,
                               expect_gen_version=expect)
        bad = runner._check_world(d, json.loads((d / "world.json").read_text()), "clean", cfg)
        assert (bad is None) == accepted


def _gate_and_floor(world, tmp_path, name):
    from decimal import Decimal

    from malha.eval.arms import run_arm
    from malha.eval.scorer import score
    from malha.forge.generator import emit
    d = tmp_path / name
    emit(world, d)
    s = score(H.jsonable(world["defects"]),
              H.jsonable([f.model_dump() for f in run_arm("malha_rules", d).findings]),
              Decimal(str(world["stats"]["receita_bruta"])))
    return H._gate(d)["oracle_agreement"], s


def test_collateral_gap_is_closed_without_losing_a_labelled_gap(tmp_path):
    """`unrecorded_nfe` with other numbered defects: the unlabelled vacancy goes,
    the labelled one stays, and every label still points at its lançamento."""
    import v3_realism_overlay as ov
    classes = ["unrecorded_nfe", "sequence_gap", "duplicate_posting", "unbalanced_entry"]
    seed = H.SEEDS[3]
    w = H.build_condition_world(seed, classes, "overlay")
    assert w["_collateral_closed"] >= 1
    nums = sorted(int(lc["num_lcto"]) for lc in w["lctos"])
    gap = next(d for d in w["defects"] if d["defect_class"] == "sequence_gap")
    vacant = sorted(set(range(1, nums[-1] + 1)) - set(nums))
    assert vacant == [int(gap["params"]["missing_num_lcto"])] == [int(gap["anchors"][0]["key"])]
    present = {lc["num_lcto"] for lc in w["lctos"]}
    for d in w["defects"]:
        for k in ("num_lcto", "dup_num_lcto", "renumbered_to"):
            if k in d["params"]:
                assert d["params"][k] in present or str(int(d["params"][k])) in {str(int(n)) for n in present}
    agreement, s = _gate_and_floor(w, tmp_path, "closed")
    assert agreement == 1.0
    assert s["fp"] == 0 and s["tp"] >= 1

    # the same world under D068's renumber_world: the injected gap is erased
    with ov.overlay():
        from malha.forge.generator import build_world
        plain = build_world(seed, defect_classes=classes)
    agreement0, s0 = _gate_and_floor(plain, tmp_path, "collateral")
    assert s0["fp"] >= 1                        # the collateral gap, priced as a false positive
    ov.renumber_world(plain)
    nums = sorted(int(lc["num_lcto"]) for lc in plain["lctos"])
    assert nums == list(range(1, len(nums) + 1))    # no vacancy left for the sequence_gap label
    assert agreement0 == 1.0


def test_no_unrecorded_nfe_means_no_renumbering():
    w = H.build_condition_world(H.SEEDS[0], ["sequence_gap", "unbalanced_entry"], "overlay")
    assert w["_collateral_closed"] == 0


# ---------------------------------------------------------------- run (stub launcher)
@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "api_client_installed", lambda: True)
    """A temporary tree with a three-pair manifest and no shard file."""
    monkeypatch.setattr(H, "REPO", tmp_path)
    (tmp_path / H.OUT).mkdir(parents=True)
    seeds = [801, 802, 803, 804, 805]
    worlds = [{"condition": c, "seed": s, "world_hash": f"h-{c}-{s}", "signature": f"sig-{c}-{s}",
               "gen_version": H.CONDITIONS[c]["gen_version"], "oracle_agreement": 1.0,
               "floors": {a: {"tp": 1, "fp": 0, "fn": 0} for a in H.FLOORS}}
              for s in seeds for c in H.CONDITIONS]
    worlds[-1]["oracle_agreement"] = 0.5          # seed 805 is not eligible
    manifest = {"design_sha256": "d", "generator_sha256": "g", "worlds": worlds,
                "pairs": [{"seed": s, "eligible": s != 805, "reasons": []} for s in seeds],
                "summary": {"seeds": 5, "eligible_pairs": 4, "ineligible_pairs": [805]}}
    (tmp_path / H.OUT / "POOL_MANIFEST.json").write_text(json.dumps(manifest))
    (tmp_path / H.OUT / "PROTOCOL.json").write_text("{}")
    ref = {"n_ok_rows": 3, "tokens_per_episode": {"max": 1000, "mean": 800},
           "list_price_usd_per_episode": {"max": 0.10, "mean": 0.08},
           "price_usd_per_1m_tokens_in_out": [1, 1]}
    monkeypatch.setattr(H, "reference_usage", lambda: ref)
    monkeypatch.setattr(H, "pool_drift", lambda m, seeds: [])
    monkeypatch.setenv(H.KEY_ENV, "not-a-key")
    return tmp_path


def _row(cond, seed, fp=0, **kw):
    return {"arm": H.ARM, "noise": H.NOISE, "seed": seed, "episode": 0,
            "pool": H.CONDITIONS[cond]["pool"], "gen_version": H.CONDITIONS[cond]["gen_version"],
            "world_signature": f"sig-{cond}-{seed}", "findings": [], "defects": [],
            "receita_bruta": "1000000.00", "tp": 0, "fp": fp, "fn": 0,
            "prompt_tokens": 900, "completion_tokens": 100, "cost_usd": 0.05, **kw}


def _append(tree, cond, row):
    p = tree / H.shard_file(cond)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(json.dumps(row) + "\n")


def _stub(tree, calls, fail=None, rc=0):
    def launch(argvs):
        calls.append({c: argv[argv.index("--seeds") + 1] for c, argv in argvs.items()})
        out = {}
        for c, argv in argvs.items():
            for s in argv[argv.index("--seeds") + 1].split(","):
                if fail and (c, int(s)) in fail:
                    _append(tree, c, {"arm": H.ARM, "noise": H.NOISE, "seed": int(s), "episode": 0,
                                      "pool": H.CONDITIONS[c]["pool"], "error": "x",
                                      "error_kind": fail[(c, int(s))]})
                else:
                    _append(tree, c, _row(c, int(s)))
            out[c] = rc
        return out
    return launch


def _args(**kw):
    base = {"max_usd": None, "max_tokens": None, "pairs": None, "block": 2, "workers": 2,
            "dry_run": False, "no_probe": True}
    return argparse.Namespace(**{**base, **kw})


FROZEN = (lambda: (True, "abc"))


def test_run_refuses_without_budget_key_or_frozen_protocol(tree, monkeypatch):
    calls = []
    assert H.cmd_run(_args(), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_USAGE
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls),
                     frozen_fn=lambda: (False, "not committed")) == H.EXIT_USAGE
    monkeypatch.setattr(H, "pool_drift", lambda m, seeds: ["control/seed801: missing"])
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_USAGE
    monkeypatch.setattr(H, "pool_drift", lambda m, seeds: [])
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN,
                     client_fn=lambda: False) == H.EXIT_USAGE
    monkeypatch.delenv(H.KEY_ENV)
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_USAGE
    assert calls == [] and not (tree / H.OUT / "shards").exists()
    assert not (tree / H.OUT / "run_journal.jsonl").exists()


def test_run_launches_both_conditions_per_block_and_skips_ineligible_seeds(tree):
    calls = []
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_OK
    assert calls == [{"control": "801,802", "overlay": "801,802"},
                     {"control": "803,804", "overlay": "803,804"}]
    assert sorted(H.ok_rows("overlay")) == [801, 802, 803, 804]
    journal = [json.loads(x) for x in (tree / H.OUT / "run_journal.jsonl").read_text().splitlines()]
    assert [j["seeds"] for j in journal] == [[801, 802], [803, 804]]
    assert journal[-1]["recorded_spend_usd"] == pytest.approx(0.4)
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_OK
    assert len(calls) == 2                       # resume: nothing left, nothing launched


def test_budget_counts_earlier_runs_and_stops_before_the_block_that_does_not_fit(tree):
    calls = []
    # one block = 4 episodes at the reference maximum of 0.10 -> 0.40 needed, 0.45 allowed
    assert H.cmd_run(_args(max_usd=0.45), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_BUDGET
    assert len(calls) == 1 and sorted(H.ok_rows("control")) == [801, 802]
    # the same cap again: the 0.20 already recorded leaves no room for another block
    assert H.cmd_run(_args(max_usd=0.45), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_BUDGET
    assert len(calls) == 1
    assert H.cmd_run(_args(max_usd=0.65), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_OK
    assert calls[-1] == {"control": "803,804", "overlay": "803,804"}


def test_error_rows_stay_pending_and_only_the_missing_condition_is_rerun(tree):
    calls = []
    fail = {("overlay", 802): "transient"}
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls, fail), frozen_fn=FROZEN) == H.EXIT_ERRORS
    assert len(calls) == 2 and 802 not in H.ok_rows("overlay")
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls), frozen_fn=FROZEN) == H.EXIT_OK
    assert calls[-1] == {"overlay": "802"}
    assert len(H.read_rows(tree / H.shard_file("control"))) == 4      # control was not rerun


def test_quota_and_non_provider_errors_stop_the_run(tree):
    calls = []
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls, {("control", 801): "quota"}, rc=H.EXIT_QUOTA),
                     frozen_fn=FROZEN) == H.EXIT_QUOTA
    assert len(calls) == 1
    calls.clear()
    assert H.cmd_run(_args(max_usd=5), _stub(tree, calls, {("control", 801): "fatal"}),
                     frozen_fn=FROZEN) == H.EXIT_ERRORS
    assert len(calls) == 1                       # stopped at the block with the non-provider error


def test_probe_failure_stops_before_any_episode(tree):
    calls = []
    assert H.cmd_run(_args(max_usd=5, no_probe=False), _stub(tree, calls),
                     probe_fn=lambda: 429, frozen_fn=FROZEN) == H.EXIT_QUOTA
    assert calls == []


def test_runner_accepts_the_argv_and_resolves_the_same_lane():
    runner = _load("run_v2_ablation")
    for c, spec in H.CONDITIONS.items():
        a = runner._parser().parse_args(H.runner_argv(c, [801, 803], 3)[2:])
        cfg = runner.config_from_args(a)
        assert cfg.lane_seeds() == [801, 803] and cfg.pool_label == spec["pool"]
        assert cfg.expect_gen_version == spec["gen_version"] and a.quota_breaker == 2
        assert cfg.world_dir(801, "clean") == H.world_dir(c, 801, H.POOL)
        assert Path(a.out) == H.shard_file(c)
    assert (H.EXIT_QUOTA, H.EXIT_LOCKED, H.EXIT_ERRORS) == (
        runner.EXIT_QUOTA, runner.EXIT_LANE_LOCKED, runner.EXIT_ERRORS_REMAIN)


# ---------------------------------------------------------------- analysis
def test_analysis_without_rows_is_not_evaluated(tree):
    a = H.build_analysis()
    assert a["verdict"] == "not_evaluated" and a["pairs"]["complete"] == 0
    assert a["primary_fp_per_world"] == {"n_pairs": 0}
    assert "none exists" in H.render_report(a)


def test_analysis_uses_complete_pairs_only_and_never_an_error_row(tree, monkeypatch):
    fp = {"defect_class": "cutoff_violation", "citations": [{"file": "ecd.txt", "record": "I250", "key": "1"}]}
    other = {"defect_class": "layout_violation", "citations": [{"file": "ecd.txt", "record": "I250", "key": "1"}]}
    _append(tree, "control", _row("control", 801, fp=2, findings=[fp, other]))
    _append(tree, "overlay", _row("overlay", 801, fp=1, findings=[other]))
    _append(tree, "control", _row("control", 802, fp=1, findings=[fp]))
    _append(tree, "overlay", {"arm": H.ARM, "noise": H.NOISE, "seed": 802, "episode": 0,
                              "pool": "v3ov_overlay", "error": "x", "error_kind": "transient"})
    _append(tree, "control", _row("control", 803))
    _append(tree, "overlay", _row("overlay", 803))
    _append(tree, "control", _row("control", 805, fp=1, findings=[fp]))      # ineligible seed
    _append(tree, "overlay", _row("overlay", 805))
    a = H.build_analysis()
    assert a["pairs"] == {"seeds_in_design": 5, "eligible": 4, "complete": 2,
                          "incomplete_seeds": [802, 804], "interim": True}
    assert a["verdict"] == "not_evaluated" and not a["problems"]
    assert a["primary_fp_per_world"]["mean_difference"] == -0.5
    assert a["secondary"]["fp_texture_linked"]["mean_difference"] == -0.5
    assert a["secondary"]["fp_other_classes"]["mean_difference"] == 0
    assert a["totals_on_complete_pairs"]["control"]["fp_classes"] == {
        "cutoff_violation": 1, "layout_violation": 1}
    assert a["inputs"]["shard_overlay"]["error_rows"] == 1


def test_verdict_wording_follows_the_interval(monkeypatch):
    monkeypatch.setattr(H, "BOOTSTRAP_REPS", 400)
    assert H.verdict(H.paired([-1.0] * 19)) == "not_evaluated"
    assert H.verdict(H.paired([-1.0] * 15 + [0.0] * 10)) == "fewer_false_positives_on_overlay"
    assert H.verdict(H.paired([1.0] * 15 + [0.0] * 10)) == "more_false_positives_on_overlay"
    assert H.verdict(H.paired([1.0, -1.0] * 12)) == "inconclusive"
    assert H.sign_test_p(0, 5) == pytest.approx(2 / 32) and H.sign_test_p(0, 0) is None
