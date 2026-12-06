"""Lane `h5-semantic-statistical-deepening-retry`: interval, cost and multiplicity
sensitivity of the H5 decomposition, with generated wording controls.

The analysis is committed in `results/v22_h5_statistical/h5_statistical.json` and rebuilt
by `make h5-statistical-check`. These tests read the committed artifact, recompute its
wording controls, guards and mutations in memory, and hold the decision entry to the build.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LANE = "lane `h5-semantic-statistical-deepening-retry`"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


S = _load("posthoc_h5_statistical")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(S.OUT.read_text())


def test_status_inputs_and_registered_h5_are_untouched(art):
    assert art["status"] == "post_hoc" and art["schema"] == S.SCHEMA
    assert art["lane"] == S.LANE
    assert "H5 as registered is unchanged" in art["not_a_registered_reading"]
    for v in art["inputs"].values():
        assert S.T.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    h5 = reg["hypotheses"]["H5"]
    assert art["registered_h5"]["ci95"] == h5["primary"]["ci95"]
    assert abs(art["registered_h5"]["point"] - h5["primary"]["point"]) < 1e-6
    assert art["registered_h5"]["decision"] == h5["decision_primary"]
    assert art["registered_h5"]["status"] == "registered (H5)"


def test_components_are_the_committed_d150_and_interaction_terms(art):
    cf = json.loads(S.C.OUT.read_text())["normalisation_only"]["decomposition"]["terms"]
    ia = json.loads(S.INTERACTION_ART.read_text())["factorial"]["components"]["terms"]
    st = art["estimands"]["series_stats"]
    assert st["registered_margin"]["ci95"] == cf["registered_margin"]["ci95"]
    assert st["parser_term"]["ci95"] == cf["parser_term"]["ci95"]
    assert st["residual_after_date_repair"]["ci95"] == cf["residual"]["ci95"]
    assert st["semantic_lexicon_component"]["ci95"] == ia["semantic_lexicon"]["ci95"]
    assert st["remainder_after_both_reference_levels"]["ci95"] == ia["remainder"]["ci95"]
    diff = st["parser_minus_semantic_component"]
    assert abs(diff["point"] - (st["parser_term"]["point"]
                                - st["semantic_lexicon_component"]["point"])) < 1e-6


def test_exact_cost_accounting_and_break_even_ratio(art):
    cw = art["cost_weighted_interpretation"]
    assert cw["exact_accounting"]["max_absolute_error_brl"] == 0.0
    assert cw["exact_accounting"]["n_worlds_checked"] == art["cell"]["n_worlds"] > 0
    fp = cw["false_positive_break_even"]
    assert fp["primary_rework_brl"] == float(S.T.PRIMARY_REWORK)
    assert fp["mean_excess_agent_false_positives_per_world"] > 0
    assert fp["mean_gross_recall_term_per_world"] > 0
    assert abs(fp["point"] - (fp["mean_gross_recall_term_per_world"]
                              / fp["mean_excess_agent_false_positives_per_world"])) < 1e-6
    assert fp["ci95"][0] > fp["primary_rework_brl"]
    assert fp["n_resamples"] == S.B.N_RESAMPLES
    assert fp["n_resamples_denominator_not_positive"] == 0
    assert cw["false_positives"]["agent"] > cw["false_positives"]["floor"]


def test_semantic_vs_format_is_cost_weighted_and_the_larger_component_is_not_resolved(art):
    st = art["estimands"]["series_stats"]
    assert st["parser_term"]["reading_by_interval"]["percentile"] == "above_zero"
    assert st["semantic_lexicon_component"]["reading_by_interval"]["percentile"] == "above_zero"
    assert st["parser_minus_semantic_component"]["reading_by_interval"]["percentile"] == "not_resolved"
    lo, hi = st["parser_minus_semantic_component"]["ci95"]
    assert lo < 0 < hi
    assert st["net_recall_semantic"]["reading_by_interval"]["percentile"] == "above_zero"
    assert st["net_recall_semantic"]["point"] > 0
    assert art["semantic_vs_format"]["reference_level_status"] == "assumed, not an arm"
    assert "not an arm" in art["estimands"]["definitions"]["semantic_lexicon_component"]


def test_interval_sensitivity_structure_and_stable_readings(art):
    sens = art["interval_sensitivity"]
    for name in ("registered_margin", "parser_term", "semantic_lexicon_component",
                 "parser_minus_semantic_component", "net_recall_semantic"):
        assert sens["methods"][name]["all_three_agree"]
        loo = sens["leave_one_world_out"][name]
        assert loo["n_deletions"] == art["cell"]["n_worlds"]
        assert loo["n_deletions_whose_reading_differs_from_full"] == 0
        assert len(loo["deletions"]) == loo["n_deletions"]
        assert all(r["n_resamples"] == S.SENSITIVITY_RESAMPLES for r in loo["deletions"])
        seed = sens["bootstrap_seed_sensitivity"][name]
        assert seed["all_seeds_agree"]
        assert [r["seed_offset"] for r in seed["rows"]] == list(S.SEED_OFFSETS)
    # A deliberately visible counterexample: the negative other-classes term is world-dependent.
    other = sens["leave_one_world_out"]["net_recall_other"]
    assert other["n_deletions_whose_reading_differs_from_full"] > 0
    assert sum(other["decision_counts"].values()) == other["n_deletions"]


def test_statistic_sensitivity_shows_mean_permutation_and_sign_test_are_not_interchangeable(art):
    rows = art["statistic_sensitivity"]["rows"]
    reg = rows["registered_margin"]
    assert reg["percentile_zero_reading"] == "above_zero"
    assert reg["sign_flip_permutation_below_alpha"]
    assert not reg["sign_test_below_alpha"]
    assert reg["worlds_positive"] > 0 and reg["worlds_negative"] > 0
    other = rows["net_recall_other"]
    assert other["percentile_zero_reading"] == "below_zero"
    assert not other["sign_flip_permutation_below_alpha"]
    assert not other["sign_test_below_alpha"]
    for row in rows.values():
        assert row["worlds_positive"] + row["worlds_negative"] + row["worlds_tied"] == art["cell"]["n_worlds"]


def test_multiple_comparison_frame_excludes_the_registered_endpoint_and_adjusts(art):
    mc = art["multiple_comparison_frame"]
    assert mc["registered_margin_in_family"] is False
    assert mc["n_comparisons"] == len(mc["rows"]) == len(S.multiplicity_rows_for_paths())
    assert [r["id"] for r in mc["rows"]] == [x[0] for x in S.multiplicity_rows_for_paths()]
    assert "registered_margin" not in {r["term"] for r in mc["rows"]}
    for r in mc["rows"]:
        assert 0 <= r["perm_p_raw"] <= r["perm_p_holm"] <= 1
        assert 0 <= r["perm_q_bh"] <= 1
        assert r["raw_below_alpha"] == (r["perm_p_raw"] < mc["alpha"])
        assert r["holm_below_alpha"] == (r["perm_p_holm"] < mc["alpha"])
    by = {r["id"]: r for r in mc["rows"]}
    assert by["semantic_net_recall_vs_zero"]["holm_below_alpha"]
    assert by["false_positive_term_vs_zero"]["holm_below_alpha"]
    assert not by["parser_minus_semantic_component_vs_zero"]["holm_below_alpha"]
    # Holm is monotone in the sorted raw p-values.
    ordered = sorted(mc["rows"], key=lambda r: r["perm_p_raw"])
    adj = [r["perm_p_holm"] for r in ordered]
    assert adj == sorted(adj)


def test_generated_wording_is_recomputed_and_has_the_declared_statuses(art):
    again = S.framing(art)
    assert again == art["generated_wording_controls"]["sentences"]
    assert {f["id"] for f in again} == set(S.DECLARED)
    for f in again:
        assert f["status"] in S.STATUSES and f["status"] == f["declared"], f["id"]
        assert f["safe_wording"] != "unreadable"
    by = {f["id"]: f["status"] for f in again}
    assert by["both_parser_and_semantic_components_are_positive"] == "licensed_post_hoc"
    assert by["the_larger_component_is_resolved"] == "not_resolved"
    assert by["false_positive_cost_erases_the_margin"] == "contradicted"
    assert by["interval_permutation_and_sign_tests_are_interchangeable"] == "contradicted"
    assert by["posthoc_comparisons_are_confirmatory"] == "forbidden"
    assert by["agent_beats_a_semantically_repaired_floor"] == "not_measured"


def test_every_guard_holds_and_an_unreadable_field_is_a_guard_that_does_not_hold(art):
    rep = S.guard_report(art)
    assert rep == art["guards"]["report"]
    assert all(r["holds"] for r in rep)
    assert {r["kind"] for r in rep} <= set(S.GUARD_KINDS)
    empty = S.guard_report({})
    assert not any(r["holds"] for r in empty)
    assert all(f["status"] == "unreadable" for f in S.framing({})
               if f["id"] not in {"break_even_false_positive_price_is_causal",
                                  "posthoc_comparisons_are_confirmatory",
                                  "agent_beats_a_semantically_repaired_floor"})
    text = S.guard_failure_text(empty)
    assert text.startswith("prose guard: ") and "new dated entry" in text


def test_every_mutation_is_the_committed_one_and_as_declared(art):
    base = {k: v for k, v in art.items() if k != "guard_sensitivity"}
    again = json.loads(S.P._json(S.sensitivity(copy.deepcopy(base))))
    assert again == art["guard_sensitivity"]
    gs = art["guard_sensitivity"]
    assert gs["every_mutation_as_declared"] and gs["expectations_declared_after_the_first_build"]
    assert gs["guards_without_a_single_field_mutation_that_stops_them"] == []
    for r in gs["mutations"]:
        if r["group"] == "tolerated":
            assert r["outcome"] == "accepted" and not r["sentences_whose_status_changes"]
        else:
            assert r["outcome"] == "requires_rewording", r["id"]


def test_committed_outputs_are_what_the_script_writes(art):
    outs = S.outputs()
    assert json.loads(outs[S.OUT]) == art
    assert S.SUMMARY.read_text() == outs[S.SUMMARY]
    assert S.OUT.read_text() == outs[S.OUT]


def test_summary_is_the_artifact_rendered(art):
    assert S.SUMMARY.read_text() == S.summary_md(art)
    assert S.SUMMARY.read_text().startswith("# POST HOC")
    for needle in ("not a causal price", "not interchangeable", "post hoc and exploratory",
                   "assumption, not an arm"):
        assert needle in S.SUMMARY.read_text()


def test_script_types_no_result_figure():
    src = (REPO / "scripts/posthoc_h5_statistical.py").read_text()
    code = re.sub(r'"""(?s:.*?)"""', "", src, count=1)
    allowed = {"0.0", "0.025", "0.05", "0.90", "0.95", "0.975", "0.99", "1.0", "2.0"}
    found = set(re.findall(r"(?<![\w.])\d+\.\d+(?![\w.])|\d+e-\d+", code))
    assert found <= allowed, found - allowed


def test_decision_entry_is_post_hoc_and_carries_no_result_figure():
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in text.splitlines() if ln.startswith("## D") and LANE in ln]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    body = text[text.index(heads[0]):]
    nxt = re.search(r"\n## D\d+", body[10:])
    body = body[:nxt.start() + 10] if nxt else body
    for needle in ("post hoc", "Reversal clause", "No frozen", "not an arm",
                   "results/v22_h5_statistical/h5_statistical.json",
                   "scripts/posthoc_h5_statistical.py", "not measured",
                   "registered H5", "requires rewording", "multiplicity",
                   "false-positive", "interval"):
        assert needle in body, needle
    for f in S.FRAMING:
        assert f"`{f['id']}`" in body, f["id"]
    for g in S.GUARDS:
        assert f"`{g['id']}`" in body, g["id"]
    prose = re.sub(r"`[^`]*`", "", body)
    assert not re.search(r"\d+[.,]\d+|\d\s?%|BRL\s?\d", prose)


def test_makefile_and_handoff_name_the_targets():
    mk = (REPO / "Makefile").read_text()
    assert "\nh5-statistical:" in mk and "\nh5-statistical-check:" in mk
    assert "scripts/posthoc_h5_statistical.py --check" in mk
    assert "h5-statistical-check" in (REPO / "docs/HANDOFF.md").read_text()
