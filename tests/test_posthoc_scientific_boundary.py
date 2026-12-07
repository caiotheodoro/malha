"""Lane `scientific-depth-negative-result-continuation`: cross-domain scientific boundary.

The analysis is committed in `results/v22_scientific_boundary/` and rebuilt by
`uv run python scripts/posthoc_scientific_boundary.py --check`. These tests read the
committed artifact, rebuild it once in memory, independently exercise the mechanism and
framing mutations, and hold the decision entry to the build. They run no model.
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
LANE = "lane `scientific-depth-negative-result-continuation`"


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


B = _load("posthoc_scientific_boundary")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(B.OUT.read_text())


@pytest.fixture(scope="module")
def rebuilt_outputs() -> dict[Path, str]:
    return B.outputs()


@pytest.fixture(scope="module")
def rebuilt(rebuilt_outputs) -> dict:
    return json.loads(rebuilt_outputs[B.OUT])


def test_status_inputs_and_execution_boundary(committed):
    assert committed["status"] == "post_hoc"
    assert committed["evidential_status"] == "exploratory"
    assert committed["schema"] == B.SCHEMA
    assert committed["lane"] == B.LANE
    assert "No registered point" in committed["not_a_registered_reading"]
    for name, value in committed["inputs"].items():
        assert B.sha256_file(REPO / value["path"]) == value["sha256"], name
    assert all(committed["execution_boundary"][key] is False for key in (
        "episode_run", "world_built", "model_or_provider_called",
        "false_positive_adjudicated", "owner_decision_made",
        "frozen_file_or_sealed_input_edited"))


def test_h5_companion_control_and_oracle_exclusion_are_posthoc_stress(committed):
    h5 = committed["h5_companion_oracle_sensitivity"]
    reg = json.loads(B.REGISTERED.read_text())["hypotheses"]["H5"]
    assert h5["registered_evidential_status"] == "exploratory"
    assert h5["primary_pool_oracle"]["oracle_pass"] is True
    assert h5["companion_pool_oracle"]["oracle_pass"] is False
    failed = h5["companion_pool_oracle"]["oracle_failed_seeds"]
    assert failed
    control = h5["scenarios"][0]
    committed_comp = reg["companion"]["contrast"]
    assert control["point"] == pytest.approx(committed_comp["point"])
    assert control["ci95"] == pytest.approx(committed_comp["ci95"])
    assert control["n_worlds"] == committed_comp["n_worlds"]
    stress = h5["scenarios"][1:]
    assert len(stress) == len(failed) + 1
    assert stress[0]["excluded_seeds"] == failed
    assert stress[0]["n_worlds"] == control["n_worlds"] - len(failed)
    assert all(row["point_condition_holds"] is True for row in stress)
    assert all(row["point"] < 0 for row in stress)
    assert h5["reading"]["point_condition_survives_every_listed_exclusion"] is True
    assert h5["reading"]["guard_failure_is_erased_by_exclusion"] is False
    assert h5["reading"]["exploratory_evidential_status_remains"] is True
    assert h5["delta_accounting"]["negative_worlds_outside_oracle_failed_set"] > 0
    assert sorted(r["seed"] for r in h5["oracle_failed_world_rows"]) == failed


def test_revenue_movement_has_an_exact_scorer_credit_mechanism(committed):
    rev = committed["revenue_field_mechanism"]
    miss = rev["miss_gate"]
    assert rev["exposure_gate"]["sensitive_defect_count"] > 0
    assert miss["rows_at_sensitive_worlds"] == len(miss["rows"])
    assert miss["movement_exactly_matches_an_uncredited_sensitive_defect"] is True
    assert miss["scorer_credit_implies_the_class_was_claimed"] is True
    for row in miss["rows"]:
        assert row["loss_moves"] == (not row["sensitive_defect_matched"])
        if row["loss_moves"]:
            assert row["company_minus_world_brl"] != "0"
        else:
            assert float(row["company_minus_world_brl"]) == 0.0
    claimed_not_credited = [r for r in miss["rows"]
                            if r["sensitive_class_claimed_in_findings"]
                            and not r["sensitive_defect_matched"]]
    assert len(claimed_not_credited) == miss[
        "rows_where_sensitive_class_is_claimed_but_not_credited"]
    assert claimed_not_credited
    assert rev["comparison_with_committed_revenue_artifact"]["moved_row_keys_equal"] is True


def test_revenue_movement_is_separated_from_registered_contrasts(committed):
    rev = committed["revenue_field_mechanism"]
    sep = rev["registered_contrast_separation"]
    assert sep["arm_overlap"] == []
    assert sep["moved_rows_in_any_registered_h1_h5_pool_noise_arm_cell"] == []
    assert rev["boundary"]["registered_contrast_rows_move_on_committed_evidence"] is False
    assert rev["boundary"]["proves_future_migration_irrelevant"] is False
    h5_rows = sep["h5_clean_rows_at_the_sensitive_world"]
    assert h5_rows
    assert all(row["sensitive_defect_matched"] for row in h5_rows)
    assert all(not row["loss_moves"] for row in h5_rows)
    assert rev["scale"]["largest_row_movement_over_registered_h5_margin"] >= 0
    assert rev["field_difference_gate"]["subtle_pool_defects_whose_exposure_differs"] == 0


def test_semantic_negative_result_ledger_keeps_positive_and_negative_rows_distinct(committed):
    sem = committed["semantic_format_negative_results"]
    source = json.loads(B.SEMANTIC_ART.read_text())
    fp_source = json.loads(B.FP_ART.read_text())
    assert sem["robustness_scorecard_rows"] == source["robustness_scorecard"]["rows"]
    share = sem["observed_share"]
    assert share["sum_of_points"] == pytest.approx(1.0)
    assert sem["observed_semantic_share_reading_against_one_half"] == "below_one_half"
    assert sem["semantic_net_positive_after_holm"] is True
    assert sem["false_positive_frame"]["decision_reversal_possible_within_frame"] is False
    assert sem["false_positive_frame"]["decision_reversal_possible_within_frame"] == \
        fp_source["scenario_lattice"]["partial_selection_robustness"][
            "decision_reversal_possible_within_frame"]
    rows = {r["id"]: r for r in sem["negative_result_ledger"]}
    assert rows["semantic_utility_is_not_the_larger_observed_share"]["kind"] == "contradicted_overclaim"
    assert rows["component_ordering_remains_unresolved"]["kind"] == "unresolved_not_negative"
    assert rows["semantic_reference_level_is_not_an_arm"]["reading"] == "assumed, not an arm"
    assert any(r["kind"] == "negative_robustness_result" for r in rows.values())


def test_generated_claim_boundary_statuses(committed):
    again = B.framing(committed)
    assert again == committed["claim_boundary"]["sentences"]
    by = {f["id"]: f["status"] for f in again}
    assert by["h5_is_confirmatory_registered_evidence"] == "forbidden"
    assert by["oracle_failed_worlds_drive_companion_inversion"] == "contradicted"
    assert by["oracle_exclusion_repairs_the_failed_guard"] == "forbidden"
    assert by["revenue_field_moves_registered_contrast_rows"] == "contradicted"
    assert by["revenue_field_is_irrelevant_to_all_losses"] == "contradicted"
    assert by["revenue_movement_is_unexplained_scoring_noise"] == "contradicted"
    assert by["semantic_utility_dominates_surface_recovery"] == "contradicted"
    assert by["semantic_result_is_blanket_robust"] == "contradicted"
    assert by["false_positive_adjudication_can_reverse_h5"] == "contradicted"
    assert by["unresolved_component_ordering_means_no_semantic_gain"] == "contradicted"
    assert by["negative_results_are_caveats_that_may_be_omitted"] == "forbidden"
    assert by["posthoc_boundary_synthesis_is_confirmatory"] == "forbidden"
    assert all(f["safe_wording"] != "unreadable" for f in again)


def test_claim_and_guard_mutations_move_in_memory(committed):
    moved = copy.deepcopy(committed)
    moved["h5_companion_oracle_sensitivity"]["reading"][
        "point_condition_survives_every_listed_exclusion"] = False
    statuses = {f["id"]: f["status"] for f in B.framing(moved)}
    assert statuses["oracle_failed_worlds_drive_companion_inversion"] == "not_resolved"

    moved = copy.deepcopy(committed)
    moved["revenue_field_mechanism"]["boundary"][
        "registered_contrast_rows_move_on_committed_evidence"] = True
    statuses = {f["id"]: f["status"] for f in B.framing(moved)}
    assert statuses["revenue_field_moves_registered_contrast_rows"] == "not_resolved"

    moved = copy.deepcopy(committed)
    moved["semantic_format_negative_results"][
        "observed_semantic_share_reading_against_one_half"] = "above_one_half"
    statuses = {f["id"]: f["status"] for f in B.framing(moved)}
    assert statuses["semantic_utility_dominates_surface_recovery"] == "not_resolved"

    broken = copy.deepcopy(committed)
    broken["revenue_field_mechanism"]["miss_gate"][
        "movement_exactly_matches_an_uncredited_sensitive_defect"] = False
    guards = {g["id"]: g["holds"] for g in B.guard_report(broken)}
    assert not guards["revenue_movement_matches_uncredited_sensitive_defect"]

    broken = copy.deepcopy(committed)
    broken["execution_boundary"]["model_or_provider_called"] = True
    guards = {g["id"]: g["holds"] for g in B.guard_report(broken)}
    assert not guards["no_episode_world_model_verdict_or_owner_action"]


def test_every_guard_holds_on_the_committed_artifact(committed):
    report = B.guard_report(committed)
    assert report == committed["guards"]["report"]
    assert all(row["holds"] for row in report)


def test_committed_outputs_are_exactly_what_the_script_writes(committed, rebuilt, rebuilt_outputs):
    assert rebuilt == committed
    assert B.OUT.read_text() == rebuilt_outputs[B.OUT]
    assert B.SUMMARY.read_text() == rebuilt_outputs[B.SUMMARY]


def test_summary_is_generated_and_carries_negative_result_boundaries(committed):
    text = B.SUMMARY.read_text()
    assert text == B.summary_md(committed)
    for needle in ("stress arithmetic, not a repair", "exploratory status remains",
                   "claim is not scorer credit", "does not decide the future revenue-field",
                   "negative robustness result", "not causal margin shares",
                   "load-bearing boundaries", "post hoc and exploratory"):
        assert needle in text


def test_script_and_decision_entry_do_not_transcribe_result_figures():
    src = (REPO / "scripts/posthoc_scientific_boundary.py").read_text()
    assert "post hoc" in src and "no model or provider" in src.lower()
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in text.splitlines() if ln.startswith("## D") and LANE in ln]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    body = text[text.index(heads[0]):]
    nxt = re.search(r"\n## D\d+", body[10:])
    body = body[:nxt.start() + 10] if nxt else body
    body_flat = re.sub(r"\s+", " ", body)
    for needle in ("post hoc", "Reversal clause", "No frozen", "not a registered",
                   "results/v22_scientific_boundary/scientific_boundary.json",
                   "scripts/posthoc_scientific_boundary.py", "oracle", "revenue-field",
                   "semantic/format", "negative", "scorer credit", "owner decision"):
        assert needle in body_flat, needle
    for row in B.framing(json.loads(B.OUT.read_text())):
        assert f"`{row['id']}`" in body_flat, row["id"]
    prose = re.sub(r"`[^`]*`", "", body)
    assert not re.search(r"\d+[.,]\d+|\d\s?%|BRL\s?\d", prose)


def test_handoff_points_to_the_generated_summary():
    text = (REPO / "docs/HANDOFF.md").read_text()
    assert "results/v22_scientific_boundary/SUMMARY.md" in text
    assert "scripts/posthoc_scientific_boundary.py --check" in text
    assert "does not repair the companion-pool oracle guard" in text
