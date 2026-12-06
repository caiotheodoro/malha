"""POST HOC: semantic-versus-format utility shares, cost weighting and robustness.

    uv run python scripts/posthoc_h5_semantic_utility.py            # artifact and summary
    uv run python scripts/posthoc_h5_semantic_utility.py --check    # write nothing; fail if stale

Why this exists (lane `h5-semantic-statistical-deepening`). D242 answered whether the
semantic and format components are positive and whether their difference is resolved, but
left the share question as prose. This script puts that share beside the observed utility
bridge, using only committed rows and committed post hoc artifacts. It runs no episode,
reads no world and calls no model or provider.

Two share questions are deliberately not collapsed into one:

  * reference-component share: the assumed semantic reference level beside the measured
    date-format parser component;
  * observed utility share: the agent-minus-floor semantic recovery beside the surface-form
    recovery in the exposure-weighted recall bridge.

Both are ratios of means on the same paired bootstrap worlds. They are accounting shares,
not causal shares of the registered margin. The semantic reference level is an assumption,
not an arm. H5 as registered is unchanged.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_semantic_utility.py"
SCHEMA = "malha-v22-posthoc-h5-semantic-utility-1"
LANE = "h5-semantic-statistical-deepening"
OUT_DIR = REPO / "results" / "v22_h5_semantic_utility"
OUT = OUT_DIR / "h5_semantic_utility.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)
_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError, ZeroDivisionError)


def _load(name: str):
    key = f"_malha_{name}_utility"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load("posthoc_h5_statistical")
T, B, P, H = S.T, S.B, S.P, S.H
STAT_ART = S.OUT
DEPTH_ART = S.P.OUT
INTERACTION_ART = S.INTERACTION_ART
INPUTS = (*S.INPUTS, ("h5_statistical", STAT_ART))


def add_series(x: dict[int, Decimal], y: dict[int, Decimal]) -> dict[int, Decimal]:
    return {s: x[s] + y[s] for s in x}


def mean_dec(series: dict[int, Decimal]) -> Decimal:
    return sum(series.values(), ZERO) / len(series)


def ratio_rows(series: dict[str, dict[int, Decimal]], seeds: list[int]) -> dict:
    """Joint ratio-of-means bootstrap rows. Resampling one world index stream keeps the
    numerator and denominator paired. A ratio is omitted only when its resampled denominator
    is zero; this is not a mean of per-world ratios."""
    ref_total = add_series(series["parser_term"], series["semantic_lexicon_component"])
    positive_recall = add_series(series["net_recall_surface_form"], series["net_recall_semantic"])
    derived = {
        "parser_plus_semantic_reference": ref_total,
        "surface_plus_semantic_recall": positive_recall,
    }

    def ser(key):
        return series.get(key, derived.get(key))

    specs = {
        "semantic_reference_to_parser": (
            "semantic_lexicon_component", "parser_term",
            "assumed semantic reference-level component / measured parser component"),
        "semantic_reference_share_of_reference_components": (
            "semantic_lexicon_component", "parser_plus_semantic_reference",
            "assumed semantic component / (measured parser component + assumed semantic component)"),
        "semantic_share_of_surface_plus_semantic_recovery": (
            "net_recall_semantic", "surface_plus_semantic_recall",
            "observed semantic net recovery / (surface-form + semantic net recovery)"),
        "surface_share_of_surface_plus_semantic_recovery": (
            "net_recall_surface_form", "surface_plus_semantic_recall",
            "observed surface-form net recovery / (surface-form + semantic net recovery)"),
        "semantic_net_over_gross_recall": (
            "net_recall_semantic", "gross_recall_term",
            "observed semantic net recovery / gross recall before false-positive rework"),
        "surface_net_over_gross_recall": (
            "net_recall_surface_form", "gross_recall_term",
            "observed surface-form net recovery / gross recall before false-positive rework"),
        "other_net_over_gross_recall": (
            "net_recall_other", "gross_recall_term",
            "classes-not-reworded net term / gross recall before false-positive rework"),
        "false_positive_term_over_gross_recall": (
            "false_positive_term", "gross_recall_term",
            "false-positive rework term / gross recall before false-positive rework"),
        "registered_margin_over_gross_recall": (
            "registered_margin", "gross_recall_term",
            "registered margin / gross recall before false-positive rework"),
    }
    rng = random.Random(B.BOOTSTRAP_SEED)
    draws = {k: [] for k in specs}
    undefined = {k: 0 for k in specs}
    negative = {k: 0 for k in specs}
    positive = {k: 0 for k in specs}
    for _ in range(B.N_RESAMPLES):
        idx = [rng.choice(seeds) for _ in seeds]
        for key, (num_key, den_key, _) in specs.items():
            num = sum(ser(num_key)[i] for i in idx)
            den = sum(ser(den_key)[i] for i in idx)
            if den == ZERO:
                undefined[key] += 1
            else:
                if den < ZERO:
                    negative[key] += 1
                else:
                    positive[key] += 1
                draws[key].append(float(num / den))
    out = {}
    for key, (num_key, den_key, what) in specs.items():
        xs = sorted(draws[key])
        num_mean = mean_dec(ser(num_key))
        den_mean = mean_dec(ser(den_key))
        assert den_mean != ZERO, key
        out[key] = {
            "what": what,
            "numerator": num_key,
            "denominator": den_key,
            "point": float(num_mean / den_mean),
            "ci95": [T._pct(xs, 0.025), T._pct(xs, 0.975)],
            "n_resamples": B.N_RESAMPLES,
            "n_resamples_denominator_zero": undefined[key],
            "n_resamples_denominator_negative": negative[key],
            "n_resamples_denominator_positive": positive[key],
            "n_resamples_defined": len(xs),
            "ratio_kind": "ratio of paired bootstrap means, not a mean of per-world ratios",
        }
    return out


def interval_reading(ci: list[float]) -> str:
    return "above_zero" if ci[0] > 0 else "below_zero" if ci[1] < 0 else "not_resolved"


def ratio_reading_against_one_half(row: dict) -> str:
    lo, hi = row["ci95"]
    return "above_one_half" if lo > 0.5 else "below_one_half" if hi < 0.5 else "not_resolved"


def utility_bridge(d: dict, ratios: dict) -> dict:
    series = d["series"]
    points = {k: float(mean_dec(series[k])) for k in (
        "net_recall_surface_form", "net_recall_semantic", "net_recall_other",
        "gross_recall_term", "false_positive_term", "registered_margin")}
    err = max(abs(points["registered_margin"] -
                  (points["gross_recall_term"] + points["false_positive_term"])), 0.0)
    gross_err = max(abs(points["gross_recall_term"] -
                        (points["net_recall_surface_form"] + points["net_recall_semantic"]
                         + points["net_recall_other"])), 0.0)
    return {
        "what": ("the additive cost-weighted bridge in BRL per world: surface-form recovery "
                 "+ semantic recovery + other-class term = gross recall; gross recall + "
                 "false-positive rework = the registered margin. Shares are of the gross "
                 "recall denominator and are accounting shares, not causal attribution."),
        "points_brl_per_world": points,
        "shares": {k: ratios[k] for k in (
            "surface_net_over_gross_recall", "semantic_net_over_gross_recall",
            "other_net_over_gross_recall", "false_positive_term_over_gross_recall",
            "registered_margin_over_gross_recall")},
        "accounting_checks": {
            "registered_margin_minus_gross_plus_false_positive_max_abs_brl": err,
            "gross_minus_kind_terms_max_abs_brl": gross_err,
        },
    }


def semantic_format_share(d: dict, ratios: dict) -> dict:
    st = d["stats"]
    return {
        "what": ("two distinct share frames. The reference-component frame compares the "
                 "assumed semantic reference level with the measured parser component. The "
                 "observed-utility frame compares exposure-weighted agent-minus-floor "
                 "semantic and surface-form recovery. Neither is a causal share of the "
                 "registered margin."),
        "reference_component_ratios": {
            k: ratios[k] for k in ("semantic_reference_to_parser",
                                   "semantic_reference_share_of_reference_components")},
        "reference_share_reading_against_one_half":
            ratio_reading_against_one_half(ratios["semantic_reference_share_of_reference_components"]),
        "direct_difference_reading":
            st["parser_minus_semantic_component"]["reading_by_interval"]["percentile"],
        "observed_utility_ratios": {
            k: ratios[k] for k in ("semantic_share_of_surface_plus_semantic_recovery",
                                   "surface_share_of_surface_plus_semantic_recovery")},
        "observed_semantic_share_reading_against_one_half":
            ratio_reading_against_one_half(ratios["semantic_share_of_surface_plus_semantic_recovery"]),
        "reference_level_status": "assumed, not an arm",
    }


def robustness_scorecard(d: dict, stat_art: dict, depth_art: dict, interaction_art: dict) -> dict:
    sens = stat_art["interval_sensitivity"]
    mc = {r["id"]: r for r in stat_art["multiple_comparison_frame"]["rows"]}
    stress = depth_art["semantic_slice_stress"]
    sweep = interaction_art["semantic_repair_sweep"]["series"]["semantic_slice"]
    price_rows = [{"id": k, "decision": v["decision"], "point": v["point"], "ci95": v["ci95"]}
                  for k, v in stress["price_grid"].items()]
    rows = [
        {"id": "semantic_net_positive_after_holm", "question": "cost-weighted semantic recovery",
         "outcome": "positive_after_multiplicity_frame"
         if mc["semantic_net_recall_vs_zero"]["holm_below_alpha"]
         and mc["semantic_net_recall_vs_zero"]["point"] > 0 else "not_resolved",
         "reads": ["multiple_comparison_frame.rows.semantic_net_recall_vs_zero"]},
        {"id": "format_component_positive", "question": "measured parser component",
         "outcome": "positive" if d["stats"]["parser_term"]["reading_by_interval"]["percentile"]
         == "above_zero" else "not_resolved",
         "reads": ["estimands.series_stats.parser_term"]},
        {"id": "component_ordering", "question": "which reference component is larger",
         "outcome": d["stats"]["parser_minus_semantic_component"]["reading_by_interval"]["percentile"],
         "reads": ["estimands.series_stats.parser_minus_semantic_component"]},
        {"id": "semantic_net_interval_recipes", "question": "interval-method sensitivity",
         "outcome": "stable" if sens["methods"]["net_recall_semantic"]["all_three_agree"] else "moves",
         "reads": ["interval_sensitivity.methods.net_recall_semantic"]},
        {"id": "semantic_net_bootstrap_seeds", "question": "bootstrap-seed sensitivity",
         "outcome": "stable" if sens["bootstrap_seed_sensitivity"]["net_recall_semantic"]["all_seeds_agree"] else "moves",
         "reads": ["interval_sensitivity.bootstrap_seed_sensitivity.net_recall_semantic"]},
        {"id": "semantic_net_leave_one_world_out", "question": "one-world deletion",
         "outcome": "stable" if sens["leave_one_world_out"]["net_recall_semantic"]
         ["n_deletions_whose_reading_differs_from_full"] == 0 else "moves",
         "reads": ["interval_sensitivity.leave_one_world_out.net_recall_semantic"]},
        {"id": "semantic_slice_every_false_positive_r250", "question": "every false positive charged at the lower grid price",
         "outcome": stress["with_every_false_positive_charged"]["r250"]["decision"],
         "reads": ["semantic_slice_stress.with_every_false_positive_charged.r250"]},
        {"id": "semantic_slice_every_false_positive_r1500", "question": "every false positive charged at the higher grid price",
         "outcome": stress["with_every_false_positive_charged"]["r1500"]["decision"],
         "reads": ["semantic_slice_stress.with_every_false_positive_charged.r1500"]},
        {"id": "semantic_slice_reference_level_sweep", "question": "uniform semantic reference-level repair",
         "outcome": "fragile_to_reference_level"
         if sweep["largest_rho_still_supported_direction"] == "0" else "not_fragile_at_zero_only",
         "largest_rho_still_supported_direction": sweep["largest_rho_still_supported_direction"],
         "smallest_rho_opposite_direction": sweep["smallest_rho_opposite_direction"],
         "reads": ["semantic_repair_sweep.series.semantic_slice"]},
    ]
    counts = {}
    for row in rows:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    return {
        "what": ("a cross-artifact robustness ledger, not independent evidence and not a new "
                 "independent-evidence count. Rows reuse overlapping slices, stress assumptions and the same worlds. "
                 "A stable row means the named reading did not move under that sensitivity; "
                 "it is not confirmation."),
        "rows": rows,
        "semantic_slice_price_grid": price_rows,
        "outcome_counts": counts,
    }


STATUSES = {
    "licensed_post_hoc": "may be written only as post hoc wording, with the artifact's limits attached",
    "not_resolved": "the fields do not resolve the proposition",
    "contradicted": "the committed fields read against the proposition",
    "not_measured": "the measurement needed for the proposition does not exist",
    "forbidden": "the proposition misstates the status of this analysis and may not be written",
    "unreadable": "a field the status reads is absent or malformed",
}


def framing(h: dict) -> list[dict]:
    def get(path, default=None):
        try:
            x = h
            for part in path.split("."):
                x = x[part]
            return x
        except _ERRORS:
            return default

    rows = []
    def add(fid, claim, status, safe):
        rows.append({"id": fid, "claim": claim, "status": status,
                     "status_meaning": STATUSES.get(status, STATUSES["unreadable"]),
                     "safe_wording": safe})

    sem_ratio = get("semantic_format_share.observed_utility_ratios.semantic_share_of_surface_plus_semantic_recovery")
    ref_ratio = get("semantic_format_share.reference_component_ratios.semantic_reference_share_of_reference_components")
    robust = {r["id"]: r for r in get("robustness_scorecard.rows", [])}
    mc_ok = robust.get("semantic_net_positive_after_holm", {}).get("outcome") == "positive_after_multiplicity_frame"
    add("semantic_gain_is_cost_weighted_positive",
        "The semantic gain is positive after cost weighting.",
        "licensed_post_hoc" if mc_ok else "not_resolved",
        "Post hoc, the exposure-weighted semantic recovery is positive and remains positive in the artifact's named multiplicity frame; this is not a causal share or a measured repaired rule."
        if mc_ok else "The committed fields do not resolve the cost-weighted semantic recovery as positive in the named frame.")
    if sem_ratio and ratio_reading_against_one_half(sem_ratio) == "below_one_half":
        status = "contradicted"
        safe = ("Do not write that semantics is the larger share of observed positive recovery: "
                "in this accounting frame the semantic share of surface-plus-semantic recovery is below one half. "
                "That does not erase the positive semantic term.")
    elif sem_ratio and ratio_reading_against_one_half(sem_ratio) == "above_one_half":
        status = "licensed_post_hoc"
        safe = "Post hoc, the semantic share of observed surface-plus-semantic recovery is above one half in this accounting frame."
    else:
        status = "not_resolved"
        safe = "The fields do not resolve whether semantics is the larger share of observed positive recovery."
    add("semantic_utility_is_the_larger_share_of_observed_positive_recovery",
        "Semantic utility is the larger share of observed positive recovery.", status, safe)
    ordering = robust.get("component_ordering", {}).get("outcome")
    add("one_reference_component_is_larger",
        "One reference component is resolved as larger than the other.",
        "licensed_post_hoc" if ordering in ("above_zero", "below_zero") else "not_resolved",
        "The direct component difference is unresolved, so neither component may be called the larger one."
        if ordering not in ("above_zero", "below_zero") else
        "Post hoc, the direct component difference excludes zero in this artifact; the semantic level is still an assumption, not an arm.")
    stress_outcomes = {r["outcome"] for k, r in robust.items()
                       if k.startswith("semantic_slice_every_false_positive")}
    rho_fragile = robust.get("semantic_slice_reference_level_sweep", {}).get("outcome") == "fragile_to_reference_level"
    every_positive = stress_outcomes == {"supported_direction"} and not rho_fragile
    add("semantic_effect_survives_every_named_cost_or_reference_stress",
        "The semantic effect survives every named cost and reference-level stress.",
        "licensed_post_hoc" if every_positive else "contradicted",
        "The semantic slice does not survive every named stress as a positive resolved reading: charging every false positive leaves it unresolved at the recorded grid prices, and the uniform semantic-reference sweep is fragile. This bounds robustness; it does not erase the positive base term."
        if not every_positive else
        "Post hoc, every named stress in this artifact keeps the positive reading; the stresses remain overlapping post hoc slices.")
    add("ratio_shares_are_causal_margin_shares",
        "The share ratios are causal shares of the registered margin.",
        "forbidden",
        "The ratios are accounting shares on overlapping decomposition terms and reference levels; they are not causal shares of the registered margin.")
    add("semantic_reference_level_is_an_arm",
        "The semantic reference level is an arm that was run.",
        "not_measured",
        "No floor repaired for the reworded semantics was run; the semantic reference level is arithmetic under an assumption, not an arm.")
    add("posthoc_utility_analysis_is_confirmatory",
        "This utility analysis is confirmatory.",
        "forbidden",
        "This analysis is post hoc and exploratory; it does not move the registered H5 reading.")
    if ref_ratio is None:
        for row in rows:
            if row["id"] in {"semantic_utility_is_the_larger_share_of_observed_positive_recovery",
                             "one_reference_component_is_larger"}:
                row["status"] = "unreadable"
                row["safe_wording"] = "unreadable"
    return rows


GUARDS = [
    {"id": "input_hashes_current", "what": "every input file hash is the committed hash"},
    {"id": "accounting_identity_exact", "what": "the registered margin is gross recall plus the false-positive term"},
    {"id": "ratio_intervals_bracket_points", "what": "every ratio interval brackets its ratio-of-means point"},
    {"id": "share_frames_not_collapsed", "what": "reference-component and observed-utility shares are separate fields"},
    {"id": "framing_statuses_as_declared", "what": "every generated wording control has its declared vocabulary status"},
]


def guard_report(h: dict) -> list[dict]:
    out = []
    try:
        inputs_ok = all(T.sha256_file(REPO / v["path"]) == v["sha256"] for v in h["inputs"].values())
    except _ERRORS:
        inputs_ok = False
    out.append({"id": "input_hashes_current", "holds": inputs_ok})
    try:
        acct = h["utility_bridge"]["accounting_checks"]
        acct_ok = (acct["registered_margin_minus_gross_plus_false_positive_max_abs_brl"] == 0.0
                   and acct["gross_minus_kind_terms_max_abs_brl"] == 0.0)
    except _ERRORS:
        acct_ok = False
    out.append({"id": "accounting_identity_exact", "holds": acct_ok})
    try:
        rr = h["ratio_of_means_bootstrap"]
        ratios_ok = all(row["ci95"][0] <= row["point"] <= row["ci95"][1]
                        and row["n_resamples_defined"] + row["n_resamples_denominator_zero"] == row["n_resamples"]
                        and row["n_resamples_denominator_negative"] + row["n_resamples_denominator_positive"] == row["n_resamples_defined"]
                        for row in rr.values())
    except _ERRORS:
        ratios_ok = False
    out.append({"id": "ratio_intervals_bracket_points", "holds": ratios_ok})
    try:
        sf = h["semantic_format_share"]
        separate = ("reference_component_ratios" in sf and "observed_utility_ratios" in sf
                    and sf["reference_level_status"] == "assumed, not an arm")
    except _ERRORS:
        separate = False
    out.append({"id": "share_frames_not_collapsed", "holds": separate})
    try:
        fs = framing(h)
        framing_ok = bool(fs) and all(f["status"] in STATUSES for f in fs)
    except _ERRORS:
        framing_ok = False
    out.append({"id": "framing_statuses_as_declared", "holds": framing_ok})
    return out


def build() -> dict:
    d = S.derive()
    stat_art = json.loads(STAT_ART.read_text())
    depth_art = json.loads(DEPTH_ART.read_text())
    interaction_art = json.loads(INTERACTION_ART.read_text())

    # Continuity controls: this analysis extends the committed artifacts rather than
    # transcribing their numbers into prose.
    assert d["stats"]["parser_term"]["ci95"] == stat_art["semantic_vs_format"]["components"]["parser_term"]["ci95"]
    assert d["stats"]["semantic_lexicon_component"]["ci95"] == stat_art["semantic_vs_format"]["components"]["semantic_lexicon_component"]["ci95"]
    assert d["stats"]["net_recall_semantic"]["ci95"] == stat_art["estimands"]["series_stats"]["net_recall_semantic"]["ci95"]

    ratios = ratio_rows(d["series"], d["seeds"])
    h = {
        "schema": SCHEMA,
        "generated_by": SCRIPT,
        "lane": LANE,
        "status": "post_hoc",
        "not_a_registered_reading": (
            "H5 as registered is unchanged. This artifact reuses committed episode rows and "
            "committed post hoc artifacts only; it runs no episode, reads no world, and calls "
            "no model or provider. Every share and robustness reading here was chosen after "
            "the registered result and earlier H5 analyses were known."),
        "convention": ("Positive loss deltas mean the agent is cheaper, BRL per world. "
                       "Ratio rows are ratios of paired bootstrap means, not means of "
                       "per-world ratios and not causal shares."),
        "cell": {
            "floor": d["a"], "agent": d["b"], "tolerant_floor": S.TOLERANT,
            "pool": d["pool"], "noise": d["noise"], "n_worlds": d["n_worlds"],
            "profile": "primary", "fp_rework_brl": T.PRIMARY_REWORK,
            "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES},
        },
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in INPUTS},
        "registered_h5": stat_art["registered_h5"],
        "ratio_of_means_bootstrap": ratios,
        "semantic_format_share": semantic_format_share(d, ratios),
        "utility_bridge": utility_bridge(d, ratios),
        "robustness_scorecard": robustness_scorecard(d, stat_art, depth_art, interaction_art),
        "limits": [
            "post hoc: every share, stress selection and wording control was chosen after earlier H5 results",
            "one cell, clean scans, one agent arm, one episode per world",
            "the semantic reference level is arithmetic under an assumption, not a measured repaired rule",
            "the ratio rows are ratios of paired bootstrap means and accounting shares, not causal margin shares",
            "the robustness rows reuse overlapping slices and worlds; counting them would not create independent evidence",
            "charging false positives and varying the semantic reference level are stress frames, not new arms",
            "original-wording and reworded-wording pools are different worlds and remain unpaired",
            "false positives were not audited by hand (D064, D116)",
        ],
    }
    h["wording_controls"] = {"status_vocabulary": STATUSES, "sentences": framing(h)}
    h["guards"] = {"report": guard_report(h), "route": {
        "what": "a guard that does not hold is a new dated entry and rewording, not silent prose repair"}}
    return h


def money(x) -> str:
    return f"{float(x):+,.0f}"


def ci_money(ci) -> str:
    return f"[{money(ci[0])}, {money(ci[1])}]"


def frac(x) -> str:
    return f"{100 * float(x):.1f}%"


def ci_frac(ci) -> str:
    return f"[{frac(ci[0])}, {frac(ci[1])}]"


def summary_md(h: dict) -> str:
    sf = h["semantic_format_share"]
    rr = h["ratio_of_means_bootstrap"]
    ub = h["utility_bridge"]
    robust = h["robustness_scorecard"]
    pts = ub["points_brl_per_world"]
    L = [
        "# POST HOC — H5 semantic/format utility shares, cost weighting and robustness",
        "",
        ("Generated by `scripts/posthoc_h5_semantic_utility.py` from committed rows and the "
         "committed H5 post hoc artifacts named in `inputs`. Not a registered reading: H5 as "
         "registered is unchanged. No episode, world, model or provider was run. The semantic "
         "reference level is an assumption, not an arm."),
        "",
        (f"Cell: `{h['cell']['pool']}`, `{h['cell']['noise']}`, floor `{h['cell']['floor']}`, "
         f"agent `{h['cell']['agent']}`. Positive deltas mean the agent is cheaper, BRL per world."),
        "",
        "## 1. Two share questions that must not be collapsed",
        "",
        "| share | point [95% interval] | reading against one half |",
        "|---|---|---|",
        (f"| semantic reference component / (parser + semantic reference) | "
         f"{frac(rr['semantic_reference_share_of_reference_components']['point'])} "
         f"{ci_frac(rr['semantic_reference_share_of_reference_components']['ci95'])} | "
         f"{sf['reference_share_reading_against_one_half']} |"),
        (f"| observed semantic recovery / (surface + semantic recovery) | "
         f"{frac(rr['semantic_share_of_surface_plus_semantic_recovery']['point'])} "
         f"{ci_frac(rr['semantic_share_of_surface_plus_semantic_recovery']['ci95'])} | "
         f"{sf['observed_semantic_share_reading_against_one_half']} |"),
        "",
        (f"The direct parser-minus-semantic reference-component difference remains "
         f"`{sf['direct_difference_reading']}`. The reference-component share is a share of "
         "two decomposition terms under an assumed semantic level. The observed-utility share "
         "is a share of exposure-weighted agent-minus-floor recovery. Neither is a causal "
         "share of the registered margin."),
        "",
        "## 2. Cost-weighted utility bridge",
        "",
        "| term | BRL per world | share of gross recall [95% interval] |",
        "|---|---|---|",
    ]
    for term, ratio_key, label in (
        ("net_recall_surface_form", "surface_net_over_gross_recall", "surface-form recovery"),
        ("net_recall_semantic", "semantic_net_over_gross_recall", "semantic recovery"),
        ("net_recall_other", "other_net_over_gross_recall", "classes not reworded"),
        ("false_positive_term", "false_positive_term_over_gross_recall", "false-positive rework"),
        ("registered_margin", "registered_margin_over_gross_recall", "registered margin"),
    ):
        row = rr[ratio_key]
        L.append(f"| {label} | {money(pts[term])} | {frac(row['point'])} {ci_frac(row['ci95'])} |")
    gross_neg = rr["registered_margin_over_gross_recall"]["n_resamples_denominator_negative"]
    L += [
        "",
        ("The bridge is exact: surface + semantic + other = gross recall, and gross recall + "
         "false-positive rework = the registered margin, world by world. A negative share is "
         "a drag on gross recall in this accounting frame. The gross-recall denominator is "
         f"negative in {gross_neg} of {rr['registered_margin_over_gross_recall']['n_resamples_defined']} "
         "defined bootstrap ratio draws; the artifact discloses that sign flip rather than "
         "dropping it."),
        "",
        "## 3. Cross-artifact robustness ledger",
        "",
        "These rows are overlapping post hoc stress views on the same worlds, not independent evidence.",
        "",
        "| row | question | outcome |",
        "|---|---|---|",
    ]
    for r in robust["rows"]:
        extra = ""
        if r["id"] == "semantic_slice_reference_level_sweep":
            extra = (f" (largest supported rho `{r['largest_rho_still_supported_direction']}`; "
                     f"smallest opposite rho `{r['smallest_rho_opposite_direction']}`)")
        L.append(f"| `{r['id']}` | {r['question']} | {r['outcome']}{extra} |")
    L += [
        "",
        "Semantic-slice price-grid decisions from D126, reported as a sensitivity grid rather than independent evidence:",
        "",
        "| grid row | decision | point [95% interval] |",
        "|---|---|---|",
    ]
    for r in robust["semantic_slice_price_grid"]:
        L.append(f"| `{r['id']}` | {r['decision']} | {money(r['point'])} {ci_money(r['ci95'])} |")
    L += [
        "",
        "## 4. Generated wording controls",
        "",
        "| claim | status | generated safe wording |",
        "|---|---|---|",
    ]
    for f in h["wording_controls"]["sentences"]:
        L.append(f"| {f['claim']} | {f['status'].replace('_', ' ')} | {f['safe_wording']} |")
    L += [
        "",
        "## Guards",
        "",
    ]
    for g in h["guards"]["report"]:
        L.append(f"- `{g['id']}`: {'holds' if g['holds'] else 'does not hold'}")
    L += ["", "Limits:", *[f"- {x}" for x in h["limits"]]]
    return "\n".join(L) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = json.loads(P._json(build()))
    if guarded:
        bad = [r["id"] for r in h["guards"]["report"] if not r["holds"]]
        if bad:
            raise SystemExit("posthoc h5 semantic utility guard failure: " + ", ".join(bad))
    return {OUT: P._json(h), SUMMARY: summary_md(h)}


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
        stale = [H.rel(p) for p, text in outs.items() if not p.exists() or p.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc h5 semantic utility: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in outs.items():
        path.write_text(text)
        print(f"wrote {H.rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
