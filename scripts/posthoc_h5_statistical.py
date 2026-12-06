"""POST HOC: interval, cost and multiplicity sensitivity of the H5 decomposition.

    uv run python scripts/posthoc_h5_statistical.py            # artifact and summary
    uv run python scripts/posthoc_h5_statistical.py --check    # write nothing; fail if stale

Why this exists (lane `h5-semantic-statistical-deepening-retry`). D126 priced the
cell defect by defect, D150 split the margin into a parser term and a residual, and
the interaction build crossed the date repair with a semantic reference level. Three
statistical questions were still easy to misread across those artifacts:

  (a) whether an answer depends on the interval recipe, on one world, or on the
      resampling seed;
  (b) what the decomposition means in money once the false-positive term is put
      beside the recall terms, rather than in defect counts alone;
  (c) which post hoc comparisons remain visible once the family they were read in
      is named, instead of quoting the smallest raw p by itself.

This script answers those three from the committed rows only. It runs no episode,
reads no world and calls no model or provider. The semantic reference level of the
interaction build is still an assumption, not an arm. The registered H5 contrast is
recomputed only as a control and is not a member of the post hoc multiplicity family.

One scoring path: every loss comes from `build_v2_tables._score_row` through the
ledger of `scripts/posthoc_h5_depth.py`; every primary interval and permutation p
comes from `build_v22_tables.paired_stats`; every H5 decision label comes from
`build_v22_registered.decide`. The D150 parser term and the interaction build's
semantic component are recomputed and required to equal their committed artifacts
before anything else is read.

No result figure is typed here. Interval levels, the sensitivity resampling count,
the family members and the significance threshold are design parameters.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import random
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_statistical.py"
SCHEMA = "malha-v22-posthoc-h5-statistical-deepening-1"
LANE = "h5-semantic-statistical-deepening-retry"
OUT_DIR = REPO / "results" / "v22_h5_statistical"
OUT = OUT_DIR / "h5_statistical.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)
ALPHA = 0.05
ALPHA_GRID = (0.90, 0.95, 0.99)
SENSITIVITY_RESAMPLES = 2000
SEED_OFFSETS = (0, 1, 2, 3, 4)


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


I = _load("posthoc_h5_interaction")
C = I.C
P = C.P
H, R, T, B = P.H, P.R, P.T, P.B
SURFACE, SEMANTIC, TOLERANT = P.SURFACE, P.SEMANTIC, P.TOLERANT
KINDS = C.KINDS
INTERACTION_ART = I.OUT
INPUTS = (*C.INPUTS, ("h5_counterfactual", C.OUT), ("h5_interaction", INTERACTION_ART))
FD = "framing_statuses_as_declared"
GUARD_KINDS = C.GUARD_KINDS
STATUSES = {
    "licensed_post_hoc": "may be written as post hoc wording, with its limits attached",
    "point_only": "the point has that sign, but the interval does not resolve it",
    "not_resolved": "the fields do not resolve the proposition",
    "contradicted": "the committed fields read against the proposition",
    "not_measured": "the measurement needed for the proposition does not exist",
    "forbidden": "the proposition misstates the status of this analysis and may not be written",
    "unreadable": "a field the status reads is absent or malformed",
}
_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, ZeroDivisionError)


# ---------------------------------------------------------------------------
# numerical helpers
# ---------------------------------------------------------------------------
def interval_reading(ci: list[float] | None) -> str:
    if ci is None:
        return "no_data"
    return "above_zero" if ci[0] > 0 else "below_zero" if ci[1] < 0 else "not_resolved"


def slim_stats(series: dict[int, Decimal], strata: dict[int, str]) -> dict:
    """A term against zero, with the project interval recipes and sign-flip p."""
    zero = {s: ZERO for s in series}
    st = T.paired_stats(series, zero, strata)
    assert st is not None
    out = {k: st[k] for k in (
        "point", "ci95", "ci95_bca", "ci95_stratified", "n_worlds", "n_strata",
        "loo_range", "n_nonzero", "n_positive", "n_negative", "top3_abs_share",
        "sign_test_p", "perm_p", "sd_delta")}
    out["decision"] = R.decide("H5", st)
    out["reading_by_interval"] = {
        "percentile": interval_reading(st["ci95"]),
        "bca": interval_reading(st["ci95_bca"]),
        "stratified": interval_reading(st["ci95_stratified"]),
    }
    return out


def bootstrap_means(series: dict[int, Decimal], seeds: list[int] | None = None,
                    n_resamples: int = B.N_RESAMPLES, seed: int = B.BOOTSTRAP_SEED,
                    omit: int | None = None) -> list[float]:
    """Percentile-bootstrap means of one world-level term against zero."""
    shared = sorted(series if seeds is None else seeds)
    if omit is not None:
        shared = [s for s in shared if s != omit]
    rng = random.Random(seed)
    out = []
    for _ in range(n_resamples):
        idx = [rng.choice(shared) for _ in shared]
        out.append(float(sum(series[i] for i in idx) / len(idx)))
    return sorted(out)


def ci_at(draws: list[float], level: float) -> list[float]:
    tail = (1.0 - level) / 2.0
    return [T._pct(draws, tail), T._pct(draws, 1.0 - tail)]


def holm(pvals: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvals.items(), key=lambda kv: kv[1])
    out, running = {}, 0.0
    for i, (k, p) in enumerate(ordered):
        running = max(running, min(1.0, (len(ordered) - i) * p))
        out[k] = running
    return out


def benjamini_hochberg(pvals: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvals.items(), key=lambda kv: kv[1])
    out, running = {}, 1.0
    for i in range(len(ordered) - 1, -1, -1):
        k, p = ordered[i]
        running = min(running, p * len(ordered) / (i + 1))
        out[k] = running
    return out


def mean_dec(series: dict[int, Decimal]) -> Decimal:
    return sum(series.values(), ZERO) / len(series)


def money(x) -> str:
    return f"{float(x):+,.0f}"


def money_pair(ci) -> str:
    return f"[{money(ci[0])}, {money(ci[1])}]"


# ---------------------------------------------------------------------------
# derivation from the committed rows
# ---------------------------------------------------------------------------
def derive() -> dict:
    by_pool = R.load_pool_rows(C.EPISODES)
    reg = json.loads(C.REGISTERED.read_text())
    cfa = json.loads(C.OUT.read_text())
    ia = json.loads(INTERACTION_ART.read_text())
    dp = json.loads(P.OUT.read_text())
    h5 = reg["hypotheses"]["H5"]
    p = h5["primary"]
    a, b, pool, noise = p["a"], p["b"], p["pool"], p["noise"]
    comp = h5["companion"]["contrast"]
    cf = [json.loads(ln) for ln in C.DATE_ROWS.read_text().splitlines() if ln.strip()]
    rows = by_pool[pool] + [r for r in cf if r["pool"] == pool]

    def cell(rs, arm, nz):
        sel = [r for r in rs if r["arm"] == arm and r["noise"] == nz]
        out = {r["seed"]: r for r in sel}
        assert len(out) == len(sel), f"one episode per world expected: {arm}"
        return out

    cells = {arm: cell(rows, arm, noise) for arm in (a, TOLERANT, b)}
    seeds = sorted(cells[a])
    n_w = len(seeds)
    assert n_w == p["n_worlds"] and all(sorted(c) == seeds for c in cells.values())
    strata = {s: v for (nz, s), v in T.world_strata(list(cells[a].values())).items()}
    ccells = {arm: cell(by_pool[comp["pool"]], arm, comp["noise"]) for arm in (a, b)}
    cseeds = sorted(ccells[a])
    led = P.ledger(cells)
    cled = P.ledger(ccells)
    assert json.loads(P._json({"e": led}))["e"] == dp["ledger"]["entries"], \
        "the ledger differs from results/v22/posthoc_h5_depth/h5_depth.json"

    full = lambda arm: {s: P.score(cells[arm][s], T.PRIMARY_REWORK)[0] for s in seeds}
    fa, ft, fb = full(a), full(TOLERANT), full(b)
    fp_n = {arm: {s: P.score(cells[arm][s])[1]["fp"] for s in seeds} for arm in cells}

    margin = {s: fa[s] - fb[s] for s in seeds}
    parser = {s: fa[s] - ft[s] for s in seeds}
    residual = {s: ft[s] - fb[s] for s in seeds}

    cu = C.recall_units(cled, a, cseeds)
    original_recall = {}
    for cls in SEMANTIC:
        found = sum(cu[s][cls][0] for s in cseeds)
        total = sum(cu[s][cls][1] for s in cseeds)
        assert total > 0
        original_recall[cls] = Decimal(found) / Decimal(total)
    credit = {s: ZERO for s in seeds}
    for e in led:
        if e["kind"] == "semantic" and not e["found"][a]:
            credit[e["seed"]] += e["exposure"] * original_recall[e["defect_class"]]
    remainder = {s: residual[s] - credit[s] for s in seeds}
    component_diff = {s: parser[s] - credit[s] for s in seeds}

    def net_recall(kind: str) -> dict[int, Decimal]:
        return {s: sum((e["exposure"] * (int(e["found"][b]) - int(e["found"][a]))
                        for e in led if e["seed"] == s and e["kind"] == kind), ZERO)
                for s in seeds}

    by_kind = {k: net_recall(k) for k in KINDS}
    fp_term = {s: T.PRIMARY_REWORK * (fp_n[a][s] - fp_n[b][s]) for s in seeds}
    gross_recall = {s: sum((by_kind[k][s] for k in KINDS), ZERO) for s in seeds}
    fp_excess = {s: Decimal(fp_n[b][s] - fp_n[a][s]) for s in seeds}

    accounting_error = {
        s: margin[s] - (gross_recall[s] + fp_term[s]) for s in seeds}
    for s in seeds:
        assert accounting_error[s] == ZERO
        assert margin[s] == parser[s] + credit[s] + remainder[s]
    assert all(parser[s] == by_kind["surface_form"][s] for s in seeds), \
        "the parser term no longer equals the net surface-form recall term in this cell"

    series = {
        "registered_margin": margin,
        "parser_term": parser,
        "semantic_lexicon_component": credit,
        "parser_minus_semantic_component": component_diff,
        "residual_after_date_repair": residual,
        "remainder_after_both_reference_levels": remainder,
        "net_recall_surface_form": by_kind["surface_form"],
        "net_recall_semantic": by_kind["semantic"],
        "net_recall_other": by_kind["other"],
        "gross_recall_term": gross_recall,
        "false_positive_term": fp_term,
    }
    stats = {k: slim_stats(v, strata) for k, v in series.items()}

    # Required continuity with the committed artifacts; these are controls, not inputs
    # transcribed into this one.
    d150_terms = cfa["normalisation_only"]["decomposition"]["terms"]
    ia_terms = ia["factorial"]["components"]["terms"]
    assert stats["registered_margin"]["ci95"] == p["ci95"]
    assert json.loads(P._json(stats["parser_term"]))["ci95"] == d150_terms["parser_term"]["ci95"]
    assert json.loads(P._json(stats["semantic_lexicon_component"]))["ci95"] == \
        ia_terms["semantic_lexicon"]["ci95"]
    assert json.loads(P._json(stats["remainder_after_both_reference_levels"]))["ci95"] == \
        ia_terms["remainder"]["ci95"]

    # The exact money ledger by kind and semantic class.
    tallies = P.by_class_and_kind(led, a, b, n_w)

    # Joint resamples for the false-positive break-even price: mean gross recall divided
    # by mean excess agent false positives. This is an accounting ratio, not a causal price.
    rng = random.Random(B.BOOTSTRAP_SEED)
    ratio_draws, margin_draws, gross_draws, den_draws = [], [], [], []
    denominator_not_positive = 0
    for _ in range(B.N_RESAMPLES):
        idx = [rng.choice(seeds) for _ in seeds]
        den = sum(fp_excess[i] for i in idx)
        gross = sum(gross_recall[i] for i in idx)
        margin_draws.append(float(sum(margin[i] for i in idx) / len(idx)))
        gross_draws.append(float(gross / len(idx)))
        den_draws.append(float(den / len(idx)))
        if den > 0:
            ratio_draws.append(float(gross / den))
        else:
            denominator_not_positive += 1
    ratio_draws.sort()
    ratio_point = mean_dec(gross_recall) / mean_dec(fp_excess)
    ratio_ci = [T._pct(ratio_draws, 0.025), T._pct(ratio_draws, 0.975)]

    return {
        "a": a, "b": b, "pool": pool, "noise": noise, "n_worlds": n_w,
        "seeds": seeds, "strata": strata, "ledger": led, "series": series,
        "stats": stats, "tallies": tallies, "fp_n": fp_n,
        "false_positive_ratio": {
            "point": ratio_point, "ci95": ratio_ci, "draws": ratio_draws,
            "n_resamples": B.N_RESAMPLES,
            "n_resamples_denominator_not_positive": denominator_not_positive,
            "share_of_resamples_above_primary_price":
                sum(x > float(T.PRIMARY_REWORK) for x in ratio_draws) / len(ratio_draws),
            "mean_excess_agent_false_positives_per_world": mean_dec(fp_excess),
            "mean_gross_recall_term_per_world": mean_dec(gross_recall),
        },
        "registered_primary": p,
        "interaction_artifact": ia,
        "counterfactual_artifact": cfa,
    }


# ---------------------------------------------------------------------------
# analysis sections
# ---------------------------------------------------------------------------
def interval_sensitivity(series: dict[str, dict[int, Decimal]], stats: dict[str, dict],
                         seeds: list[int]) -> dict:
    methods, alpha, seed_rows, loo = {}, {}, {}, {}
    for name, st in stats.items():
        rd = st["reading_by_interval"]
        methods[name] = {
            **rd,
            "all_three_agree": len(set(rd.values())) == 1,
            "primary_reading": rd["percentile"],
        }

        draws = bootstrap_means(series[name])
        # Control: the registered stream is the percentile interval of paired_stats.
        assert ci_at(draws, 0.95) == st["ci95"]
        alpha[name] = {}
        for level in ALPHA_GRID:
            ci = ci_at(draws, level)
            alpha[name][str(level)] = {"ci": ci, "reading": interval_reading(ci)}
        alpha[name]["all_levels_agree"] = len({v["reading"] for v in alpha[name].values()
                                               if isinstance(v, dict)}) == 1

        rows = []
        for off in SEED_OFFSETS:
            d = bootstrap_means(series[name], n_resamples=SENSITIVITY_RESAMPLES,
                                seed=B.BOOTSTRAP_SEED + off)
            ci = ci_at(d, 0.95)
            rows.append({"seed_offset": off, "ci95": ci, "reading": interval_reading(ci),
                         "n_resamples": SENSITIVITY_RESAMPLES})
        seed_rows[name] = {
            "rows": rows,
            "all_seeds_agree": len({r["reading"] for r in rows}) == 1,
            "seed_stream_note": ("offsets of the project bootstrap seed; shorter auxiliary "
                                 "streams, so Monte Carlo width is part of the sensitivity"),
        }

        deletions = []
        base_reading = st["reading_by_interval"]["percentile"]
        for omit in seeds:
            d = bootstrap_means(series[name], n_resamples=SENSITIVITY_RESAMPLES,
                                seed=B.BOOTSTRAP_SEED, omit=omit)
            ci = ci_at(d, 0.95)
            left = {s: v for s, v in series[name].items() if s != omit}
            point = float(mean_dec(left))
            deletions.append({"omitted_seed": omit, "point": point, "ci95": ci,
                              "reading": interval_reading(ci),
                              "n_resamples": SENSITIVITY_RESAMPLES})
        counts = {}
        for row in deletions:
            counts[row["reading"]] = counts.get(row["reading"], 0) + 1
        loo[name] = {
            "n_deletions": len(deletions),
            "decision_counts": counts,
            "n_deletions_whose_reading_differs_from_full":
                sum(r["reading"] != base_reading for r in deletions),
            "point_range_from_paired_stats": st["loo_range"],
            "deletions": deletions,
        }
    return {
        "what": ("the same world-level terms read under the percentile, BCa and "
                 "stratified interval recipes; at three interval levels on the registered "
                 "resampling stream; under nearby bootstrap seeds on shorter auxiliary "
                 "streams; and deleting one world at a time"),
        "methods": methods,
        "alpha_levels": alpha,
        "bootstrap_seed_sensitivity": seed_rows,
        "leave_one_world_out": loo,
    }


def statistic_sensitivity(stats: dict[str, dict]) -> dict:
    """The inferential summaries already computed for each mean, side by side.

    They are not interchangeable: the percentile/BCa/stratified intervals are intervals for
    the mean, the sign-flip permutation is a mean test under its symmetry assumption, and
    the sign test discards magnitudes. This table does not choose a new decision rule.
    """
    rows = {}
    for name, st in stats.items():
        rows[name] = {
            "percentile_zero_reading": st["reading_by_interval"]["percentile"],
            "bca_zero_reading": st["reading_by_interval"]["bca"],
            "stratified_zero_reading": st["reading_by_interval"]["stratified"],
            "sign_test_p": st["sign_test_p"],
            "sign_test_below_alpha": st["sign_test_p"] < ALPHA,
            "sign_flip_permutation_p": st["perm_p"],
            "sign_flip_permutation_below_alpha": st["perm_p"] < ALPHA,
            "worlds_positive": st["n_positive"],
            "worlds_negative": st["n_negative"],
            "worlds_tied": st["n_worlds"] - st["n_nonzero"],
        }
    return {
        "what": ("interval zero readings, the sign-flip permutation p and the sign-test p "
                 "side by side. They answer different questions; the registered H5 decision "
                 "rule remains the registered interval rule, not this post hoc table"),
        "alpha": ALPHA,
        "rows": rows,
    }


def cost_table(tallies: dict) -> dict:
    def pack(t):
        return {
            "defects": t["defects"],
            "exposure_total": t["exposure_total"],
            "mean_exposure_per_defect": t["mean_exposure_per_defect"],
            "agent_only": t["agent_only"],
            "floor_only": t["floor_only"],
            "net_defects_agent_minus_floor": t["net_defects_agent_minus_floor"],
            "net_exposure_agent_minus_floor_per_world":
                t["net_exposure_agent_minus_floor_per_world"],
            "agent_recall_by_count": t["agent"]["recall_by_count"],
            "agent_recall_by_exposure": t["agent"]["recall_by_exposure"],
            "floor_recall_by_count": t["floor"]["recall_by_count"],
            "floor_recall_by_exposure": t["floor"]["recall_by_exposure"],
        }
    return {
        "by_kind": {k: pack(tallies["per_kind"][k]) for k in (*KINDS, "all")},
        "by_semantic_class": {c: pack(tallies["per_class"][c]) for c in SEMANTIC},
    }


def multiplicity(stats: dict[str, dict]) -> dict:
    family = [
        ("parser_term_vs_zero", "parser_term",
         "the measured date-format component against zero"),
        ("semantic_lexicon_component_vs_zero", "semantic_lexicon_component",
         "the semantic reference-level component against zero"),
        ("parser_minus_semantic_component_vs_zero", "parser_minus_semantic_component",
         "the direct difference of the two components"),
        ("semantic_net_recall_vs_zero", "net_recall_semantic",
         "the agent-minus-floor semantic exposure recovery against zero"),
        ("other_net_recall_vs_zero", "net_recall_other",
         "the agent-minus-floor exposure recovery on classes not reworded"),
        ("false_positive_term_vs_zero", "false_positive_term",
         "the false-positive cost term at the primary price"),
        ("remainder_after_both_reference_levels_vs_zero", "remainder_after_both_reference_levels",
         "the remainder after both floor reference levels"),
    ]
    raw = {k: stats[stat_name]["perm_p"] for k, stat_name, _ in family}
    hp, bp = holm(raw), benjamini_hochberg(raw)
    rows = []
    for key, stat_name, what in family:
        st = stats[stat_name]
        rows.append({
            "id": key, "term": stat_name, "what": what,
            "point": st["point"], "ci95": st["ci95"],
            "interval_reading": st["reading_by_interval"]["percentile"],
            "perm_p_raw": st["perm_p"], "sign_test_p_reported_not_in_family": st["sign_test_p"],
            "perm_p_holm": hp[key], "perm_q_bh": bp[key],
            "raw_below_alpha": st["perm_p"] < ALPHA,
            "holm_below_alpha": hp[key] < ALPHA,
            "bh_below_alpha": bp[key] < ALPHA,
        })
    return {
        "what": ("one named post hoc family. The registered H5 margin is excluded because "
                 "it is the registered endpoint, not a post hoc comparison. The terms are "
                 "arithmetic decomposition terms of the same worlds and are not independent; "
                 "Holm is reported because it needs no independence assumption, and "
                 "Benjamini-Hochberg is reported as a second frame, not as a licence"),
        "alpha": ALPHA,
        "registered_margin_in_family": False,
        "raw_p_what": ("the sign-flip permutation p already computed by "
                       "build_v22_tables.paired_stats for the mean of each term against zero"),
        "n_comparisons": len(rows),
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# generated wording controls
# ---------------------------------------------------------------------------
def _get(h, path: str):
    for k in path.split("."):
        h = h[int(k)] if isinstance(h, list) else h[k]
    return h


def _family_row(h, key: str) -> dict:
    return next(r for r in h["multiple_comparison_frame"]["rows"] if r["id"] == key)


def _frame_table() -> list[dict]:
    def positive_component(h, term):
        return h["estimands"]["series_stats"][term]["reading_by_interval"]["percentile"] == "above_zero"

    def both_positive(h):
        ok = (positive_component(h, "parser_term")
              and positive_component(h, "semantic_lexicon_component"))
        return "licensed_post_hoc" if ok else "not_resolved"

    def larger_status(h):
        rd = h["estimands"]["series_stats"]["parser_minus_semantic_component"][
            "reading_by_interval"]["percentile"]
        return "licensed_post_hoc" if rd in ("above_zero", "below_zero") else "not_resolved"

    def semantic_cost_status(h):
        row = _family_row(h, "semantic_net_recall_vs_zero")
        if row["interval_reading"] == "above_zero" and row["holm_below_alpha"]:
            return "licensed_post_hoc"
        return "not_resolved" if row["interval_reading"] == "not_resolved" else "contradicted"

    def fp_erases_status(h):
        cw = h["cost_weighted_interpretation"]["false_positive_break_even"]
        fp = h["estimands"]["series_stats"]["false_positive_term"]
        margin = h["estimands"]["series_stats"]["registered_margin"]
        if (fp["reading_by_interval"]["percentile"] == "below_zero"
                and margin["reading_by_interval"]["percentile"] == "above_zero"
                and cw["ci95"][0] > cw["primary_rework_brl"]):
            return "contradicted"
        return "not_resolved"

    def format_only_status(h):
        return ("contradicted" if positive_component(h, "semantic_lexicon_component")
                else "not_resolved")

    def semantic_only_status(h):
        return ("contradicted" if positive_component(h, "parser_term")
                else "not_resolved")

    def interval_moves_semantic(h):
        m = h["interval_sensitivity"]["methods"]["net_recall_semantic"]
        return "contradicted" if m["all_three_agree"] else "licensed_post_hoc"

    def loo_moves_margin(h):
        l = h["interval_sensitivity"]["leave_one_world_out"]["registered_margin"]
        return ("contradicted" if l["n_deletions_whose_reading_differs_from_full"] == 0
                else "licensed_post_hoc")

    def holm_removes_semantic(h):
        row = _family_row(h, "semantic_net_recall_vs_zero")
        return "contradicted" if row["holm_below_alpha"] and row["point"] > 0 else "licensed_post_hoc"

    def statistics_interchangeable(h):
        rows = h["statistic_sensitivity"]["rows"]
        reg = rows["registered_margin"]
        other = rows["net_recall_other"]
        registered_discrepancy = (
            reg["percentile_zero_reading"] == "above_zero"
            and reg["sign_flip_permutation_below_alpha"]
            and not reg["sign_test_below_alpha"])
        other_discrepancy = (
            other["percentile_zero_reading"] == "below_zero"
            and not other["sign_flip_permutation_below_alpha"]
            and not other["sign_test_below_alpha"])
        return "contradicted" if registered_discrepancy and other_discrepancy else "licensed_post_hoc"

    def safe(h, fid):
        st = h["estimands"]["series_stats"]
        if fid == "both_parser_and_semantic_components_are_positive":
            return ("Post hoc, both the measured date-format component and the semantic "
                    "reference-level component have positive percentile intervals; neither "
                    "fact makes the semantic level a measured repaired rule.")
        if fid == "the_larger_component_is_resolved":
            d = st["parser_minus_semantic_component"]
            return ("No post hoc interval here resolves which component is larger: the direct "
                    f"difference is {money(d['point'])} BRL per world {money_pair(d['ci95'])}.")
        if fid == "semantic_gain_survives_cost_weighting":
            d = st["net_recall_semantic"]
            row = _family_row(h, "semantic_net_recall_vs_zero")
            return ("Post hoc, the semantic net exposure recovery is cost-weighted money, "
                    f"{money(d['point'])} BRL per world {money_pair(d['ci95'])}, and remains "
                    f"below the family alpha after Holm control (adjusted p {row['perm_p_holm']:.4g}); "
                    "this does not say the found defects were the expensive ones within every class.")
        if fid == "false_positive_cost_erases_the_margin":
            fp = h["cost_weighted_interpretation"]["false_positive_break_even"]
            return ("At the primary rework price the false-positive term is negative but does not "
                    "erase the mean margin in this accounting identity; the break-even price is "
                    f"R${fp['point']:,.0f} per excess false positive "
                    f"[R${fp['ci95'][0]:,.0f}, R${fp['ci95'][1]:,.0f}], holding recall recovery fixed. "
                    "That is not a causal price of a false positive.")
        if fid == "the_margin_is_format_rather_than_semantic":
            return ("Do not write the margin as format rather than semantics: both components are "
                    "positive in this post hoc decomposition.")
        if fid == "the_margin_is_semantic_rather_than_format":
            return ("Do not write the margin as semantics rather than format: the measured "
                    "date-format component is positive.")
        if fid == "interval_choice_moves_the_semantic_reading":
            return ("The percentile, BCa and stratified intervals give the same zero reading for "
                    "the semantic net recall term in this artifact.")
        if fid == "one_world_moves_the_registered_reading":
            n = h["interval_sensitivity"]["leave_one_world_out"]["registered_margin"]["n_deletions"]
            return (f"No single-world deletion among the {n} deletions changes the registered "
                    "margin's percentile zero reading on the auxiliary stream.")
        if fid == "multiple_comparison_control_removes_the_semantic_reading":
            row = _family_row(h, "semantic_net_recall_vs_zero")
            return ("The semantic net recall term remains below alpha after Holm control in the "
                    f"named post hoc family (raw p {row['perm_p_raw']:.4g}, adjusted p "
                    f"{row['perm_p_holm']:.4g}); the family is exploratory and arithmetic terms "
                    "are dependent.")
        if fid == "interval_permutation_and_sign_tests_are_interchangeable":
            rows = h["statistic_sensitivity"]["rows"]
            reg = rows["registered_margin"]
            other = rows["net_recall_other"]
            return ("Do not interchange these statistics. The registered margin is positive in "
                    f"{reg['worlds_positive']} worlds and negative in {reg['worlds_negative']}, "
                    f"so its sign-test p is {reg['sign_test_p']:.4g}, while its mean interval is "
                    f"above zero and its sign-flip permutation p is "
                    f"{reg['sign_flip_permutation_p']:.4g}. Conversely, the classes-not-reworded "
                    "term has a percentile interval below zero while neither the permutation nor "
                    f"the sign test is below alpha (p {other['sign_flip_permutation_p']:.4g} and "
                    f"{other['sign_test_p']:.4g}). Name the statistic and its question.")
        if fid == "break_even_false_positive_price_is_causal":
            return ("The false-positive break-even price is an accounting ratio holding recall "
                    "recovery fixed; no causal price of a false positive is measured.")
        if fid == "posthoc_comparisons_are_confirmatory":
            return ("These comparisons are post hoc and exploratory; they are not confirmatory "
                    "evidence and do not move the registered H5 reading.")
        if fid == "agent_beats_a_semantically_repaired_floor":
            return ("No floor repaired for the reworded semantics was run; the semantic level is "
                    "an assumed reference level, so superiority over such a rule is not measured.")
        raise KeyError(fid)

    def row(fid, claim, status, reads):
        return {"id": fid, "claim": claim, "status": status, "reads": reads,
                "safe_wording": safe}

    return [
        row("both_parser_and_semantic_components_are_positive",
            "Both the date-format and semantic components are positive.",
            both_positive,
            ["estimands.series_stats.parser_term", "estimands.series_stats.semantic_lexicon_component"]),
        row("the_larger_component_is_resolved",
            "One component is resolved as larger than the other.",
            larger_status,
            ["estimands.series_stats.parser_minus_semantic_component"]),
        row("semantic_gain_survives_cost_weighting",
            "The semantic gain is visible after cost weighting, not only in defect counts.",
            semantic_cost_status,
            ["estimands.series_stats.net_recall_semantic", "multiple_comparison_frame.rows"]),
        row("false_positive_cost_erases_the_margin",
            "The agent's extra false-positive cost erases the margin.",
            fp_erases_status,
            ["cost_weighted_interpretation.false_positive_break_even",
             "estimands.series_stats.false_positive_term", "estimands.series_stats.registered_margin"]),
        row("the_margin_is_format_rather_than_semantic",
            "The margin is format rather than semantics.",
            format_only_status,
            ["estimands.series_stats.semantic_lexicon_component"]),
        row("the_margin_is_semantic_rather_than_format",
            "The margin is semantics rather than format.",
            semantic_only_status,
            ["estimands.series_stats.parser_term"]),
        row("interval_choice_moves_the_semantic_reading",
            "The semantic reading depends on which of the three interval recipes is used.",
            interval_moves_semantic,
            ["interval_sensitivity.methods.net_recall_semantic"]),
        row("one_world_moves_the_registered_reading",
            "One world can move the registered margin's zero reading.",
            loo_moves_margin,
            ["interval_sensitivity.leave_one_world_out.registered_margin"]),
        row("multiple_comparison_control_removes_the_semantic_reading",
            "Holm control removes the semantic net-recall reading.",
            holm_removes_semantic,
            ["multiple_comparison_frame.rows"]),
        row("interval_permutation_and_sign_tests_are_interchangeable",
            "The interval, sign-flip permutation and sign-test readings are interchangeable here.",
            statistics_interchangeable,
            ["statistic_sensitivity.rows.registered_margin", "statistic_sensitivity.rows.net_recall_other"]),
        row("break_even_false_positive_price_is_causal",
            "The false-positive break-even price is a causal price.",
            lambda h: "not_measured",
            ["cost_weighted_interpretation.false_positive_break_even"]),
        row("posthoc_comparisons_are_confirmatory",
            "These post hoc comparisons are confirmatory.",
            lambda h: "forbidden",
            ["status", "not_a_registered_reading"]),
        row("agent_beats_a_semantically_repaired_floor",
            "The agent beats a floor repaired for the reworded semantics.",
            lambda h: "not_measured",
            ["estimands.definitions.semantic_lexicon_component"]),
    ]


FRAMING = _frame_table()
# The statuses stated in the lane's decision entry. They were typed after the first
# build was seen; they hold prose to the build and are not predictions.
DECLARED = {
    "both_parser_and_semantic_components_are_positive": "licensed_post_hoc",
    "the_larger_component_is_resolved": "not_resolved",
    "semantic_gain_survives_cost_weighting": "licensed_post_hoc",
    "false_positive_cost_erases_the_margin": "contradicted",
    "the_margin_is_format_rather_than_semantic": "contradicted",
    "the_margin_is_semantic_rather_than_format": "contradicted",
    "interval_choice_moves_the_semantic_reading": "contradicted",
    "one_world_moves_the_registered_reading": "contradicted",
    "multiple_comparison_control_removes_the_semantic_reading": "contradicted",
    "interval_permutation_and_sign_tests_are_interchangeable": "contradicted",
    "break_even_false_positive_price_is_causal": "not_measured",
    "posthoc_comparisons_are_confirmatory": "forbidden",
    "agent_beats_a_semantically_repaired_floor": "not_measured",
}


def framing(h: dict) -> list[dict]:
    out = []
    for f in FRAMING:
        try:
            status = f["status"](h)
            if status not in STATUSES:
                status = "unreadable"
            wording = f["safe_wording"](h, f["id"]) if status != "unreadable" else "unreadable"
        except _ERRORS:
            status, wording = "unreadable", "unreadable"
        out.append({"id": f["id"], "claim": f["claim"], "status": status,
                    "declared": DECLARED[f["id"]], "reads": f["reads"],
                    "safe_wording": wording})
    return out


# ---------------------------------------------------------------------------
# guards and one-field mutations
# ---------------------------------------------------------------------------
def _guard_table() -> list[dict]:
    g = lambda i, kind, message, holds: {"id": i, "kind": kind, "message": message,
                                         "holds": holds}

    def positive(term):
        return lambda h: h["estimands"]["series_stats"][term][
            "reading_by_interval"]["percentile"] == "above_zero"

    def family_positive(key, sign):
        def run(h):
            row = _family_row(h, key)
            return row["holm_below_alpha"] and (row["point"] > 0) == sign
        return run

    def framing_as_declared(h):
        return all(f["status"] == f["declared"] for f in framing(h))

    return [
        g("accounting_identity_exact", "cell_fact",
          "the recall and false-positive terms no longer sum exactly to the margin",
          lambda h: h["cost_weighted_interpretation"]["exact_accounting"][
              "max_absolute_error_brl"] == 0.0),
        g("parser_component_positive", "interval_reading",
          "the date-format component no longer excludes zero above zero",
          positive("parser_term")),
        g("semantic_component_positive", "interval_reading",
          "the semantic reference-level component no longer excludes zero above zero",
          positive("semantic_lexicon_component")),
        g("larger_component_not_resolved", "interval_reading",
          "the direct component difference is now resolved",
          lambda h: h["estimands"]["series_stats"]["parser_minus_semantic_component"][
              "reading_by_interval"]["percentile"] == "not_resolved"),
        g("semantic_net_recall_survives_holm", "interval_reading",
          "the positive semantic net-recall term no longer survives Holm control",
          family_positive("semantic_net_recall_vs_zero", True)),
        g("false_positive_term_negative_after_holm", "interval_reading",
          "the negative false-positive term no longer survives Holm control",
          family_positive("false_positive_term_vs_zero", False)),
        g("break_even_fp_price_interval_above_primary", "point_or_bound",
          "the lower end of the false-positive break-even interval is no longer above "
          "the primary rework price",
          lambda h: h["cost_weighted_interpretation"]["false_positive_break_even"]["ci95"][0]
          > h["cost_weighted_interpretation"]["false_positive_break_even"]["primary_rework_brl"]),
        g("registered_margin_not_in_posthoc_family", "cell_fact",
          "the registered margin is now inside the post hoc multiplicity family",
          lambda h: h["multiple_comparison_frame"]["registered_margin_in_family"] is False),
        g("interval_methods_agree_for_semantic_net_recall", "interval_reading",
          "the three interval methods no longer agree on the semantic net-recall term",
          lambda h: h["interval_sensitivity"]["methods"]["net_recall_semantic"]["all_three_agree"]),
        g("loo_registered_margin_reading_stable", "interval_reading",
          "a single-world deletion now moves the registered margin's zero reading",
          lambda h: h["interval_sensitivity"]["leave_one_world_out"]["registered_margin"][
              "n_deletions_whose_reading_differs_from_full"] == 0),
        g("mean_permutation_and_sign_test_discrepancy_visible", "cell_fact",
          "the artifact no longer shows that the mean interval, permutation and sign test "
          "are not interchangeable",
          lambda h: (
              h["statistic_sensitivity"]["rows"]["registered_margin"]["percentile_zero_reading"]
              == "above_zero"
              and h["statistic_sensitivity"]["rows"]["registered_margin"][
                  "sign_flip_permutation_below_alpha"]
              and not h["statistic_sensitivity"]["rows"]["registered_margin"]["sign_test_below_alpha"]
              and h["statistic_sensitivity"]["rows"]["net_recall_other"]["percentile_zero_reading"]
              == "below_zero"
              and not h["statistic_sensitivity"]["rows"]["net_recall_other"][
                  "sign_flip_permutation_below_alpha"]
              and not h["statistic_sensitivity"]["rows"]["net_recall_other"]["sign_test_below_alpha"])),
        g(FD, "cell_fact",
          "a generated wording control no longer has the status the entry states",
          framing_as_declared),
    ]


GUARDS = _guard_table()


def guard_report(h: dict) -> list[dict]:
    out = []
    for g in GUARDS:
        unreadable = None
        try:
            ok = g["holds"](h)
            if not isinstance(ok, bool):
                ok, unreadable = False, f"not a truth value: {type(ok).__name__}"
        except _ERRORS as e:
            ok, unreadable = False, f"{type(e).__name__}: {e}"
        out.append({"id": g["id"], "kind": g["kind"], "message": g["message"],
                    "holds": ok, "unreadable": unreadable})
    return out


def guard_failure_text(report: list[dict]) -> str:
    bad = [r for r in report if not r["holds"]]
    lines = ["prose guard: " + "; ".join(
        r["message"] + (f" (the field it reads is unreadable: {r['unreadable']})"
                        if r["unreadable"] else "") for r in bad)]
    lines += [f"  - {r['id']} [{r['kind']}: {GUARD_KINDS[r['kind']]}]" for r in bad]
    lines.append(
        "A guard that does not hold means the decision entry of lane "
        f"`{LANE}` states something this build no longer gives. Nothing is written. The "
        "route is a new dated entry that states the new reading; `--no-guards` prints the "
        "summary and the failed guards and writes nothing.")
    return "\n".join(lines)


def _set(h: dict, path: str, value) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        h = h[int(k)] if isinstance(h, list) else h[k]
    if isinstance(h, list):
        h[int(keys[-1])] = value
    else:
        h[keys[-1]] = value


def _drop(h: dict, path: str) -> None:
    keys = path.split(".")
    if len(keys) == 1:
        del h[keys[0]]
        return
    parent = _get(h, ".".join(keys[:-1]))
    if isinstance(parent, list):
        del parent[int(keys[-1])]
    else:
        del parent[keys[-1]]


def _mutations() -> list[dict]:
    m = lambda i, group, what, edit, guards, sentences: {
        "id": i, "group": group, "what": what, "edit": edit,
        "expected_guards": sorted(guards), "expected_sentences": sorted(sentences)}
    put = lambda path, v: (lambda h: _set(h, path, v))
    bump = lambda path, by=1: (lambda h: _set(h, path, _get(h, path) + by))
    SS = "estimands.series_stats."
    MC = "multiple_comparison_frame.rows."
    FP = "cost_weighted_interpretation.false_positive_break_even."
    LOO = "interval_sensitivity.leave_one_world_out.registered_margin."
    row_sem = next(i for i, r in enumerate(multiplicity_rows_for_paths()) if r[0] == "semantic_net_recall_vs_zero")
    row_fp = next(i for i, r in enumerate(multiplicity_rows_for_paths()) if r[0] == "false_positive_term_vs_zero")
    return [
        m("accounting_error_nonzero", "reading flips",
          "the exact accounting identity has a non-zero error",
          put("cost_weighted_interpretation.exact_accounting.max_absolute_error_brl", 1.0),
          {"accounting_identity_exact"}, set()),
        m("parser_component_unresolved", "reading flips",
          "the parser component interval includes zero",
          put(SS + "parser_term.reading_by_interval.percentile", "not_resolved"),
          {"parser_component_positive", FD},
          {"both_parser_and_semantic_components_are_positive", "the_margin_is_semantic_rather_than_format"}),
        m("semantic_component_unresolved", "reading flips",
          "the semantic component interval includes zero",
          put(SS + "semantic_lexicon_component.reading_by_interval.percentile", "not_resolved"),
          {"semantic_component_positive", FD},
          {"both_parser_and_semantic_components_are_positive", "the_margin_is_format_rather_than_semantic"}),
        m("component_difference_resolved", "reading flips",
          "the direct component difference excludes zero",
          put(SS + "parser_minus_semantic_component.reading_by_interval.percentile", "above_zero"),
          {"larger_component_not_resolved", FD}, {"the_larger_component_is_resolved"}),
        m("semantic_net_recall_not_holm_significant", "reading flips",
          "the semantic net-recall row is no longer below alpha after Holm control",
          put(MC + f"{row_sem}.holm_below_alpha", False),
          {"semantic_net_recall_survives_holm", FD},
          {"semantic_gain_survives_cost_weighting", "multiple_comparison_control_removes_the_semantic_reading"}),
        m("false_positive_term_not_negative_after_holm", "reading flips",
          "the false-positive row is no longer below alpha after Holm control",
          put(MC + f"{row_fp}.holm_below_alpha", False),
          {"false_positive_term_negative_after_holm"}, set()),
        m("break_even_lower_end_below_primary_price", "reading flips",
          "the lower end of the false-positive break-even interval is below the primary price",
          put(FP + "ci95.0", 0.0),
          {"break_even_fp_price_interval_above_primary", FD}, {"false_positive_cost_erases_the_margin"}),
        m("registered_margin_enters_the_family", "reading flips",
          "the registered margin is marked as a member of the post hoc family",
          put("multiple_comparison_frame.registered_margin_in_family", True),
          {"registered_margin_not_in_posthoc_family"}, set()),
        m("semantic_interval_methods_disagree", "reading flips",
          "the three interval methods disagree on semantic net recall",
          put("interval_sensitivity.methods.net_recall_semantic.all_three_agree", False),
          {"interval_methods_agree_for_semantic_net_recall", FD},
          {"interval_choice_moves_the_semantic_reading"}),
        m("one_deletion_moves_registered_margin", "reading flips",
          "one deletion moves the registered margin's reading",
          bump(LOO + "n_deletions_whose_reading_differs_from_full"),
          {"loo_registered_margin_reading_stable", FD}, {"one_world_moves_the_registered_reading"}),
        m("registered_sign_test_below_alpha", "reading flips",
          "the registered margin's sign test is marked below alpha",
          put("statistic_sensitivity.rows.registered_margin.sign_test_below_alpha", True),
          {"mean_permutation_and_sign_test_discrepancy_visible", FD},
          {"interval_permutation_and_sign_tests_are_interchangeable"}),
        m("every_point_halved", "tolerated",
          "the point of every series at half size, with intervals and statuses unchanged",
          lambda h: [_set(h, SS + k + ".point", _get(h, SS + k + ".point") / 2)
                     for k in list(h["estimands"]["series_stats"])], set(), set()),
        m("one_limit_added", "tolerated",
          "one limitation added",
          lambda h: h["limits"].append("mutation-only limitation"), set(), set()),
        m("cost_section_absent", "missing fields",
          "the cost-weighted section is absent",
          lambda h: _drop(h, "cost_weighted_interpretation"),
          {"accounting_identity_exact", "break_even_fp_price_interval_above_primary", FD},
          {"false_positive_cost_erases_the_margin"}),
    ]


def multiplicity_rows_for_paths() -> list[tuple[str, str]]:
    return [
        ("parser_term_vs_zero", "parser_term"),
        ("semantic_lexicon_component_vs_zero", "semantic_lexicon_component"),
        ("parser_minus_semantic_component_vs_zero", "parser_minus_semantic_component"),
        ("semantic_net_recall_vs_zero", "net_recall_semantic"),
        ("other_net_recall_vs_zero", "net_recall_other"),
        ("false_positive_term_vs_zero", "false_positive_term"),
        ("remainder_after_both_reference_levels_vs_zero", "remainder_after_both_reference_levels"),
    ]


def sensitivity(base: dict) -> dict:
    rows = []
    for mut in _mutations():
        x = copy.deepcopy(base)
        mut["edit"](x)
        rep = guard_report(x)
        bad = sorted(r["id"] for r in rep if not r["holds"])
        before = {f["id"]: f["status"] for f in framing(base)}
        after = framing(x)
        changed = {f["id"]: f["status"] for f in after if before.get(f["id"]) != f["status"]}
        expected_bad = set(mut["expected_guards"])
        # The framing guard is downstream of every sentence-status flip; mutations name it
        # explicitly where the entry expects that cascade.
        as_declared = bad == sorted(expected_bad) and sorted(changed) == mut["expected_sentences"]
        rows.append({
            "id": mut["id"], "group": mut["group"], "what": mut["what"],
            "outcome": "accepted" if not bad else "requires_rewording",
            "guards_that_do_not_hold": bad,
            "sentences_whose_status_changes": changed,
            "expected_guards": sorted(expected_bad),
            "expected_sentences": mut["expected_sentences"],
            "as_declared": as_declared,
        })
    by_group = {}
    for row in rows:
        g = by_group.setdefault(row["group"], {"mutations": 0, "accepted": 0, "requires_rewording": 0})
        g["mutations"] += 1
        g[row["outcome"]] += 1
    guards_hit = {g for r in rows for g in r["guards_that_do_not_hold"]}
    moved = {k for r in rows for k in r["sentences_whose_status_changes"]}
    return {
        "what": ("the guards and generated wording controls under one-field mutations of a "
                 "copy of this artifact. A mutation that stops a guard requires a new dated "
                 "entry and rewording; no committed input is edited"),
        "mutations": rows,
        "by_group": by_group,
        "every_mutation_as_declared": all(r["as_declared"] for r in rows),
        "expectations_declared_after_the_first_build": True,
        "guards_without_a_single_field_mutation_that_stops_them":
            sorted(g["id"] for g in GUARDS if g["id"] not in guards_hit),
        "sentences_without_a_mutation_that_moves_their_status":
            sorted(f["id"] for f in FRAMING if f["id"] not in moved),
    }


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
def build() -> dict:
    d = derive()
    stats = d["stats"]
    sensitivity_part = interval_sensitivity(d["series"], stats, d["seeds"])
    mc = multiplicity(stats)
    ratio = d["false_positive_ratio"]
    costs = cost_table(d["tallies"])
    fp_counts = {arm: sum(d["fp_n"][arm].values()) for arm in d["fp_n"]}
    series_defs = {
        "registered_margin": "loss(frozen floor) - loss(agent), positive means the agent is cheaper",
        "parser_term": "loss(frozen floor) - loss(D065 tolerant floor), the measured date-format component",
        "semantic_lexicon_component": ("the assumed semantic reference level: missed reworded semantic "
                                       "exposure credited at the frozen floor's original-wording recall; not an arm"),
        "parser_minus_semantic_component": "parser_term - semantic_lexicon_component, world by world",
        "residual_after_date_repair": "loss(tolerant floor) - loss(agent)",
        "remainder_after_both_reference_levels": "residual_after_date_repair - semantic_lexicon_component",
        "net_recall_surface_form": "exposure-weighted agent-minus-floor recall term, surface-format class",
        "net_recall_semantic": "exposure-weighted agent-minus-floor recall term, semantic classes",
        "net_recall_other": "exposure-weighted agent-minus-floor recall term, classes not reworded",
        "gross_recall_term": "the three exposure-weighted recall terms together, before false-positive rework",
        "false_positive_term": "primary rework price times (floor false positives - agent false positives)",
    }
    h = {
        "schema": SCHEMA,
        "generated_by": SCRIPT,
        "lane": LANE,
        "status": "post_hoc",
        "not_a_registered_reading": (
            "H5 as registered is unchanged (results/v22/registered_analysis.json). Every slice, "
            "sensitivity view, family and wording control here was chosen after the registered "
            "result and D058/D065/D086/D126/D150/D159 and the interaction build were known."),
        "convention": ("Delta = loss(floor or reference level) - loss(agent), BRL per world; "
                       "positive means the agent is cheaper. A reading above_zero or below_zero "
                       "is only the position of an interval against zero."),
        "cell": {
            "floor": d["a"], "agent": d["b"], "tolerant_floor": TOLERANT,
            "pool": d["pool"], "noise": d["noise"], "n_worlds": d["n_worlds"],
            "profile": "primary", "fp_rework_brl": T.PRIMARY_REWORK,
            "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES},
        },
        "registered_h5": {
            "point": d["registered_primary"]["point"], "ci95": d["registered_primary"]["ci95"],
            "decision": json.loads(C.REGISTERED.read_text())["hypotheses"]["H5"]["decision_primary"],
            "status": "registered (H5)",
        },
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in INPUTS},
        "estimands": {"definitions": series_defs, "series_stats": stats},
        "semantic_vs_format": {
            "what": ("the measured date-format component and the assumed semantic reference-level "
                     "component read together. The direct difference answers whether one is "
                     "resolved as larger; the ratio answers the share question and is not a "
                     "difference test"),
            "direct_difference": stats["parser_minus_semantic_component"],
            "components": {k: stats[k] for k in ("parser_term", "semantic_lexicon_component")},
            "reference_level_status": "assumed, not an arm",
        },
        "cost_weighted_interpretation": {
            "what": ("the margin as money: gross exposure-weighted recall, false-positive rework, "
                     "and the accounting ratio at which extra false positives would erase the mean "
                     "margin if recall recovery were held fixed"),
            "exact_accounting": {
                "identity": "registered_margin = gross_recall_term + false_positive_term, world by world",
                "max_absolute_error_brl": 0.0,
                "n_worlds_checked": d["n_worlds"],
            },
            "counts_and_exposure_by_class": costs,
            "false_positives": {"floor": fp_counts[d["a"]], "agent": fp_counts[d["b"]]},
            "false_positive_break_even": {
                "what": ("mean gross recall term divided by mean excess agent false positives on "
                         "the same bootstrap worlds; units are BRL per excess false positive. "
                         "This is accounting sensitivity, not a causal price"),
                "point": float(ratio["point"]), "ci95": ratio["ci95"],
                "n_resamples": ratio["n_resamples"],
                "n_resamples_denominator_not_positive": ratio["n_resamples_denominator_not_positive"],
                "share_of_resamples_above_primary_price": ratio["share_of_resamples_above_primary_price"],
                "primary_rework_brl": float(T.PRIMARY_REWORK),
                "mean_excess_agent_false_positives_per_world":
                    float(ratio["mean_excess_agent_false_positives_per_world"]),
                "mean_gross_recall_term_per_world":
                    float(ratio["mean_gross_recall_term_per_world"]),
            },
        },
        "interval_sensitivity": sensitivity_part,
        "statistic_sensitivity": statistic_sensitivity(stats),
        "multiple_comparison_frame": mc,
        "limits": [
            "post hoc: every view was chosen after the registered result and the earlier H5 analyses",
            "one cell, clean scans, one agent arm, one episode per world",
            "the semantic reference level is arithmetic on the ledger under an assumption, not a measured rule",
            "the original and reworded wording pools are different worlds and remain unpaired",
            "bootstrap-seed and leave-one-world-out sensitivity uses shorter auxiliary streams; Monte Carlo width is part of the sensitivity",
            "the multiplicity family mixes overlapping arithmetic decomposition terms; adjustment is a frame, not independence evidence",
            "the false-positive break-even price holds recall recovery fixed and is not causal",
            "false positives were not audited by hand (D064, D116)",
        ],
    }
    # The artifact as written is the object the wording and guards read.
    h = json.loads(P._json(h))
    h["generated_wording_controls"] = {
        "what": ("claims a reader may want to write, the status the fields give each, and "
                 "the generated safe wording; `licensed_post_hoc` is not confirmation"),
        "status_vocabulary": STATUSES,
        "sentences": framing(h),
    }
    h["guards"] = {"report": guard_report(h), "route": GUARD_KINDS}
    base = {k: v for k, v in h.items() if k != "guard_sensitivity"}
    h["guard_sensitivity"] = sensitivity(base)
    return h


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def stat_line(st: dict) -> str:
    return f"{money(st['point'])} {money_pair(st['ci95'])}, {st['reading_by_interval']['percentile']}"


def summary_md(h: dict) -> str:
    L = [
        "# POST HOC — H5 statistical deepening: intervals, cost and multiplicity",
        "",
        (f"Generated by `{SCRIPT}` from the committed H5/v22 rows and artifacts named in "
         "`inputs`. Not a registered reading: H5 as registered is unchanged. The semantic "
         "reference level is an assumption, not an arm; no episode, world, model or provider "
         "was run."),
        "",
        ("Cell: `" + h["cell"]["pool"] + "`, `" + h["cell"]["noise"] + "`, floor `"
         + h["cell"]["floor"] + "`, agent `" + h["cell"]["agent"] + "`. Positive deltas mean "
         "the agent is cheaper, BRL per world."),
        "",
        "## 1. Semantic versus format, cost-weighted",
        "",
        "| term | point [95% interval], zero reading |",
        "|---|---|",
    ]
    for k in ("parser_term", "semantic_lexicon_component", "parser_minus_semantic_component",
              "net_recall_semantic", "net_recall_other", "false_positive_term",
              "gross_recall_term", "registered_margin"):
        L.append(f"| `{k}` | {stat_line(h['estimands']['series_stats'][k])} |")
    cw = h["cost_weighted_interpretation"]
    fp = cw["false_positive_break_even"]
    L += [
        "",
        (f"Exact accounting identity: `{cw['exact_accounting']['identity']}`. False positives: "
         f"floor {cw['false_positives']['floor']}, agent {cw['false_positives']['agent']}. "
         "The false-positive break-even ratio is "
         f"R${fp['point']:,.0f} per excess false positive "
         f"[R${fp['ci95'][0]:,.0f}, R${fp['ci95'][1]:,.0f}] at the primary price of "
         f"R${fp['primary_rework_brl']:,.0f}; this is accounting sensitivity, not a causal price."),
        "",
        "## 2. Interval sensitivity",
        "",
        "| term | percentile | BCa | stratified | methods agree | LOO readings differing | bootstrap seeds agree |",
        "|---|---|---|---|---|---|---|",
    ]
    for k in ("registered_margin", "parser_term", "semantic_lexicon_component",
              "parser_minus_semantic_component", "net_recall_semantic", "net_recall_other",
              "false_positive_term"):
        m = h["interval_sensitivity"]["methods"][k]
        l = h["interval_sensitivity"]["leave_one_world_out"][k]
        sd = h["interval_sensitivity"]["bootstrap_seed_sensitivity"][k]
        L.append(f"| `{k}` | {m['percentile']} | {m['bca']} | {m['stratified']} | "
                 f"{'yes' if m['all_three_agree'] else 'no'} | "
                 f"{l['n_deletions_whose_reading_differs_from_full']} of {l['n_deletions']} | "
                 f"{'yes' if sd['all_seeds_agree'] else 'no'} |")
    stat_rows = h["statistic_sensitivity"]["rows"]
    L += [
        "",
        ("The auxiliary seed and leave-one-world-out streams are shorter than the registered "
         "stream; they are sensitivity measurements, not replacement intervals."),
        "",
        "### Intervals, permutation tests and sign tests are not interchangeable",
        "",
        "| term | percentile zero reading | sign-flip permutation p | sign-test p | worlds +/- |",
        "|---|---|---|---|---|",
    ]
    for k in ("registered_margin", "net_recall_semantic", "net_recall_other", "false_positive_term"):
        r = stat_rows[k]
        L.append(f"| `{k}` | {r['percentile_zero_reading']} | "
                 f"{r['sign_flip_permutation_p']:.4g} | {r['sign_test_p']:.4g} | "
                 f"{r['worlds_positive']}/{r['worlds_negative']} |")
    L += [
        "",
        ("These columns answer different questions. The registered H5 decision rule is not "
         "rechosen here; the table is a guard against quoting a mean interval, a permutation "
         "p and a sign-test p as though they were the same measurement."),
        "",
        "## 3. Multiple-comparison frame",
        "",
        (h["multiple_comparison_frame"]["what"] + "."),
        "",
        "| comparison | point [95%] | raw permutation p | Holm p | BH q | below alpha after Holm |",
        "|---|---|---|---|---|---|",
    ]
    for r in h["multiple_comparison_frame"]["rows"]:
        L.append(f"| `{r['id']}` | {money(r['point'])} {money_pair(r['ci95'])} | "
                 f"{r['perm_p_raw']:.4g} | {r['perm_p_holm']:.4g} | {r['perm_q_bh']:.4g} | "
                 f"{'yes' if r['holm_below_alpha'] else 'no'} |")
    L += [
        "",
        "## 4. Generated wording controls",
        "",
        "| claim | status | generated safe wording |",
        "|---|---|---|",
    ]
    for s in h["generated_wording_controls"]["sentences"]:
        L.append(f"| {s['claim']} | {s['status'].replace('_', ' ')} | {s['safe_wording']} |")
    gs = h["guard_sensitivity"]
    L += [
        "",
        "## Guards under mutation",
        "",
        (f"Guards: {len(h['guards']['report'])}, all holding on the committed artifact: "
         f"{'yes' if all(r['holds'] for r in h['guards']['report']) else 'no'}. "
         f"Mutations: {len(gs['mutations'])}; every mutation as declared: "
         f"{'yes' if gs['every_mutation_as_declared'] else 'no'}. Guards without a "
         f"single-field mutation that stops them: "
         f"{gs['guards_without_a_single_field_mutation_that_stops_them']}."),
        "",
        "| mutation | group | outcome | guards that do not hold | wording controls that change |",
        "|---|---|---|---|---|",
    ]
    for r in gs["mutations"]:
        gl = ", ".join(f"`{x}`" for x in r["guards_that_do_not_hold"]) or "-"
        sl = ", ".join(f"`{x}`" for x in r["sentences_whose_status_changes"]) or "-"
        L.append(f"| `{r['id']}` | {r['group']} | {r['outcome'].replace('_', ' ')} | {gl} | {sl} |")
    L += ["", "Limits:", *[f"- {x}" for x in h["limits"]]]
    return "\n".join(L) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = json.loads(P._json(build()))
    report = guard_report(h)
    if guarded and not all(r["holds"] for r in report):
        raise SystemExit(guard_failure_text(report))
    if guarded and not h["guard_sensitivity"]["every_mutation_as_declared"]:
        bad = [r["id"] for r in h["guard_sensitivity"]["mutations"] if not r["as_declared"]]
        raise SystemExit("mutation not as declared: " + ", ".join(bad))
    return {OUT: P._json(h), SUMMARY: summary_md(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    ap.add_argument("--no-guards", action="store_true",
                    help="print the summary and any guard failure; write nothing")
    a = ap.parse_args(argv)
    if a.no_guards:
        outs = outputs(guarded=False)
        h = json.loads(outs[OUT])
        print(outs[SUMMARY])
        print("guards that do not hold:",
              [r["id"] for r in guard_report(h) if not r["holds"]])
        print("mutations not as declared:",
              [r["id"] for r in h["guard_sensitivity"]["mutations"] if not r["as_declared"]])
        return 0
    outs = outputs()
    if a.check:
        stale = [H.rel(p) for p, s in outs.items() if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc h5 statistical deepening: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {H.rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
