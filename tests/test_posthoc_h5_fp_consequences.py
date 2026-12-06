"""Lane `h5-falsepositive-scientific-deepening`: false-positive consequence lattice,
semantic/format invariance and adjudication design scale.

The analysis is committed in `results/v22_h5_fp_consequences/` and rebuilt by
`uv run python scripts/posthoc_h5_fp_consequences.py --check`. These tests read the
committed artifact, rebuild it once in memory, independently recompute small controls,
and hold the decision entry to the build. They write no verdict and run no model.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LANE = "lane `h5-falsepositive-scientific-deepening`"


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


F = _load("posthoc_h5_fp_consequences")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(F.OUT.read_text())


@pytest.fixture(scope="module")
def rebuilt_outputs() -> dict[Path, str]:
    return F.outputs()


@pytest.fixture(scope="module")
def rebuilt(rebuilt_outputs) -> dict:
    return json.loads(rebuilt_outputs[F.OUT])


def test_status_inputs_and_no_verdict_boundary(committed):
    assert committed["status"] == "post_hoc"
    assert committed["evidential_status"] == "exploratory"
    assert committed["schema"] == F.SCHEMA
    assert committed["lane"] == F.LANE
    assert "H5 as registered is unchanged" in committed["not_a_registered_reading"]
    assert "no false-positive verdict" in committed["not_a_registered_reading"]
    for value in committed["inputs"].values():
        assert F.T.sha256_file(REPO / value["path"]) == value["sha256"], value["path"]
    assert committed["hand_audit"]["status"] == "not_done"
    assert committed["hand_audit"]["n_verdicts"] == 0


def test_population_matches_committed_rows_and_kind_boundary():
    rows = [json.loads(ln) for ln in F.FP_POPULATION.read_text().splitlines() if ln.strip()]
    art = json.loads(F.OUT.read_text())
    cell = f"{art['cell']['pool']}|{art['cell']['noise']}|{art['cell']['agent']}"
    cell_rows = [r for r in rows if r["cell"] == cell and r["category"] != F.INHERITED]
    by_cat = Counter(r["category"] for r in cell_rows)
    by_kind = Counter(F.H.kind_of(r["claimed_class"]) for r in cell_rows)
    assert art["population"]["agent_originated"] == len(cell_rows)
    assert {r["category"]: r["agent_originated_count"] for r in art["population"]["by_category"]} == dict(by_cat)
    assert {r["kind"]: r["agent_originated_claimed_count"]
            for r in art["population"]["by_claimed_kind"]} == {
                kind: by_kind.get(kind, 0) for kind in ("surface_form", "semantic", "other")}
    assert by_kind["surface_form"] == 0
    assert sum(by_cat.values()) == len(cell_rows)
    for row in art["population"]["by_category"]:
        assert row["sampled"] <= row["agent_originated_count"]
        expected = float(F.T.PRIMARY_REWORK) * row["agent_originated_count"] / art["cell"]["n_worlds"]
        assert row["maximum_one_sided_uplift_brl_per_world"] == pytest.approx(expected)


def test_lattice_is_exhaustive_and_endpoints_reproduce_the_uniform_bound(committed):
    rows = committed["scenario_lattice"]["rows"]
    assert len(rows) == 2 ** len(F.CATEGORIES)
    subsets = {tuple(r["forgiven_categories"]) for r in rows}
    assert subsets == set(F.subset_masks(F.CATEGORIES))
    controls = committed["scenario_lattice"]["endpoint_controls"]
    assert all(controls.values())
    fp = json.loads(F.FP_AUDIT.read_text())["forgiven_contrasts"]["H5"]["steps"]
    assert rows[0]["point"] == pytest.approx(fp[0]["point"])
    assert rows[0]["ci95"] == fp[0]["ci95"]
    assert rows[-1]["point"] == pytest.approx(fp[-1]["point"])
    assert rows[-1]["ci95"] == fp[-1]["ci95"]
    assert all(r["decision_same_as_registered"] for r in rows)
    assert all(r["uplift_brl_per_world_from_registered_scoring"] >= 0 for r in rows)


def test_partial_selection_robustness_is_arithmetic_not_truth(committed):
    rob = committed["scenario_lattice"]["partial_selection_robustness"]
    n_worlds = committed["cell"]["n_worlds"]
    n_items = committed["population"]["agent_originated"]
    assert rob["per_item_mean_uplift_brl_per_world"] == pytest.approx(float(F.T.PRIMARY_REWORK) / n_worlds)
    assert rob["maximum_total_uplift_brl_per_world"] == pytest.approx(
        float(F.T.PRIMARY_REWORK) * n_items / n_worlds)
    assert rob["minimum_total_uplift_brl_per_world"] == 0.0
    assert rob["per_world_uplift_nonnegative"] is True
    assert rob["shared_bootstrap_draw_cannot_fall_below_registered_scoring"] is True
    assert rob["decision_reversal_possible_within_frame"] is False
    assert "not a statement about truth" in rob["what"]


def test_forgiveness_moves_only_the_false_positive_term(committed):
    stat = json.loads(F.H5_STATISTICAL.read_text())["estimands"]["series_stats"]
    sem = committed["semantic_format_invariance"]
    for key in ("net_recall_surface_form", "net_recall_semantic", "net_recall_other", "gross_recall_term"):
        assert sem["unchanged_points_brl_per_world"][key] == pytest.approx(stat[key]["point"])
    base_fp = stat["false_positive_term"]["point"]
    assert sem["false_positive_term_base_point"] == pytest.approx(base_fp)
    for row in committed["scenario_lattice"]["rows"]:
        assert row["recall_terms_changed"] is False
        shift = row["false_positive_term_point_after"] - sem["false_positive_term_base_point"]
        assert shift == pytest.approx(row["uplift_brl_per_world_from_registered_scoring"])
    full = committed["scenario_lattice"]["rows"][-1]
    assert full["false_positive_term_point_after"] == pytest.approx(0.0)


def test_semantic_utility_shares_are_copied_as_invariant_committed_evidence(committed):
    util = json.loads(F.H5_SEMANTIC_UTILITY.read_text())
    got = committed["semantic_format_invariance"]["unchanged_utility_ratios"]
    for key in ("semantic_share_of_surface_plus_semantic_recovery",
                "surface_share_of_surface_plus_semantic_recovery"):
        assert got[key] == util["ratio_of_means_bootstrap"][key]
    assert (got["semantic_share_of_surface_plus_semantic_recovery"]["point"]
            + got["surface_share_of_surface_plus_semantic_recovery"]["point"]) == pytest.approx(1.0)
    assert committed["semantic_format_invariance"]["semantic_reference_level_status"] == "assumed, not an arm"


def test_adjudication_design_precision_is_recomputed_from_strata(committed):
    design = committed["adjudication_design_precision"]
    total = design["n_agent_originated_population"]
    variance = 0.0
    for row in design["strata"].values():
        n_pop = row["population"]
        n_samp = row["sampled"]
        within = (0.25 / n_samp) * max(0.0, 1.0 - n_samp / n_pop) if n_samp else 0.25
        assert row["worst_case_within_stratum_sd_at_one_half"] == pytest.approx(math.sqrt(within))
        assert row["weight_in_agent_originated_population"] == pytest.approx(n_pop / total)
        variance += (n_pop / total) ** 2 * within
    assert design["worst_case_uphold_share_sd_at_one_half"] == pytest.approx(math.sqrt(variance))
    scale = float(F.T.PRIMARY_REWORK) * total / committed["cell"]["n_worlds"]
    assert design["brl_per_world_for_unit_uphold_share"] == pytest.approx(scale)
    assert design["same_scale_times_worst_case_sd"] == pytest.approx(scale * math.sqrt(variance))
    assert design["reliability_rows_are_not_extra_primary_observations"] is True
    assert "not an inferred uphold rate" in design["what"]


def test_generated_wording_controls_have_the_bounded_statuses(committed):
    again = F.framing(committed)
    assert again == committed["wording_controls"]["sentences"]
    by = {f["id"]: f["status"] for f in again}
    assert by["false_positive_adjudication_can_reverse_h5_direction"] == "contradicted"
    assert by["false_positive_adjudication_moves_semantic_format_split"] == "contradicted"
    assert by["semantic_claimed_false_positives_are_semantic_recall_evidence"] == "forbidden"
    assert by["surface_format_class_dominates_h5_false_positive_burden"] == "contradicted"
    assert by["category_scenario_lattice_measures_truth"] == "forbidden"
    assert by["sample_design_estimates_an_uphold_rate"] == "not_measured"
    assert by["inherited_prepass_false_positives_are_agent_originated"] == "contradicted"
    assert by["posthoc_fp_consequence_analysis_is_confirmatory"] == "forbidden"


def test_wording_and_guards_move_under_in_memory_mutations(committed):
    moved = copy.deepcopy(committed)
    moved["scenario_lattice"]["rows"][0]["decision_same_as_registered"] = False
    statuses = {f["id"]: f["status"] for f in F.framing(moved)}
    assert statuses["false_positive_adjudication_can_reverse_h5_direction"] == "not_resolved"

    broken = copy.deepcopy(committed)
    broken["scenario_lattice"]["rows"][1]["false_positive_term_shift_equals_margin_uplift"] = False
    guards = {g["id"]: g["holds"] for g in F.guard_report(broken)}
    assert not guards["forgiveness_moves_rework_not_recall"]

    verdicts = copy.deepcopy(committed)
    verdicts["hand_audit"]["n_verdicts"] = 1
    guards = {g["id"]: g["holds"] for g in F.guard_report(verdicts)}
    assert not guards["no_human_verdict_or_truth_fabricated"]


def test_every_guard_holds_on_the_committed_artifact(committed):
    report = F.guard_report(committed)
    assert report == committed["guards"]["report"]
    assert all(r["holds"] for r in report)


def test_committed_outputs_are_exactly_what_the_script_writes(committed, rebuilt, rebuilt_outputs):
    assert rebuilt == committed
    assert F.OUT.read_text() == rebuilt_outputs[F.OUT]
    assert F.SUMMARY.read_text() == rebuilt_outputs[F.SUMMARY]


def test_summary_is_generated_and_carries_negative_result_and_limits(committed):
    text = F.SUMMARY.read_text()
    assert text == F.summary_md(committed)
    for needle in ("negative robustness result", "not a verdict", "cannot move",
                   "not semantic recall evidence", "not an inferred uphold rate",
                   "post hoc and exploratory", "assumed, not an arm"):
        assert needle in text


def test_script_and_decision_entry_do_not_transcribe_result_figures():
    src = (REPO / "scripts/posthoc_h5_fp_consequences.py").read_text()
    assert "post hoc" in src and "not a measurement" in src and "no model or provider" in src
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in text.splitlines() if ln.startswith("## D") and LANE in ln]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    body = text[text.index(heads[0]):]
    nxt = re.search(r"\n## D\d+", body[10:])
    body = body[:nxt.start() + 10] if nxt else body
    body_flat = re.sub(r"\s+", " ", body)
    for needle in ("post hoc", "Reversal clause", "No frozen", "not a step",
                   "results/v22_h5_fp_consequences/h5_fp_consequences.json",
                   "scripts/posthoc_h5_fp_consequences.py", "negative result",
                   "semantic/format", "false-positive", "design scale", "not measured"):
        assert needle in body_flat, needle
    for needle in ("mechanical agent-originated categories", "truth measurement",
                   "confirmatory status", "rework-only adjudication"):
        assert needle in body_flat, needle
    prose = re.sub(r"`[^`]*`", "", body)
    assert not re.search(r"\d+[.,]\d+|\d\s?%|BRL\s?\d", prose)


def test_handoff_points_to_the_generated_summary():
    text = (REPO / "docs/HANDOFF.md").read_text()
    assert "results/v22_h5_fp_consequences/SUMMARY.md" in text
    assert "scripts/posthoc_h5_fp_consequences.py --check" in text
    assert "design scale rather than an uphold rate" in text
