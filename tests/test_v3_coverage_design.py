"""Gen 3.0 design, second part (D094): target-coverage sweep, the proposed
debit-positive ledger aggregates and the proposed J100 no-op guard.

Nothing under src/ is patched on disk. The tests pin (a) that the in-memory
swaps are undone and that the forcing stream forces only the first target
draw, (b) the counterfactuals the note relies on, recomputed on a few worlds,
and (c) that the committed artifact carries the readings the note cites and
is internally consistent.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import random
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "results" / "v3_design" / "coverage_sweep.json"

_spec = importlib.util.spec_from_file_location(
    "v3_coverage_design", ROOT / "scripts" / "v3_coverage_design.py")
c = importlib.util.module_from_spec(_spec)
sys.modules["v3_coverage_design"] = c
_spec.loader.exec_module(c)
base = c.base


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


# ---- the prototype leaves the frozen tree as found --------------------------
def test_frozen_modules_are_left_as_found():
    import malha.forge.defects as fx
    import malha.forge.generator as gen
    from malha.forge import ledger
    before = (gen.inject, ledger.j100_rows, dict(fx.INJECTORS), dict(fx.POST_INJECTORS))
    c.run_forced(8001, "j100_vs_i155_break", 3, 0, None, False)
    c.contra_world("proposed")
    c.ledger_identity_one(("x", 8002, None, "overt"))
    with pytest.raises(RuntimeError), c.ledger_mode("proposed"), \
            c.injected_with(random.Random(0)):
        raise RuntimeError
    assert (gen.inject, ledger.j100_rows, dict(fx.INJECTORS),
            dict(fx.POST_INJECTORS)) == before


def test_forcing_stream_forces_only_the_first_target_draw():
    key = "k"
    plain, forced = random.Random(key), c.ForcedFirst(key, 2)
    assert forced.choice("abcde") == "c" and (forced.first, forced.n) == ("choice", 5)
    plain_after = [plain.choice(range(100)) for _ in range(5)]
    assert [forced.choice(range(100)) for _ in range(5)] == plain_after
    # nothing forced: the stream is random.Random's own
    a, b = random.Random(key), c.ForcedFirst(key, None)
    xs, ys = list(range(20)), list(range(20))
    a.shuffle(xs), b.shuffle(ys)
    assert xs == ys and a.randint(1, 9) == b.randint(1, 9) and a.random() == b.random()
    # a first draw that is not a target draw is recorded as such, not forced
    o = c.ForcedFirst(key, 1)
    assert o.randint(100, 899) == random.Random(key).randint(100, 899) and o.first == "other"
    # shuffle: the forced element leads, nothing is lost
    s = c.ForcedFirst(key, 4)
    zs = list(range(10))
    s.shuffle(zs)
    ref = list(range(10))
    random.Random(key).shuffle(ref)
    assert zs[0] == ref[4] and sorted(zs) == list(range(10))


def test_sweep_gate_inputs_for_book_classes_are_what_emit_writes(tmp_path):
    from malha.forge.generator import emit
    rng = c.ForcedFirst("8002:coverage:duplicate_posting:0", 5)
    with c.injected_with(rng):
        from malha.forge.generator import build_world
        w = build_world(8002, defect_classes=["duplicate_posting"])
    emit(w, tmp_path / "w")
    on_disk = tuple((tmp_path / "w" / n).read_text()
                    for n in ("ecd.txt", "efd_contrib.txt", "postings.jsonl"))
    assert c._gate_inputs(w, False)[:3] == on_disk
    assert base._plain(w["defects"]) == json.loads((tmp_path / "w" / "defects.json").read_text())


# ---- sweep: recomputed on one world, compared with what D084 measured --------
def test_j100_sweep_of_one_world_misses_exactly_the_synthetic_rows():
    p = c.sweep_one((8001, "j100_vs_i155_break", False))
    assert p["first_draw"] == "choice" and len(p["rows"]) == p["candidates"]
    w = base.build(8001, [])
    chart = base.ecd_view(base.book_texts(w)[0])["chart"]
    for r in p["rows"]:
        kind = chart[r["anchors"][0]["key"]]["ind_cta"]
        assert r["frozen_found"] == (kind == "A"), r
        assert r["proposed_found"], r
    s = c._class_summary("j100_vs_i155_break", [p])
    assert s["missed_by_frozen_gate"] == sum(
        chart[r["anchors"][0]["key"]]["ind_cta"] == "S" for r in p["rows"]) > 0
    assert s["recovered_by_frozen_plus_inv_j100_agg"] == s["injections_that_changed_something"]


def test_an_injector_without_a_target_draw_gets_replica_streams():
    p = c.sweep_one((8001, "apuracao_vs_dre", False))
    assert p["candidates"] is None and len(p["rows"]) == c.REPLICAS
    assert [r["replica"] for r in p["rows"]] == list(range(c.REPLICAS))
    assert all(r["frozen_found"] for r in p["rows"])


def test_sweep_spends_no_new_seed(art):
    assert set(c.BOOK_SEEDS) | set(c.SCAN_SEEDS) <= set(base.DESIGN_SEEDS)
    assert art["inputs"]["new_seeds_spent"] == []
    for lo, hi in ((501, 530), (601, 660), (701, 730)):
        assert not set(range(lo, hi + 1)) & (set(c.BOOK_SEEDS) | set(c.SCAN_SEEDS))


# ---- proposed ledger ---------------------------------------------------------
@pytest.mark.parametrize("seed", [13, 521, 635, 8003])
def test_proposed_ledger_changes_no_22_world(seed):
    r = c.ledger_identity_one(("x", seed, None, "overt"))
    assert r["same_books"] and r["same_defects"]


def test_proposed_ledger_subtracts_a_contra_account():
    from malha.forge.company import chart_of_accounts
    acc = chart_of_accounts()
    closing = {"1.02.01": Decimal("500.00"), "1.02.02": Decimal("120.00")}
    from malha.forge.ledger import j100_rows
    frozen = {r["cod_agl"]: r for r in j100_rows(acc, closing)}
    prop = {r["cod_agl"]: r for r in c.j100_rows_debit_positive(acc, closing)}
    nature = {a.cod_cta: a.ind_dc_default for a in acc}
    assert nature["1.02.02"] != nature["1.02"], "1.02.02 is the chart's contra account"
    assert frozen["1.02"]["vl"] == Decimal("620.00")      # the fault D084 recorded
    assert prop["1.02"]["vl"] == Decimal("380.00")
    assert prop["1.02.01"] == frozen["1.02.01"] and prop["1.02.02"] == frozen["1.02.02"]
    # an aggregate that goes negative flips its indicator, as an analytic row does
    neg = {r["cod_agl"]: r for r in c.j100_rows_debit_positive(
        acc, {"1.02.02": Decimal("120.00")})}
    assert neg["1.02"]["vl"] == Decimal("120.00") and neg["1.02"]["ind_dc"] != nature["1.02"]


def test_contra_counterfactual_is_silent_only_under_the_proposed_ledger(art):
    fz, pr = c.contra_world("frozen"), c.contra_world("proposed")
    assert fz["inv_j100_agg_findings"] and not pr["inv_j100_agg_findings"]
    assert fz["frozen_engine_l1_l2_l3_findings"] == pr["frozen_engine_l1_l2_l3_findings"] == 0
    cf = art["ledger_debit_positive_aggregates"]["contra_account_counterfactual"]
    assert cf["frozen_ledger"] == fz and cf["proposed_ledger"] == pr
    # same reading as D084's artifact for the frozen ledger
    d084 = json.loads((ROOT / "results" / "v3_design" / "seed521_design.json").read_text())
    assert (d084["aggregate_invariant"]["contra_account_counterfactual"]["aggregate_findings"]
            == fz["inv_j100_agg_findings"])


# ---- proposed no-op guard ----------------------------------------------------
def test_guard_removes_a_row_the_break_would_not_move():
    from malha.forge import defects as fx
    w = base.build(8001, [])
    live = [r for r in w["j100"] if Decimal(str(r["vl"])) != 0]
    live[0]["vl"] = Decimal("0.03")          # 0.03 * 0.91 rounds back to 0.03
    assert not c._moves(live[0]) and all(c._moves(r) for r in live[1:])
    frozen = fx._post_j100_break(copy.deepcopy(w), c._Pick(0, guard=False))
    assert Decimal(frozen["params"]["vl_doc"]) == 0          # the no-op D084 counted
    for i in range(len(live) - 1):
        d = fx._post_j100_break(copy.deepcopy(w), c._Pick(i, guard=True))
        assert Decimal(d["params"]["vl_doc"]) != 0 and d["params"]["cod_agl"] != live[0]["cod_agl"]
    for k in range(40):
        d = fx._post_j100_break(copy.deepcopy(w), c.GuardedChoice(f"g{k}"))
        assert Decimal(d["params"]["vl_doc"]) != 0


def test_guard_is_the_frozen_draw_when_no_row_is_excluded():
    from malha.forge import defects as fx
    w = base.build(8004, [])
    assert all(c._moves(r) for r in w["j100"] if Decimal(str(r["vl"])) != 0)
    for k in range(20):
        assert (fx._post_j100_break(copy.deepcopy(w), random.Random(f"s{k}"))
                == fx._post_j100_break(copy.deepcopy(w), c.GuardedChoice(f"s{k}")))


# ---- the artifact carries the readings the note cites -------------------------
def test_artifact_sweep(art):
    from malha.forge import defects as fx
    sw = art["target_coverage_sweep"]
    impl = [k for k, v in fx.REGISTRY.items() if v["implemented"]]
    assert sorted(sw["by_class"]) == sorted(impl) and sw["classes"] == len(impl)
    for cls, v in sw["by_class"].items():
        done = v["runs"] - sum(v["refused_by_injector"].values())
        assert done == v["injections_that_changed_something"] + v["changed_nothing_the_gate_reads"]
        assert (v["recovered_by_frozen_gate"] + v["missed_by_frozen_gate"]
                == v["injections_that_changed_something"])
        assert v["recovered_by_frozen_plus_inv_j100_agg"] >= v["recovered_by_frozen_gate"]
        assert len(v["missed_examples"]) == min(8, v["missed_by_frozen_gate"])
        assert (cls in sw["classes_with_a_target_the_frozen_gate_misses"]) == bool(
            v["missed_by_frozen_gate"])
    # the D084 fault is seen by the sweep, on synthetic rows only, and closed by the rule
    j = sw["by_class"]["j100_vs_i155_break"]
    assert j["missed_by_frozen_gate"] > 0
    assert j["recovered_by_frozen_plus_inv_j100_agg"] == j["injections_that_changed_something"]
    w = base.build(8001, [])
    chart = base.ecd_view(base.book_texts(w)[0])["chart"]
    assert all(chart[e["anchors"][0]["key"]]["ind_cta"] == "S" for e in j["missed_examples"])
    assert "j100_vs_i155_break" not in sw["classes_still_missed_with_inv_j100_agg"]


def test_artifact_ledger_and_guard(art):
    led = art["ledger_debit_positive_aggregates"]
    pools = led["books_under_proposed_ledger_vs_frozen"]
    assert set(pools) == set(c.LEDGER_POOLS) | {"design_8001_8060_class_draw"}
    assert led["no_world_changes"] == all(
        not p["worlds_whose_books_differ"] and not p["worlds_whose_defects_differ"]
        for p in pools.values())
    assert led["no_world_changes"] is True
    g = art["j100_noop_guard"]
    assert g["guarded_every_candidate_broken_in_turn"]["breaks_that_change_nothing"] == 0
    assert g["picks_that_change_nothing"]["guarded_candidate_list"] == 0
    a, n = g["same_stream_same_pick"]["worlds_without_such_a_row"]
    assert a == n
    d084 = json.loads((ROOT / "results" / "v3_design" / "seed521_design.json").read_text())
    rows = d084["aggregate_invariant"]["every_candidate_row_broken_in_turn"]
    assert g["candidate_rows"] == rows["candidate_rows_broken"]
    assert g["candidate_rows_the_break_would_not_move"] == rows["breaks_that_change_nothing"]


def test_artifact_names_the_frozen_sources_it_read(art):
    import hashlib
    for p, h in art["inputs"]["frozen_sources_sha256"].items():
        assert hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h, p
    assert art["inputs"]["d084_prototype_sha256"] == hashlib.sha256(
        (ROOT / "scripts" / "v3_seed521_design.py").read_bytes()).hexdigest()
