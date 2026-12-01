"""Gen 3.0 design prototype (D084): the proposed aggregate-row invariant and
the proposed per-injector streams, checked against the frozen tree.

Nothing under src/ is patched on disk. The tests pin (a) that the prototype
differs from the frozen code only where it says it does, (b) the
counterfactuals the design note relies on, recomputed here on a few worlds,
and (c) that the committed artifact carries the readings the note cites.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "results" / "v3_design" / "seed521_design.json"

_spec = importlib.util.spec_from_file_location(
    "v3_seed521_design", ROOT / "scripts" / "v3_seed521_design.py")
m = importlib.util.module_from_spec(_spec)
sys.modules["v3_seed521_design"] = m
_spec.loader.exec_module(m)


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


# ---- the prototype differs from the frozen code only where it says ---------
def test_frozen_modules_are_left_as_found():
    import malha.forge.defects as fx
    import malha.forge.generator as gen
    before = (gen.inject, dict(fx.INJECTORS), dict(fx.POST_INJECTORS))
    m.build(8001, None, "per_class", edit=("unbalanced_entry", "leading"))
    m.build(8001, ["j100_vs_i155_break"], "shared_mirror",
            edit=("j100_vs_i155_break", "trailing"))
    assert (gen.inject, dict(fx.INJECTORS), dict(fx.POST_INJECTORS)) == before


@pytest.mark.parametrize("seed", [13, 521, 635, 8003])
def test_orchestrator_fed_the_shared_stream_is_the_frozen_inject(seed):
    a, b = m.build(seed, None, "frozen"), m.build(seed, None, "shared_mirror")
    assert m._plain(a["defects"]) == m._plain(b["defects"])
    assert m.book_texts(a) == m.book_texts(b)


def test_book_texts_are_what_emit_writes(tmp_path):
    from malha.forge.generator import emit
    w = m.build(8002, ["layout_violation", "control_total_forgery", "j100_vs_i155_break"])
    emit(w, tmp_path / "w")
    on_disk = tuple((tmp_path / "w" / n).read_text()
                    for n in ("ecd.txt", "efd_contrib.txt", "postings.jsonl"))
    assert m.book_texts(w) == on_disk


def test_frozen_sources_are_the_ones_the_artifact_was_built_on(art):
    import hashlib
    for rel, digest in art["inputs"]["frozen_sources_sha256"].items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == digest, rel


# ---- aggregate-row invariant ------------------------------------------------
def test_seed_521_missed_by_the_frozen_oracle_recovered_by_the_proposed_one(art):
    row = m.gate_world((521, None, "overt", "frozen"))
    assert row["frozen_missed"] == ["j100_vs_i155_break"]
    assert row["proposed_missed"] == []
    (j,) = row["j100_defects"]
    assert j["account_kind"] == "S"
    assert j["rules_citing_the_row"] == [m.RULE_AGG]
    assert j["aggregate_gap_equals_vl_doc"] is True
    assert row["n_j100_findings"] == 1 and not row["j100_findings_not_on_an_injected_row"]
    pool = art["aggregate_invariant"]["gates"]["legacy_seeds_501_530_gen22_class_draw"]
    assert pool["focus_seed"] == row


@pytest.mark.parametrize("seed", [635, 647])
def test_the_two_confirmatory_misses_of_d054(seed):
    design = {r["seed"]: r for r in m._design_rows("confirmatory_601_660")}[seed]
    row = m.gate_world((seed, design["defect_classes"], "overt", "frozen"))
    assert row["frozen_missed"] == ["j100_vs_i155_break"]
    assert row["proposed_missed"] == []
    assert [j["rules_citing_the_row"] for j in row["j100_defects"]] == [[m.RULE_AGG]]


def test_every_candidate_row_of_one_world():
    """The frozen invariant cites a broken row iff it is analytic; the pair
    cites every broken row, once, and the gap is the injected amount."""
    rows = [r for r in m.forced_rows_one(8001)["rows"] if not r["noop"]]
    assert {r["kind"] for r in rows} == {"A", "S"}
    for r in rows:
        assert r["frozen_cites_row"] == (r["kind"] == "A"), r
        assert r["proposed_cites_row"] and r["findings"] == 1 and r["gap_ok"], r


def test_silent_on_a_defect_free_world_and_on_other_classes():
    assert m.silent_one((8004, []))["aggregate_findings"] == 0
    for cls in ("unbalanced_entry", "duplicate_posting", "coa_referencial_gap",
                "transitoria_parking", "nfe_value_mismatch"):
        assert m.silent_one((8004, [cls]))["aggregate_findings"] == 0, cls


def test_leaf_break_is_not_reported_twice():
    """Reference is I155, not the J100 rows below: an analytic-row break must
    not also fire on the aggregates above it."""
    import copy

    from malha.forge import defects as fx
    base = m.build(8005, [])
    i = next(i for i, r in enumerate(x for x in base["j100"] if Decimal(str(x["vl"])) != 0)
             if r["nivel"] == 3)
    w = copy.deepcopy(base)
    w["defects"] = [fx._post_j100_break(w, m.PickIndex(i))]
    assert m.aggregate_findings(m.book_texts(w)[0]) == []


def test_contra_account_counterfactual_is_a_generator_problem_not_a_defect(art):
    """A legitimate depreciation entry makes the 2.2 aggregate rows disagree
    with I155. The 2.2 economy posts none, so no pool world is affected; the
    reading is kept so the invariant is not adopted without the ledger fix."""
    got = m.contra_account()
    assert got == art["aggregate_invariant"]["contra_account_counterfactual"]
    assert got["frozen_l1_l2_l3_findings"] == 0
    assert sorted(f["key"] for f in got["aggregate_findings"]) == ["1", "1.02"]


def test_artifact_gates(art):
    g = art["aggregate_invariant"]["gates"]
    assert g["legacy_seeds_501_530_gen22_class_draw"]["frozen_oracle"]["failing_seeds"] == [521]
    assert g["confirmatory_601_660"]["frozen_oracle"]["failing_seeds"] == [635, 647]
    assert g["subtle_701_730"]["frozen_oracle"]["failing_seeds"] == []
    for name in ("confirmatory_601_660", "subtle_701_730"):
        assert g[name]["frozen_gate_equals_committed_clean_gate_per_world"] is True
    for name, pool in g.items():
        assert pool["proposed_oracle"]["failing_seeds"] == [], name
        assert pool["proposed_oracle"]["defects_found"] == pool["defects_total"], name
        assert pool["j100_findings_not_on_an_injected_row"] == 0, name
        assert pool["j100_defects_cited_by_exactly_one_rule"] == pool["j100_defects"], name
        assert pool["j100_findings_in_pool"] == pool["j100_defects"], name
        assert pool["worlds_with_unread_j100_rows"] == [], name
        for d in pool["j100_defects_on_synthetic_rows"]:
            assert d["aggregate_gap_equals_vl_doc"] is True


def test_artifact_rows_and_silence(art):
    a = art["aggregate_invariant"]
    f = a["every_candidate_row_broken_in_turn"]
    s, an = f["synthetic_rows"], f["analytic_rows"]
    assert s["breaks"] > 0 and an["breaks"] > 0
    assert s["cited_by_frozen_oracle"] == 0
    assert an["cited_by_frozen_oracle"] == an["breaks"]
    for cell in (s, an):
        assert cell["cited_by_proposed_oracle"] == cell["breaks"]
        assert cell["with_exactly_one_j100_finding"] == cell["breaks"]
    assert f["aggregate_gap_equals_injected_amount_on_every_aggregate_finding"] is True
    sil = a["silence"]
    assert sil["defect_free_worlds"]["aggregate_findings"] == 0
    assert sil["defect_free_worlds"]["worlds_with_unread_j100_rows"] == 0
    assert sil["each_other_class_alone"]["aggregate_findings"] == 0


# ---- per-injector streams ---------------------------------------------------
def test_streams_are_keyed_by_seed_class_and_occurrence():
    draws = {k: m.class_stream(*k).random()
             for k in [(1, "a", 0), (1, "a", 1), (1, "b", 0), (2, "a", 0)]}
    assert len(set(draws.values())) == 4
    assert m.class_stream(1, "a", 0).random() == draws[(1, "a", 0)]
    assert m.class_draw_stream(1).random() != m.class_draw_stream(2).random()


@pytest.mark.parametrize("seed", [521, 8006, 8007])
def test_a_trailing_draw_in_one_injector_moves_no_other_class(seed):
    classes = [d["defect_class"] for d in m.build(seed, None, "frozen")["defects"]]
    classes = sorted(set(classes) | {"unbalanced_entry", "j100_vs_i155_break"},
                     key=lambda c: (c == "j100_vs_i155_break", c))
    base = m._by_class(m.build(seed, classes, "per_class")["defects"])
    for cls in classes:
        got = m._by_class(m.build(seed, classes, "per_class",
                                  edit=(cls, "trailing"))["defects"])
        assert got == base, cls


def test_one_seed_agrees_with_the_artifact_and_is_deterministic():
    a, b = m.streams_one(8008), m.streams_one(8008)
    assert a == b and a["mirror_equals_frozen"] and a["per_class_deterministic"]


def test_artifact_streams(art):
    s = art["per_class_streams"]
    eq = s["orchestrator_fed_the_shared_stream_equals_frozen_inject"]
    assert eq["equal"] == eq["seeds"]
    det = s["per_class_same_seed_same_books"]
    assert det["equal"] == det["seeds"]
    trailing = s["one_injector_takes_one_more_draw_after_its_work"]
    assert trailing["per_class_streams"]["moved"] == 0
    assert trailing["per_class_streams"]["other_class_defects_compared"] > 0
    assert trailing["shared_stream"]["moved"] > 0
    # what the scheme does NOT buy is kept in the artifact, whatever it reads
    for key in ("one_injector_takes_one_more_draw_before_its_work",
                "one_class_removed_from_the_list"):
        for mode in ("shared_stream", "per_class_streams"):
            assert s[key][mode]["other_class_defects_compared"] > 0
    f = s["focus_seed_521"]
    assert f["shared_stream"]["j100_row"] == "1"
    assert f["per_class_streams"]["j100_row"] == f["per_class_streams"]["j100_row_after_edit"]


def test_design_seed_range_is_disjoint_from_every_measured_pool(art):
    lo, hi = art["inputs"]["design_seed_range_spent"]
    used = set(range(501, 531)) | set(range(601, 661)) | set(range(701, 731)) | {7, 13, 42, 999}
    assert not used & set(range(lo, hi + 1))
