"""POST HOC: the H5 margin as a date-format component, a semantic component and an
interaction, each with a control.

    uv run python scripts/posthoc_h5_interaction.py            # artifact and summary
    uv run python scripts/posthoc_h5_interaction.py --check    # write nothing; fail if stale

Why this exists (docs/DECISIONS.md, lane `h5-semantic-decomposition-deepening`). D150
split the registered H5 margin into a parser term and a residual, and D159 put its guards
under mutation. Three things were still not in any artifact:

  (a) the rewording changed two things for the frozen floor at once, the date stamp
      and the wording of the semantic classes. D150 repaired the first and left the
      second as it ran. Nothing said what the second is worth, or whether the two
      add up or interact;
  (b) D150 reports the agent's lower semantic recall under the rewording across two
      pools of different worlds, with no control for the pools themselves;
  (c) D150's sentences about "the whole margin" and "a semantic advantage" were
      guarded one by one, but no artifact said which sentence a reader may write,
      which only as a point, and which is not measured.

Five sections, all from the committed rows; no world is read and no agent is called:

  1. factorial. Two repairs of the floor, crossed. Date: the D065 tolerant floor,
     as it ran in the worlds (measured). Semantic: the floor credited with each
     reworded semantic defect at the recall the frozen floor had on that class
     under the original wording (companion cell). The second level is NOT an arm:
     no rule repaired for the reworded semantics exists in the tree, so it is an
     upper reference level stated as such, with no false positive added. Per world
     and exactly: registered margin = date-format component + semantic-lexicon
     component + interaction + remainder. The interaction is computed, not assumed.
     Control: the tolerant floor differs from the frozen floor on date defects only.
  2. semantic repair sweep. The credited share rho of the reworded semantic
     exposure is moved from zero to one on a typed grid; the reading of the
     margin, of the residual and of the semantic slice is taken at each step, on
     the registered resampling stream. The break-even shares are ratios with
     intervals.
  3. world-level interaction. Whether a world that holds a date defect differs,
     on each term, from a world that does not: difference of means, a bootstrap
     interval with the two halves resampled independently, and a label
     permutation. Control: the parser term is zero in every world without a date
     defect; the exposure of the two halves is compared so that an imbalance is
     visible.
  4. wording by kind. The recall of the agent under the original wording and under
     the rewording, for the date class, the semantic classes and, as the negative
     control, the classes that were not reworded; then the difference in
     differences against that control.
  5. framing. Sentences a reader may want to write about H5, each with a status
     computed from the fields above, and the guards of this build under mutation.

What it is NOT. Nothing here is a registered reading and no registered number
changes. Every view was chosen after the registered result and D058, D065, D086,
D126, D150 and D159 were known. Section 1's semantic level and section 2 are
arithmetic on the ledger under a stated assumption, not measurements of a rule.

One scoring path: every loss comes from `build_v2_tables._score_row` through the
ledger of `scripts/posthoc_h5_depth.py`; every contrast interval from
`build_v22_tables.paired_stats`; every reading from `build_v22_registered.decide`.
The parser term, the residual and the semantic recall term are required to equal
the fields of the committed D150 artifact before anything else is read.

No result figure is typed here. The grid of section 2 and the thresholds a status
names (zero, one half, one, the 95% level) are parameters of the design.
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
SCRIPT = "scripts/posthoc_h5_interaction.py"
SCHEMA = "malha-v22-posthoc-h5-interaction-1"
LANE = "h5-semantic-decomposition-deepening"
OUT_DIR = REPO / "results" / "v22_h5_interaction"
OUT = OUT_DIR / "h5_interaction.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)
# section 2: the credited share of the reworded semantic exposure, in twentieths
RHO_STEPS = 20
RHO_GRID = [Decimal(i) / RHO_STEPS for i in range(RHO_STEPS + 1)]
# section 3: comparisons a date defect moves by construction, kept out of the family
MECHANICAL = (("terms", "parser_term"), ("terms", "registered_margin"))
LEVEL = 0.975     # a share of resamples at or above this reads as resolved (two-sided 95%)


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


C = _load("posthoc_h5_counterfactual")
P = C.P
H, R, T, B = P.H, P.R, P.T, P.B
SURFACE, SEMANTIC, TOLERANT = P.SURFACE, P.SEMANTIC, P.TOLERANT
KINDS = C.KINDS
CF_ART = C.OUT
INPUTS = (*C.INPUTS, ("h5_counterfactual", CF_ART))


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _reading(ci: list[float] | None) -> str:
    """An interval of a difference against zero, two-sided, no hypothesis attached."""
    if ci is None:
        return "no_data"
    return "above_zero" if ci[0] > 0 else "below_zero" if ci[1] < 0 else "not_resolved"


def _ci(vals: list[float]) -> list[float] | None:
    s = sorted(vals)
    return [T._pct(s, 0.025), T._pct(s, 0.975)] if s else None


def two_group(f, g1: list[int], g0: list[int], permute: bool = True) -> dict:
    """f(seeds) -> a number or None. The difference f(g1) - f(g0); a bootstrap interval
    with the two groups resampled independently (g1 drawn first in every resample); a
    two-sided label permutation of the absolute difference. Resamples and permutations
    in which f is undefined on a group are counted and left out."""
    p1, p0 = f(g1), f(g0)
    point = None if p1 is None or p0 is None else p1 - p0
    rng = random.Random(B.BOOTSTRAP_SEED)
    d, d1, d0, undefined = [], [], [], 0
    for _ in range(B.N_RESAMPLES):
        x1 = f([rng.choice(g1) for _ in g1])
        x0 = f([rng.choice(g0) for _ in g0])
        if x1 is None or x0 is None:
            undefined += 1
            continue
        d.append(x1 - x0)
        d1.append(x1)
        d0.append(x0)
    ci = _ci(d)
    out = {"first": {"point": p1, "ci95": _ci(d1), "n_worlds": len(g1)},
           "second": {"point": p0, "ci95": _ci(d0), "n_worlds": len(g0)},
           "difference": {"point": point, "ci95": ci, "reading": _reading(ci)},
           "n_resamples": B.N_RESAMPLES, "n_resamples_undefined": undefined}
    if permute and point is not None:
        rng = random.Random(B.BOOTSTRAP_SEED)
        pool = sorted(g1 + g0)
        hits = used = 0
        for _ in range(B.N_RESAMPLES):
            sh = pool[:]
            rng.shuffle(sh)
            x1, x0 = f(sh[:len(g1)]), f(sh[len(g1):])
            if x1 is None or x0 is None:
                continue
            used += 1
            hits += abs(x1 - x0) >= abs(point) - 1e-9
        out["label_permutation"] = {"p": (hits + 1) / (used + 1), "n_permutations": used,
                                    "what": "two-sided, on the absolute difference"}
    return out


def mean_of(v: dict[int, Decimal]):
    return lambda idx: float(sum((v[i] for i in idx), ZERO) / len(idx))


def kind_units(led: list[dict], arm: str, seeds: list[int]) -> dict[int, dict[str, list]]:
    """seed -> kind -> [found, n, found exposure, exposure]."""
    out = {s: {k: [0, 0, ZERO, ZERO] for k in KINDS} for s in seeds}
    for e in led:
        u = out[e["seed"]][e["kind"]]
        u[1] += 1
        u[3] += e["exposure"]
        if e["found"][arm]:
            u[0] += 1
            u[2] += e["exposure"]
    return out


def kind_recall(units: dict[int, dict[str, list]], idx: list[int], kind: str,
                by: str) -> float | None:
    j = 0 if by == "count" else 2
    num = sum((units[s][kind][j] for s in idx), 0 if by == "count" else ZERO)
    den = sum((units[s][kind][j + 1] for s in idx), 0 if by == "count" else ZERO)
    return float(num / den) if den else None


def wording_by_kind(orig: dict, rew: dict) -> dict:
    """Recall per kind under both wordings, pools resampled independently on one stream
    (the original pool drawn first), and the change of each reworded kind less the
    change of the classes that were not reworded."""
    so, sr = sorted(orig), sorted(rew)
    keys = [(k, by) for k in KINDS for by in ("count", "exposure")]
    val = lambda u, idx: {key: kind_recall(u, idx, *key) for key in keys}
    po, pr = val(orig, so), val(rew, sr)
    rng = random.Random(B.BOOTSTRAP_SEED)
    draws = []
    for _ in range(B.N_RESAMPLES):
        draws.append((val(orig, [rng.choice(so) for _ in so]),
                      val(rew, [rng.choice(sr) for _ in sr])))

    def change(key):
        ok = [(o[key], r[key]) for o, r in draws if o[key] is not None and r[key] is not None]
        ci = _ci([r - o for o, r in ok])
        return {"original": {"point": po[key], "ci95": _ci([o for o, _ in ok])},
                "reworded": {"point": pr[key], "ci95": _ci([r for _, r in ok])},
                "change_reworded_minus_original": {
                    "point": pr[key] - po[key], "ci95": ci, "reading": _reading(ci)},
                "n_resamples_undefined": len(draws) - len(ok)}

    def did(kind, by):
        k, c = (kind, by), ("other", by)
        ok = [(r[k] - o[k]) - (r[c] - o[c]) for o, r in draws
              if None not in (o[k], r[k], o[c], r[c])]
        ci = _ci(ok)
        return {"point": (pr[k] - po[k]) - (pr[c] - po[c]), "ci95": ci,
                "reading": _reading(ci), "n_resamples_undefined": len(draws) - len(ok)}

    return {
        "recall": {k: {by: change((k, by)) for by in ("count", "exposure")} for k in KINDS},
        "change_less_the_change_of_the_classes_not_reworded": {
            k: {by: did(k, by) for by in ("count", "exposure")}
            for k in ("surface_form", "semantic")}}


# ---------------------------------------------------------------------------
def analyse() -> dict:
    by_pool = R.load_pool_rows(C.EPISODES)
    reg = json.loads(C.REGISTERED.read_text())
    cfa = json.loads(CF_ART.read_text())
    h5 = reg["hypotheses"]["H5"]
    p = h5["primary"]
    a, b, pool, noise = p["a"], p["b"], p["pool"], p["noise"]
    comp = h5["companion"]["contrast"]
    assert (comp["a"], comp["b"]) == (a, b)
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
    arms_in_cell = sorted({r["arm"] for r in rows if r["noise"] == noise})

    full = lambda arm: {s: P.score(cells[arm][s], T.PRIMARY_REWORK)[0] for s in seeds}
    fa, ft, fb = full(a), full(TOLERANT), full(b)
    fpn = {arm: {s: P.score(cells[arm][s])[1]["fp"] for s in seeds} for arm in cells}

    def by_seed(test) -> dict[int, Decimal]:
        out = {s: ZERO for s in seeds}
        for e in led:
            out[e["seed"]] += test(e)
        return out

    sign = lambda e, x, y: e["exposure"] * (int(e["found"][x]) - int(e["found"][y]))
    stat = lambda v: C.stat(v, strata)

    # ---- the D150 terms again, and required to be the committed ones ---------------------
    base = {
        "registered_margin": {s: fa[s] - fb[s] for s in seeds},
        "parser_term": {s: fa[s] - ft[s] for s in seeds},
        "residual": {s: ft[s] - fb[s] for s in seeds},
        **{f"residual_recall_{k}": by_seed(lambda e, k=k: sign(e, b, TOLERANT)
                                           if e["kind"] == k else ZERO) for k in KINDS},
        "residual_false_positives": {s: T.PRIMARY_REWORK * (fpn[TOLERANT][s] - fpn[b][s])
                                     for s in seeds},
    }
    base_stats = {k: stat(v) for k, v in base.items()}
    assert base_stats["registered_margin"]["ci95"] == p["ci95"]
    d150 = cfa["normalisation_only"]["decomposition"]["terms"]
    for k, st in base_stats.items():
        assert json.loads(P._json(st)) == d150[k], f"{k} differs from the D150 artifact"

    # ---- 1. factorial --------------------------------------------------------------------
    # the semantic level: each reworded semantic defect credited at the recall the frozen
    # floor had on its class under the original wording (companion cell), by count
    cu = C.recall_units(cled, a, cseeds)
    orig_recall = {}
    for c in SEMANTIC:
        f = sum(cu[s][c][0] for s in cseeds)
        n = sum(cu[s][c][1] for s in cseeds)
        assert n > 0, f"no defect of {c} under the original wording"
        orig_recall[c] = Decimal(f) / Decimal(n)
    sem_exposure = by_seed(lambda e: e["exposure"] if e["kind"] == "semantic" else ZERO)
    sem_missed_by_floor = by_seed(
        lambda e: e["exposure"] if e["kind"] == "semantic" and not e["found"][a] else ZERO)
    credit = by_seed(lambda e: e["exposure"] * orig_recall[e["defect_class"]]
                     if e["kind"] == "semantic" and not e["found"][a] else ZERO)
    m = {"frozen|as_run": base["registered_margin"],
         "tolerant|as_run": base["residual"],
         "frozen|credited": {s: base["registered_margin"][s] - credit[s] for s in seeds},
         "tolerant|credited": {s: base["residual"][s] - credit[s] for s in seeds}}
    comp_terms = {
        "date_format": {s: m["frozen|as_run"][s] - m["tolerant|as_run"][s] for s in seeds},
        "semantic_lexicon": {s: m["frozen|as_run"][s] - m["frozen|credited"][s] for s in seeds},
        "interaction": {s: m["frozen|as_run"][s] - m["tolerant|as_run"][s]
                        - m["frozen|credited"][s] + m["tolerant|credited"][s] for s in seeds},
        "remainder": m["tolerant|credited"],
    }
    # the semantic component taken second (after the date repair) instead of first
    sem_after_date = {s: m["tolerant|as_run"][s] - m["tolerant|credited"][s] for s in seeds}
    date_after_sem = {s: m["frozen|credited"][s] - m["tolerant|credited"][s] for s in seeds}
    for s in seeds:
        assert sum((comp_terms[k][s] for k in comp_terms), ZERO) == base["registered_margin"][s]
        assert comp_terms["date_format"][s] == base["parser_term"][s]
    remainder_parts = {
        "recall_date_class": base["residual_recall_surface_form"],
        "recall_semantic_classes_less_credit":
            {s: base["residual_recall_semantic"][s] - credit[s] for s in seeds},
        "recall_classes_not_reworded": base["residual_recall_other"],
        "false_positives": base["residual_false_positives"],
    }
    for s in seeds:
        assert sum((v[s] for v in remainder_parts.values()), ZERO) == comp_terms["remainder"][s]
    spill = [e for e in led if e["kind"] != "surface_form"
             and e["found"][a] != e["found"][TOLERANT]]
    floor_loss = {s: comp_terms["date_format"][s] + comp_terms["semantic_lexicon"][s]
                  for s in seeds}
    jm = C.joint_means({**m, **comp_terms, "floor_loss": floor_loss})
    assert C.pct_ci(jm["frozen|as_run"]) == p["ci95"], \
        "the joint stream does not reproduce the registered interval"
    mean = lambda v: float(sum(v.values(), ZERO) / n_w)
    factorial = {
        "what": ("two repairs of the floor, crossed. Date: the D065 tolerant floor as it ran "
                 "(measured). Semantic: the floor credited with each reworded semantic defect "
                 "it missed, at the recall the frozen floor had on that class under the "
                 "original wording (companion cell), with no false positive added. The "
                 "semantic level is a reference level under that assumption, not an arm"),
        "levels": {
            "date": {"as_run": a, "repaired": TOLERANT, "status": "measured (D065 rows)"},
            "semantic": {
                "as_run": "the frozen floor's findings on the reworded semantic classes",
                "credited": ("exposure of each missed reworded semantic defect times the "
                             "frozen floor's recall on its class under the original wording"),
                "status": "assumed reference level; no rule repaired for the rewording exists",
                "frozen_floor_recall_original_wording_by_class": orig_recall,
                "original_pool": {"pool": comp["pool"], "noise": comp["noise"],
                                  "n_worlds": len(cseeds)},
                "arms_with_rows_in_the_h5_cell": arms_in_cell}},
        "cells": {k: stat(v) for k, v in m.items()},
        "components": {
            "what": ("per world and exactly: registered margin = date_format + "
                     "semantic_lexicon + interaction + remainder. date_format = "
                     "margin(frozen, as run) - margin(tolerant, as run), the D150 parser term; "
                     "semantic_lexicon = margin(frozen, as run) - margin(frozen, credited); "
                     "interaction = the difference of the two differences; remainder = "
                     "margin(tolerant, credited), the agent against a floor with both repairs"),
            "terms": {k: stat(v) for k, v in comp_terms.items()},
            "interaction_by_world": {
                "n_worlds": n_w,
                "n_worlds_zero": sum(comp_terms["interaction"][s] == ZERO for s in seeds),
                "largest_absolute": max(abs(v) for v in comp_terms["interaction"].values())},
            "order_of_attribution": {
                "what": ("each component taken first and taken second; equal in a world "
                         "exactly when the interaction is zero there"),
                "n_worlds": n_w,
                "n_worlds_date_component_same_in_both_orders":
                    sum(comp_terms["date_format"][s] == date_after_sem[s] for s in seeds),
                "n_worlds_semantic_component_same_in_both_orders":
                    sum(comp_terms["semantic_lexicon"][s] == sem_after_date[s] for s in seeds)},
            "remainder_parts": {k: stat(v) for k, v in remainder_parts.items()},
        },
        "floor_loss_to_the_rewording": {
            "what": ("date_format + semantic_lexicon: what the two repairs together give "
                     "back to the floor; and the date component's share of it"),
            "total": stat(floor_loss),
            "date_share": C.ratio_stats(jm["date_format"], jm["floor_loss"],
                                        mean(comp_terms["date_format"]) / mean(floor_loss)),
        },
        "controls": {
            "tolerant_floor_differs_on_date_defects_only": {
                "defects_not_of_the_date_class": sum(e["kind"] != "surface_form" for e in led),
                "of_which_found_differently_by_the_two_floors": len(spill),
                "worlds": n_w,
                "worlds_with_the_same_false_positive_count":
                    sum(fpn[a][s] == fpn[TOLERANT][s] for s in seeds)},
            "semantic_credit": {
                "reworded_semantic_defects": sum(e["kind"] == "semantic" for e in led),
                "found_by_the_frozen_floor": sum(e["kind"] == "semantic" and e["found"][a]
                                                 for e in led),
                "exposure_per_world": mean(sem_exposure),
                "missed_exposure_per_world": mean(sem_missed_by_floor),
                "credited_per_world": mean(credit)},
        },
    }

    # ---- 2. semantic repair sweep --------------------------------------------------------
    # credit at share rho of the missed semantic exposure (uniform over the defects); the
    # resampled mean of margin - rho * exposure is linear in the two resampled means
    jm2 = C.joint_means({"missed": sem_missed_by_floor})
    sem_slice = cfa["semantic_only"]["contrast"]
    wm_s = B.world_means([r for arm in (a, b) for r in cells[arm].values()],
                         T.PRIMARY_PROFILE, T.PRIMARY_REWORK, class_filter=set(SEMANTIC))
    slice_w = {s: wm_s[f"{a}|{noise}"][s] - wm_s[f"{b}|{noise}"][s] for s in seeds}
    jslice = C.joint_means({"slice": slice_w})["slice"]
    assert C.pct_ci(jslice) == sem_slice["ci95"], "the semantic slice is not D150's"
    series = {"registered_margin": (jm["frozen|as_run"], base["registered_margin"]),
              "residual": (jm["tolerant|as_run"], base["residual"]),
              "semantic_slice": (jslice, slice_w)}

    def sweep(name):
        js, w = series[name]
        pts = []
        for rho in RHO_GRID:
            r = float(rho)
            ci = C.pct_ci([x - r * q for x, q in zip(js, jm2["missed"], strict=True)])
            pts.append({"rho": str(rho), "point": mean(w) - r * mean(sem_missed_by_floor),
                        "ci95": ci, "decision": R.decide("H5", {"ci95": ci})})
        sup = [q["rho"] for q in pts if q["decision"] == "supported_direction"]
        opp = [q["rho"] for q in pts if q["decision"] == "opposite_direction"]
        return {"grid": pts,
                "largest_rho_still_supported_direction": sup[-1] if sup else None,
                "smallest_rho_opposite_direction": opp[0] if opp else None,
                "break_even_rho": C.ratio_stats(js, jm2["missed"],
                                                mean(w) / mean(sem_missed_by_floor))}

    sweep_out = {
        "what": ("the floor credited with a share rho of the reworded semantic exposure it "
                 "missed, uniformly over the defects, no false positive added; rho = 0 is "
                 "the floor as it ran. For each series the reading at each rho on the "
                 "registered resampling stream, and the rho at which the series' mean is "
                 "zero (a ratio of resampled means)"),
        "rho_grid_steps": RHO_STEPS,
        "series": {k: sweep(k) for k in series},
        "reference_levels": {
            "frozen_floor_recall_original_wording_by_exposure":
                cfa["semantic_only"]["recall_under_both_wordings"]["frozen_floor"]["original"][
                    "exposure"],
            "agent_recall_reworded_by_exposure":
                cfa["semantic_only"]["recall_under_both_wordings"]["agent"]["exposure"][
                    "reworded"]["point"]},
    }

    # ---- 3. world-level interaction ------------------------------------------------------
    with_date = sorted({e["seed"] for e in led if e["kind"] == "surface_form"})
    without = sorted(set(seeds) - set(with_date))
    units_b = kind_units(led, b, seeds)
    exposure_not_date = by_seed(lambda e: e["exposure"] if e["kind"] != "surface_form" else ZERO)
    wl_terms = {
        "registered_margin": base["registered_margin"],
        "parser_term": base["parser_term"],
        "residual": base["residual"],
        "residual_recall_semantic": base["residual_recall_semantic"],
        "residual_recall_other": base["residual_recall_other"],
        "residual_false_positives": base["residual_false_positives"],
        "semantic_slice": slice_w,
    }
    balance = {
        "semantic_exposure": sem_exposure,
        "exposure_not_of_the_date_class": exposure_not_date,
        "agent_false_positive_count": {s: Decimal(fpn[b][s]) for s in seeds},
    }
    world_level = {
        "what": ("worlds that hold a date defect (first) against worlds that do not "
                 "(second): difference of means per world, halves resampled independently, "
                 "and a label permutation. Not a randomised split: which worlds hold a date "
                 "defect is a property of the generator's draw"),
        "n_worlds_with_date_defect": len(with_date),
        "n_worlds_without_date_defect": len(without),
        "terms": {k: two_group(mean_of(v), with_date, without) for k, v in wl_terms.items()},
        "agent_recall": {
            f"{k}|{by}": two_group(lambda idx, k=k, by=by: kind_recall(units_b, idx, k, by),
                                   with_date, without)
            for k in ("semantic", "other") for by in ("count", "exposure")},
        "balance_of_the_halves": {k: two_group(mean_of(v), with_date, without)
                                  for k, v in balance.items()},
        "controls": {
            "parser_term_zero_without_date_defect": {
                "worlds_without_date_defect": len(without),
                "of_which_parser_term_zero":
                    sum(base["parser_term"][s] == ZERO for s in without)}},
    }

    # the comparisons that are not fixed by construction, as one family
    family = {f"{sec}|{k}": world_level[sec][k]["label_permutation"]["p"]
              for sec in ("terms", "agent_recall", "balance_of_the_halves")
              for k in world_level[sec] if (sec, k) not in MECHANICAL}
    order = sorted(family, key=lambda k: (family[k], k))
    adj, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * family[k]))
        adj[k] = run
    world_level["family"] = {
        "what": ("every comparison above except the two that a date defect moves by "
                 "construction (the parser term and the registered margin, which contains "
                 "it): label-permutation p and its Holm adjustment over the family"),
        "excluded_as_mechanical": [f"{sec}|{k}" for sec, k in MECHANICAL],
        "n_comparisons": len(order),
        "p": family, "p_holm": adj,
        "smallest_p_holm": adj[order[0]], "comparison_with_smallest_p": order[0],
        "comparisons_with_interval_excluding_zero": sorted(
            f"{sec}|{k}" for sec in ("terms", "agent_recall", "balance_of_the_halves")
            for k in world_level[sec] if (sec, k) not in MECHANICAL
            and world_level[sec][k]["difference"]["reading"] != "not_resolved")}

    # ---- 4. wording by kind, with the classes not reworded as the control ----------------
    cunits = {arm: kind_units(cled, arm, cseeds) for arm in (a, b)}
    runits = {arm: kind_units(led, arm, seeds) for arm in (a, b)}
    wk = wording_by_kind(cunits[b], runits[b])
    d150_recall = cfa["semantic_only"]["recall_under_both_wordings"]["agent"]
    for by in ("count", "exposure"):                  # the semantic rows are D150's
        mine = wk["recall"]["semantic"][by]
        for w in ("original", "reworded"):
            assert abs(mine[w]["point"] - d150_recall[by][w]["point"]) < 1e-12, (by, w)
    floor_points = {
        k: {by: {"original": kind_recall(cunits[a], cseeds, k, by),
                 "reworded": kind_recall(runits[a], seeds, k, by)}
            for by in ("count", "exposure")} for k in KINDS}
    n_kind = lambda ld: {k: sum(e["kind"] == k for e in ld) for k in KINDS}
    wording = {
        "what": ("recall under the original wording (companion cell) and under the rewording "
                 "(H5 cell) for the date class, the semantic classes and the classes that "
                 "were not reworded; then the change of each reworded kind less the change "
                 "of the classes that were not reworded, which no rewording touched. "
                 "Different worlds: unpaired; the pools are resampled independently"),
        "pools": {"original": {"pool": comp["pool"], "noise": comp["noise"],
                               "n_worlds": len(cseeds), "defects_by_kind": n_kind(cled)},
                  "reworded": {"pool": pool, "noise": noise, "n_worlds": n_w,
                               "defects_by_kind": n_kind(led)}},
        "agent": wk,
        "frozen_floor_points": floor_points,
    }

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc", "lane": LANE,
        "not_a_registered_reading": (
            "H5 as registered is unchanged (registered_analysis.json). Every view here was "
            "chosen after the registered result, D058, D065, D086, D126, D150 and D159 were "
            "known; per-class contrasts on this slice are descriptive "
            "(PRE-REGISTRATION-V3.md s.9.4)."),
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in INPUTS},
        "cell": {"pool": pool, "noise": noise, "n_worlds": n_w, "floor": a, "agent": b,
                 "tolerant_floor": TOLERANT, "profile": T.PRIMARY_PROFILE,
                 "fp_rework_brl": str(T.PRIMARY_REWORK), "scorer_mode": "permissive",
                 "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES}},
        "convention": ("Delta = EL(a) - EL(b), BRL per world, a the floor and b the agent: "
                       "positive means the agent is cheaper. Exposure of a defect = the loss of "
                       "missing it alone under the primary profile"),
        "registered_h5": {**base_stats["registered_margin"], "status": "registered (H5)"},
        "d150_terms_reproduced": sorted(base_stats),
        "d150_fields_read": {
            "parser_term_over_registered_margin": {
                k: cfa["normalisation_only"]["decomposition"]["shares"][
                    "parser_term_over_registered_margin"][k]
                for k in ("point", "ci95", "share_of_resamples_at_least_one")}},
        "factorial": factorial,
        "semantic_repair_sweep": sweep_out,
        "world_level_interaction": world_level,
        "wording_by_kind": wording,
        "limits": [
            ("post hoc: every view was chosen after the registered result and "
             "D058/D065/D086/D126/D150/D159"),
            f"one cell, {noise} scans, one agent arm, one episode per world, {n_w} worlds",
            ("the semantic level of the factorial and the whole sweep are arithmetic on the "
             "ledger: a floor credited with exposure it did not recover, with no false "
             "positive added. No rule repaired for the reworded semantics exists in the "
             "tree; a real one would find some defects and not others and would raise false "
             "positives, and neither is modelled"),
            ("the credit is the frozen floor's recall under the original wording, measured on "
             "other worlds; it says what the floor did before the rewording, not what a "
             "repaired floor would do after it"),
            ("the interaction is zero because the loss is a sum over defects and the two "
             "repairs touch different defects; that is a property of the scoring in this "
             "cell, checked world by world, and not a finding about agents"),
            ("the world-level split is not randomised and each half is small; an interval "
             "that includes zero there is an absence of evidence at this size"),
            ("the wording comparison is across different worlds; the classes that were not "
             "reworded control for the pool only as far as their defects resemble the "
             "reworded ones, and their number is a field"),
            "false positives were not audited by hand (D064, D116)"],
    }


# ---------------------------------------------------------------------------
# 5a. framing: what a reader may write, computed from the fields
# ---------------------------------------------------------------------------
STATUSES = {
    "licensed": "the fields say so, with the interval or the count the sentence needs",
    "point_only": "the point says so; the interval or the resamples do not all say so",
    "depends_on_weighting": "one weighting of the defects says so and the other does not",
    "not_shown": "the fields do not resolve it either way at this size",
    "not_licensed": "the fields say otherwise",
    "contradicted_under_reference_level": (
        "under the assumed semantic reference level the fields say the opposite; the level "
        "is an assumption, so this is a bound and not a measurement"),
    "not_measured": "no committed row measures it; the nearest bound is named",
}


def _framing_table() -> list[dict]:
    F = lambda h: h["factorial"]
    cells = lambda h: F(h)["cells"]
    wl = lambda h: h["world_level_interaction"]
    did = lambda h: h["wording_by_kind"]["agent"][
        "change_less_the_change_of_the_classes_not_reworded"]["semantic"]

    def whole_margin(h):
        sh = h["d150_fields_read"]["parser_term_over_registered_margin"]
        if sh["point"] >= 1 and sh["share_of_resamples_at_least_one"] >= LEVEL:
            return "licensed"
        return "point_only" if sh["point"] >= 1 else "not_licensed"

    def parser_alone(h):
        if cells(h)["tolerant|as_run"]["decision"] == "supported_direction":
            return "not_licensed"
        return ("licensed" if cells(h)["frozen|credited"]["decision"] == "supported_direction"
                else "contradicted_under_reference_level")

    def agent_recovers(h):
        ok = (F(h)["controls"]["semantic_credit"]["found_by_the_frozen_floor"] == 0
              and h["semantic_repair_sweep"]["series"]["semantic_slice"]["grid"][0]["decision"]
              == "supported_direction")
        return "licensed" if ok else "not_shown"

    def both_repairs(h):
        d = cells(h)["tolerant|credited"]["decision"]
        return {"supported_direction": "licensed",
                "opposite_direction": "contradicted_under_reference_level"}.get(d, "not_shown")

    def additive(h):
        iw = F(h)["components"]["interaction_by_world"]
        return ("licensed" if iw["n_worlds"] > 0 and iw["n_worlds_zero"] == iw["n_worlds"]
                else "not_licensed")

    def date_changes_semantic(h):
        rd = [wl(h)["terms"][k]["difference"]["reading"]
              for k in ("semantic_slice", "residual_recall_semantic")]
        rd += [wl(h)["agent_recall"][f"semantic|{by}"]["difference"]["reading"]
               for by in ("count", "exposure")]
        return "not_shown" if all(r == "not_resolved" for r in rd) else "licensed"

    def beyond_pools(h):
        r = [did(h)[by]["reading"] == "below_zero" for by in ("count", "exposure")]
        return "licensed" if all(r) else "depends_on_weighting" if any(r) else "not_shown"

    def date_larger(h):
        sh = F(h)["floor_loss_to_the_rewording"]["date_share"]
        if sh["ci95"][0] > 0.5:
            return "licensed"
        return "point_only" if sh["point"] > 0.5 else "not_licensed"

    f = lambda i, sentence, reads, status: {"id": i, "sentence": sentence, "reads": reads,
                                            "status": status}
    return [
        f("parser_term_is_the_whole_margin",
          "The parser term is at least as large as the registered margin.",
          ["d150_fields_read.parser_term_over_registered_margin"], whole_margin),
        f("margin_rests_on_the_parser_alone",
          "The registered margin rests on the date parser alone: repair anything else of "
          "the floor and the margin is still resolved.",
          ["factorial.cells.frozen|credited", "factorial.cells.tolerant|as_run"], parser_alone),
        f("agent_recovers_semantic_exposure_the_frozen_floor_does_not",
          "In this cell the agent recovers reworded semantic exposure that the frozen floor "
          "does not.",
          ["factorial.controls.semantic_credit",
           "semantic_repair_sweep.series.semantic_slice.grid[0]"], agent_recovers),
        f("agent_has_a_semantic_advantage_over_a_repaired_rule",
          "The agent has a semantic advantage over a keyword rule repaired for the rewording.",
          ["factorial.levels.semantic.status",
           "semantic_repair_sweep.series.semantic_slice.break_even_rho"],
          lambda h: "not_measured"),
        f("agent_beats_the_floor_with_both_repairs",
          "The agent is cheaper than a floor that parses the new stamp and keeps the "
          "semantic recall it had under the original wording.",
          ["factorial.cells.tolerant|credited"], both_repairs),
        f("components_add_up_without_interaction",
          "The date-format component and the semantic component add up; there is no "
          "interaction term in BRL, and the order of attribution does not matter.",
          ["factorial.components.interaction_by_world",
           "factorial.components.order_of_attribution"], additive),
        f("date_defect_changes_what_the_agent_recovers_on_semantics",
          "A date defect in the world changes what the agent recovers on the semantic classes.",
          ["world_level_interaction.terms.semantic_slice",
           "world_level_interaction.terms.residual_recall_semantic",
           "world_level_interaction.agent_recall"], date_changes_semantic),
        f("semantic_recall_drop_exceeds_the_pool_difference",
          "The agent's semantic recall is lower under the rewording by more than its recall "
          "on the classes that were not reworded differs between the two pools.",
          ["wording_by_kind.agent.change_less_the_change_of_the_classes_not_reworded.semantic"],
          beyond_pools),
        f("rewording_cost_the_floor_more_through_the_date_stamp",
          "The rewording cost the frozen floor more through the date stamp than through the "
          "wording of the semantic classes.",
          ["factorial.floor_loss_to_the_rewording.date_share"], date_larger),
    ]


FRAMING = _framing_table()
# The statuses the decision entry states in words. Typed after the first build was seen:
# they hold the entry to the build (guard `framing_statuses_as_declared`), they predict
# nothing. A status that moves is a new dated entry, not an edit of this table alone.
DECLARED = {
    "parser_term_is_the_whole_margin": "point_only",
    "margin_rests_on_the_parser_alone": "contradicted_under_reference_level",
    "agent_recovers_semantic_exposure_the_frozen_floor_does_not": "licensed",
    "agent_has_a_semantic_advantage_over_a_repaired_rule": "not_measured",
    "agent_beats_the_floor_with_both_repairs": "contradicted_under_reference_level",
    "components_add_up_without_interaction": "licensed",
    "date_defect_changes_what_the_agent_recovers_on_semantics": "not_shown",
    "semantic_recall_drop_exceeds_the_pool_difference": "depends_on_weighting",
    "rewording_cost_the_floor_more_through_the_date_stamp": "point_only",
}
_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError)


def framing(h: dict) -> list[dict]:
    """Every sentence with the status the fields give it. A field that is absent or
    malformed gives `unreadable`, which is no status a sentence may be written under."""
    out = []
    for f in FRAMING:
        try:
            st = f["status"](h)
            if st not in STATUSES:
                st = "unreadable"
        except _ERRORS:
            st = "unreadable"
        out.append({"id": f["id"], "sentence": f["sentence"], "reads": f["reads"],
                    "status": st, "declared": DECLARED[f["id"]]})
    return out


# ---------------------------------------------------------------------------
# 5b. guards: the directions the decision entry states in words
# ---------------------------------------------------------------------------
GUARD_KINDS = C.GUARD_KINDS
GUARD_ROUTE = (
    "A guard that does not hold means the decision entry of lane "
    f"`{LANE}` states something this build no longer gives. Nothing is written. The "
    "readings stay post hoc either way and the registered H5 is not touched. The route is "
    "a new dated entry that states the new reading and changes the guard with it; "
    "`--no-guards` prints the summary and the guards that fail and writes nothing.")


def _guard_table() -> list[dict]:
    F = lambda h: h["factorial"]
    CL = lambda h: F(h)["cells"]
    CO = lambda h: F(h)["components"]
    CT = lambda h: F(h)["controls"]
    SW = lambda h: h["semantic_repair_sweep"]["series"]
    WL = lambda h: h["world_level_interaction"]
    WK = lambda h: h["wording_by_kind"]["agent"]
    DID = lambda h: WK(h)["change_less_the_change_of_the_classes_not_reworded"]["semantic"]
    g = lambda i, kind, message, holds: {"id": i, "kind": kind, "message": message,
                                         "holds": holds}

    def no_interaction(h):
        iw, oa = CO(h)["interaction_by_world"], CO(h)["order_of_attribution"]
        n = iw["n_worlds"]
        return (n > 0 and iw["n_worlds_zero"] == n and oa["n_worlds"] == n
                and oa["n_worlds_date_component_same_in_both_orders"] == n
                and oa["n_worlds_semantic_component_same_in_both_orders"] == n)

    def no_spillover(h):
        c = CT(h)["tolerant_floor_differs_on_date_defects_only"]
        return (c["defects_not_of_the_date_class"] > 0 and c["worlds"] > 0
                and c["of_which_found_differently_by_the_two_floors"] == 0
                and c["worlds_with_the_same_false_positive_count"] == c["worlds"])

    def parser_zero(h):
        c = WL(h)["controls"]["parser_term_zero_without_date_defect"]
        return (c["worlds_without_date_defect"] > 0
                and c["of_which_parser_term_zero"] == c["worlds_without_date_defect"])

    def credit_is_whole(h):
        rc = F(h)["levels"]["semantic"]["frozen_floor_recall_original_wording_by_class"]
        c = CT(h)["semantic_credit"]
        return (len(rc) > 0 and all(Decimal(v) == 1 for v in rc.values())
                and c["reworded_semantic_defects"] > 0 and c["found_by_the_frozen_floor"] == 0)

    def world_level_unresolved(h):
        rd = [WL(h)["terms"][k]["difference"]["reading"]
              for k in ("semantic_slice", "residual_recall_semantic", "residual")]
        rd += [WL(h)["agent_recall"][f"semantic|{by}"]["difference"]["reading"]
               for by in ("count", "exposure")]
        return all(r == "not_resolved" for r in rd)

    def framing_as_declared(h):
        return all(f["status"] == f["declared"] for f in framing(h))

    return [
        g("no_interaction_in_any_world", "cell_fact",
          "the interaction is no longer zero in every world, or an order of attribution "
          "now matters", no_interaction),
        g("tolerant_floor_differs_on_date_defects_only", "cell_fact",
          "the tolerant floor differs from the frozen floor outside the date class",
          no_spillover),
        g("parser_term_zero_without_date_defect", "cell_fact",
          "the parser term is not zero in a world without a date defect", parser_zero),
        g("semantic_credit_is_the_whole_missed_exposure", "cell_fact",
          "the frozen floor no longer finds every semantic defect under the original "
          "wording and none under the rewording", credit_is_whole),
        g("either_repair_alone_leaves_the_margin_unresolved", "interval_reading",
          "the margin is no longer unresolved after either repair taken alone",
          lambda h: CL(h)["frozen|credited"]["decision"] == "not_resolved"
          and CL(h)["tolerant|as_run"]["decision"] == "not_resolved"),
        g("both_repairs_read_against_the_agent", "interval_reading",
          "the remainder after both repairs no longer reads against the agent",
          lambda h: CL(h)["tolerant|credited"]["decision"] == "opposite_direction"),
        g("semantic_lexicon_component_positive", "interval_reading",
          "the semantic-lexicon component no longer excludes zero",
          lambda h: CO(h)["terms"]["semantic_lexicon"]["decision"] == "supported_direction"),
        g("date_share_interval_includes_one_half", "point_or_bound",
          "the date component's share of the floor's loss no longer has one half inside "
          "its interval",
          lambda h: F(h)["floor_loss_to_the_rewording"]["date_share"]["ci95"][0] < 0.5
          < F(h)["floor_loss_to_the_rewording"]["date_share"]["ci95"][1]),
        g("margin_break_even_interval_includes_one", "point_or_bound",
          "the credited share at which the registered margin is zero no longer has one "
          "inside its interval",
          lambda h: SW(h)["registered_margin"]["break_even_rho"]["ci95"][0] < 1
          < SW(h)["registered_margin"]["break_even_rho"]["ci95"][1]),
        g("slice_break_even_upper_end_below_one_half", "point_or_bound",
          "the credited share at which the semantic slice is zero no longer has its upper "
          "end below one half",
          lambda h: SW(h)["semantic_slice"]["break_even_rho"]["ci95"][1] < 0.5),
        g("world_level_semantic_differences_unresolved", "interval_reading",
          "a world-level difference on the semantic terms or on the residual is now resolved",
          world_level_unresolved),
        g("control_classes_recall_unchanged", "interval_reading",
          "the agent's recall on the classes not reworded now differs between the pools",
          lambda h: all(WK(h)["recall"]["other"][by]["change_reworded_minus_original"]["reading"]
                        == "not_resolved" for by in ("count", "exposure"))),
        g("semantic_drop_less_control_by_count_below_zero", "interval_reading",
          "the semantic recall change by count, less the control's, no longer excludes zero",
          lambda h: DID(h)["count"]["reading"] == "below_zero"),
        g("semantic_drop_less_control_by_exposure_unresolved", "interval_reading",
          "the semantic recall change by exposure, less the control's, is no longer "
          "unresolved with a negative point",
          lambda h: DID(h)["exposure"]["reading"] == "not_resolved"
          and DID(h)["exposure"]["point"] < 0),
        g("framing_statuses_as_declared", "cell_fact",
          "a framing sentence no longer has the status the entry states",
          framing_as_declared),
    ]


GUARDS = _guard_table()


def guard_report(h: dict) -> list[dict]:
    """Every guard on one artifact; an absent or malformed field is that guard not holding."""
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
    lines.append(GUARD_ROUTE)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 5c. the guards and the framing under mutation (in memory, one field at a time)
# ---------------------------------------------------------------------------
FD = "framing_statuses_as_declared"


def _set(h: dict, path: str, value) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        h = h[int(k)] if isinstance(h, list) else h[k]
    if isinstance(h, list):
        h[int(keys[-1])] = value
    else:
        h[keys[-1]] = value


def _get(h, path: str):
    for k in path.split("."):
        h = h[int(k)] if isinstance(h, list) else h[k]
    return h


def _drop(h: dict, path: str) -> None:
    keys = path.split(".")
    del _get(h, ".".join(keys[:-1]))[keys[-1]]


def _mutations() -> list[dict]:
    """id, group, what, edit, the guards expected to stop, the sentences expected to change
    status. A mutation moves a field to a threshold a guard or a status names, by one
    unit, or to another member of its vocabulary; none carries a result figure."""
    FC = "factorial.cells."
    CO = "factorial.components."
    WLT = "world_level_interaction.terms."
    WLR = "world_level_interaction.agent_recall."
    DID = "wording_by_kind.agent.change_less_the_change_of_the_classes_not_reworded.semantic."
    OTH = "wording_by_kind.agent.recall.other."
    SH = "factorial.floor_loss_to_the_rewording.date_share."
    SW = "semantic_repair_sweep.series."
    D150 = "d150_fields_read.parser_term_over_registered_margin."
    m = lambda i, group, what, edit, guards, sentences: {
        "id": i, "group": group, "what": what, "edit": edit,
        "expected_guards": sorted(guards), "expected_sentences": sorted(sentences)}
    bump = lambda path, by=1: (lambda h: _set(h, path, _get(h, path) + by))
    put = lambda path, v: (lambda h: _set(h, path, v))

    def many(*edits):
        def run(h):
            for e in edits:
                e(h)
        return run

    return [
        # --- a reading flips: one clause of one guard
        m("interaction_not_zero_in_one_world", "reading flips",
          "the interaction is not zero in one world",
          bump(CO + "interaction_by_world.n_worlds_zero", -1),
          {"no_interaction_in_any_world", FD}, {"components_add_up_without_interaction"}),
        m("date_component_depends_on_order_in_one_world", "reading flips",
          "the date component differs between the two orders of attribution in one world",
          bump(CO + "order_of_attribution.n_worlds_date_component_same_in_both_orders", -1),
          {"no_interaction_in_any_world"}, set()),
        m("tolerant_floor_finds_one_other_defect_differently", "reading flips",
          "the two floors differ on one defect outside the date class",
          bump("factorial.controls.tolerant_floor_differs_on_date_defects_only."
               "of_which_found_differently_by_the_two_floors"),
          {"tolerant_floor_differs_on_date_defects_only"}, set()),
        m("tolerant_floor_adds_a_false_positive_in_one_world", "reading flips",
          "the two floors have different false-positive counts in one world",
          bump("factorial.controls.tolerant_floor_differs_on_date_defects_only."
               "worlds_with_the_same_false_positive_count", -1),
          {"tolerant_floor_differs_on_date_defects_only"}, set()),
        m("parser_term_not_zero_in_a_world_without_date_defect", "reading flips",
          "the parser term is not zero in one world without a date defect",
          bump("world_level_interaction.controls.parser_term_zero_without_date_defect."
               "of_which_parser_term_zero", -1),
          {"parser_term_zero_without_date_defect"}, set()),
        m("frozen_floor_finds_one_reworded_semantic_defect", "reading flips",
          "the frozen floor finds one reworded semantic defect",
          bump("factorial.controls.semantic_credit.found_by_the_frozen_floor"),
          {"semantic_credit_is_the_whole_missed_exposure", FD},
          {"agent_recovers_semantic_exposure_the_frozen_floor_does_not"}),
        m("margin_survives_the_semantic_credit", "reading flips",
          "the margin with the semantic credit alone still reads for the agent",
          put(FC + "frozen|credited.decision", "supported_direction"),
          {"either_repair_alone_leaves_the_margin_unresolved", FD},
          {"margin_rests_on_the_parser_alone"}),
        m("residual_reads_for_the_agent", "reading flips",
          "the margin with the date repair alone still reads for the agent",
          put(FC + "tolerant|as_run.decision", "supported_direction"),
          {"either_repair_alone_leaves_the_margin_unresolved", FD},
          {"margin_rests_on_the_parser_alone"}),
        m("both_repairs_unresolved", "reading flips",
          "the remainder after both repairs is not resolved",
          put(FC + "tolerant|credited.decision", "not_resolved"),
          {"both_repairs_read_against_the_agent", FD},
          {"agent_beats_the_floor_with_both_repairs"}),
        m("both_repairs_for_the_agent", "reading flips",
          "the remainder after both repairs reads for the agent",
          put(FC + "tolerant|credited.decision", "supported_direction"),
          {"both_repairs_read_against_the_agent", FD},
          {"agent_beats_the_floor_with_both_repairs"}),
        m("semantic_lexicon_component_unresolved", "reading flips",
          "the semantic-lexicon component's interval includes zero",
          put(CO + "terms.semantic_lexicon.decision", "not_resolved"),
          {"semantic_lexicon_component_positive"}, set()),
        m("date_share_lower_end_at_one_half", "reading flips",
          "the lower end of the date component's share is one half",
          put(SH + "ci95.0", 0.5), {"date_share_interval_includes_one_half"}, set()),
        m("date_share_resolved_above_one_half", "reading flips",
          "the whole interval of the date component's share is above one half",
          lambda h: _set(h, SH + "ci95.0", (0.5 + _get(h, SH + "point")) / 2),
          {"date_share_interval_includes_one_half", FD},
          {"rewording_cost_the_floor_more_through_the_date_stamp"}),
        m("date_share_point_at_one_half", "reading flips",
          "the date component is exactly half of the floor's loss",
          put(SH + "point", 0.5), {FD},
          {"rewording_cost_the_floor_more_through_the_date_stamp"}),
        m("margin_break_even_upper_end_at_one", "reading flips",
          "the upper end of the margin's break-even share is one",
          put(SW + "registered_margin.break_even_rho.ci95.1", 1.0),
          {"margin_break_even_interval_includes_one"}, set()),
        m("slice_break_even_upper_end_at_one_half", "reading flips",
          "the upper end of the semantic slice's break-even share is one half",
          put(SW + "semantic_slice.break_even_rho.ci95.1", 0.5),
          {"slice_break_even_upper_end_below_one_half"}, set()),
        m("semantic_slice_not_resolved_as_run", "reading flips",
          "the semantic slice at no credit is not resolved",
          put(SW + "semantic_slice.grid.0.decision", "not_resolved"),
          {FD}, {"agent_recovers_semantic_exposure_the_frozen_floor_does_not"}),
        m("world_level_semantic_slice_resolved", "reading flips",
          "the semantic slice differs between worlds with and without a date defect",
          put(WLT + "semantic_slice.difference.reading", "above_zero"),
          {"world_level_semantic_differences_unresolved", FD},
          {"date_defect_changes_what_the_agent_recovers_on_semantics"}),
        m("world_level_semantic_recall_by_count_resolved", "reading flips",
          "the agent's semantic recall by count differs between the halves",
          put(WLR + "semantic|count.difference.reading", "below_zero"),
          {"world_level_semantic_differences_unresolved", FD},
          {"date_defect_changes_what_the_agent_recovers_on_semantics"}),
        m("world_level_residual_resolved", "reading flips",
          "the residual differs between the halves",
          put(WLT + "residual.difference.reading", "below_zero"),
          {"world_level_semantic_differences_unresolved"}, set()),
        m("control_classes_recall_differs_by_count", "reading flips",
          "the agent's recall on the classes not reworded differs between the pools, by count",
          put(OTH + "count.change_reworded_minus_original.reading", "below_zero"),
          {"control_classes_recall_unchanged"}, set()),
        m("semantic_drop_less_control_by_count_unresolved", "reading flips",
          "the semantic recall change less the control's, by count, is not resolved",
          put(DID + "count.reading", "not_resolved"),
          {"semantic_drop_less_control_by_count_below_zero", FD},
          {"semantic_recall_drop_exceeds_the_pool_difference"}),
        m("semantic_drop_less_control_by_exposure_resolved", "reading flips",
          "the semantic recall change less the control's, by exposure, excludes zero",
          put(DID + "exposure.reading", "below_zero"),
          {"semantic_drop_less_control_by_exposure_unresolved", FD},
          {"semantic_recall_drop_exceeds_the_pool_difference"}),
        m("semantic_drop_less_control_by_exposure_point_at_zero", "reading flips",
          "the semantic recall change less the control's, by exposure, has a zero point",
          put(DID + "exposure.point", 0.0),
          {"semantic_drop_less_control_by_exposure_unresolved"}, set()),
        m("parser_share_reaches_one_in_every_resample", "reading flips",
          "D150's parser share is at least one in every resample",
          put(D150 + "share_of_resamples_at_least_one", 1.0),
          {FD}, {"parser_term_is_the_whole_margin"}),
        m("parser_share_point_below_one", "reading flips",
          "D150's parser share has a point half way from one half to one",
          put(D150 + "point", 0.75), {FD}, {"parser_term_is_the_whole_margin"}),
        # --- tolerated: sizes, counts and texts the entry does not state
        m("every_cell_point_halved", "tolerated",
          "the point of every cell of the factorial at half its size; readings unchanged",
          lambda h: [_set(h, FC + k + ".point", _get(h, FC + k + ".point") / 2)
                     for k in list(h["factorial"]["cells"])], set(), set()),
        m("one_more_world_read_like_the_others", "tolerated",
          "one more world, with a zero interaction and the same order of attribution",
          many(bump(CO + "interaction_by_world.n_worlds"),
               bump(CO + "interaction_by_world.n_worlds_zero"),
               bump(CO + "order_of_attribution.n_worlds"),
               bump(CO + "order_of_attribution.n_worlds_date_component_same_in_both_orders"),
               bump(CO + "order_of_attribution."
                    "n_worlds_semantic_component_same_in_both_orders")), set(), set()),
        m("date_share_point_half_way_to_one_half", "tolerated",
          "the date share's point half as far above one half",
          lambda h: _set(h, SH + "point", (0.5 + _get(h, SH + "point")) / 2), set(), set()),
        m("world_level_false_positive_difference_unresolved", "tolerated",
          "the false-positive difference between the halves is not resolved (a field with "
          "no guard)",
          put("world_level_interaction.balance_of_the_halves.agent_false_positive_count."
              "difference.reading", "not_resolved"), set(), set()),
        m("world_level_other_recall_resolved", "tolerated",
          "the agent's recall on the classes not reworded differs between the halves (a "
          "field with no guard)",
          put(WLR + "other|count.difference.reading", "below_zero"), set(), set()),
        m("date_class_recall_change_resolved", "tolerated",
          "the agent's recall on the date class is resolved higher under the rewording (a "
          "field with no guard)",
          put("wording_by_kind.agent.recall.surface_form.count."
              "change_reworded_minus_original.reading", "above_zero"), set(), set()),
        m("sweep_thresholds_moved_one_step", "tolerated",
          "the grid values at which the margin and the residual change reading moved (fields "
          "with no guard)",
          many(put(SW + "registered_margin.largest_rho_still_supported_direction", None),
               put(SW + "residual.smallest_rho_opposite_direction", None)), set(), set()),
        m("limits_edited", "tolerated", "a limit appended",
          lambda h: h["limits"].append("another limit"), set(), set()),
        # --- absent or malformed
        m("empty_artifact", "absent or malformed", "an artifact with no field at all",
          lambda h: h.clear(), {g["id"] for g in GUARDS},
          {f["id"] for f in FRAMING} - {"agent_has_a_semantic_advantage_over_a_repaired_rule"}),
        m("no_world", "absent or malformed",
          "the interaction counts no world: 'zero in every world' would hold over nothing",
          many(put(CO + "interaction_by_world.n_worlds", 0),
               put(CO + "interaction_by_world.n_worlds_zero", 0)),
          {"no_interaction_in_any_world", FD}, {"components_add_up_without_interaction"}),
        m("no_world_without_date_defect", "absent or malformed",
          "the control counts no world without a date defect",
          many(put("world_level_interaction.controls.parser_term_zero_without_date_defect."
                   "worlds_without_date_defect", 0),
               put("world_level_interaction.controls.parser_term_zero_without_date_defect."
                   "of_which_parser_term_zero", 0)),
          {"parser_term_zero_without_date_defect"}, set()),
        m("no_original_recall", "absent or malformed",
          "the frozen floor's recall under the original wording has no class",
          put("factorial.levels.semantic.frozen_floor_recall_original_wording_by_class", {}),
          {"semantic_credit_is_the_whole_missed_exposure"}, set()),
        m("date_share_interval_undefined", "absent or malformed",
          "the date share has no interval",
          put(SH + "ci95", None),
          {"date_share_interval_includes_one_half", FD},
          {"rewording_cost_the_floor_more_through_the_date_stamp"}),
        m("a_decision_in_another_case", "absent or malformed",
          "the reading after both repairs is spelt with a capital",
          put(FC + "tolerant|credited.decision", "Opposite_direction"),
          {"both_repairs_read_against_the_agent", FD},
          {"agent_beats_the_floor_with_both_repairs"}),
        m("wording_section_absent", "absent or malformed",
          "the `wording_by_kind` section is absent",
          lambda h: h.pop("wording_by_kind"),
          {"control_classes_recall_unchanged", "semantic_drop_less_control_by_count_below_zero",
           "semantic_drop_less_control_by_exposure_unresolved", FD},
          {"semantic_recall_drop_exceeds_the_pool_difference"}),
        m("a_count_written_as_text", "absent or malformed",
          "the number of worlds with a zero interaction is a string of the same digits",
          lambda h: _set(h, CO + "interaction_by_world.n_worlds_zero",
                         str(_get(h, CO + "interaction_by_world.n_worlds_zero"))),
          {"no_interaction_in_any_world", FD}, {"components_add_up_without_interaction"}),
    ]


MUTATIONS = _mutations()


def sensitivity(h: dict) -> dict:
    """Every mutation on a copy of the artifact: which guards stop, which sentences change
    status, against what the mutation declares."""
    base = {f["id"]: f["status"] for f in framing(h)}
    rows = []
    for mu in MUTATIONS:
        x = copy.deepcopy(h)
        mu["edit"](x)
        stopped = sorted(r["id"] for r in guard_report(x) if not r["holds"])
        moved = {f["id"]: f["status"] for f in framing(x) if f["status"] != base[f["id"]]}
        rows.append({"id": mu["id"], "group": mu["group"], "what": mu["what"],
                     "guards_that_do_not_hold": stopped,
                     "sentences_whose_status_changes": moved,
                     "outcome": "requires_rewording" if stopped else "accepted",
                     "as_declared": stopped == mu["expected_guards"]
                     and sorted(moved) == mu["expected_sentences"]})
    hit = {g for r in rows for g in r["guards_that_do_not_hold"]
           if r["group"] == "reading flips"}
    moved_once = {s for r in rows for s in r["sentences_whose_status_changes"]
                  if r["group"] == "reading flips"}
    return {
        "what": ("the artifact edited in one place, in memory; the guards and the framing "
                 "read on the result. A mutation that stops a guard is a build that writes "
                 "nothing until a new dated entry states the new reading; one that stops "
                 "none is accepted and promotes nothing"),
        "expectations_declared_after_the_first_build": True,
        "mutations": rows,
        "by_group": {grp: {"mutations": sum(r["group"] == grp for r in rows),
                           "accepted": sum(r["group"] == grp and r["outcome"] == "accepted"
                                           for r in rows),
                           "requires_rewording": sum(r["group"] == grp
                                                     and r["outcome"] == "requires_rewording"
                                                     for r in rows)}
                     for grp in ("reading flips", "tolerated", "absent or malformed")},
        "guards_without_a_single_field_mutation_that_stops_them":
            sorted({g["id"] for g in GUARDS} - hit),
        "sentences_without_a_mutation_that_moves_their_status":
            sorted({f["id"] for f in FRAMING} - moved_once),
        "sentences_whose_status_no_field_can_move": sorted(
            f["id"] for f in FRAMING if DECLARED[f["id"]] == "not_measured"),
        "every_mutation_as_declared": all(r["as_declared"] for r in rows),
    }


def build() -> dict:
    """The analysis with the framing, the guard report and the mutation record."""
    h = json.loads(P._json(analyse()))
    h["framing"] = {"statuses": STATUSES, "level_for_licensed_share_of_resamples": LEVEL,
                    "declared_after_the_first_build": True, "sentences": framing(h)}
    h["guards"] = {"kinds": GUARD_KINDS, "route": GUARD_ROUTE,
                   "report": [{k: r[k] for k in ("id", "kind", "message", "holds")}
                              for r in guard_report(h)]}
    h["guard_sensitivity"] = sensitivity(h)
    return h


# ---------------------------------------------------------------------------
# rendering (reads the artifact as written)
# ---------------------------------------------------------------------------
_f, _pct = P._f, P._pct
_r = lambda x: f"{float(x):.2f}"


def _c(c: dict) -> str:
    return f"{_f(c['point'])} [{_f(c['ci95'][0])}, {_f(c['ci95'][1])}]"


def _rc(s: dict) -> str:
    return f"{_r(s['point'])} [{_r(s['ci95'][0])}, {_r(s['ci95'][1])}]"


def _pp(d: dict) -> str:
    return (f"{100 * d['point']:+.0f} [{100 * d['ci95'][0]:+.0f}, {100 * d['ci95'][1]:+.0f}] "
            f"points")


CELL_LABEL = {"frozen|as_run": "frozen floor, semantics as run (registered H5)",
              "tolerant|as_run": "date repaired, semantics as run (D065 residual)",
              "frozen|credited": "date as run, semantics credited (assumed level)",
              "tolerant|credited": "date repaired, semantics credited (assumed level)"}
COMP_LABEL = {"date_format": "date-format component (D150 parser term)",
              "semantic_lexicon": "semantic-lexicon component (assumed level)",
              "interaction": "interaction",
              "remainder": "remainder: agent against the floor with both repairs"}
PART_LABEL = {"recall_date_class": "recall, date class",
              "recall_semantic_classes_less_credit": "recall, semantic classes, less the credit",
              "recall_classes_not_reworded": "recall, classes not reworded",
              "false_positives": "false positives"}
KIND_LABEL = {"surface_form": "date class", "semantic": "semantic classes",
              "other": "classes not reworded (control)"}


def summary_md(h: dict) -> str:
    c, f, sw = h["cell"], h["factorial"], h["semantic_repair_sweep"]
    wl, wk = h["world_level_interaction"], h["wording_by_kind"]
    co, ctl = f["components"], f["controls"]
    sp, sc = ctl["tolerant_floor_differs_on_date_defects_only"], ctl["semantic_credit"]
    iw, oa = co["interaction_by_world"], co["order_of_attribution"]
    ds = f["floor_loss_to_the_rewording"]["date_share"]
    L = [
        ("# POST HOC — the H5 margin as a date-format component, a semantic component and "
         f"an interaction (lane `{h['lane']}`)"),
        "",
        (f"Generated by `{SCRIPT}` from the committed rows and the committed artifacts of "
         f"D058, D065, D126 and D150. Not a registered reading: {h['not_a_registered_reading']}"),
        "",
        (f"Cell: `{c['pool']}`, {c['noise']} scans, {c['n_worlds']} worlds, floor "
         f"`{c['floor']}`, agent `{c['agent']}`. Registered H5: {_c(h['registered_h5'])}, "
         f"{h['registered_h5']['decision']}. {h['convention']}."),
        "",
        "## 1. Two repairs of the floor, crossed",
        "",
        f"{f['what']}.",
        "",
        "| floor | margin over the agent, BRL per world [95%] | reading |",
        "|---|---|---|",
        *[f"| {lab} | {_c(f['cells'][k])} | {f['cells'][k]['decision']} |"
          for k, lab in CELL_LABEL.items()],
        "",
        "The registered margin as a sum, exact in every world:",
        "",
        "| component | BRL per world [95%] | reading against zero |",
        "|---|---|---|",
        *[f"| {lab} | {_c(co['terms'][k])} | {co['terms'][k]['decision']} |"
          for k, lab in COMP_LABEL.items()],
        "",
        (f"- Interaction: zero in {iw['n_worlds_zero']} of {iw['n_worlds']} worlds (largest "
         f"absolute value {_f(iw['largest_absolute'], False)} BRL). The date component is the "
         f"same taken first or second in "
         f"{oa['n_worlds_date_component_same_in_both_orders']} of {oa['n_worlds']} worlds, "
         f"the semantic component in "
         f"{oa['n_worlds_semantic_component_same_in_both_orders']}."),
        (f"- Control, the date repair touches date defects only: of "
         f"{sp['defects_not_of_the_date_class']} defects outside the date class the two "
         f"floors find {sp['of_which_found_differently_by_the_two_floors']} differently; "
         f"their false-positive counts are equal in "
         f"{sp['worlds_with_the_same_false_positive_count']} of {sp['worlds']} worlds."),
        ("- The semantic level: the frozen floor's recall under the original wording, by "
         "class, is "
         + ", ".join(f"`{k}` {_pct(v)}" for k, v in f["levels"]["semantic"][
             "frozen_floor_recall_original_wording_by_class"].items())
         + f"; it finds {sc['found_by_the_frozen_floor']} of {sc['reworded_semantic_defects']} "
         f"reworded semantic defects. Credited per world: {_f(sc['credited_per_world'], False)} "
         f"of {_f(sc['missed_exposure_per_world'], False)} BRL missed."),
        (f"- What the two repairs give back to the floor: "
         f"{_c(f['floor_loss_to_the_rewording']['total'])} BRL per world; the date component's "
         f"share of it: {_rc(ds)}, above one half in "
         f"{_pct(ds['share_of_resamples_above_one_half'])} of the resamples."),
        "",
        "The remainder, split exactly in every world:",
        "",
        "| part | BRL per world [95%] | reading against zero |",
        "|---|---|---|",
        *[f"| {lab} | {_c(co['remainder_parts'][k])} | {co['remainder_parts'][k]['decision']} |"
          for k, lab in PART_LABEL.items()],
        "",
        "## 2. Semantic repair sweep",
        "",
        f"{sw['what']}.",
        "",
        ("| series | largest rho still read for the agent | smallest rho read against the "
         "agent | rho at which the mean is zero [95%] |"),
        "|---|---|---|---|",
    ]
    for k, lab in (("registered_margin", "registered margin (frozen floor)"),
                   ("residual", "residual (date repaired)"),
                   ("semantic_slice", "semantic slice")):
        v = sw["series"][k]
        L.append(f"| {lab} | {v['largest_rho_still_supported_direction'] or 'none'} | "
                 f"{v['smallest_rho_opposite_direction'] or 'none on the grid'} | "
                 f"{_rc(v['break_even_rho'])} |")
    rl = sw["reference_levels"]
    L += [
        "",
        (f"- Reference levels on the same axis: the frozen floor's recall by exposure under "
         f"the original wording, "
         f"{_pct(rl['frozen_floor_recall_original_wording_by_exposure'])}; the agent's under "
         f"the rewording, {_pct(rl['agent_recall_reworded_by_exposure'])}."),
        "",
        ("| rho | registered margin [95%] | reading | residual [95%] | reading | "
        "semantic slice [95%] | reading |"),
        "|---|---|---|---|---|---|---|",
    ]
    ser = sw["series"]
    for i, q in enumerate(ser["registered_margin"]["grid"]):
        a, b = ser["residual"]["grid"][i], ser["semantic_slice"]["grid"][i]
        L.append(f"| {q['rho']} | {_c(q)} | {q['decision']} | {_c(a)} | {a['decision']} | "
                 f"{_c(b)} | {b['decision']} |")
    pz = wl["controls"]["parser_term_zero_without_date_defect"]
    fam = wl["family"]
    L += [
        "",
        "## 3. Worlds with a date defect against worlds without",
        "",
        (f"{wl['what']}. {wl['n_worlds_with_date_defect']} worlds with, "
         f"{wl['n_worlds_without_date_defect']} without."),
        "",
        "| quantity | with | without | difference [95%] | reading | permutation p | Holm |",
        "|---|---|---|---|---|---|---|",
    ]
    for sec, unit in (("terms", "brl"), ("agent_recall", "rate"),
                      ("balance_of_the_halves", "brl")):
        for k, v in wl[sec].items():
            d = v["difference"]
            if unit == "rate":
                cells_ = (_pct(v["first"]["point"]), _pct(v["second"]["point"]), _pp(d))
                lab = f"agent recall, {KIND_LABEL[k.split('|')[0]]}, by {k.split('|')[1]}"
            elif k == "agent_false_positive_count":
                cells_ = (_r(v["first"]["point"]), _r(v["second"]["point"]),
                          f"{d['point']:+.2f} [{d['ci95'][0]:+.2f}, {d['ci95'][1]:+.2f}]")
                lab = "agent false positives per world (count)"
            else:
                cells_ = (_f(v["first"]["point"]), _f(v["second"]["point"]), _c(d))
                lab = k.replace("_", " ") + (" (balance)" if sec == "balance_of_the_halves"
                                             else "")
            key = f"{sec}|{k}"
            holm = f"{fam['p_holm'][key]:.3f}" if key in fam["p_holm"] else "by construction"
            L.append(f"| {lab} | {cells_[0]} | {cells_[1]} | {cells_[2]} | {d['reading']} | "
                     f"{v['label_permutation']['p']:.3f} | {holm} |")
    L += [
        "",
        (f"- Control: the parser term is zero in {pz['of_which_parser_term_zero']} of "
         f"{pz['worlds_without_date_defect']} worlds without a date defect."),
        (f"- Family of {fam['n_comparisons']} comparisons (the two fixed by construction "
         f"left out): intervals excluding zero: "
         f"{fam['comparisons_with_interval_excluding_zero'] or 'none'}; smallest "
         f"Holm-adjusted p {fam['smallest_p_holm']:.3f} "
         f"(`{fam['comparison_with_smallest_p']}`)."),
        "",
        "## 4. Wording by kind, with the classes not reworded as the control",
        "",
        f"{wk['what']}.",
        "",
        (f"Defects by kind: original `{wk['pools']['original']['pool']}` "
         f"({wk['pools']['original']['n_worlds']} worlds) "
         f"{wk['pools']['original']['defects_by_kind']}; reworded "
         f"`{wk['pools']['reworded']['pool']}` ({wk['pools']['reworded']['n_worlds']} worlds) "
         f"{wk['pools']['reworded']['defects_by_kind']}."),
        "",
        ("| agent recall | original [95%] | reworded [95%] | change [95%] | reading | "
        "frozen floor, original to reworded |"),
        "|---|---|---|---|---|---|",
    ]
    for k in KINDS:
        for by in ("count", "exposure"):
            v = wk["agent"]["recall"][k][by]
            fp = wk["frozen_floor_points"][k][by]
            pc = lambda s: f"{_pct(s['point'])} [{_pct(s['ci95'][0])}, {_pct(s['ci95'][1])}]"
            ch = v["change_reworded_minus_original"]
            L.append(f"| {KIND_LABEL[k]}, by {by} | {pc(v['original'])} | {pc(v['reworded'])} | "
                     f"{_pp(ch)} | {ch['reading']} | {_pct(fp['original'])} to "
                     f"{_pct(fp['reworded'])} |")
    L += ["", ("| change less the control's change | by count [95%] | reading | "
               "by exposure [95%] | reading |"), "|---|---|---|---|---|"]
    dd = wk["agent"]["change_less_the_change_of_the_classes_not_reworded"]
    for k in ("surface_form", "semantic"):
        L.append(f"| {KIND_LABEL[k]} | {_pp(dd[k]['count'])} | {dd[k]['count']['reading']} | "
                 f"{_pp(dd[k]['exposure'])} | {dd[k]['exposure']['reading']} |")
    fr, gs = h["framing"], h["guard_sensitivity"]
    L += [
        "",
        "## 5. What a reader may write",
        "",
        ("Each status is computed from the fields named; the list of sentences and the "
        "statuses the decision entry states were typed after the first build was seen."),
        "",
        "| sentence | status | reads |",
        "|---|---|---|",
        *[f"| {s['sentence']} | {s['status'].replace('_', ' ')} | "
          f"{', '.join('`' + r + '`' for r in s['reads'])} |" for s in fr["sentences"]],
        "",
        *[f"- *{k.replace('_', ' ')}*: {v}" for k, v in fr["statuses"].items()],
        "",
        "## Guards under mutation",
        "",
        f"{gs['what']}.",
        "",
        "| group | mutations | accepted | requires rewording |",
        "|---|---|---|---|",
        *[f"| {g} | {v['mutations']} | {v['accepted']} | {v['requires_rewording']} |"
          for g, v in gs["by_group"].items()],
        "",
        (f"Guards: {len(h['guards']['report'])}, all holding on the committed artifact: "
         f"{'yes' if all(r['holds'] for r in h['guards']['report']) else 'no'}. Guards "
         f"without a single-field mutation that stops them: "
         f"{gs['guards_without_a_single_field_mutation_that_stops_them']}. Sentences whose "
         f"status no mutation moves: "
         f"{gs['sentences_without_a_mutation_that_moves_their_status']} (no field can move: "
         f"{gs['sentences_whose_status_no_field_can_move']}). Every mutation as declared: "
         f"{'yes' if gs['every_mutation_as_declared'] else 'no'}."),
        "",
        ("| mutation | group | what | outcome | guards that do not hold | sentences that "
        "change status |"),
        "|---|---|---|---|---|---|",
    ]
    ng = len(h["guards"]["report"])
    for r in gs["mutations"]:
        gl = r["guards_that_do_not_hold"]
        gtxt = f"all {ng}" if len(gl) == ng else ", ".join(f"`{x}`" for x in gl) or "-"
        stx = ", ".join(f"`{k}` to {v.replace('_', ' ')}"
                        for k, v in r["sentences_whose_status_changes"].items()) or "-"
        L.append(f"| `{r['id']}` | {r['group']} | {r['what']} | "
                 f"{r['outcome'].replace('_', ' ')} | {gtxt} | {stx} |")
    L += ["", "Limits:", *[f"- {x}" for x in h["limits"]]]
    return "\n".join(L) + "\n"


def outputs(guarded: bool = True) -> dict[Path, str]:
    h = json.loads(P._json(build()))        # rendered from the artifact as written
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
        print("posthoc h5 interaction: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {H.rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
