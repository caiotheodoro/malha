"""Lane `h5-semantic-statistical-deepening`: semantic/format share separation,
cost-weighted utility and cross-artifact robustness.

The analysis is committed in `results/v22_h5_semantic_utility/` and rebuilt by
`uv run python scripts/posthoc_h5_semantic_utility.py --check`. These tests read the
committed artifact, rebuild it once in memory, and hold the decision entry to the build.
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
LANE = "lane `h5-semantic-statistical-deepening`"


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


U = _load("posthoc_h5_semantic_utility")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(U.OUT.read_text())


@pytest.fixture(scope="module")
def rebuilt_outputs() -> dict[Path, str]:
    return U.outputs()


@pytest.fixture(scope="module")
def rebuilt(rebuilt_outputs) -> dict:
    return json.loads(rebuilt_outputs[U.OUT])


def test_status_inputs_and_registered_h5_are_untouched(committed):
    assert committed["status"] == "post_hoc"
    assert committed["schema"] == U.SCHEMA
    assert committed["lane"] == U.LANE
    assert "H5 as registered is unchanged" in committed["not_a_registered_reading"]
    assert "no model or provider" in committed["not_a_registered_reading"]
    for value in committed["inputs"].values():
        assert U.T.sha256_file(REPO / value["path"]) == value["sha256"], value["path"]
    stat = json.loads(U.STAT_ART.read_text())
    assert committed["registered_h5"] == stat["registered_h5"]
    assert committed["registered_h5"]["status"] == "registered (H5)"


def test_ratio_rows_are_joint_ratio_of_means_and_intervals_are_well_formed(committed):
    rows = committed["ratio_of_means_bootstrap"]
    expected = {
        "semantic_reference_to_parser",
        "semantic_reference_share_of_reference_components",
        "semantic_share_of_surface_plus_semantic_recovery",
        "surface_share_of_surface_plus_semantic_recovery",
        "semantic_net_over_gross_recall",
        "surface_net_over_gross_recall",
        "other_net_over_gross_recall",
        "false_positive_term_over_gross_recall",
        "registered_margin_over_gross_recall",
    }
    assert set(rows) == expected
    for row in rows.values():
        assert row["ratio_kind"].startswith("ratio of paired bootstrap means")
        assert row["n_resamples_defined"] + row["n_resamples_denominator_zero"] == row["n_resamples"]
        assert row["n_resamples_denominator_negative"] + row["n_resamples_denominator_positive"] == row["n_resamples_defined"]
        assert row["n_resamples_denominator_negative"] >= 0
        assert row["ci95"][0] <= row["point"] <= row["ci95"][1]
    gross_rows = [k for k in rows if k.endswith("over_gross_recall")]
    assert gross_rows
    assert len({rows[k]["n_resamples_denominator_negative"] for k in gross_rows}) == 1
    pair = rows["semantic_share_of_surface_plus_semantic_recovery"]
    comp = rows["surface_share_of_surface_plus_semantic_recovery"]
    assert abs(pair["point"] + comp["point"] - 1.0) < 1e-9


def test_share_frames_answer_different_questions_and_are_not_collapsed(committed):
    sf = committed["semantic_format_share"]
    assert sf["reference_level_status"] == "assumed, not an arm"
    assert sf["direct_difference_reading"] == "not_resolved"
    assert sf["reference_share_reading_against_one_half"] == "not_resolved"
    assert sf["observed_semantic_share_reading_against_one_half"] == "below_one_half"
    ref = sf["reference_component_ratios"]["semantic_reference_share_of_reference_components"]
    obs = sf["observed_utility_ratios"]["semantic_share_of_surface_plus_semantic_recovery"]
    assert ref["ci95"][0] < 0.5 < ref["ci95"][1]
    assert obs["ci95"][1] < 0.5
    assert "not causal shares" in committed["convention"]


def test_cost_weighted_utility_bridge_is_exact_and_matches_d242_points(committed):
    ub = committed["utility_bridge"]
    checks = ub["accounting_checks"]
    assert checks["registered_margin_minus_gross_plus_false_positive_max_abs_brl"] == 0.0
    assert checks["gross_minus_kind_terms_max_abs_brl"] == 0.0
    pts = ub["points_brl_per_world"]
    assert abs(pts["net_recall_surface_form"] + pts["net_recall_semantic"]
               + pts["net_recall_other"] - pts["gross_recall_term"]) < 1e-6
    assert abs(pts["gross_recall_term"] + pts["false_positive_term"]
               - pts["registered_margin"]) < 1e-6
    stat = json.loads(U.STAT_ART.read_text())["estimands"]["series_stats"]
    assert abs(pts["net_recall_semantic"] - stat["net_recall_semantic"]["point"]) < 1e-6
    assert abs(pts["net_recall_surface_form"] - stat["net_recall_surface_form"]["point"]) < 1e-6
    assert abs(pts["false_positive_term"] - stat["false_positive_term"]["point"]) < 1e-6


def test_robustness_ledger_reflects_the_committed_stress_artifacts(committed):
    rows = {r["id"]: r for r in committed["robustness_scorecard"]["rows"]}
    assert rows["semantic_net_positive_after_holm"]["outcome"] == "positive_after_multiplicity_frame"
    assert rows["component_ordering"]["outcome"] == "not_resolved"
    assert rows["semantic_net_interval_recipes"]["outcome"] == "stable"
    assert rows["semantic_net_bootstrap_seeds"]["outcome"] == "stable"
    assert rows["semantic_net_leave_one_world_out"]["outcome"] == "stable"
    depth = json.loads(U.DEPTH_ART.read_text())["semantic_slice_stress"]
    assert rows["semantic_slice_every_false_positive_r250"]["outcome"] == \
        depth["with_every_false_positive_charged"]["r250"]["decision"]
    assert rows["semantic_slice_every_false_positive_r1500"]["outcome"] == \
        depth["with_every_false_positive_charged"]["r1500"]["decision"]
    ia = json.loads(U.INTERACTION_ART.read_text())["semantic_repair_sweep"]["series"]["semantic_slice"]
    sweep = rows["semantic_slice_reference_level_sweep"]
    assert sweep["outcome"] == "fragile_to_reference_level"
    assert sweep["largest_rho_still_supported_direction"] == ia["largest_rho_still_supported_direction"]
    assert sweep["smallest_rho_opposite_direction"] == ia["smallest_rho_opposite_direction"]
    grid = committed["robustness_scorecard"]["semantic_slice_price_grid"]
    assert {r["id"] for r in grid} == set(depth["price_grid"])
    assert "not independent evidence" in committed["robustness_scorecard"]["what"]


def test_generated_wording_controls_have_the_bounded_statuses(committed):
    again = U.framing(committed)
    assert again == committed["wording_controls"]["sentences"]
    by = {f["id"]: f["status"] for f in again}
    assert by["semantic_gain_is_cost_weighted_positive"] == "licensed_post_hoc"
    assert by["semantic_utility_is_the_larger_share_of_observed_positive_recovery"] == "contradicted"
    assert by["one_reference_component_is_larger"] == "not_resolved"
    assert by["semantic_effect_survives_every_named_cost_or_reference_stress"] == "contradicted"
    assert by["ratio_shares_are_causal_margin_shares"] == "forbidden"
    assert by["semantic_reference_level_is_an_arm"] == "not_measured"
    assert by["posthoc_utility_analysis_is_confirmatory"] == "forbidden"
    assert all(f["safe_wording"] != "unreadable" for f in again)


def test_wording_controls_move_under_in_memory_mutations(committed):
    moved = copy.deepcopy(committed)
    row = moved["ratio_of_means_bootstrap"]["semantic_share_of_surface_plus_semantic_recovery"]
    row["point"] = 0.65
    row["ci95"] = [0.6, 0.7]
    moved["semantic_format_share"]["observed_utility_ratios"][
        "semantic_share_of_surface_plus_semantic_recovery"] = row
    moved["semantic_format_share"]["observed_semantic_share_reading_against_one_half"] = "above_one_half"
    statuses = {f["id"]: f["status"] for f in U.framing(moved)}
    assert statuses["semantic_utility_is_the_larger_share_of_observed_positive_recovery"] == "licensed_post_hoc"

    broken = copy.deepcopy(committed)
    broken["utility_bridge"]["accounting_checks"][
        "registered_margin_minus_gross_plus_false_positive_max_abs_brl"] = 1.0
    guards = {g["id"]: g["holds"] for g in U.guard_report(broken)}
    assert not guards["accounting_identity_exact"]


def test_every_guard_holds_on_the_committed_artifact(committed):
    report = U.guard_report(committed)
    assert report == committed["guards"]["report"]
    assert all(r["holds"] for r in report)
    assert {r["id"] for r in report} == {g["id"] for g in U.GUARDS}


def test_committed_outputs_are_exactly_what_the_script_writes(committed, rebuilt, rebuilt_outputs):
    assert rebuilt == committed
    assert U.OUT.read_text() == rebuilt_outputs[U.OUT]
    assert U.SUMMARY.read_text() == rebuilt_outputs[U.SUMMARY]


def test_summary_is_generated_and_carries_the_boundary(committed):
    text = U.SUMMARY.read_text()
    assert text == U.summary_md(committed)
    for needle in ("Two share questions", "not a causal share", "not independent evidence",
                   "fragile_to_reference_level", "post hoc and exploratory",
                   "assumption, not an arm"):
        assert needle in text


def test_script_and_decision_entry_do_not_transcribe_result_figures():
    src = (REPO / "scripts/posthoc_h5_semantic_utility.py").read_text()
    assert "post hoc" in src and "ratio of paired bootstrap means" in src
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in text.splitlines() if ln.startswith("## D") and LANE in ln]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    body = text[text.index(heads[0]):]
    nxt = re.search(r"\n## D\d+", body[10:])
    body = body[:nxt.start() + 10] if nxt else body
    for needle in ("post hoc", "Reversal clause", "No frozen", "not an arm",
                   "results/v22_h5_semantic_utility/h5_semantic_utility.json",
                   "scripts/posthoc_h5_semantic_utility.py", "not measured",
                   "registered H5", "ratio", "robustness", "false-positive"):
        assert needle in body, needle
    for f in U.framing(json.loads(U.OUT.read_text())):
        assert f"`{f['id']}`" in body, f["id"]
    prose = re.sub(r"`[^`]*`", "", body)
    assert not re.search(r"\d+[.,]\d+|\d\s?%|BRL\s?\d", prose)


def test_handoff_points_to_the_generated_summary():
    text = (REPO / "docs/HANDOFF.md").read_text()
    assert "results/v22_h5_semantic_utility/SUMMARY.md" in text
    assert "scripts/posthoc_h5_semantic_utility.py --check" in text
    assert "mixed rather than a blanket semantic result" in text
