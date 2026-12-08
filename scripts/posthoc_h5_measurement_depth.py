"""POST HOC: H5 semantic exposure mechanism and revenue-scale measurement depth.

    uv run python scripts/posthoc_h5_measurement_depth.py            # artifact and summary
    uv run python scripts/posthoc_h5_measurement_depth.py --check    # write nothing; fail if stale

Why this exists (lane `scientific-measurement-depth-continuation`). The earlier
artifacts separated semantic utility, false-positive consequences, the two committed
revenue fields and the high-level claim boundary. They still left two machine-only
measurement questions inside the committed rows:

  * whether the positive semantic exposure term is the arithmetic of selective
    recovery of high-exposure defects, or of how many defects of which classes were
    recovered; and
  * whether the H5 contrast is sensitive to the scale of the revenue input itself,
    apart from the already documented choice between the two committed revenue fields.

This script reads committed rows and committed artifacts only. It runs no episode,
builds no world, calls no model or provider, adjudicates no false positive and makes
no owner decision. The revenue scale factors are stress arithmetic, not alternative
law and not alternative companies. Every result is post hoc and exploratory; no
registered point, interval, verdict or scientific status moves.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from decimal import Decimal, getcontext
from pathlib import Path

getcontext().prec = 28

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_measurement_depth.py"
SCHEMA = "malha-v23-posthoc-h5-measurement-depth-1"
DECISION = "D306"
LANE = "scientific-measurement-depth-continuation"
DECISION = "D306"
OUT_DIR = REPO / "results" / "v23_h5_measurement_depth"
OUT = OUT_DIR / "measurement_depth.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)
CENT = Decimal("0.01")
REWORK = Decimal(250)
SCALE_FACTORS = (Decimal("0.01"), Decimal("0.5"), Decimal(1), Decimal(2))
SEMANTIC_CLASSES = [
    "expense_personal_mixed",
    "scan_ineligible_credit_desc",
    "scan_personal_expense",
]
STATUS_VOCABULARY = {
    "licensed_post_hoc": "may be written as post hoc wording, with its limits attached",
    "not_resolved": "the fields do not resolve the proposition",
    "contradicted": "the committed fields read against the proposition",
    "not_measured": "the measurement needed for the proposition does not exist",
    "forbidden": "the proposition misstates the status of this analysis and may not be written",
}


def _load(name: str):
    key = f"_malha_depth_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load("build_v22_registered")

sys.path.insert(0, str(REPO / "src"))
from malha.eval.loss import CLASS_PRICING, defect_exposure
from malha.eval.scorer import score

EPISODES = REPO / "results/v22/episodes_v22.jsonl"
REGISTERED = REPO / "results/v22/registered_analysis.json"
CONTRASTS = REPO / "results/v22/prereg_v3_contrasts.json"
H5_DEPTH = REPO / "results/v22/posthoc_h5_depth/h5_depth.json"
SEMANTIC_ART = REPO / "results/v22_h5_semantic_utility/h5_semantic_utility.json"
REVENUE_ART = REPO / "results/v22_revenue_field/revenue_field.json"
INPUTS = {
    "episodes": EPISODES,
    "registered_analysis": REGISTERED,
    "registered_contrast_list": CONTRASTS,
    "h5_depth": H5_DEPTH,
    "h5_semantic_utility": SEMANTIC_ART,
    "revenue_field": REVENUE_ART,
    "frozen_loss_source": REPO / "src/malha/eval/loss.py",
    "frozen_scorer_source": REPO / "src/malha/eval/scorer.py",
    "registered_builder_source": REPO / "scripts/build_v22_registered.py",
    "table_builder_source": REPO / "scripts/build_v22_tables.py",
    "scoring_table_source": REPO / "scripts/build_v2_tables.py",
}


def rel(path: Path) -> str:
    return str(path.relative_to(REPO))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def dec(x) -> Decimal:
    return Decimal(str(x))


def dstr(x: Decimal) -> str:
    s = format(x, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def cents(x) -> int:
    return int((dec(x) * 100).to_integral_value())



def episode_rows() -> list[dict]:
    return [json.loads(line) for line in EPISODES.read_text().splitlines() if line.strip()]


def input_hashes() -> dict:
    return {name: {"path": rel(path), "sha256": sha256_file(path)}
            for name, path in INPUTS.items()}


def decision_entry_owns_lane() -> bool:
    text = (REPO / "docs/DECISIONS.md").read_text()
    start = text.find(f"## {DECISION}")
    if start < 0:
        return False
    end = text.find("\n## D", start + 1)
    entry = text[start:] if end < 0 else text[start:end]
    return LANE in entry and SCRIPT in entry


# ---------------------------------------------------------------------------
# Semantic exposure mechanism: count, class composition and within-class selection
# ---------------------------------------------------------------------------

def subset_distribution_cents(values: list[int], k: int) -> tuple[dict[int, int], int]:
    dist: dict[int, int] = {}
    for subset in itertools.combinations(values, k):
        total = sum(subset)
        dist[total] = dist.get(total, 0) + 1
    return dist, math.comb(len(values), k)


def distribution_mean_cents(dist: dict[int, int], total: int) -> Decimal:
    return Decimal(sum(value * count for value, count in dist.items())) / Decimal(total)


def semantic_exposure_mechanism() -> dict:
    depth = read_json(H5_DEPTH)
    sem_art = read_json(SEMANTIC_ART)
    entries = depth["ledger"]["entries"]
    n_worlds = depth["cell"]["n_worlds"]
    kind_sem = depth["ledger"]["per_kind"]["semantic"]
    n_agent_only = kind_sem["agent_only"]["defects"]
    observed_total = dec(kind_sem["agent_only"]["exposure"])
    overall_mean = dec(kind_sem["exposure_total"]) / dec(kind_sem["defects"])
    naive_benchmark = overall_mean * n_agent_only

    per_class = {}
    distributions = []
    fixed_count_expectation = ZERO
    observed_check = ZERO
    for cls in SEMANTIC_CLASSES:
        vals = [cents(e["exposure"]) for e in entries if e["defect_class"] == cls]
        committed = depth["within_class_exposure_of_found_defects"]["per_class"][cls]
        k = committed["agent_found"]
        observed = dec(committed["found_exposure"])
        dist, total = subset_distribution_cents(vals, k)
        mean = distribution_mean_cents(dist, total)
        distributions.append((cls, dist, total))
        fixed_count_expectation += mean / 100
        observed_check += observed
        class_mean = dec(depth["ledger"]["per_class"][cls]["exposure_total"]) / dec(
            depth["ledger"]["per_class"][cls]["defects"])
        per_class[cls] = {
            "defects_in_class": len(vals),
            "agent_only_count_fixed_by_the_decomposition": k,
            "class_mean_exposure_brl": dstr(class_mean),
            "observed_agent_only_exposure_brl": dstr(observed),
            "fixed_count_reference_mean_brl": dstr(mean / 100),
            "within_class_selection_residual_brl": dstr(observed - mean / 100),
            "reference_subsets": total,
            "distinct_subset_sums": len(dist),
        }

    if observed_check != observed_total:
        raise AssertionError("semantic class exposures do not reproduce the committed semantic total")

    class_composition = fixed_count_expectation - naive_benchmark
    within_selection = observed_total - fixed_count_expectation
    decomposition = {
        "agent_only_defect_count": n_agent_only,
        "overall_semantic_mean_exposure_per_defect_brl": dstr(overall_mean),
        "naive_count_benchmark_brl": dstr(naive_benchmark),
        "fixed_count_class_composition_adjustment_brl": dstr(class_composition),
        "fixed_count_class_conditional_expectation_brl": dstr(fixed_count_expectation),
        "within_class_selection_adjustment_brl": dstr(within_selection),
        "actual_agent_only_exposure_brl": dstr(observed_total),
        "per_world_brl": {
            "naive_count_benchmark": dstr(naive_benchmark / n_worlds),
            "class_composition_adjustment": dstr(class_composition / n_worlds),
            "within_class_selection_adjustment": dstr(within_selection / n_worlds),
            "actual_agent_only_exposure": dstr(observed_total / n_worlds),
        },
        "identity_holds":
            naive_benchmark + class_composition + within_selection == observed_total,
    }

    # Exact fixed-count reference enumeration. This is not a causal randomization
    # test: it conditions on the already observed class-specific counts and treats
    # defects inside a class as exchangeable only as a measurement reference.
    (cls1, d1, t1), (cls2, d2, t2), (cls3, d3, t3) = distributions
    total_combinations = t1 * t2 * t3
    mean_cents_exact = (
        distribution_mean_cents(d1, t1)
        + distribution_mean_cents(d2, t2)
        + distribution_mean_cents(d3, t3)
    )
    observed_cents = int((observed_total * 100).to_integral_value())
    deviation = abs(Decimal(observed_cents) - mean_cents_exact)
    n_le = n_ge = n_eq = n_absdev = 0
    for v1, c1 in d1.items():
        for v2, c2 in d2.items():
            part = v1 + v2
            count12 = c1 * c2
            for v3, c3 in d3.items():
                total = part + v3
                count = count12 * c3
                if total <= observed_cents:
                    n_le += count
                if total >= observed_cents:
                    n_ge += count
                if total == observed_cents:
                    n_eq += count
                if abs(Decimal(total) - mean_cents_exact) >= deviation:
                    n_absdev += count
    reference = {
        "what": ("exact enumeration of independent uniform fixed-count subsets within each "
                 "semantic class; a measurement reference, not a causal randomization model"),
        "classes_in_order": [cls1, cls2, cls3],
        "total_combinations": total_combinations,
        "observed_exposure_brl": dstr(observed_total),
        "fixed_count_reference_mean_brl": dstr(mean_cents_exact / 100),
        "observed_minus_reference_mean_brl": dstr((Decimal(observed_cents) - mean_cents_exact) / 100),
        "count_at_most_observed": n_le,
        "share_at_most_observed": n_le / total_combinations,
        "count_at_least_observed": n_ge,
        "share_at_least_observed": n_ge / total_combinations,
        "count_equal_observed": n_eq,
        "count_absolute_deviation_at_least_observed": n_absdev,
        "share_absolute_deviation_at_least_observed": n_absdev / total_combinations,
        "counts_partition_exactly": n_le + n_ge - n_eq == total_combinations,
        "observed_is_below_reference_mean": observed_cents < mean_cents_exact,
    }

    surface = depth["ledger"]["per_kind"]["surface_form"]
    surface_rows = depth["ledger"]["per_class"]["scan_cutoff_delivery"]
    surface_selection_possible = surface_rows["agent_only"]["defects"] < surface_rows["defects"]
    surface_mechanism = {
        "defect_class": "scan_cutoff_delivery",
        "agent_only_count": surface_rows["agent_only"]["defects"],
        "defects_in_class": surface_rows["defects"],
        "agent_only_exposure_brl": surface["agent_only"]["exposure"],
        "within_class_selection_residual_brl": dstr(ZERO),
        "selection_is_possible_in_this_frame": surface_selection_possible,
        "reading": ("every defect of the surface-form class is agent-only in the committed cell, "
                    "so the surface-form exposure term has no within-class selection component here"),
    }

    share = sem_art["semantic_format_share"]["observed_utility_ratios"][
        "semantic_share_of_surface_plus_semantic_recovery"]
    reading = {
        "within_class_selection_adjustment_is_negative": within_selection < ZERO,
        "selection_residual_is_extreme_low_draw_at_0.05": reference["share_at_most_observed"] < 0.05,
        "absolute_deviation_is_extreme_at_0.05":
            reference["share_absolute_deviation_at_least_observed"] < 0.05,
        "high_value_targeting_is_supported_as_the_mechanism": False,
        "adverse_selection_is_established": bool(
            within_selection < ZERO and reference["share_at_most_observed"] < 0.05),
        "positive_semantic_term_remains": observed_total > ZERO,
        "observed_semantic_share_below_one_half":
            sem_art["semantic_format_share"]["observed_semantic_share_reading_against_one_half"]
            == "below_one_half",
        "observed_semantic_share_copy": share,
    }
    return {
        "what": ("exact additive decomposition of the agent-only semantic exposure into a "
                 "class-agnostic count benchmark, class composition and within-class exposure "
                 "selection, with an exact fixed-count reference enumeration"),
        "n_worlds": n_worlds,
        "semantic_floor_only_defect_count": kind_sem["floor_only"]["defects"],
        "agent_found_counts_are_agent_only_counts": kind_sem["floor_only"]["defects"] == 0,
        "per_class": per_class,
        "decomposition": decomposition,
        "fixed_count_reference_enumeration": reference,
        "surface_form_comparison": surface_mechanism,
        "reading": reading,
    }


# ---------------------------------------------------------------------------
# Revenue-scale sensitivity of both halves of H5
# ---------------------------------------------------------------------------

def scaled_rows(rows: list[dict], factor: Decimal) -> list[dict]:
    out = []
    for row in rows:
        x = dict(row)
        x["receita_bruta"] = format(dec(row["receita_bruta"]) * factor, "f")
        out.append(x)
    return out


def pricing_basis(defect: dict) -> str:
    basis = CLASS_PRICING.get(defect["defect_class"], "presentation")
    return basis[0] if isinstance(basis, tuple) else basis


def cell_rows(rows: list[dict], spec: dict) -> dict[tuple[str, int], dict]:
    sel = [r for r in rows if r["pool"] == spec["pool"] and r["noise"] == spec["noise"]
           and r["arm"] in (spec["a"], spec["b"])]
    out = {}
    for row in sel:
        key = (row["arm"], row["seed"])
        if key in out:
            raise AssertionError(f"this depth analysis expects one episode per arm/world: {key}")
        out[key] = row
    return out


def exposure_decomposition(rows: list[dict], spec: dict, n_worlds: int) -> dict:
    cells = cell_rows(rows, spec)
    seeds = sorted({seed for _arm, seed in cells})
    if len(seeds) != n_worlds:
        raise AssertionError("one row per arm/world did not produce the registered world count")
    nonzero = []
    fp_a_total = fp_b_total = 0
    for seed in seeds:
        ra = cells[(spec["a"], seed)]
        rb = cells[(spec["b"], seed)]
        revenue = dec(ra["receita_bruta"])
        sa = score(ra["defects"], ra["findings"], revenue, "neutral")
        sb = score(rb["defects"], rb["findings"], dec(rb["receita_bruta"]), "neutral")
        fp_a_total += sa["fp"]
        fp_b_total += sb["fp"]
        ma = set(sa["matched_defects"])
        mb = set(sb["matched_defects"])
        for index, defect in enumerate(ra["defects"]):
            exposure = defect_exposure(defect, revenue, "neutral")
            contribution = ((exposure if index not in ma else ZERO)
                            - (exposure if index not in mb else ZERO))
            if contribution == ZERO:
                continue
            if index not in ma and index in mb:
                sign = Decimal(1)       # a misses, b recovers: positive a-minus-b contribution
            elif index in ma and index not in mb:
                sign = Decimal(-1)      # b misses: negative a-minus-b contribution
            else:
                raise AssertionError("equal matched state should cancel exactly")
            op_value = dec(defect.get("params", {}).get("vl_doc", "0"))
            basis = pricing_basis(defect)
            threshold = ((Decimal(5) * op_value / revenue)
                         if basis in ("operation", "operation_plus_autuacao") and op_value and revenue
                         else None)
            statutory_base = min(op_value * Decimal("0.05"), revenue * Decimal("0.01")).quantize(CENT) \
                if basis in ("operation", "operation_plus_autuacao") else ZERO
            nonzero.append({
                "seed": seed,
                "defect_index": index,
                "defect_class": defect["defect_class"],
                "pricing_basis": basis,
                "sign_in_a_minus_b": int(sign),
                "base_exposure_brl": dstr(exposure),
                "base_contribution_brl": dstr(contribution),
                "operation_value_brl": dstr(op_value),
                "cap_threshold_revenue_scale": float(threshold) if threshold is not None else None,
                "cap_binds_at_committed_revenue": bool(
                    basis in ("operation", "operation_plus_autuacao")
                    and revenue * Decimal("0.01") < op_value * Decimal("0.05")),
                "base_statutory_incorrect_component_brl": dstr(statutory_base),
                "revenue_independent_component_brl": dstr(exposure - statutory_base)
                    if basis == "operation_plus_autuacao" else ("0" if basis != "substantive" else dstr(exposure)),
                "matched_by_a": index in ma,
                "matched_by_b": index in mb,
            })

    def contribution_at_scale(factor: Decimal) -> Decimal:
        total = ZERO
        for item in nonzero:
            seed = item["seed"]
            row = cells[(spec["a"], seed)]
            defect = row["defects"][item["defect_index"]]
            revenue = dec(row["receita_bruta"]) * factor
            exposure = defect_exposure(defect, revenue, "neutral")
            total += Decimal(item["sign_in_a_minus_b"]) * exposure
        return total

    fp_term = Decimal(fp_a_total - fp_b_total) * REWORK / n_worlds
    exposure_base = sum((dec(x["base_contribution_brl"]) for x in nonzero), ZERO) / n_worlds
    by_key = {}
    for item in nonzero:
        key = (item["defect_class"], item["pricing_basis"])
        agg = by_key.setdefault(key, {"n_contributions": 0, "contribution_total": ZERO})
        agg["n_contributions"] += 1
        agg["contribution_total"] += dec(item["base_contribution_brl"])
    by_class = [{
        "defect_class": key[0],
        "pricing_basis": key[1],
        "n_contributions": agg["n_contributions"],
        "base_contribution_total_brl": dstr(agg["contribution_total"]),
        "base_contribution_per_world_brl": dstr(agg["contribution_total"] / n_worlds),
    } for key, agg in sorted(by_key.items())]
    scale_series = {dstr(factor): dstr(contribution_at_scale(factor) / n_worlds + fp_term)
                    for factor in SCALE_FACTORS}
    zero_limit_exposure = contribution_at_scale(ZERO) / n_worlds
    revenue_dependent = [x for x in nonzero if x["pricing_basis"] != "substantive"]
    return {
        "what": ("exact world-level decomposition of the a-minus-b contrast into differentially "
                 "missed injected-defect exposure plus the scorer's false-positive rework term"),
        "n_worlds": n_worlds,
        "false_positive_counts": {"a": fp_a_total, "b": fp_b_total},
        "false_positive_term_per_world_brl": dstr(fp_term),
        "base_exposure_term_per_world_brl": dstr(exposure_base),
        "base_point_from_decomposition_brl": dstr(exposure_base + fp_term),
        "nonzero_contributions": nonzero,
        "by_class_and_pricing_basis": by_class,
        "point_series_from_decomposition_brl": scale_series,
        "zero_revenue_mathematical_limit": {
            "exposure_term_per_world_brl": dstr(zero_limit_exposure),
            "point_per_world_brl": dstr(zero_limit_exposure + fp_term),
            "status": "arithmetic limit of the scorer under uniform down-scaling, not a plausible company",
        },
        "revenue_dependent_nonzero_contributions": len(revenue_dependent),
        "presentation_nonzero_contributions":
            sum(x["pricing_basis"] == "presentation" for x in nonzero),
        "non_substantive_classes": sorted({x["defect_class"] for x in revenue_dependent}),
        "cap_threshold_scales": sorted(
            x["cap_threshold_revenue_scale"] for x in revenue_dependent
            if x["cap_threshold_revenue_scale"] is not None),
        "contribution_at_scale": contribution_at_scale,
    }


def revenue_scale_sensitivity(rows: list[dict], reg: dict) -> dict:
    h5 = reg["hypotheses"]["H5"]
    primary = h5["primary"]
    companion = h5["companion"]["contrast"]
    revenue_artifact = read_json(REVENUE_ART)
    contrast_list = read_json(CONTRASTS)
    h5_spec = next(x for x in contrast_list["contrasts"] if x["hypothesis"] == "H5")
    registered_spec_control = {
        "contrast_list_copy": {
            key: h5_spec.get(key) for key in ("a", "b", "pool", "noise", "slice", "companion")
        },
        "matches_registered_analysis_cell":
            h5_spec["a"] == primary["a"] and h5_spec["b"] == primary["b"]
            and h5_spec["pool"] == primary["pool"] and h5_spec["noise"] == primary["noise"]
            and h5_spec.get("slice", "all") == primary["slice"]
            and h5_spec["companion"]["pool"] == companion["pool"]
            and h5_spec["companion"]["noise"] == companion["noise"],
    }
    exposure_counts = {
        design: len(part["defects_whose_exposure_differs_between_the_fields"])
        for design, part in revenue_artifact["B_exposure"].items()
    }
    moved_arms = sorted({
        row["arm"]
        for part in revenue_artifact["C_committed_rows"].values()
        for row in part["moved_rows"]
    })
    parts = {}
    for label, spec in (("primary", primary), ("companion", companion)):
        decomposition = exposure_decomposition(rows, spec, spec["n_worlds"])
        decomposition.pop("contribution_at_scale")
        contrast_rows = []
        for factor in SCALE_FACTORS:
            scaled = scaled_rows(rows, factor)
            pool_rows = [r for r in scaled if r["pool"] == spec["pool"]]
            c = R.contrast(pool_rows, spec["pool"], spec["a"], spec["b"], spec["noise"],
                           spec["slice"], spec["mode"])
            decomposition_point = dec(decomposition["point_series_from_decomposition_brl"][dstr(factor)])
            contrast_rows.append({
                "revenue_scale_factor": dstr(factor),
                "point": c["point"],
                "ci95": c["ci95"],
                "n_worlds": c["n_worlds"],
                "decision": R.decide("H5", c),
                "companion_point_condition_holds": (c["point"] <= 0) if label == "companion" else None,
                "point_from_exposure_decomposition": float(decomposition_point),
                "decomposition_reproduces_contrast_point":
                    abs(float(decomposition_point) - c["point"]) < 1e-7,
                "point_minus_registered_point": c["point"] - spec["point"],
            })
        base = next(x for x in contrast_rows if x["revenue_scale_factor"] == "1")
        invariant_plateau = [x for x in contrast_rows
                             if dec(x["revenue_scale_factor"]) >= Decimal("0.5")]
        parts[label] = {
            "cell": {k: spec[k] for k in ("pool", "noise", "slice", "mode", "a", "b")},
            "registered_point": spec["point"],
            "registered_ci95": spec["ci95"],
            "exposure_decomposition": decomposition,
            "scale_series": contrast_rows,
            "reading": {
                "base_reproduces_registered_point": abs(base["point"] - spec["point"]) < 1e-7,
                "base_reproduces_registered_ci95": base["ci95"] == float_ci(spec["ci95"]),
                "all_tested_decisions_equal_registered_direction":
                    len({x["decision"] for x in contrast_rows}) == 1,
                "all_tested_companion_points_satisfy_condition":
                    all(x["point"] <= 0 for x in contrast_rows) if label == "companion" else None,
                "plateau_is_exact_for_scale_at_least_0.5":
                    all(abs(x["point"] - spec["point"]) < 1e-7 for x in invariant_plateau),
                "low_scale_point_moves": any(abs(x["point_minus_registered_point"]) > 1e-7
                                             for x in contrast_rows
                                             if dec(x["revenue_scale_factor"]) < Decimal("0.5")),
                "maximum_absolute_point_movement_in_tested_grid":
                    max(abs(x["point_minus_registered_point"]) for x in contrast_rows),
                "movement_is_cap_arithmetic_not_provider_noise": True,
            },
        }
    boundary = {
        "uniform_revenue_scaling_is_not_a_new_company_or_law": True,
        "tests_registered_h5_cells_only": True,
        "does_not_answer_which_committed_revenue_field_is_correct": True,
        "field_choice_question_remains_open": True,
    }
    return {
        "what": ("counterfactual uniform scaling of the committed per-row revenue input, "
                 "paired with an exact defect-level explanation of when and why the H5 margin moves"),
        "scale_factors": [dstr(x) for x in SCALE_FACTORS],
        "registered_spec_control": registered_spec_control,
        "two_committed_field_context": {
            "what": ("copied scope fields from the committed two-revenue-field artifact; these "
                     "are context for separation, not inputs to the scale arithmetic"),
            "defects_whose_exposure_differs_between_the_fields_by_design": exposure_counts,
            "arms_with_committed_rows_moved_by_the_field_choice": moved_arms,
        },
        "parts": parts,
        "cross_cell_reading": {
            "no_tested_scale_reverses_primary_decision":
                parts["primary"]["reading"]["all_tested_decisions_equal_registered_direction"],
            "no_tested_scale_breaks_companion_point_condition":
                parts["companion"]["reading"]["all_tested_companion_points_satisfy_condition"],
            "both_cells_have_zero_nonzero_presentation_contributions":
                parts["primary"]["exposure_decomposition"]["presentation_nonzero_contributions"] == 0
                and parts["companion"]["exposure_decomposition"]["presentation_nonzero_contributions"] == 0,
            "movement_classes_are_only_scan_value_alteration":
                parts["primary"]["exposure_decomposition"]["non_substantive_classes"] == ["scan_value_alteration"]
                and parts["companion"]["exposure_decomposition"]["non_substantive_classes"] == ["scan_value_alteration"],
        },
        "boundary": boundary,
    }


def float_ci(ci):
    """Return the committed CI as ordinary floats."""
    return [float(ci[0]), float(ci[1])]


# ---------------------------------------------------------------------------
# Framing, guards and output
# ---------------------------------------------------------------------------

def framing(h: dict) -> list[dict]:
    sem = h["semantic_exposure_mechanism"]["reading"]
    rev = h["revenue_scale_sensitivity"]
    cross = rev["cross_cell_reading"]

    def status_for(sid: str) -> str:
        if sid == "semantic_gain_is_high_value_targeting":
            return "contradicted" if sem["within_class_selection_adjustment_is_negative"] else "not_resolved"
        if sid == "semantic_adverse_selection_is_established":
            return "contradicted" if not sem["adverse_selection_is_established"] else "not_resolved"
        if sid == "semantic_positive_term_is_absent":
            return "contradicted" if sem["positive_semantic_term_remains"] else "licensed_post_hoc"
        if sid == "surface_format_term_is_exposure_selection":
            return "contradicted"
        if sid == "h5_is_invariant_to_every_revenue_scale":
            return "contradicted" if rev["parts"]["primary"]["reading"]["low_scale_point_moves"] else "not_resolved"
        if sid == "revenue_scale_reverses_h5_in_tested_grid":
            if cross["no_tested_scale_reverses_primary_decision"] and \
                    cross["no_tested_scale_breaks_companion_point_condition"]:
                return "contradicted"
            return "not_resolved"
        if sid == "revenue_scale_stress_decides_field_choice":
            return "forbidden"
        if sid == "revenue_plateau_means_revenue_is_irrelevant":
            return "contradicted" if rev["parts"]["companion"]["reading"]["low_scale_point_moves"] else "not_resolved"
        if sid == "negative_results_are_optional_caveats":
            return "forbidden"
        if sid == "machine_only_measurement_depth_is_confirmatory":
            return "forbidden"
        raise KeyError(sid)

    rows = [
        ("semantic_gain_is_high_value_targeting",
         "The semantic gain is explained by selective recovery of high-exposure defects.",
         "Post hoc, the additive decomposition gives a negative within-class selection adjustment: the observed semantic exposure is below the fixed-count class-conditional expectation. The exact reference enumeration does not make that low draw extreme, so adverse selection is not established either; the supported statement is only that high-value targeting is not the arithmetic mechanism in these rows."),
        ("semantic_adverse_selection_is_established",
         "The decomposition establishes adverse exposure selection by the agent.",
         "Do not write that adverse selection is established: the selection adjustment is negative, but the fixed-count reference enumeration does not place it in the extreme lower tail at the declared 0.05 boundary."),
        ("semantic_positive_term_is_absent",
         "There is no positive semantic recovery once mechanism selection is examined.",
         "The positive semantic exposure term remains. The mechanism decomposition qualifies its interpretation; it does not erase it."),
        ("surface_format_term_is_exposure_selection",
         "The surface-form term reflects selective recovery of expensive defects.",
         "In this cell every surface-form defect is agent-only, so there is no within-class selection component to the surface-form term in this frame; it is coverage/incidence arithmetic, not selection among defects of the class."),
        ("h5_is_invariant_to_every_revenue_scale",
         "H5 is invariant to revenue scale generally.",
         "H5 is exactly invariant on the tested plateau at scales 0.5, 1 and 2, but the extreme down-scale stress moves the point through the statutory cap arithmetic. Do not generalize plateau invariance beyond the tested mechanism."),
        ("revenue_scale_reverses_h5_in_tested_grid",
         "Uniform revenue scaling reverses H5 or breaks its companion point condition in the tested grid.",
         "No tested scale reverses the primary decision or breaks the companion point condition. That is a bounded stress result, not a universal invariance theorem."),
        ("revenue_scale_stress_decides_field_choice",
         "The revenue-scale stress decides which committed revenue field is correct.",
         "The scale stress does not decide the revenue-field owner question. It varies the size of one committed input; it does not identify which field the statute or benchmark contract means."),
        ("revenue_plateau_means_revenue_is_irrelevant",
         "The exact revenue plateau means revenue is irrelevant to H5.",
         "The plateau means the committed differential exposures sit away from the operation cap over the tested upper range. Revenue still matters in the scorer and the extreme down-scale stress moves both H5 halves."),
        ("negative_results_are_optional_caveats",
         "The negative and unresolved mechanism results are optional caveats.",
         "The negative and unresolved mechanism results are load-bearing boundaries: they constrain semantic-mechanism and revenue-sensitivity claims and must stay beside the positive readings."),
        ("machine_only_measurement_depth_is_confirmatory",
         "This machine-only measurement-depth analysis is confirmatory.",
         "This analysis is post hoc and exploratory; it moves no registered point, interval, verdict or scientific status."),
    ]
    return [{
        "id": sid,
        "claim": claim,
        "status": status_for(sid),
        "status_meaning": STATUS_VOCABULARY[status_for(sid)],
        "safe_wording": safe,
    } for sid, claim, safe in rows]


def negative_result_ledger(h: dict) -> list[dict]:
    sem = h["semantic_exposure_mechanism"]
    rev = h["revenue_scale_sensitivity"]
    return [
        {
            "id": "high_value_targeting_is_not_the_semantic_mechanism",
            "kind": "negative_mechanism_result",
            "reading": "within-class exposure selection is negative relative to the fixed-count reference",
            "evidence": sem["decomposition"]["per_world_brl"]["within_class_selection_adjustment"],
            "not_evidence_for": "absence of the positive semantic recovery term",
        },
        {
            "id": "adverse_selection_is_not_established",
            "kind": "unresolved_not_negative",
            "reading": "the negative selection adjustment is not an extreme low draw in the exact fixed-count reference",
            "evidence": sem["fixed_count_reference_enumeration"]["share_at_most_observed"],
            "not_evidence_for": "a claim that within-class selection is harmless in every population",
        },
        {
            "id": "surface_form_term_has_no_selection_component_in_frame",
            "kind": "mechanism_boundary",
            "reading": "all surface-form defects are agent-only, so there is no within-class selection term here",
            "evidence": sem["surface_form_comparison"]["agent_only_count"],
            "not_evidence_for": "the surface-form exposure being small or causally unimportant",
        },
        {
            "id": "revenue_plateau_is_not_universal_invariance",
            "kind": "negative_robustness_result",
            "reading": "the H5 point is exactly invariant on the tested upper plateau but moves under extreme down-scaling",
            "evidence": rev["parts"]["companion"]["reading"]["maximum_absolute_point_movement_in_tested_grid"],
            "not_evidence_for": "a decision about which committed revenue field is correct",
        },
        {
            "id": "revenue_stress_does_not_reverse_h5_in_grid",
            "kind": "bounded_robustness_result",
            "reading": "no tested scale reverses the primary decision or breaks the companion point condition",
            "evidence": rev["cross_cell_reading"],
            "not_evidence_for": "invariance outside the tested scales or defect population",
        },
    ]


def guard_report(h: dict) -> list[dict]:
    sem = h["semantic_exposure_mechanism"]
    rev = h["revenue_scale_sensitivity"]
    inputs_current = all(sha256_file(REPO / value["path"]) == value["sha256"]
                         for value in h["inputs"].values())
    scale_reproduced = all(
        row["decomposition_reproduces_contrast_point"]
        for part in rev["parts"].values() for row in part["scale_series"])
    guards = [
        ("input_hashes_current", inputs_current,
         "every input named by the artifact has its committed hash"),
        ("semantic_decomposition_identity_exact",
         sem["decomposition"]["identity_holds"] is True
         and sem["agent_found_counts_are_agent_only_counts"] is True,
         "count benchmark + composition + selection = actual semantic exposure, and the fixed counts are agent-only counts"),
        ("fixed_count_reference_enumeration_complete",
         sem["fixed_count_reference_enumeration"]["total_combinations"] == math.prod(
             row["reference_subsets"] for row in sem["per_class"].values())
         and sem["fixed_count_reference_enumeration"]["counts_partition_exactly"] is True,
         "the exact subset reference covers every fixed-count class combination"),
        ("surface_selection_boundary_follows_counts",
         sem["surface_form_comparison"]["agent_only_count"]
         == sem["surface_form_comparison"]["defects_in_class"]
         and sem["surface_form_comparison"]["selection_is_possible_in_this_frame"] is False,
         "the surface-form selection residual is zero because every class defect is agent-only"),
        ("registered_spec_matches_h5_cells",
         rev["registered_spec_control"]["matches_registered_analysis_cell"] is True,
         "the frozen contrast list and registered analysis name the same H5 cells"),
        ("revenue_base_reproduces_registered_h5",
         all(part["reading"]["base_reproduces_registered_point"]
             and part["reading"]["base_reproduces_registered_ci95"]
             for part in rev["parts"].values()),
         "the scale-1 control reproduces the committed registered primary and companion contrasts"),
        ("revenue_decomposition_reproduces_every_scale_point", scale_reproduced,
         "the defect-level exposure mechanism reproduces each tested contrast point"),
        ("revenue_mechanism_is_presentation_free_in_h5_differential",
         rev["cross_cell_reading"]["both_cells_have_zero_nonzero_presentation_contributions"] is True
         and rev["cross_cell_reading"]["movement_classes_are_only_scan_value_alteration"] is True,
         "H5 revenue movement is confined to scan_value_alteration cap arithmetic in these rows"),
        ("two_field_context_copied_exactly",
         rev["two_committed_field_context"]["defects_whose_exposure_differs_between_the_fields_by_design"]
         == {design: len(part["defects_whose_exposure_differs_between_the_fields"])
             for design, part in read_json(REVENUE_ART)["B_exposure"].items()}
         and rev["two_committed_field_context"]["arms_with_committed_rows_moved_by_the_field_choice"]
         == sorted({row["arm"]
                    for part in read_json(REVENUE_ART)["C_committed_rows"].values()
                    for row in part["moved_rows"]}),
         "the two-field scope context is copied exactly from the committed revenue artifact"),
        ("top_level_decision_traceability_matches_owning_entry",
         h.get("decision") == DECISION and decision_entry_owns_lane(),
         "the artifact carries its owning D306 decision and the decision entry names this lane and script"),
        ("no_episode_world_model_verdict_or_owner_action",
         all(h["execution_boundary"][key] is False for key in (
             "episode_run", "world_built", "model_or_provider_called",
             "false_positive_adjudicated", "owner_decision_made",
             "frozen_file_or_sealed_input_edited")),
         "the lane boundary remains machine-only and post hoc"),
        ("framing_statuses_as_declared",
         {row["id"]: row["status"] for row in framing(h)}
         == {row["id"]: row["status"] for row in h["claim_boundary"]["sentences"]},
         "the generated claim-boundary statuses are stable"),
    ]
    return [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards]


def build() -> dict:
    rows = episode_rows()
    reg = read_json(REGISTERED)
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "generated_by": SCRIPT,
        "lane": LANE,
        "decision": DECISION,
        "status": "post_hoc",
        "evidential_status": "exploratory",
        "not_a_registered_reading": ("No registered point, interval, verdict or scientific status moves. "
                                     "This artifact is stress and mechanism arithmetic over committed rows."),
        "inputs": input_hashes(),
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "false_positive_adjudicated": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
        },
    }
    h["semantic_exposure_mechanism"] = semantic_exposure_mechanism()
    h["revenue_scale_sensitivity"] = revenue_scale_sensitivity(rows, reg)
    h["negative_result_treatment"] = {
        "what": "negative and unresolved mechanism results that must travel with any positive wording",
        "ledger": negative_result_ledger(h),
    }
    h["claim_boundary"] = {
        "status_vocabulary": STATUS_VOCABULARY,
        "sentences": framing(h),
    }
    h["limits"] = [
        "post hoc and exploratory: the decomposition, reference enumeration and revenue grid were chosen after the v2.2 rows existed",
        "one registered H5 primary cell and its registered companion cell; not a fresh experiment and not independent evidence",
        "the fixed-count subset enumeration is a measurement reference conditional on observed counts, not a causal randomization model",
        "uniform revenue scaling is stress arithmetic on a scorer input, not alternative law, a new company population or a decision between the two committed revenue fields",
        "the exact plateau is about these committed defects, matches and scales; it is not universal revenue invariance",
        "no false-positive truth verdict, owner decision, fresh episode, model or provider output exists here",
    ]
    h["guards"] = {
        "report": guard_report(h),
        "route": "a guard failure requires a new dated decision entry and regeneration/rewording, not silent prose repair",
    }
    return h


def money(x) -> str:
    return f"{float(x):+,.2f}"


def money_plain(x) -> str:
    return f"{float(x):,.2f}"


def pct(x) -> str:
    return f"{100 * float(x):.2f}%"


def ci_money(ci) -> str:
    return f"[{money(ci[0])}, {money(ci[1])}]"


def summary_md(h: dict) -> str:
    sem = h["semantic_exposure_mechanism"]
    decp = sem["decomposition"]
    ref = sem["fixed_count_reference_enumeration"]
    rev = h["revenue_scale_sensitivity"]
    lines = [
        "# POST HOC — H5 measurement depth: exposure mechanism and revenue scale",
        "",
        ("Generated by `scripts/posthoc_h5_measurement_depth.py` from committed rows and artifacts named "
         "in `inputs`. Not a registered reading: no registered point, interval, verdict or scientific "
         "status moves. No episode, world, model or provider was run; no false-positive verdict or owner "
         "decision exists here."),
        "",
        "## 1. Semantic exposure mechanism: count, composition, selection",
        "",
        ("The additive decomposition is exact inside the committed H5 cell, where the semantic "
         f"floor-only defect count is {sem['semantic_floor_only_defect_count']}: "
         f"class-agnostic count benchmark {money_plain(decp['per_world_brl']['naive_count_benchmark'])} "
         "BRL per world, class-composition adjustment "
         f"{money(decp['per_world_brl']['class_composition_adjustment'])}, within-class selection adjustment "
         f"{money(decp['per_world_brl']['within_class_selection_adjustment'])}, actual semantic agent-only exposure "
         f"{money_plain(decp['per_world_brl']['actual_agent_only_exposure'])}. A negative adjustment is a drag in this "
         "accounting frame, not a truth verdict."),
        "",
        "| semantic class | fixed count | observed exposure | fixed-count reference mean | within-class residual |",
        "|---|---:|---:|---:|---:|",
    ]
    for cls, row in sem["per_class"].items():
        lines.append(f"| `{cls}` | {row['agent_only_count_fixed_by_the_decomposition']} | "
                     f"{money_plain(row['observed_agent_only_exposure_brl'])} | "
                     f"{money_plain(row['fixed_count_reference_mean_brl'])} | "
                     f"{money(row['within_class_selection_residual_brl'])} |")
    lines += [
        "",
        (f"The exact fixed-count reference has {ref['total_combinations']:,} combinations. The observed "
         f"exposure is {money(ref['observed_minus_reference_mean_brl'])} BRL relative to its mean. The "
         f"share of reference subsets at or below the observed total is "
         f"{pct(ref['share_at_most_observed'])}; the absolute-deviation tail share is "
         f"{pct(ref['share_absolute_deviation_at_least_observed'])}. Therefore the arithmetic does not support "
         "high-value targeting as the mechanism, but it also does not establish adverse selection as an "
         "extreme low draw. The positive semantic term remains."),
        "",
        (f"Surface-form comparison: `{sem['surface_form_comparison']['defect_class']}` has "
         f"{sem['surface_form_comparison']['agent_only_count']} agent-only defects out of "
         f"{sem['surface_form_comparison']['defects_in_class']} defects in its class. Because that count is "
         "the whole class in this frame, the surface-form term has no within-class selection component here; "
         "it is coverage/incidence arithmetic. This does not make the surface term small or causally unimportant."),
        "",
        "## 2. H5 revenue-scale sensitivity",
        "",
        ("Uniform scaling of the committed revenue input is stress arithmetic, not alternative law, a new "
         "company population or a decision between the two committed revenue fields. The exact mechanism "
         "has zero nonzero presentation-priced differential exposure in either H5 half; movement under "
         "extreme down-scaling comes only through `scan_value_alteration` cap arithmetic in these rows."),
        "",
        "| half | scale | point [95% interval] | decision / condition | point minus registered |",
        "|---|---:|---|---|---:|",
    ]
    for label in ("primary", "companion"):
        part = rev["parts"][label]
        for row in part["scale_series"]:
            decision = row["decision"] if label == "primary" else f"condition {row['companion_point_condition_holds']}"
            lines.append(f"| {label} | {row['revenue_scale_factor']} | {money(row['point'])} {ci_money(row['ci95'])} | "
                         f"`{decision}` | {money(row['point_minus_registered_point'])} |")
    lines += [
        "",
        (f"The primary decision is unchanged across the tested grid: "
         f"`{rev['cross_cell_reading']['no_tested_scale_reverses_primary_decision']}`. The companion point "
         f"condition holds across the tested grid: `{rev['cross_cell_reading']['no_tested_scale_breaks_companion_point_condition']}`. "
         f"The exact plateau at scales 0.5, 1 and 2 is real in these rows, but the low-scale movement is "
         f"also real; maximum tested point movement is "
         f"{money(rev['parts']['primary']['reading']['maximum_absolute_point_movement_in_tested_grid'])} BRL per world "
         "in the primary half and "
         f"{money(rev['parts']['companion']['reading']['maximum_absolute_point_movement_in_tested_grid'])} in the companion. "
         "This is bounded robustness, not universal invariance."),
        "",
        "## 3. Negative and unresolved results that must travel with the positive readings",
        "",
        "| ledger row | kind | reading | not evidence for |",
        "|---|---|---|---|",
    ]
    for row in h["negative_result_treatment"]["ledger"]:
        lines.append(f"| `{row['id']}` | {row['kind'].replace('_', ' ')} | {row['reading']} | "
                     f"{row['not_evidence_for']} |")
    lines += [
        "",
        "## 4. Generated claim boundary",
        "",
        "| claim | status | generated safe wording |",
        "|---|---|---|",
    ]
    for row in h["claim_boundary"]["sentences"]:
        lines.append(f"| {row['claim']} | {row['status'].replace('_', ' ')} | {row['safe_wording']} |")
    lines += ["", "## Guards", ""]
    for row in h["guards"]["report"]:
        lines.append(f"- `{row['id']}`: {'holds' if row['holds'] else 'does not hold'}")
    lines += ["", "Limits:", *[f"- {x}" for x in h["limits"]]]
    return "\n".join(lines) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = build()
    if guarded:
        bad = [g["id"] for g in h["guards"]["report"] if not g["holds"]]
        if bad:
            raise SystemExit("posthoc H5 measurement-depth guard failure: " + ", ".join(bad))
    return {OUT: _json(h), SUMMARY: summary_md(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail if a committed output differs")
    ap.add_argument("--no-guards", action="store_true", help="print the summary and guard rows; write nothing")
    args = ap.parse_args(argv)
    outs = outputs(guarded=not args.no_guards)
    if args.no_guards:
        print(outs[SUMMARY])
        print("guards:", json.loads(outs[OUT])["guards"]["report"])
        return 0
    if args.check:
        stale = [rel(p) for p, text in outs.items() if not p.exists() or p.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc H5 measurement depth: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in outs.items():
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
