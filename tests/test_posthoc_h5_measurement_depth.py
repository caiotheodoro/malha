"""Lane `scientific-measurement-depth-continuation`: H5 mechanism and revenue-scale depth.

The committed artifact is rebuilt once in memory. These tests check its arithmetic,
mechanism separation, negative-result treatment, generated claim boundary and decision
entry. They run no episode, world, model or provider.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("posthoc_h5_measurement_depth")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(M.OUT.read_text())


@pytest.fixture(scope="module")
def rebuilt_outputs() -> dict[Path, str]:
    return M.outputs()


@pytest.fixture(scope="module")
def rebuilt(rebuilt_outputs) -> dict:
    return json.loads(rebuilt_outputs[M.OUT])


def dec(x) -> Decimal:
    return Decimal(str(x))


def test_status_inputs_and_execution_boundary(committed):
    assert committed["status"] == "post_hoc"
    assert committed["evidential_status"] == "exploratory"
    assert committed["schema"] == M.SCHEMA
    assert committed["decision"] == "D306" == M.DECISION
    assert committed["lane"] == M.LANE
    assert committed["decision"] == "D306"
    assert "No registered point" in committed["not_a_registered_reading"]
    for name, value in committed["inputs"].items():
        assert M.sha256_file(REPO / value["path"]) == value["sha256"], name
    assert all(committed["execution_boundary"][key] is False for key in (
        "episode_run", "world_built", "model_or_provider_called",
        "false_positive_adjudicated", "owner_decision_made",
        "frozen_file_or_sealed_input_edited"))


def test_semantic_exposure_decomposition_is_exact_and_signed(committed):
    sem = committed["semantic_exposure_mechanism"]
    part = sem["decomposition"]["per_world_brl"]
    assert sem["decomposition"]["identity_holds"] is True
    assert (dec(part["naive_count_benchmark"])
            + dec(part["class_composition_adjustment"])
            + dec(part["within_class_selection_adjustment"])) == pytest.approx(
                dec(part["actual_agent_only_exposure"]))
    assert sum(row["agent_only_count_fixed_by_the_decomposition"]
               for row in sem["per_class"].values()) == sem["decomposition"]["agent_only_defect_count"]
    assert sem["semantic_floor_only_defect_count"] == 0
    assert sem["agent_found_counts_are_agent_only_counts"] is True
    assert dec(sem["decomposition"]["within_class_selection_adjustment_brl"]) < 0
    assert dec(sem["decomposition"]["actual_agent_only_exposure_brl"]) > 0
    assert sem["reading"]["within_class_selection_adjustment_is_negative"] is True
    assert sem["reading"]["high_value_targeting_is_supported_as_the_mechanism"] is False
    assert sem["reading"]["positive_semantic_term_remains"] is True
    assert sem["reading"]["adverse_selection_is_established"] is False
    cls = sem["per_class"]
    assert set(cls) == set(M.SEMANTIC_CLASSES)
    for row in cls.values():
        assert (dec(row["observed_agent_only_exposure_brl"])
                - dec(row["fixed_count_reference_mean_brl"])) == pytest.approx(
                    dec(row["within_class_selection_residual_brl"]))


def test_exact_fixed_count_reference_is_complete_but_not_extreme(committed):
    ref = committed["semantic_exposure_mechanism"]["fixed_count_reference_enumeration"]
    per_class = committed["semantic_exposure_mechanism"]["per_class"]
    total = 1
    for row in per_class.values():
        total *= row["reference_subsets"]
    assert ref["total_combinations"] == total
    assert ref["count_at_most_observed"] <= total
    assert ref["count_at_least_observed"] <= total
    assert ref["count_at_most_observed"] + ref["count_at_least_observed"] \
        - ref["count_equal_observed"] == total
    assert ref["counts_partition_exactly"] is True
    assert ref["share_at_most_observed"] == pytest.approx(
        ref["count_at_most_observed"] / total)
    assert ref["share_absolute_deviation_at_least_observed"] == pytest.approx(
        ref["count_absolute_deviation_at_least_observed"] / total)
    assert ref["observed_is_below_reference_mean"] is True
    assert dec(ref["observed_minus_reference_mean_brl"]) < 0
    # The negative selection residual is arithmetic, but not an extreme low draw.
    assert ref["share_at_most_observed"] > 0.05
    assert ref["share_absolute_deviation_at_least_observed"] > 0.05


def test_surface_form_term_has_no_selection_component_in_this_frame(committed):
    surface = committed["semantic_exposure_mechanism"]["surface_form_comparison"]
    assert surface["defect_class"] == "scan_cutoff_delivery"
    assert surface["agent_only_count"] == surface["defects_in_class"]
    assert surface["selection_is_possible_in_this_frame"] is False
    assert dec(surface["within_class_selection_residual_brl"]) == 0


def test_revenue_scale_control_plateau_and_extreme_downscale(committed):
    rev = committed["revenue_scale_sensitivity"]
    assert rev["scale_factors"] == ["0.01", "0.5", "1", "2"]
    h5_spec = next(x for x in json.loads(M.CONTRASTS.read_text())["contrasts"]
                   if x["hypothesis"] == "H5")
    assert rev["registered_spec_control"]["contrast_list_copy"]["pool"] == h5_spec["pool"]
    assert rev["registered_spec_control"]["matches_registered_analysis_cell"] is True
    reg = json.loads(M.REGISTERED.read_text())["hypotheses"]["H5"]
    for label, registered in (("primary", reg["primary"]),
                              ("companion", reg["companion"]["contrast"])):
        part = rev["parts"][label]
        rows = {row["revenue_scale_factor"]: row for row in part["scale_series"]}
        assert rows["1"]["point"] == pytest.approx(registered["point"])
        assert rows["1"]["ci95"] == pytest.approx(registered["ci95"])
        assert rows["0.5"]["point"] == pytest.approx(rows["1"]["point"])
        assert rows["2"]["point"] == pytest.approx(rows["1"]["point"])
        assert rows["0.01"]["point"] != pytest.approx(rows["1"]["point"])
        assert rows["0.01"]["point"] > rows["1"]["point"]
        assert part["reading"]["plateau_is_exact_for_scale_at_least_0.5"] is True
        assert part["reading"]["low_scale_point_moves"] is True
        assert all(row["decomposition_reproduces_contrast_point"] is True
                   for row in rows.values())
    assert all(row["decision"] == "supported_direction"
               for row in rev["parts"]["primary"]["scale_series"])
    assert all(row["point"] <= 0 for row in rev["parts"]["companion"]["scale_series"])
    assert rev["cross_cell_reading"]["no_tested_scale_reverses_primary_decision"] is True
    assert rev["cross_cell_reading"]["no_tested_scale_breaks_companion_point_condition"] is True


def test_revenue_movement_is_cap_arithmetic_not_presentation_or_noise(committed):
    rev = committed["revenue_scale_sensitivity"]
    source = json.loads(M.REVENUE_ART.read_text())
    assert rev["two_committed_field_context"][
        "defects_whose_exposure_differs_between_the_fields_by_design"] == {
        design: len(part["defects_whose_exposure_differs_between_the_fields"])
        for design, part in source["B_exposure"].items()}
    assert rev["two_committed_field_context"]["arms_with_committed_rows_moved_by_the_field_choice"] == sorted({
        row["arm"]
        for part in source["C_committed_rows"].values()
        for row in part["moved_rows"]})
    assert rev["cross_cell_reading"]["both_cells_have_zero_nonzero_presentation_contributions"] is True
    assert rev["cross_cell_reading"]["movement_classes_are_only_scan_value_alteration"] is True
    for part in rev["parts"].values():
        exposure = part["exposure_decomposition"]
        assert exposure["presentation_nonzero_contributions"] == 0
        assert exposure["non_substantive_classes"] == ["scan_value_alteration"]
        assert exposure["revenue_dependent_nonzero_contributions"] > 0
        scan_value = [row for row in exposure["nonzero_contributions"]
                      if row["defect_class"] == "scan_value_alteration"]
        assert scan_value
        assert all(row["pricing_basis"] == "operation_plus_autuacao" for row in scan_value)
        assert all(row["cap_threshold_revenue_scale"] is not None for row in scan_value)
        assert all(row["cap_binds_at_committed_revenue"] is False for row in scan_value)
        # Every tested upper-plateau scale is above every cap threshold in the row set;
        # the extreme 0.01 scale is below at least one companion threshold.
        assert max(row["cap_threshold_revenue_scale"] for row in scan_value) < 0.5
        substantive = [row for row in exposure["nonzero_contributions"]
                       if row["pricing_basis"] == "substantive"]
        assert substantive
        assert all(row["cap_threshold_revenue_scale"] is None for row in substantive)
    companion_thresholds = [row["cap_threshold_revenue_scale"]
                            for row in rev["parts"]["companion"]["exposure_decomposition"]["nonzero_contributions"]
                            if row["cap_threshold_revenue_scale"] is not None]
    assert any(x > 0.01 for x in companion_thresholds)


def test_negative_result_ledger_keeps_negative_and_unresolved_distinct(committed):
    rows = {row["id"]: row for row in committed["negative_result_treatment"]["ledger"]}
    assert rows["high_value_targeting_is_not_the_semantic_mechanism"]["kind"] == "negative_mechanism_result"
    assert rows["adverse_selection_is_not_established"]["kind"] == "unresolved_not_negative"
    assert rows["surface_form_term_has_no_selection_component_in_frame"]["kind"] == "mechanism_boundary"
    assert rows["revenue_plateau_is_not_universal_invariance"]["kind"] == "negative_robustness_result"
    assert rows["revenue_stress_does_not_reverse_h5_in_grid"]["kind"] == "bounded_robustness_result"
    assert "absence of the positive semantic recovery term" in \
        rows["high_value_targeting_is_not_the_semantic_mechanism"]["not_evidence_for"]
    assert "which committed revenue field is correct" in \
        rows["revenue_plateau_is_not_universal_invariance"]["not_evidence_for"]


def test_generated_claim_boundary_and_mutations(committed):
    again = M.framing(committed)
    assert again == committed["claim_boundary"]["sentences"]
    by = {row["id"]: row["status"] for row in again}
    assert by["semantic_gain_is_high_value_targeting"] == "contradicted"
    assert by["semantic_adverse_selection_is_established"] == "contradicted"
    assert by["semantic_positive_term_is_absent"] == "contradicted"
    assert by["surface_format_term_is_exposure_selection"] == "contradicted"
    assert by["h5_is_invariant_to_every_revenue_scale"] == "contradicted"
    assert by["revenue_scale_reverses_h5_in_tested_grid"] == "contradicted"
    assert by["revenue_scale_stress_decides_field_choice"] == "forbidden"
    assert by["revenue_plateau_means_revenue_is_irrelevant"] == "contradicted"
    assert by["negative_results_are_optional_caveats"] == "forbidden"
    assert by["machine_only_measurement_depth_is_confirmatory"] == "forbidden"

    moved = copy.deepcopy(committed)
    moved["semantic_exposure_mechanism"]["reading"]["within_class_selection_adjustment_is_negative"] = False
    statuses = {row["id"]: row["status"] for row in M.framing(moved)}
    assert statuses["semantic_gain_is_high_value_targeting"] == "not_resolved"

    moved = copy.deepcopy(committed)
    moved["semantic_exposure_mechanism"]["reading"]["adverse_selection_is_established"] = True
    statuses = {row["id"]: row["status"] for row in M.framing(moved)}
    assert statuses["semantic_adverse_selection_is_established"] == "not_resolved"

    moved = copy.deepcopy(committed)
    moved["revenue_scale_sensitivity"]["parts"]["primary"]["reading"]["low_scale_point_moves"] = False
    statuses = {row["id"]: row["status"] for row in M.framing(moved)}
    assert statuses["h5_is_invariant_to_every_revenue_scale"] == "not_resolved"

    moved = copy.deepcopy(committed)
    moved["revenue_scale_sensitivity"]["cross_cell_reading"]["no_tested_scale_reverses_primary_decision"] = False
    statuses = {row["id"]: row["status"] for row in M.framing(moved)}
    assert statuses["revenue_scale_reverses_h5_in_tested_grid"] == "not_resolved"


def test_every_guard_holds_and_guard_mutations_move(committed):
    report = M.guard_report(committed)
    assert report == committed["guards"]["report"]
    assert all(row["holds"] for row in report)

    broken = copy.deepcopy(committed)
    broken["semantic_exposure_mechanism"]["decomposition"]["identity_holds"] = False
    guards = {row["id"]: row["holds"] for row in M.guard_report(broken)}
    assert not guards["semantic_decomposition_identity_exact"]

    broken = copy.deepcopy(committed)
    broken["revenue_scale_sensitivity"]["parts"]["primary"]["scale_series"][0][
        "decomposition_reproduces_contrast_point"] = False
    guards = {row["id"]: row["holds"] for row in M.guard_report(broken)}
    assert not guards["revenue_decomposition_reproduces_every_scale_point"]

    broken = copy.deepcopy(committed)
    broken["execution_boundary"]["model_or_provider_called"] = True
    guards = {row["id"]: row["holds"] for row in M.guard_report(broken)}
    assert not guards["no_episode_world_model_verdict_or_owner_action"]


def test_committed_outputs_are_exactly_what_the_script_writes(committed, rebuilt, rebuilt_outputs):
    assert rebuilt == committed
    assert M.OUT.read_text() == rebuilt_outputs[M.OUT]
    assert M.SUMMARY.read_text() == rebuilt_outputs[M.SUMMARY]


def test_summary_is_generated_and_carries_claim_boundaries(committed):
    text = M.SUMMARY.read_text()
    assert text == M.summary_md(committed)
    for needle in ("not a causal randomization model", "does not support high-value targeting",
                   "does not establish adverse selection", "positive semantic term remains",
                   "zero nonzero presentation-priced differential exposure",
                   "not universal invariance", "does not decide the revenue-field owner question",
                   "post hoc and exploratory"):
        assert needle in text


def test_decision_entry_records_posthoc_addition_and_reversal():
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.index("## D306")
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    assert "scientific-measurement-depth-continuation" in entry
    assert "scripts/posthoc_h5_measurement_depth.py" in entry
    assert "POST HOC" in entry
    assert "No frozen file is edited" in entry
    assert "Reversal clause" in entry
