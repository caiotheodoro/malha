"""POST HOC: cross-domain H5/revenue scientific boundary and negative-result ledger.

    uv run python scripts/posthoc_scientific_boundary.py            # artifact and summary
    uv run python scripts/posthoc_scientific_boundary.py --check    # write nothing; fail if stale

Why this exists (lane `scientific-depth-negative-result-continuation`). The wave-21
false-positive lattice bounded adjudication leverage, and the earlier revenue-field
artifacts bounded the revenue-base migration. Three scientific boundaries still sat in
separate artifacts and were easy to merge into claims they do not support:

  * the H5 companion-pool point condition is numerically strong, but the companion
    pool's oracle guard failed; the registered builder reports oracle-exclusion
    sensitivity for primary hypotheses on that pool, not for the H5 companion half;
  * the revenue-field mechanism was described in aggregate, while the exact gate that
    makes a row move — a presentation-priced defect is both revenue-sensitive and
    uncredited — was not joined to the registered contrast arms;
  * semantic/format utility, false-positive robustness and unresolved orderings were
    at risk of being compressed into either a blanket semantic win or a blanket null.

This script reads committed rows and committed generated artifacts only. It runs no
episode, builds no world, calls no model or provider, adjudicates no finding and makes
no owner decision. The oracle-exclusion rows are stress arithmetic: they do not repair
a failed oracle guard or move H5 out of its exploratory evidential status.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_scientific_boundary.py"
SCHEMA = "malha-v22-posthoc-scientific-boundary-1"
LANE = "scientific-depth-negative-result-continuation"
OUT_DIR = REPO / "results" / "v22_scientific_boundary"
OUT = OUT_DIR / "scientific_boundary.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)
_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError, ZeroDivisionError)
STATUSES = {
    "licensed_post_hoc": "may be written as post hoc wording, with its limits attached",
    "not_resolved": "the fields do not resolve the proposition",
    "contradicted": "the committed fields read against the proposition",
    "not_measured": "the measurement needed for the proposition does not exist",
    "forbidden": "the proposition misstates the status of this analysis and may not be written",
    "unreadable": "a field the status reads is absent or malformed",
}


def _load(name: str):
    key = f"_malha_boundary_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load("build_v22_registered")

EPISODES = REPO / "results/v22/episodes_v22.jsonl"
FRONTIER = REPO / "results/v22/episodes_frontier.jsonl"
REGISTERED = REPO / "results/v22/registered_analysis.json"
CONTRASTS = REPO / "results/v22/prereg_v3_contrasts.json"
REVENUE_ART = REPO / "results/v22_revenue_field/revenue_field.json"
SEMANTIC_ART = REPO / "results/v22_h5_semantic_utility/h5_semantic_utility.json"
FP_ART = REPO / "results/v22_h5_fp_consequences/h5_fp_consequences.json"
INPUTS = {
    "registered_analysis": REGISTERED,
    "registered_contrast_list": CONTRASTS,
    "episodes": EPISODES,
    "frontier_episodes": FRONTIER,
    "revenue_field": REVENUE_ART,
    "h5_semantic_utility": SEMANTIC_ART,
    "h5_fp_consequences": FP_ART,
    "frozen_scorer_source": REPO / "src/malha/eval/scorer.py",
    "registered_builder_source": REPO / "scripts/build_v22_registered.py",
}


def rel(path: Path) -> str:
    return str(path.relative_to(REPO))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def episode_rows() -> list[dict]:
    rows = []
    for path in (EPISODES, FRONTIER):
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                row["_file"] = rel(path)
                rows.append(row)
    return rows


def dec(x) -> Decimal:
    return Decimal(str(x))


def slim_contrast(c: dict) -> dict:
    keys = ("point", "ci95", "ci95_bca", "ci95_stratified", "n_worlds", "perm_p",
            "sign_test_p", "mean_a_shared", "mean_b_shared", "n_positive", "n_negative",
            "n_nonzero", "loo_range", "status")
    out = {k: c.get(k) for k in keys}
    out["decision"] = R.decide("H5", c if c.get("status") == "ok" else None)
    return out


def close_enough(a, b, tol: float = 1e-6) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= tol
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close_enough(x, y, tol) for x, y in zip(a, b))
    return a == b


# ---------------------------------------------------------------------------
# H5 companion oracle-failure sensitivity
# ---------------------------------------------------------------------------

def h5_companion_sensitivity() -> dict:
    reg = read_json(REGISTERED)
    h5 = reg["hypotheses"]["H5"]
    comp = h5["companion"]["contrast"]
    failed = sorted(h5["guards"]["companion_pool"]["oracle_failed_seeds"])
    rows = R.load_pool_rows(EPISODES)[comp["pool"]]
    a, b = comp["a"], comp["b"]
    noise, slice_name, mode = comp["noise"], comp["slice"], comp["mode"]
    am = R.cell_means(rows, a, noise, mode, slice_name)
    bm = R.cell_means(rows, b, noise, mode, slice_name)
    shared = sorted(set(am) & set(bm))

    def view(excluded: set[int]) -> dict:
        c = R.contrast(rows, comp["pool"], a, b, noise, slice_name, mode, exclude=excluded)
        out = slim_contrast(c)
        out["excluded_seeds"] = sorted(excluded)
        out["point_condition_holds"] = (c["point"] <= 0) if c["status"] == "ok" else None
        return out

    scenarios = [{"id": "registered_all_worlds", **view(set())},
                 {"id": "without_all_oracle_failed_worlds", **view(set(failed))}]
    scenarios += [{"id": f"without_seed_{seed}", **view({seed})} for seed in failed]
    control = scenarios[0]
    stress = scenarios[1:]
    seed_rows = []
    for seed in failed:
        if seed in am and seed in bm:
            delta = am[seed] - bm[seed]
            seed_rows.append({
                "seed": seed,
                "floor_loss_brl": str(am[seed]),
                "agent_loss_brl": str(bm[seed]),
                "delta_floor_minus_agent_brl": str(delta),
                "delta_direction": "positive" if delta > ZERO else "negative" if delta < ZERO else "zero",
                "oracle_missed_defects": [x[1] for x in h5["guards"]["companion_pool"]["oracle_missed"]
                                          if x[0] == seed],
            })
    total_delta = sum((am[s] - bm[s] for s in shared), ZERO)
    failed_delta = sum((am[s] - bm[s] for s in failed if s in shared), ZERO)
    return {
        "what": ("post hoc sensitivity of the H5 companion point condition to the worlds "
                 "whose oracle guard failed; it is not a repair of that guard"),
        "companion_cell": {k: comp[k] for k in ("pool", "noise", "slice", "mode", "a", "b")},
        "registered_companion_copy": slim_contrast(comp),
        "companion_condition": h5["companion"]["condition"],
        "companion_pool_oracle": {
            "oracle_pass": h5["guards"]["companion_pool"]["oracle_pass"],
            "oracle_failed_seeds": failed,
            "oracle_missed": h5["guards"]["companion_pool"]["oracle_missed"],
        },
        "primary_pool_oracle": {
            "oracle_pass": h5["guards"]["pool"]["oracle_pass"],
            "oracle_failed_seeds": h5["guards"]["pool"]["oracle_failed_seeds"],
        },
        "registered_evidential_status": h5["evidential_status"],
        "registered_exploratory_reasons": h5["exploratory_reasons"],
        "scenarios": scenarios,
        "oracle_failed_world_rows": seed_rows,
        "delta_accounting": {
            "n_shared_worlds": len(shared),
            "summed_floor_minus_agent_delta_brl": str(total_delta),
            "summed_delta_on_oracle_failed_worlds_brl": str(failed_delta),
            "negative_worlds_outside_oracle_failed_set": sum(
                (am[s] - bm[s]) < ZERO for s in shared if s not in failed),
            "oracle_failed_worlds_include_a_negative_world": any(
                (am[s] - bm[s]) < ZERO for s in failed if s in shared),
            "mean_delta_control_point_recomputed": float(total_delta / len(shared)),
        },
        "reading": {
            "point_condition_survives_every_listed_exclusion": all(
                x["point_condition_holds"] is True for x in stress),
            "point_sign_unchanged_by_every_listed_exclusion": all(
                (x["point"] < ZERO) == (control["point"] < ZERO) for x in stress),
            "decision_unchanged_by_every_listed_exclusion": all(
                x["decision"] == control["decision"] for x in stress),
            "guard_failure_is_erased_by_exclusion": False,
            "exploratory_evidential_status_remains": h5["evidential_status"] == "exploratory",
        },
    }


# ---------------------------------------------------------------------------
# Revenue-field mechanism chain and registered-contrast separation
# ---------------------------------------------------------------------------

def revenue_mechanism(rows: list[dict]) -> dict:
    sys.path.insert(0, str(REPO / "src"))
    from malha.eval.scorer import score

    rf = read_json(REVENUE_ART)
    contrasts = read_json(CONTRASTS)["contrasts"]
    sensitive_hits = []
    for design, part in rf["B_exposure"].items():
        for hit in part["defects_whose_exposure_differs_between_the_fields"]:
            world = next(w for w in rf["A_fields"][design]["differing_worlds"]
                         if w["seed"] == hit["seed"])
            sensitive_hits.append((design, rf["A_fields"][design]["pool"], hit, world))

    mechanism_rows = []
    for design, pool, hit, world in sensitive_hits:
        s = dec(world["world_json_truth_fields_receita_bruta"])
        lf = dec(world["company_json_receita_bruta_periodo"])
        mine = [r for r in rows if r.get("pool") == pool and r.get("seed") == hit["seed"]]
        for row in sorted(mine, key=lambda r: (r["noise"], r["arm"], r["episode"], r["_file"])):
            sensitive_indices = [i for i, d in enumerate(row["defects"])
                                 if d["defect_class"] == hit["defect_class"]]
            on_s = score(row["defects"], row["findings"], s, "neutral")
            on_l = score(row["defects"], row["findings"], lf, "neutral")
            matched = any(i in set(on_s["matched_defects"]) for i in sensitive_indices)
            claimed = any(f.get("defect_class") == hit["defect_class"] for f in row["findings"])
            move = dec(on_l["expected_loss_brl"]) - dec(on_s["expected_loss_brl"])
            mechanism_rows.append({
                "design": design,
                "pool": pool,
                "seed": hit["seed"],
                "noise": row["noise"],
                "arm": row["arm"],
                "episode": row["episode"],
                "file": row["_file"],
                "sensitive_defect_class": hit["defect_class"],
                "sensitive_defect_matched": matched,
                "sensitive_class_claimed_in_findings": claimed,
                "loss_on_world_json_field_brl": str(on_s["expected_loss_brl"]),
                "loss_on_company_json_field_brl": str(on_l["expected_loss_brl"]),
                "company_minus_world_brl": str(move),
                "loss_moves": move != ZERO,
                "tp": on_s["tp"],
                "fp": on_s["fp"],
                "fn": on_s["fn"],
            })

    def key(row: dict) -> tuple:
        return (row["file"], row["seed"], row["noise"], row["arm"], row["episode"])

    artifact_moved = []
    for design, part in rf["C_committed_rows"].items():
        for row in part["moved_rows"]:
            artifact_moved.append({"design": design, **row})
    artifact_keys = sorted(key(r) for r in artifact_moved)
    mechanism_moved = [r for r in mechanism_rows if r["loss_moves"]]
    mechanism_keys = sorted(key(r) for r in mechanism_moved)
    moved_arms = sorted({r["arm"] for r in artifact_moved})
    registered_arms = sorted({x for spec in contrasts for x in (spec["a"], spec["b"])})
    overlap = sorted(set(moved_arms) & set(registered_arms))

    contrast_moved_rows = []
    for moved in artifact_moved:
        for spec in contrasts:
            pool_noise = [(spec["pool"], spec["noise"])]
            if spec.get("companion"):
                pool_noise.append((spec["companion"]["pool"], spec["companion"]["noise"]))
            if moved["arm"] in (spec["a"], spec["b"]) and any(
                    (moved.get("pool") or rf["C_committed_rows"][moved["design"]]["pool"], moved["noise"])
                    == pn for pn in pool_noise):
                contrast_moved_rows.append({"hypothesis": spec["hypothesis"], **moved})

    max_move = max((abs(dec(r["company_minus_world_brl"])) for r in artifact_moved), default=ZERO)
    reg = read_json(REGISTERED)
    h5_point = abs(dec(reg["hypotheses"]["H5"]["primary"]["point"]))
    movement_ratio = float(max_move / h5_point) if h5_point else None
    exact = all(r["loss_moves"] == (not r["sensitive_defect_matched"]) for r in mechanism_rows)
    target_clean_h5 = [r for r in mechanism_rows if r["noise"] == "clean"
                       and r["arm"] in (reg["hypotheses"]["H5"]["primary"]["a"],
                                        reg["hypotheses"]["H5"]["primary"]["b"])]
    return {
        "what": ("the committed mechanism chain from a revenue-field difference to a moved "
                 "loss row, and its separation from the registered contrast rows"),
        "field_difference_gate": {
            "designs_with_differing_worlds": {
                n: rf["A_fields"][n]["worlds_where_the_fields_differ"] for n in rf["A_fields"]},
            "subtle_pool_defects_whose_exposure_differs":
                len(rf["B_exposure"]["subtle_701_730"]
                    ["defects_whose_exposure_differs_between_the_fields"]),
        },
        "exposure_gate": {
            "sensitive_defects": [
                {"design": design, "pool": pool, **hit} for design, pool, hit, _w in sensitive_hits],
            "sensitive_defect_count": len(sensitive_hits),
        },
        "miss_gate": {
            "rows_at_sensitive_worlds": len(mechanism_rows),
            "rows_where_sensitive_defect_is_matched": sum(
                r["sensitive_defect_matched"] for r in mechanism_rows),
            "rows_where_sensitive_defect_is_not_matched": sum(
                not r["sensitive_defect_matched"] for r in mechanism_rows),
            "rows_where_sensitive_class_is_claimed": sum(
                r["sensitive_class_claimed_in_findings"] for r in mechanism_rows),
            "rows_where_sensitive_class_is_claimed_but_not_credited": sum(
                r["sensitive_class_claimed_in_findings"] and not r["sensitive_defect_matched"]
                for r in mechanism_rows),
            "rows_where_sensitive_class_is_neither_claimed_nor_credited": sum(
                not r["sensitive_class_claimed_in_findings"] and not r["sensitive_defect_matched"]
                for r in mechanism_rows),
            "scorer_credit_implies_the_class_was_claimed": all(
                not r["sensitive_defect_matched"] or r["sensitive_class_claimed_in_findings"]
                for r in mechanism_rows),
            "rows_whose_loss_moves": len(mechanism_moved),
            "movement_exactly_matches_an_uncredited_sensitive_defect": exact,
            "rows": mechanism_rows,
        },
        "comparison_with_committed_revenue_artifact": {
            "moved_row_keys_equal": mechanism_keys == artifact_keys,
            "artifact_moved_rows": len(artifact_moved),
            "mechanism_moved_rows": len(mechanism_moved),
        },
        "registered_contrast_separation": {
            "registered_h1_h5_arms": registered_arms,
            "arms_with_moved_rows": moved_arms,
            "arm_overlap": overlap,
            "moved_rows_in_any_registered_h1_h5_pool_noise_arm_cell": contrast_moved_rows,
            "h5_clean_rows_at_the_sensitive_world": target_clean_h5,
        },
        "scale": {
            "largest_absolute_committed_row_movement_brl": str(max_move),
            "registered_h5_primary_margin_brl_per_world":
                str(reg["hypotheses"]["H5"]["primary"]["point"]),
            "largest_row_movement_over_registered_h5_margin": movement_ratio,
        },
        "boundary": {
            "registered_contrast_rows_move_on_committed_evidence": bool(contrast_moved_rows or overlap),
            "proves_future_migration_irrelevant": False,
            "explains_committed_movement_as_mechanism_not_noise": exact,
        },
    }


# ---------------------------------------------------------------------------
# Semantic/format robustness and negative-result treatment
# ---------------------------------------------------------------------------

def semantic_negative_result_ledger() -> dict:
    sem = read_json(SEMANTIC_ART)
    fp = read_json(FP_ART)
    score_rows = {r["id"]: r for r in sem["robustness_scorecard"]["rows"]}
    share = sem["semantic_format_share"]["observed_utility_ratios"][
        "semantic_share_of_surface_plus_semantic_recovery"]
    surface = sem["semantic_format_share"]["observed_utility_ratios"][
        "surface_share_of_surface_plus_semantic_recovery"]
    fp_partial = fp["scenario_lattice"]["partial_selection_robustness"]
    invariant = fp["semantic_format_invariance"]
    ledger = [
        {
            "id": "false_positive_adjudication_has_no_reversal_leverage_in_frame",
            "kind": "negative_robustness_result",
            "reading": "no categorical vertex or partial selection reverses the registered direction "
                       "inside the one-sided rework-only frame",
            "evidence": {
                "decision_reversal_possible_within_frame":
                    fp_partial["decision_reversal_possible_within_frame"],
                "maximum_total_uplift_brl_per_world":
                    fp_partial["maximum_total_uplift_brl_per_world"],
            },
            "not_evidence_for": "truth or defensibility of any individual false positive",
        },
        {
            "id": "false_positive_adjudication_cannot_move_recall_split",
            "kind": "invariance_boundary",
            "reading": "rework-only forgiveness leaves semantic, surface-form, other and gross recall terms unchanged",
            "evidence": {
                "unchanged_points_brl_per_world": invariant["unchanged_points_brl_per_world"],
                "semantic_share_point": invariant["unchanged_utility_ratios"][
                    "semantic_share_of_surface_plus_semantic_recovery"]["point"],
            },
            "not_evidence_for": "semantic recall evidence from a false-positive claim",
        },
        {
            "id": "semantic_utility_is_not_the_larger_observed_share",
            "kind": "contradicted_overclaim",
            "reading": "the observed semantic share of surface-plus-semantic recovery is below one half",
            "evidence": {
                "point": share["point"],
                "ci95": share["ci95"],
                "reading_against_one_half":
                    sem["semantic_format_share"]["observed_semantic_share_reading_against_one_half"],
            },
            "not_evidence_for": "erasing the positive cost-weighted semantic term",
        },
        {
            "id": "semantic_result_is_not_blanket_robust",
            "kind": "negative_robustness_result",
            "reading": "charging every false positive leaves the semantic slice unresolved and the "
                       "reference-level sweep is fragile",
            "evidence": {
                "every_false_positive_r250": score_rows["semantic_slice_every_false_positive_r250"]["outcome"],
                "every_false_positive_r1500": score_rows["semantic_slice_every_false_positive_r1500"]["outcome"],
                "reference_level_sweep": score_rows["semantic_slice_reference_level_sweep"]["outcome"],
            },
            "not_evidence_for": "a blanket semantic win or a blanket semantic null",
        },
        {
            "id": "component_ordering_remains_unresolved",
            "kind": "unresolved_not_negative",
            "reading": "the direct reference-component difference does not resolve which component is larger",
            "evidence": {
                "component_ordering": score_rows["component_ordering"]["outcome"],
                "reference_share_reading":
                    sem["semantic_format_share"]["reference_share_reading_against_one_half"],
            },
            "not_evidence_for": "absence of the positive semantic recovery term",
        },
        {
            "id": "semantic_reference_level_is_not_an_arm",
            "kind": "measurement_boundary",
            "reading": sem["semantic_format_share"]["reference_level_status"],
            "evidence": {"reference_level_status": sem["semantic_format_share"]["reference_level_status"]},
            "not_evidence_for": "a measured repaired semantic rule",
        },
    ]
    return {
        "what": "semantic/format robustness readings joined to their negative-result and boundary treatment",
        "observed_semantic_share_reading_against_one_half":
            sem["semantic_format_share"]["observed_semantic_share_reading_against_one_half"],
        "observed_share": {
            "semantic": {"point": share["point"], "ci95": share["ci95"]},
            "surface_form": {"point": surface["point"], "ci95": surface["ci95"]},
            "sum_of_points": share["point"] + surface["point"],
        },
        "robustness_scorecard_rows": sem["robustness_scorecard"]["rows"],
        "semantic_net_positive_after_holm":
            score_rows["semantic_net_positive_after_holm"]["outcome"] == "positive_after_multiplicity_frame",
        "false_positive_frame": {
            "decision_reversal_possible_within_frame":
                fp_partial["decision_reversal_possible_within_frame"],
            "shared_bootstrap_draw_cannot_fall_below_registered_scoring":
                fp_partial["shared_bootstrap_draw_cannot_fall_below_registered_scoring"],
            "recall_terms_unchanged": invariant["unchanged_points_brl_per_world"],
        },
        "negative_result_ledger": ledger,
    }


# ---------------------------------------------------------------------------
# generated claims and guards
# ---------------------------------------------------------------------------

def _rec(claim_id: str, claim: str, status: str, safe: str) -> dict:
    return {"id": claim_id, "claim": claim, "status": status, "safe_wording": safe}


def framing(h: dict) -> list[dict]:
    try:
        h5 = h["h5_companion_oracle_sensitivity"]
        rev = h["revenue_field_mechanism"]
        sem = h["semantic_format_negative_results"]
        h5_exploratory = h5["registered_evidential_status"] == "exploratory"
        exclusion_survives = h5["reading"]["point_condition_survives_every_listed_exclusion"]
        registered_revenue_moves = rev["boundary"]["registered_contrast_rows_move_on_committed_evidence"]
        exact_mechanism = rev["miss_gate"]["movement_exactly_matches_an_uncredited_sensitive_defect"]
        share_reading = sem["observed_semantic_share_reading_against_one_half"]
        fragile = any(r["outcome"] in {"not_resolved", "fragile_to_reference_level"}
                      for r in sem["robustness_scorecard_rows"]
                      if r["id"].startswith("semantic_slice_"))
        fp_reverse = sem["false_positive_frame"]["decision_reversal_possible_within_frame"]
        semantic_positive = sem["semantic_net_positive_after_holm"]
    except _ERRORS:
        h5_exploratory = exclusion_survives = registered_revenue_moves = exact_mechanism = False
        share_reading = "unreadable"
        fragile = fp_reverse = semantic_positive = False

    return [
        _rec("h5_is_confirmatory_registered_evidence",
             "H5 is confirmatory registered evidence.",
             "forbidden" if h5_exploratory else "not_resolved",
             "H5 has a supported numerical reading in the committed registered analysis, but its "
             "evidential status is exploratory because the companion-pool oracle guard failed."),
        _rec("oracle_failed_worlds_drive_companion_inversion",
             "The H5 companion inversion condition depends on the oracle-failed worlds.",
             "contradicted" if exclusion_survives else "not_resolved",
             "Post hoc exclusion of the oracle-failed companion worlds leaves the companion point "
             "negative and the point condition in force; that sensitivity does not repair the guard."),
        _rec("oracle_exclusion_repairs_the_failed_guard",
             "Dropping the oracle-failed worlds repairs the failed oracle guard.",
             "forbidden",
             "Do not write that exclusion repairs the guard: the guard failure is why H5 remains "
             "exploratory, and the exclusion rows are stress arithmetic only."),
        _rec("revenue_field_moves_registered_contrast_rows",
             "The revenue-field choice moves committed rows of registered H1-H5 contrasts.",
             "contradicted" if not registered_revenue_moves else "not_resolved",
             "In the committed rows the revenue-sensitive movement is confined to non-registered "
             "control arms at the sensitive world; the registered H1-H5 arm set has no overlap."),
        _rec("revenue_field_is_irrelevant_to_all_losses",
             "The revenue-field choice is irrelevant to all losses.",
             "contradicted",
             "The field choice does move committed control-arm rows and the adoption anchor; the "
             "bounded statement is only that it does not move the committed registered contrast rows."),
        _rec("revenue_movement_is_unexplained_scoring_noise",
             "The committed revenue-field movement is unexplained scoring noise.",
             "contradicted" if exact_mechanism else "not_resolved",
             "The committed movement has an exact mechanism chain in the target rows: the fields differ, "
             "a presentation-priced defect is revenue-sensitive, and the loss moves exactly when that "
             "defect is uncredited."),
        _rec("semantic_utility_dominates_surface_recovery",
             "Semantic utility is the larger share of observed surface-plus-semantic recovery.",
             "contradicted" if share_reading == "below_one_half" else "not_resolved",
             "The observed semantic share is below one half in the paired ratio-of-means frame; the "
             "positive semantic term remains, but it is not the larger share."),
        _rec("semantic_result_is_blanket_robust",
             "The semantic result survives every named stress as a resolved positive reading.",
             "contradicted" if fragile else "not_resolved",
             "The semantic robustness ledger is mixed: charging every false positive leaves the slice "
             "unresolved at the grid prices and the reference-level sweep is fragile."),
        _rec("false_positive_adjudication_can_reverse_h5",
             "False-positive adjudication could reverse the registered H5 direction inside the committed frame.",
             "not_resolved" if fp_reverse else "contradicted",
             "Inside the one-sided rework-only frame, no category vertex or partial selection reverses "
             "the direction; this bounds adjudication leverage and says nothing about truth."),
        _rec("false_positive_adjudication_moves_semantic_format_split",
             "False-positive adjudication can move the semantic-versus-format recall split.",
             "contradicted",
             "Rework-only forgiveness cannot move matched-defect recall terms or the observed "
             "semantic-versus-surface utility share."),
        _rec("unresolved_component_ordering_means_no_semantic_gain",
             "Because the component ordering is unresolved, there is no positive semantic recovery.",
             "contradicted" if semantic_positive else "not_resolved",
             "The ordering of reference components is unresolved, but the cost-weighted semantic "
             "recovery remains positive in the artifact's named post hoc multiplicity frame."),
        _rec("negative_results_are_caveats_that_may_be_omitted",
             "The negative robustness results are caveats that may be omitted.",
             "forbidden",
             "The negative robustness results are load-bearing boundaries: they constrain adjudication, "
             "semantic-share and revenue-field claims and must stay beside the positive readings."),
        _rec("posthoc_boundary_synthesis_is_confirmatory",
             "This boundary synthesis is confirmatory.",
             "forbidden",
             "This synthesis is post hoc and exploratory; it moves no registered reading and runs no "
             "episode, world, model or provider."),
    ]


def guard_report(h: dict) -> list[dict]:
    def holds(gid: str, ok: bool, what: str) -> dict:
        return {"id": gid, "holds": bool(ok), "what": what}

    try:
        inputs_ok = all(sha256_file(path) == v["sha256"] for path, v in
                        ((p, h["inputs"][k]) for k, p in INPUTS.items()))
    except _ERRORS:
        inputs_ok = False
    try:
        h5 = h["h5_companion_oracle_sensitivity"]
        committed = h5["registered_companion_copy"]
        control = h5["scenarios"][0]
        control_ok = all(close_enough(control[k], committed[k]) for k in
                         ("point", "ci95", "n_worlds", "perm_p"))
        failed = set(h5["companion_pool_oracle"]["oracle_failed_seeds"])
        ids = [s["id"] for s in h5["scenarios"]]
        complete_ids = (ids[0] == "registered_all_worlds"
                        and ids[1] == "without_all_oracle_failed_worlds"
                        and len(ids) == len(failed) + 2)
        seed_rows_ok = sorted(r["seed"] for r in h5["oracle_failed_world_rows"]) == sorted(failed)
        consistency = (h5["reading"]["point_condition_survives_every_listed_exclusion"]
                       == all(s["point_condition_holds"] is True for s in h5["scenarios"][1:]))
    except _ERRORS:
        control_ok = complete_ids = seed_rows_ok = consistency = False
    try:
        rev = h["revenue_field_mechanism"]
        mechanism_exact = (rev["miss_gate"]["movement_exactly_matches_an_uncredited_sensitive_defect"]
                           and rev["miss_gate"]["scorer_credit_implies_the_class_was_claimed"])
        moved_equal = rev["comparison_with_committed_revenue_artifact"]["moved_row_keys_equal"]
        separation = (not rev["registered_contrast_separation"]["arm_overlap"]
                      and not rev["registered_contrast_separation"]
                      ["moved_rows_in_any_registered_h1_h5_pool_noise_arm_cell"]
                      and not rev["boundary"]["registered_contrast_rows_move_on_committed_evidence"])
    except _ERRORS:
        mechanism_exact = moved_equal = separation = False
    try:
        sem_art = read_json(SEMANTIC_ART)
        fp_art = read_json(FP_ART)
        sem = h["semantic_format_negative_results"]
        semantic_exact = (
            sem["robustness_scorecard_rows"] == sem_art["robustness_scorecard"]["rows"]
            and sem["observed_share"]["semantic"]["point"] == sem_art["semantic_format_share"]
            ["observed_utility_ratios"]["semantic_share_of_surface_plus_semantic_recovery"]["point"]
            and sem["false_positive_frame"]["decision_reversal_possible_within_frame"]
            == fp_art["scenario_lattice"]["partial_selection_robustness"]
            ["decision_reversal_possible_within_frame"])
    except _ERRORS:
        semantic_exact = False
    try:
        boundary = h["execution_boundary"]
        no_execution = all(boundary[k] is False for k in (
            "episode_run", "world_built", "model_or_provider_called", "false_positive_adjudicated",
            "owner_decision_made", "frozen_file_or_sealed_input_edited"))
        framing_ok = {f["id"]: f["status"] for f in h["claim_boundary"]["sentences"]} == {
            f["id"]: f["status"] for f in framing(h)}
    except _ERRORS:
        no_execution = framing_ok = False
    return [
        holds("input_hashes_current", inputs_ok,
              "every named committed input still has the hash the artifact was built from"),
        holds("h5_registered_companion_control_reproduced", control_ok,
              "the recomputed all-world companion control agrees with the committed registered contrast"),
        holds("oracle_exclusion_scenarios_complete", complete_ids and seed_rows_ok,
              "the all-failed and single-seed stress rows cover exactly the failed companion worlds"),
        holds("oracle_exclusion_reading_follows_rows", consistency,
              "the survival reading is computed from the scenario rows, not copied as prose"),
        holds("revenue_movement_matches_uncredited_sensitive_defect", mechanism_exact,
              "at the sensitive worlds a loss moves exactly when the revenue-sensitive defect is uncredited"),
        holds("revenue_mechanism_reproduces_committed_moved_rows", moved_equal,
              "the focused mechanism table reproduces the committed revenue artifact's moved-row keys"),
        holds("registered_contrasts_separated_from_revenue_movement", separation,
              "no moved row belongs to a registered H1-H5 pool/noise/arm cell in the committed evidence"),
        holds("semantic_and_fp_inputs_copied_exactly", semantic_exact,
              "the synthesis copies the committed semantic-utility and false-positive readings exactly"),
        holds("no_episode_world_model_verdict_or_owner_action", no_execution,
              "the artifact's execution boundary remains machine-only and decision-free"),
        holds("framing_statuses_as_declared", framing_ok,
              "the claim-boundary statuses are the ones the committed fields imply"),
    ]


def build() -> dict:
    rows = episode_rows()
    h5 = h5_companion_sensitivity()
    rev = revenue_mechanism(rows)
    sem = semantic_negative_result_ledger()
    h = {
        "schema": SCHEMA,
        "generated_by": SCRIPT,
        "lane": LANE,
        "status": "post_hoc",
        "evidential_status": "exploratory",
        "not_a_registered_reading": ("No registered point, interval, verdict or scientific status moves. "
                                     "No episode, world, model or provider was run; no false-positive "
                                     "verdict or owner decision exists here."),
        "what": ("cross-domain scientific boundary: H5 companion oracle sensitivity, revenue-field "
                 "mechanism sensitivity, semantic/format robustness and negative-result treatment"),
        "inputs": {name: {"path": rel(path), "sha256": sha256_file(path)}
                   for name, path in INPUTS.items()},
        "execution_boundary": {
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "false_positive_adjudicated": False,
            "owner_decision_made": False,
            "frozen_file_or_sealed_input_edited": False,
        },
        "h5_companion_oracle_sensitivity": h5,
        "revenue_field_mechanism": rev,
        "semantic_format_negative_results": sem,
        "limits": [
            "post hoc and exploratory: every synthesis question was chosen after the v2.2 rows and earlier artifacts existed",
            "oracle-seed exclusion is stress arithmetic, not a repair of the failed oracle guard and not a registered sensitivity",
            "the revenue mechanism is exact only for the committed rows and sensitive worlds measured here",
            "no movement in registered contrast rows does not decide the future revenue-field owner question",
            "semantic/format shares are accounting shares in overlapping post hoc frames, not causal shares of the registered margin",
            "false-positive scenario arithmetic is not truth and no finding has been adjudicated",
            "negative robustness results bound leverage and overclaiming; they are not equivalence proofs or blanket nulls",
        ],
    }
    h["claim_boundary"] = {"status_vocabulary": STATUSES, "sentences": framing(h)}
    h["guards"] = {"report": guard_report(h), "route": {
        "what": "a guard that does not hold requires a dated decision entry and rewording, not silent prose repair"}}
    return h


# ---------------------------------------------------------------------------
# rendering and command line
# ---------------------------------------------------------------------------

def money(x) -> str:
    return f"{float(x):+,.0f}"


def money_exact(x) -> str:
    return f"{float(x):,.2f}"


def ci_money(ci) -> str:
    return f"[{money(ci[0])}, {money(ci[1])}]"


def pct(x) -> str:
    return f"{100 * float(x):.2f}%"


def summary_md(h: dict) -> str:
    h5 = h["h5_companion_oracle_sensitivity"]
    rev = h["revenue_field_mechanism"]
    sem = h["semantic_format_negative_results"]
    lines = [
        "# POST HOC — scientific boundary, negative results and claim limits",
        "",
        ("Generated by `scripts/posthoc_scientific_boundary.py` from committed rows and artifacts named "
         "in `inputs`. Not a registered reading: no registered point, interval, verdict or scientific "
         "status moves. No episode, world, model or provider was run; no false-positive verdict or owner "
         "decision exists here."),
        "",
        "## 1. H5 companion oracle sensitivity",
        "",
        (f"The primary subtle pool oracle passes: `{h5['primary_pool_oracle']['oracle_pass']}`. The "
         f"companion confirmatory pool oracle passes: `{h5['companion_pool_oracle']['oracle_pass']}`; "
         "that failure is the reason the registered analysis gives H5 exploratory evidential status. "
         "The exclusions below are stress arithmetic, not a repair."),
        "",
        "| scenario | excluded seeds | worlds | companion point [95% interval] | decision | point condition holds |",
        "|---|---|---:|---|---|---|",
    ]
    for row in h5["scenarios"]:
        seeds = "none" if not row["excluded_seeds"] else ", ".join(str(s) for s in row["excluded_seeds"])
        lines.append(f"| `{row['id']}` | {seeds} | {row['n_worlds']} | "
                     f"{money(row['point'])} {ci_money(row['ci95'])} | `{row['decision']}` | "
                     f"{row['point_condition_holds']} |")
    lines += [
        "",
        ("In the companion contrast a negative point is the required point condition for the registered "
         "inversion reading: the floor is cheaper on the confirmatory pool while the primary subtle-pool "
         "contrast goes the other way. The `opposite_direction` label is therefore the direction the H5 "
         "companion half requires, not by itself a failure of H5."),
        "",
        "Oracle-failed companion worlds:",
        "",
        "| seed | floor loss | agent loss | floor minus agent | direction | oracle missed |",
        "|---:|---:|---:|---:|---|---|",
    ]
    for row in h5["oracle_failed_world_rows"]:
        lines.append(f"| {row['seed']} | {money_exact(row['floor_loss_brl'])} | "
                     f"{money_exact(row['agent_loss_brl'])} | {money_exact(row['delta_floor_minus_agent_brl'])} | "
                     f"{row['delta_direction']} | {', '.join(row['oracle_missed_defects'])} |")
    lines += [
        "",
        (f"Reading: the companion point condition survives every listed exclusion: "
         f"`{h5['reading']['point_condition_survives_every_listed_exclusion']}`; the sign is unchanged: "
         f"`{h5['reading']['point_sign_unchanged_by_every_listed_exclusion']}`. Outside the "
         f"oracle-failed set, {h5['delta_accounting']['negative_worlds_outside_oracle_failed_set']} "
         "shared worlds still have a negative floor-minus-agent delta. This is a robustness "
         "boundary around the numerical companion half. It does not erase the guard failure, so the "
         "exploratory status remains."),
        "",
        "## 2. Revenue-field mechanism sensitivity",
        "",
        (f"The committed revenue artifact has {rev['exposure_gate']['sensitive_defect_count']} "
         "revenue-sensitive injected defect exposure(s). At the sensitive worlds, the mechanism table "
         f"covers {rev['miss_gate']['rows_at_sensitive_worlds']} committed rows: the sensitive defect is "
         f"credited in {rev['miss_gate']['rows_where_sensitive_defect_is_matched']} and uncredited in "
         f"{rev['miss_gate']['rows_where_sensitive_defect_is_not_matched']}; "
         f"{rev['miss_gate']['rows_whose_loss_moves']} rows move. The class is claimed in "
         f"{rev['miss_gate']['rows_where_sensitive_class_is_claimed']} rows, including "
         f"{rev['miss_gate']['rows_where_sensitive_class_is_claimed_but_not_credited']} rows where a "
         "claim is not scorer credit. Movement exactly matches an uncredited sensitive defect: "
         f"`{rev['miss_gate']['movement_exactly_matches_an_uncredited_sensitive_defect']}`."),
        "",
        "| noise | arm | class claimed | sensitive defect credited | loss moves | company minus world |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in rev["miss_gate"]["rows"]:
        lines.append(f"| {row['noise']} | `{row['arm']}` | {row['sensitive_class_claimed_in_findings']} | "
                     f"{row['sensitive_defect_matched']} | {row['loss_moves']} | "
                     f"{money_exact(row['company_minus_world_brl'])} |")
    lines += [
        "",
        (f"Moved-row arms are {', '.join(f'`{a}`' for a in rev['registered_contrast_separation']['arms_with_moved_rows'])}. "
         "Their overlap with registered H1-H5 contrast arms is "
         f"{len(rev['registered_contrast_separation']['arm_overlap'])}; moved rows inside any registered "
         f"H1-H5 pool/noise/arm cell: {len(rev['registered_contrast_separation']['moved_rows_in_any_registered_h1_h5_pool_noise_arm_cell'])}. "
         "The largest committed row movement as a share of the registered H5 primary margin is "
         f"{pct(rev['scale']['largest_row_movement_over_registered_h5_margin'])}. This bounds the "
         "mechanism for committed evidence; it does not decide the future revenue-field migration question."),
        "",
        "## 3. Semantic/format robustness and negative-result treatment",
        "",
        (f"The observed semantic share of surface-plus-semantic recovery is "
         f"{pct(sem['observed_share']['semantic']['point'])} "
         f"[{pct(sem['observed_share']['semantic']['ci95'][0])}, {pct(sem['observed_share']['semantic']['ci95'][1])}]; "
         f"the surface-form share is {pct(sem['observed_share']['surface_form']['point'])}. These are "
         "accounting shares, not causal margin shares."),
        "",
        "| ledger row | kind | reading | not evidence for |",
        "|---|---|---|---|",
    ]
    for row in sem["negative_result_ledger"]:
        lines.append(f"| `{row['id']}` | {row['kind'].replace('_', ' ')} | {row['reading']} | "
                     f"{row['not_evidence_for']} |")
    lines += [
        "",
        ("These negative and unresolved rows are load-bearing boundaries, not caveats to hide: they limit "
         "what false-positive adjudication, semantic utility and revenue-field arithmetic can be said to show."),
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
            raise SystemExit("posthoc scientific boundary guard failure: " + ", ".join(bad))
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
        print("posthoc scientific boundary: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in outs.items():
        path.write_text(text)
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
