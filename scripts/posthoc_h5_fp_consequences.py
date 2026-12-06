"""POST HOC: H5 false-positive adjudication consequences beside the semantic/format split.

    uv run python scripts/posthoc_h5_fp_consequences.py            # artifact and summary
    uv run python scripts/posthoc_h5_fp_consequences.py --check    # write nothing; fail if stale

Why this exists (lane `h5-falsepositive-scientific-deepening`). The earlier H5 work
prices semantic and format recovery and prices false-positive rework, and the false-positive
audit gives a uniform q bound. Left open were three questions that are easy to collapse:

  * which mechanical false-positive strata carry how much one-sided margin movement if a
    future auditor upholds them;
  * whether any categorical uphold pattern can reverse H5 or move the semantic/format recall
    decomposition;
  * what the committed stratified sample can and cannot say before one verdict exists.

This script answers those from committed rows and artifacts only. It runs no episode,
reads no world, calls no model or provider, and writes no verdict. A scenario in which a
category is "forgiven" is arithmetic at the committed rework price, not a measurement that
any finding was defensible. H5 as registered is unchanged.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_fp_consequences.py"
SCHEMA = "malha-v22-posthoc-h5-fp-consequences-1"
LANE = "h5-falsepositive-scientific-deepening"
OUT_DIR = REPO / "results" / "v22_h5_fp_consequences"
OUT = OUT_DIR / "h5_fp_consequences.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)
CATEGORIES = (
    "class_present_uncited",
    "no_injected_counterpart",
    "on_benign_texture",
    "other_class_at_defect_anchor",
)
INHERITED = "inherited_prepass"
STATUSES = {
    "licensed_post_hoc": "may be written as post hoc wording, with its limits attached",
    "not_resolved": "the fields do not resolve the proposition",
    "contradicted": "the committed fields read against the proposition",
    "not_measured": "the measurement needed for the proposition does not exist",
    "forbidden": "the proposition misstates the status of this analysis and may not be written",
}
_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, ZeroDivisionError)


def _load(name: str):
    key = f"_malha_fpcons_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load("build_v22_h5")
R = H.R
T = R.T
B = T.B

EPISODES = REPO / "results" / "v22" / "episodes_v22.jsonl"
REGISTERED = REPO / "results" / "v22" / "registered_analysis.json"
FP_AUDIT = REPO / "results" / "v22" / "fp_audit" / "fp_audit.json"
FP_POPULATION = REPO / "results" / "v22" / "fp_audit" / "fp_population.jsonl"
H5_STATISTICAL = REPO / "results" / "v22_h5_statistical" / "h5_statistical.json"
H5_SEMANTIC_UTILITY = REPO / "results" / "v22_h5_semantic_utility" / "h5_semantic_utility.json"
INPUTS = (
    ("episodes", EPISODES),
    ("registered_analysis", REGISTERED),
    ("fp_audit", FP_AUDIT),
    ("fp_population", FP_POPULATION),
    ("h5_statistical", H5_STATISTICAL),
    ("h5_semantic_utility", H5_SEMANTIC_UTILITY),
)


def jloads(path: Path):
    return json.loads(path.read_text())


def mean_decimal(xs) -> Decimal:
    xs = list(xs)
    return sum(xs, ZERO) / len(xs)


def fp_count(row: dict, mode: str) -> int:
    _, summary = B._score_row(row, T.PRIMARY_PROFILE, T.PRIMARY_REWORK,
                              **T.SCORER_MODES[mode])
    return int(summary["fp"])


def subset_masks(categories: tuple[str, ...]) -> list[tuple[str, ...]]:
    out = []
    for size in range(len(categories) + 1):
        out.extend(tuple(x) for x in combinations(categories, size))
    return out


def bootstrap_lattice(base_delta: dict[int, Decimal],
                      counts: dict[str, Counter],
                      seeds: list[int]) -> dict[tuple[str, ...], dict]:
    """Scenario percentile intervals on one shared world-resampling stream.

    The stream exactly follows `build_v2_tables.paired_bootstrap`: same seed, same world
    order, same draw count, and the same order-statistic interval positions. Counts are
    world-level numbers of agent-originated false positives in the forgiven categories.
    """
    n = len(seeds)
    masks = subset_masks(CATEGORIES)
    rng = random.Random(B.BOOTSTRAP_SEED)
    draws = {mask: [] for mask in masks}
    for _ in range(B.N_RESAMPLES):
        idx = [rng.choice(seeds) for _ in seeds]
        base = sum(base_delta[s] for s in idx)
        cat_totals = {c: sum(counts[c][s] for s in idx) for c in CATEGORIES}
        for mask in masks:
            forgiven = sum(cat_totals[c] for c in mask)
            draws[mask].append(float((base + T.PRIMARY_REWORK * forgiven) / n))
    lo_i = int(0.025 * B.N_RESAMPLES)
    hi_i = int(0.975 * B.N_RESAMPLES)
    out = {}
    for mask in masks:
        xs = sorted(draws[mask])
        count = sum(counts[c][s] for c in mask for s in seeds)
        point = float(mean_decimal(base_delta[s] for s in seeds)
                      + T.PRIMARY_REWORK * Decimal(count) / n)
        ci = [xs[lo_i], xs[hi_i]]
        out[mask] = {
            "point": point,
            "ci95": ci,
            "decision": R.decide("H5", {"ci95": ci}),
            "n_worlds": n,
            "n_agent_originated_forgiven": count,
        }
    return out


def design_precision(agent_rows: list[dict], audit: dict, cell: str, n_worlds: int) -> dict:
    """Worst-case binomial design scale of the committed stratified sample.

    This is not an inferred uphold rate and not a confidence interval. It is the largest
    binomial standard error (at one half) implied by each committed stratum size and sample
    count, with finite-population scaling and stratum weights. Reliability rows are a subset
    for agreement checking and are not counted as extra primary observations.
    """
    by_cat = Counter(r["category"] for r in agent_rows)
    sampled = Counter(r["category"] for r in agent_rows if r["sampled"])
    prefix = cell + "|"
    strata = {}
    total = sum(by_cat.values())
    variance = 0.0
    for cat in CATEGORIES:
        key = prefix + cat
        rec = audit["sampling"]["strata"].get(key, {})
        n_pop = by_cat[cat]
        n_samp = sampled[cat]
        assert rec.get("size") == n_pop and rec.get("sampled") == n_samp, key
        within = (0.25 / n_samp) * max(0.0, 1.0 - n_samp / n_pop) if n_samp else 0.25
        weight = n_pop / total
        contribution = weight * weight * within
        variance += contribution
        strata[cat] = {
            "population": n_pop,
            "sampled": n_samp,
            "reliability": rec.get("reliability"),
            "inclusion_fraction": n_samp / n_pop,
            "worst_case_within_stratum_sd_at_one_half": math.sqrt(within),
            "weight_in_agent_originated_population": weight,
            "variance_contribution_at_one_half": contribution,
        }
    se = math.sqrt(variance)
    scale = float(T.PRIMARY_REWORK) * total / n_worlds
    return {
        "what": ("design-scale arithmetic under the committed seeded stratified sample; "
                 "not an inferred uphold rate, not a confidence interval, and not evidence "
                 "that the deterministic hash ranks are random draws"),
        "strata": strata,
        "n_agent_originated_population": total,
        "worst_case_uphold_share_sd_at_one_half": se,
        "brl_per_world_for_unit_uphold_share": scale,
        "same_scale_times_worst_case_sd": se * scale,
        "reliability_rows_are_not_extra_primary_observations": True,
    }


def derive() -> dict:
    reg = jloads(REGISTERED)
    audit = jloads(FP_AUDIT)
    stat = jloads(H5_STATISTICAL)
    util = jloads(H5_SEMANTIC_UTILITY)
    h5 = reg["hypotheses"]["H5"]
    primary = h5["primary"]
    a, b = primary["a"], primary["b"]
    pool, noise, mode, slice_name = primary["pool"], primary["noise"], primary["mode"], primary["slice"]
    cell = f"{pool}|{noise}|{b}"

    rows = R.load_pool_rows(EPISODES)[pool]
    means = {side: R.cell_means(rows, primary[side], noise, mode, slice_name) for side in ("a", "b")}
    seeds = sorted(set(means["a"]) & set(means["b"]))
    assert len(seeds) == primary["n_worlds"]
    base_delta = {s: means["a"][s] - means["b"][s] for s in seeds}
    assert abs(float(mean_decimal(base_delta.values())) - primary["point"]) < 1e-9

    population = [json.loads(ln) for ln in FP_POPULATION.read_text().splitlines() if ln.strip()]
    cell_rows = [r for r in population if r["cell"] == cell]
    inherited_rows = [r for r in cell_rows if r["category"] == INHERITED]
    agent_rows = [r for r in cell_rows if r["category"] != INHERITED]
    assert len(cell_rows) == audit["cells"][cell]["fp"]
    assert len(agent_rows) == audit["forgiven_contrasts"]["H5"]["agent_originated_fp"]["b"]
    assert {r["category"] for r in agent_rows} <= set(CATEGORIES)

    counts = {c: Counter() for c in CATEGORIES}
    for r in agent_rows:
        counts[r["category"]][r["seed"]] += 1
    lattice = bootstrap_lattice(base_delta, counts, seeds)

    # Episode-row false-positive counts are needed for the exact accounting bridge. The H5
    # cell has one episode per world; if that changes this artifact must be revised rather
    # than silently averaging a count whose loss has already been averaged.
    fp_n = {side: {} for side in ("a", "b")}
    for side in ("a", "b"):
        sel = [r for r in rows if r["arm"] == primary[side] and r["noise"] == noise]
        by_seed = defaultdict(list)
        for r in sel:
            by_seed[r["seed"]].append(r)
        assert sorted(by_seed) == seeds
        assert all(len(v) == 1 for v in by_seed.values())
        fp_n[side] = {s: fp_count(by_seed[s][0], mode) for s in seeds}

    fp_term_base = {s: T.PRIMARY_REWORK * Decimal(fp_n["a"][s] - fp_n["b"][s]) for s in seeds}
    gross_recall = {s: base_delta[s] - fp_term_base[s] for s in seeds}
    stat_stats = stat["estimands"]["series_stats"]
    assert abs(float(mean_decimal(fp_term_base.values())) - stat_stats["false_positive_term"]["point"]) < 1e-6
    assert abs(float(mean_decimal(gross_recall.values())) - stat_stats["gross_recall_term"]["point"]) < 1e-6

    scenarios = []
    base_point = float(mean_decimal(base_delta.values()))
    base_fp_point = float(mean_decimal(fp_term_base.values()))
    for mask in subset_masks(CATEGORIES):
        row = lattice[mask]
        forgiven_by_seed = {s: sum(counts[c][s] for c in mask) for s in seeds}
        fp_after = {
            s: T.PRIMARY_REWORK * Decimal(fp_n["a"][s] - (fp_n["b"][s] - forgiven_by_seed[s]))
            for s in seeds
        }
        fp_point = float(mean_decimal(fp_after.values()))
        uplift = row["point"] - base_point
        scenarios.append({
            "id": "none" if not mask else "+".join(mask),
            "forgiven_categories": list(mask),
            **row,
            "q_equivalent_share_of_agent_originated": row["n_agent_originated_forgiven"] / len(agent_rows),
            "uplift_brl_per_world_from_registered_scoring": uplift,
            "false_positive_term_point_after": fp_point,
            "false_positive_term_shift_equals_margin_uplift": abs((fp_point - base_fp_point) - uplift) < 1e-6,
            "recall_terms_changed": False,
            "decision_same_as_registered": row["decision"] == h5["decision_primary"],
        })

    by_category = Counter(r["category"] for r in agent_rows)
    by_kind = Counter(H.kind_of(r["claimed_class"]) for r in agent_rows)
    by_category_class = Counter((r["category"], r["claimed_class"]) for r in agent_rows)
    category_rows = []
    for cat in CATEGORIES:
        count = by_category[cat]
        category_rows.append({
            "category": cat,
            "agent_originated_count": count,
            "share_of_agent_originated": count / len(agent_rows),
            "maximum_one_sided_uplift_brl_per_world": float(T.PRIMARY_REWORK) * count / len(seeds),
            "sampled": sum(1 for r in agent_rows if r["category"] == cat and r["sampled"]),
        })
    kind_rows = []
    for kind in ("surface_form", "semantic", "other"):
        count = by_kind[kind]
        kind_rows.append({
            "kind": kind,
            "agent_originated_claimed_count": count,
            "share_of_agent_originated": count / len(agent_rows),
            "maximum_one_sided_uplift_brl_per_world": float(T.PRIMARY_REWORK) * count / len(seeds),
        })

    endpoint = audit["forgiven_contrasts"]["H5"]["steps"]
    empty = scenarios[0]
    full = scenarios[-1]
    endpoint_controls = {
        "empty_equals_q0_point": abs(empty["point"] - endpoint[0]["point"]) < 1e-9,
        "empty_equals_q0_ci95": empty["ci95"] == endpoint[0]["ci95"],
        "full_equals_q1_point": abs(full["point"] - endpoint[-1]["point"]) < 1e-9,
        "full_equals_q1_ci95": full["ci95"] == endpoint[-1]["ci95"],
        "q0_is_registered": endpoint[0]["q"] == 0.0,
        "q1_is_all_agent_originated": endpoint[-1]["q"] == 1.0,
    }

    semantic_format_invariance = {
        "what": ("false-positive forgiveness subtracts rework only. It cannot change matched "
                 "defects, missed-defect exposure, the surface-form/semantic/other recall terms, "
                 "or the observed semantic-versus-surface utility share in these artifacts."),
        "unchanged_points_brl_per_world": {
            k: stat_stats[k]["point"] for k in (
                "net_recall_surface_form", "net_recall_semantic", "net_recall_other", "gross_recall_term")
        },
        "unchanged_utility_ratios": {
            k: util["ratio_of_means_bootstrap"][k] for k in (
                "semantic_share_of_surface_plus_semantic_recovery",
                "surface_share_of_surface_plus_semantic_recovery")
        },
        "semantic_reference_level_status": util["semantic_format_share"]["reference_level_status"],
        "false_positive_term_base_point": base_fp_point,
        "accounting_identity": "registered_margin = gross_recall_term + false_positive_term",
    }

    return {
        "a": a, "b": b, "pool": pool, "noise": noise, "mode": mode, "slice": slice_name,
        "cell": cell, "seeds": seeds, "n_worlds": len(seeds),
        "registered_h5": {
            "point": primary["point"], "ci95": primary["ci95"], "decision": h5["decision_primary"],
        },
        "population": {
            "cell_false_positives": len(cell_rows),
            "inherited_prepass": len(inherited_rows),
            "agent_originated": len(agent_rows),
            "sampled_agent_originated": sum(1 for r in agent_rows if r["sampled"]),
            "by_category": category_rows,
            "by_claimed_kind": kind_rows,
            "by_category_and_claimed_class": [
                {"category": cat, "claimed_class": cls, "count": n}
                for (cat, cls), n in sorted(by_category_class.items())
            ],
        },
        "scenario_lattice": {
            "what": ("every all-or-none subset of the four mechanical agent-originated "
                     "categories. None is a verdict or a truth measurement. Partial "
                     "within-category selections are not rerun as though a mixture were a "
                     "measurement; their mean uplift is bounded by item count and their "
                     "per-world uplift is nonnegative in this one-sided frame."),
            "partial_selection_robustness": {
                "per_item_mean_uplift_brl_per_world": float(T.PRIMARY_REWORK) / len(seeds),
                "minimum_total_uplift_brl_per_world": 0.0,
                "maximum_total_uplift_brl_per_world": float(T.PRIMARY_REWORK) * len(agent_rows) / len(seeds),
                "per_world_uplift_nonnegative": True,
                "shared_bootstrap_draw_cannot_fall_below_registered_scoring": True,
                "decision_reversal_possible_within_frame": False,
                "what": ("arithmetic support for the negative robustness result: every forgiven "
                         "item has the same committed rework price, so a partial selection's "
                         "mean uplift is its item count times that price divided by worlds; "
                         "because the per-world adjustment is never negative, no shared bootstrap "
                         "draw of a partial selection falls below the registered-scoring draw. "
                         "This is not a statement about truth or about evidence outside the frame."),
            },
            "bootstrap": {
                "seed": B.BOOTSTRAP_SEED,
                "n_resamples": B.N_RESAMPLES,
                "shared_world_stream": True,
                "interval": "same order-statistic percentile positions as the registered paired bootstrap",
            },
            "rows": scenarios,
            "endpoint_controls": endpoint_controls,
        },
        "semantic_format_invariance": semantic_format_invariance,
        "adjudication_design_precision": design_precision(agent_rows, audit, cell, len(seeds)),
        "hand_audit": audit["hand_audit"],
        "committed_artifacts_read": {
            "statistical_schema": stat["schema"],
            "semantic_utility_schema": util["schema"],
            "fp_audit_schema": audit["schema"],
        },
    }


def framing(h: dict) -> list[dict]:
    rows = h["scenario_lattice"]["rows"]
    all_same = all(r["decision_same_as_registered"] for r in rows)
    all_positive_uplift = all(r["uplift_brl_per_world_from_registered_scoring"] >= 0 for r in rows)
    kinds = {r["kind"]: r for r in h["population"]["by_claimed_kind"]}
    surface_zero = kinds["surface_form"]["agent_originated_claimed_count"] == 0
    no_verdicts = h["hand_audit"]["status"] == "not_done" and h["hand_audit"]["n_verdicts"] == 0

    def rec(cid, claim, status, wording):
        return {"id": cid, "claim": claim, "status": status,
                "status_meaning": STATUSES[status], "safe_wording": wording}

    return [
        rec("false_positive_adjudication_can_reverse_h5_direction",
            "A false-positive adjudication could reverse the registered H5 direction.",
            "contradicted" if all_same and all_positive_uplift else "not_resolved",
            "Within this one-sided post hoc frame, forgiveness only removes rework and every "
            "categorical scenario vertex keeps the registered H5 decision; this is a bound on "
            "decision movement, not an adjudication outcome."),
        rec("false_positive_adjudication_moves_semantic_format_split",
            "False-positive adjudication can move the semantic-versus-format recall split.",
            "contradicted",
            "The audit forgiveness frame subtracts rework only; it cannot change matched "
            "defects, missed-defect exposure or the semantic/surface recall terms."),
        rec("semantic_claimed_false_positives_are_semantic_recall_evidence",
            "False positives claiming semantic classes are evidence for semantic recall.",
            "forbidden",
            "A false positive's claimed class is not a true positive and is not recall evidence; "
            "even an upheld defensible flag would only alter rework in this bounded frame."),
        rec("surface_format_class_dominates_h5_false_positive_burden",
            "The H5 false-positive burden is dominated by the surface date-format class.",
            "contradicted" if surface_zero else "not_resolved",
            "In this cell no agent-originated false positive claims the surface date-format "
            "class; that absence is a committed-row description of one cell, not a general law."),
        rec("category_scenario_lattice_measures_truth",
            "The all-or-none category scenarios measure which findings were truly defensible.",
            "forbidden" if no_verdicts else "not_measured",
            "The lattice is scenario arithmetic. No human verdict is committed, so it measures "
            "consequences if categories were upheld, not whether they should be."),
        rec("sample_design_estimates_an_uphold_rate",
            "The committed sample already estimates an uphold rate.",
            "not_measured" if no_verdicts else "not_resolved",
            "The sample supplies strata and design scale only until verdicts exist; its "
            "worst-case precision arithmetic is not an estimate of truth."),
        rec("inherited_prepass_false_positives_are_agent_originated",
            "Inherited pre-pass false positives are agent-originated false positives.",
            "contradicted",
            "The inherited pre-pass category is reported separately and is outside the D064 "
            "agent-originated forgiveness bound."),
        rec("posthoc_fp_consequence_analysis_is_confirmatory",
            "This false-positive consequence analysis is confirmatory.",
            "forbidden",
            "This analysis is post hoc and exploratory; it does not move the registered H5 "
            "reading and does not adjudicate any finding."),
    ]


def guard_report(h: dict) -> list[dict]:
    def holds(gid, ok, what):
        return {"id": gid, "holds": bool(ok), "what": what}

    try:
        inputs_ok = all(T.sha256_file(REPO / v["path"]) == v["sha256"] for v in h["inputs"].values())
    except _ERRORS:
        inputs_ok = False
    try:
        rows = h["scenario_lattice"]["rows"]
        cats = {r["category"]: r["agent_originated_count"] for r in h["population"]["by_category"]}
        lattice_ok = (len(rows) == 2 ** len(CATEGORIES)
                      and sum(r["n_agent_originated_forgiven"] for r in rows
                              if len(r["forgiven_categories"]) == 1)
                      == sum(cats.values()))
        endpoints = h["scenario_lattice"]["endpoint_controls"]
        endpoint_ok = all(endpoints.values())
        accounting_ok = all(r["false_positive_term_shift_equals_margin_uplift"] and not r["recall_terms_changed"]
                            for r in rows)
        semantic_ok = (h["semantic_format_invariance"]["unchanged_utility_ratios"]
                       ["semantic_share_of_surface_plus_semantic_recovery"]["point"]
                       + h["semantic_format_invariance"]["unchanged_utility_ratios"]
                       ["surface_share_of_surface_plus_semantic_recovery"]["point"] == 1.0)
        no_verdicts = h["hand_audit"]["status"] == "not_done" and h["hand_audit"]["n_verdicts"] == 0
        framing_ok = {f["id"]: f["status"] for f in h["wording_controls"]["sentences"]} == \
            {f["id"]: f["status"] for f in framing(h)}
    except _ERRORS:
        lattice_ok = endpoint_ok = accounting_ok = semantic_ok = no_verdicts = framing_ok = False
    return [
        holds("input_hashes_current", inputs_ok,
              "every named committed input still has the hash the artifact was built from"),
        holds("scenario_lattice_is_exhaustive", lattice_ok,
              "the lattice has every subset of the four agent-originated mechanical categories"),
        holds("uniform_q_endpoints_reproduce_fp_audit", endpoint_ok,
              "the empty and full vertices reproduce the committed q endpoints exactly"),
        holds("forgiveness_moves_rework_not_recall", accounting_ok,
              "every scenario's false-positive-term shift equals its margin uplift and recall is unchanged"),
        holds("semantic_surface_share_frame_remains_a_complement", semantic_ok,
              "the copied observed utility shares remain complements and are not recomputed as causal shares"),
        holds("no_human_verdict_or_truth_fabricated", no_verdicts,
              "the hand audit is still not done and the artifact carries no verdicts"),
        holds("framing_statuses_as_declared", framing_ok,
              "the wording-control statuses are the ones the committed fields imply"),
    ]


def build() -> dict:
    d = derive()
    h = {
        "schema": SCHEMA,
        "generated_by": SCRIPT,
        "lane": LANE,
        "status": "post_hoc",
        "evidential_status": "exploratory",
        "not_a_registered_reading": ("H5 as registered is unchanged. No episode, world, model "
                                     "or provider was run; no false-positive verdict exists or "
                                     "is fabricated here."),
        "what": ("H5 false-positive adjudication consequence lattice, design precision, and "
                 "the invariance of the semantic/format recall decomposition under rework-only "
                 "forgiveness"),
        "cell": {
            "pool": d["pool"], "noise": d["noise"], "floor": d["a"], "agent": d["b"],
            "mode": d["mode"], "slice": d["slice"], "n_worlds": d["n_worlds"],
            "fp_rework_brl": float(T.PRIMARY_REWORK),
        },
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in INPUTS},
        "registered_h5": {**d["registered_h5"], "status": "registered (H5)"},
        "population": d["population"],
        "scenario_lattice": d["scenario_lattice"],
        "semantic_format_invariance": d["semantic_format_invariance"],
        "adjudication_design_precision": d["adjudication_design_precision"],
        "hand_audit": d["hand_audit"],
        "limits": [
            "post hoc: the categories, sample and consequence questions were fixed after the v2.2 rows existed",
            "one cell, clean scans, one agent arm, one episode per world",
            "no false positive has been judged by a person; every uphold scenario is arithmetic, not truth",
            "forgiveness is one-sided for agent-originated false positives and cannot represent new floor evidence",
            "the scenario vertices are all-or-none category stresses; partial rates are linear mixtures, not independent measurements",
            "false-positive forgiveness changes rework only and cannot repair the unpaired-wording-pool limitation of the semantic decomposition",
            "the semantic reference level remains arithmetic under an assumption, not a measured repaired rule",
            "design precision is a worst-case planning scale, not a confidence interval or an inferred uphold rate",
        ],
    }
    h["wording_controls"] = {"status_vocabulary": STATUSES, "sentences": framing(h)}
    h["guards"] = {"report": guard_report(h), "route": {
        "what": "a guard that does not hold is a new dated entry and rewording, not silent prose repair"}}
    return h


def money(x) -> str:
    return f"{float(x):+,.0f}"


def money_plain(x) -> str:
    return f"{float(x):,.0f}"


def money_tenth(x, sign: bool = False) -> str:
    return f"{float(x):+,.1f}" if sign else f"{float(x):,.1f}"


def ci_money(ci) -> str:
    return f"[{money(ci[0])}, {money(ci[1])}]"


def pct(x) -> str:
    return f"{100 * float(x):.1f}%"


def summary_md(h: dict) -> str:
    pop = h["population"]
    lattice = h["scenario_lattice"]
    sem = h["semantic_format_invariance"]
    design = h["adjudication_design_precision"]
    L = [
        "# POST HOC — H5 false-positive consequences and the semantic/format boundary",
        "",
        ("Generated by `scripts/posthoc_h5_fp_consequences.py` from committed rows and artifacts "
         "named in `inputs`. Not a registered reading: H5 as registered is unchanged. No episode, "
         "world, model or provider was run. No false-positive verdict exists here; every uphold "
         "scenario is arithmetic, not truth."),
        "",
        (f"Cell: `{h['cell']['pool']}`, `{h['cell']['noise']}`, floor `{h['cell']['floor']}`, "
         f"agent `{h['cell']['agent']}`. Positive deltas mean the agent is cheaper, BRL per world."),
        "",
        "## 1. Population and claim-class boundary",
        "",
        (f"The cell has {pop['cell_false_positives']} false positives as the primary scorer counts "
         f"them: {pop['inherited_prepass']} inherited from the pre-pass and "
         f"{pop['agent_originated']} agent-originated items inside the D064 forgiveness frame. "
         f"{pop['sampled_agent_originated']} agent-originated items are in the committed primary sample."),
        "",
        "| mechanical category | agent-originated | sampled | maximum one-sided uplift |",
        "|---|---:|---:|---:|",
    ]
    for r in pop["by_category"]:
        L.append(f"| `{r['category']}` | {r['agent_originated_count']} | {r['sampled']} | "
                 f"{money_tenth(r['maximum_one_sided_uplift_brl_per_world'])} |")
    L += [
        "",
        "| claimed class kind | agent-originated | share | maximum one-sided uplift |",
        "|---|---:|---:|---:|",
    ]
    for r in pop["by_claimed_kind"]:
        L.append(f"| `{r['kind']}` | {r['agent_originated_claimed_count']} | {pct(r['share_of_agent_originated'])} | "
                 f"{money_tenth(r['maximum_one_sided_uplift_brl_per_world'])} |")
    L += [
        "",
        ("A claimed semantic-class false positive is not semantic recall evidence. It is a false-positive "
         "claim whose class field is semantic; even if a person later upholds it as defensible, this frame "
         "removes rework and creates no matched-defect exposure."),
        "",
        "## 2. Exhaustive mechanical-category scenario lattice",
        "",
        (lattice["what"][0].upper() + lattice["what"][1:] + " The intervals use one shared "
         "world-resampling stream, so scenario comparisons are paired rather than independent evidence. "
         f"Each forgiven item carries {money_tenth(lattice['partial_selection_robustness']['per_item_mean_uplift_brl_per_world'])} "
         "BRL per world of mean uplift at the committed rework price."),
        "",
        "| forgiven categories | items | q-equivalent | uplift | margin [95% interval] | decision |",
        "|---|---:|---:|---:|---|---|",
    ]
    for r in lattice["rows"]:
        cats = "none" if not r["forgiven_categories"] else ", ".join(f"`{c}`" for c in r["forgiven_categories"])
        L.append(f"| {cats} | {r['n_agent_originated_forgiven']} | "
                 f"{pct(r['q_equivalent_share_of_agent_originated'])} | "
                 f"{money_tenth(r['uplift_brl_per_world_from_registered_scoring'], sign=True)} | "
                 f"{money(r['point'])} {ci_money(r['ci95'])} | `{r['decision']}` |")
    empty, full = lattice["rows"][0], lattice["rows"][-1]
    L += [
        "",
        (f"The empty vertex reproduces the committed q=0 row exactly and the full vertex reproduces q=1 "
         f"exactly: {money(empty['point'])} {ci_money(empty['ci95'])} and {money(full['point'])} "
         f"{ci_money(full['ci95'])}. Since forgiveness can only remove agent rework inside this frame, "
         "no categorical vertex or partial within-category selection reverses the registered direction: "
         "the per-world adjustment is nonnegative on the shared resamples. That is "
         "a negative robustness result about decision leverage, not a verdict that any flag is defensible."),
        "",
        "## 3. What adjudication cannot move: semantic/format recall accounting",
        "",
        "| term | point, unchanged by false-positive forgiveness |",
        "|---|---:|",
    ]
    for key, label in (
        ("net_recall_surface_form", "surface-form recovery"),
        ("net_recall_semantic", "semantic recovery"),
        ("net_recall_other", "classes not reworded"),
        ("gross_recall_term", "gross recall before false-positive rework"),
    ):
        L.append(f"| {label} | {money(sem['unchanged_points_brl_per_world'][key])} |")
    ratio = sem["unchanged_utility_ratios"]["semantic_share_of_surface_plus_semantic_recovery"]
    L += [
        "",
        (f"The observed semantic share of surface-plus-semantic recovery remains {pct(ratio['point'])} "
         f"under every false-positive forgiveness scenario, because both numerator and denominator are "
         "recall terms and forgiveness is rework-only. The semantic reference level remains "
         f"`{sem['semantic_reference_level_status']}`. This does not strengthen the semantic result: the "
         "earlier reference-level fragility and unresolved component ordering remain in force."),
        "",
        "## 4. Adjudication design scale before verdicts",
        "",
        "| stratum | population | sampled | worst-case within-stratum SD at one half |",
        "|---|---:|---:|---:|",
    ]
    for cat, r in design["strata"].items():
        L.append(f"| `{cat}` | {r['population']} | {r['sampled']} | {pct(r['worst_case_within_stratum_sd_at_one_half'])} |")
    L += [
        "",
        (f"At the least favorable binomial proportion, the committed stratified primary sample has design-scale "
         f"standard deviation {pct(design['worst_case_uphold_share_sd_at_one_half'])} for the population share. "
         f"Moving the upheld share from zero to one is {money_tenth(design['brl_per_world_for_unit_uphold_share'])} "
         f"BRL per world, so the same design scale is {money_tenth(design['same_scale_times_worst_case_sd'])} "
         "BRL per world. "
         "This is planning arithmetic under the documented seeded sample, not an inferred uphold rate or a "
         "confidence interval. Reliability rows are a subset for agreement checking and are not extra primary observations."),
        "",
        "## 5. Generated wording controls",
        "",
        "| claim | status | generated safe wording |",
        "|---|---|---|",
    ]
    for f in h["wording_controls"]["sentences"]:
        L.append(f"| {f['claim']} | {f['status'].replace('_', ' ')} | {f['safe_wording']} |")
    L += ["", "## Guards", ""]
    for g in h["guards"]["report"]:
        L.append(f"- `{g['id']}`: {'holds' if g['holds'] else 'does not hold'}")
    L += ["", "Limits:", *[f"- {x}" for x in h["limits"]]]
    return "\n".join(L) + "\n"


def _json(h: dict) -> str:
    return json.dumps(h, indent=1, sort_keys=True) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = build()
    if guarded:
        bad = [r["id"] for r in h["guards"]["report"] if not r["holds"]]
        if bad:
            raise SystemExit("posthoc h5 fp consequence guard failure: " + ", ".join(bad))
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
        stale = [H.rel(p) for p, text in outs.items() if not p.exists() or p.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc h5 fp consequences: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in outs.items():
        path.write_text(text)
        print(f"wrote {H.rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
