"""POST HOC: the registered H5 margin split into a parser term and what is left of it.

    uv run python scripts/posthoc_h5_counterfactual.py            # artifact and summary
    uv run python scripts/posthoc_h5_counterfactual.py --check    # write nothing; fail if stale

Why this exists (docs/DECISIONS.md D150). D058, D065, D086 and D126 each looked at
the H5 cell from one side: by class, with a floor that parses the new stamp, with
a guess, and defect by defect. None of them put the two explanations of the
registered margin in one account, on the same resamples:

  (a) the frozen floor's stamp pattern stops matching the reworded date format
      (a failure of one regular expression), and
  (b) the agent reads what a keyword rule cannot (semantic generalisation).

This script builds three counterfactual views from the committed rows and makes
them answer to each other:

  1. normalisation only. The stamps of the injected date defects are rewritten to
     the slashed form by a table of month abbreviations typed here, and the
     frozen pattern and the frozen predicate are applied to the result. Nothing
     else about the floor moves. The defects this recovers are compared with the
     ones the D065 floor recovered in the worlds. The registered margin is then
     split, world by world and exactly, into the parser term (frozen floor minus
     tolerant floor) and the residual (tolerant floor minus agent); the residual
     into recall on the semantic classes, recall on the classes that were not
     reworded, recall on the date class and false positives. All terms are
     resampled together, so a share of the margin has an interval.
  2. class excluded. The date class is removed from both arms instead of being
     repaired in one. The two routes are compared world by world. Every other
     class is excluded in turn as a control.
  3. semantic only. The slice of the three semantic classes with the percentile,
     BCa and two stratified intervals; its split into the agent's recovered
     exposure and its false positives; and the agent's recall on those classes
     under the original wording and under the rewording, with a world-cluster
     bootstrap of the change, pooled and with the class mix held equal.

What it is NOT. Nothing here is a registered reading and no registered number
changes. Every view was chosen after the registered result, D058, D065, D086 and
D126 were known. The normalisation is told which stamps to rewrite (it reads the
defect records), so it is an analysis and not an arm: it cannot raise a false
positive, and how a parsing floor behaves on the documents without a defect is
the measurement of D065, not of this script. No episode is run and no world is
read.

One scoring path: every loss comes from `build_v2_tables._score_row`, every
contrast interval from `build_v22_tables.paired_stats`, every reading from
`build_v22_registered.decide`. The joint resampling uses the index stream of
`build_v2_tables.paired_bootstrap` and is asserted to reproduce the registered
interval before any other term is read off it.

No number is typed here.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import re
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_counterfactual.py"
SCHEMA = "malha-v22-posthoc-h5-counterfactual-1"
DECISION = "D150"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_h5_counterfactual"
OUT = OUT_DIR / "h5_counterfactual.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
ZERO = Decimal(0)

# the calendar, typed here: three-letter Portuguese month abbreviations. Not imported
# from the generator's lexicon and not from scripts/posthoc_date_floor.py.
MONTH_ABBR = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
_TEXTUAL = re.compile(r"(?<!\d)(\d{2}) (" + "|".join(MONTH_ABBR) + r") (\d{4})(?!\d)")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_h5_depth")
H, R, T, B = P.H, P.R, P.T, P.B
SURFACE, SEMANTIC = P.SURFACE, P.SEMANTIC
TOLERANT = P.TOLERANT
EPISODES, REGISTERED, H5_ART = P.EPISODES, P.REGISTERED, P.H5_ART
DATE_ROWS, DATE_ART, DEPTH_ART = P.DATE_ROWS, P.DATE_ART, P.OUT
INPUTS = (("episodes", EPISODES), ("registered_analysis", REGISTERED),
          ("h5_decomposition", H5_ART), ("date_floor_rows", DATE_ROWS),
          ("date_floor_counterfactual", DATE_ART), ("h5_depth", DEPTH_ART))
KINDS = ["surface_form", "semantic", "other"]


# ---------------------------------------------------------------------------
# 1. normalisation only
# ---------------------------------------------------------------------------
def normalise(stamp: str) -> str:
    """`05 JAN 2026` -> `05/01/2026`; any other text is returned unchanged."""
    return _TEXTUAL.sub(
        lambda m: f"{m.group(1)}/{MONTH_ABBR.index(m.group(2)) + 1:02d}/{m.group(3)}", stamp)


def frozen_rule_fires(pat: re.Pattern, stamp: str, dt_doc: str) -> bool:
    """The frozen floor's date predicate (src/malha/eval/arms.py) on one stamp: the
    pattern matches, the document is dated December, the stamp's year is the next.
    `dt_doc` is the defect record's document date, YYYY-MM-DD."""
    m = pat.search(stamp)
    return bool(m) and dt_doc[5:7] == "12" and int(m.group(1)) == int(dt_doc[:4]) + 1


def stamp_table(pat: re.Pattern, cells: dict[str, dict[int, dict]], led: list[dict],
                floor: str, tolerant: str | None) -> dict:
    """Every injected date defect of a cell: the frozen rule on the stamp as printed
    and on the normalised stamp, against what the floors found in the worlds."""
    found = {(e["seed"], e["index"]): e["found"] for e in led}
    rows = []
    for seed in sorted(cells[floor]):
        for i, d in enumerate(cells[floor][seed]["defects"]):
            if d["defect_class"] != SURFACE:
                continue
            raw = d["params"]["delivery_stamp"]
            norm = normalise(raw)
            rows.append({
                "seed": seed, "index": i, "shape": P.shape(raw),
                "normalised_shape": P.shape(norm), "changed_by_normalisation": norm != raw,
                "frozen_rule_as_printed": frozen_rule_fires(pat, raw, d["params"]["dt_doc"]),
                "frozen_rule_after_normalisation":
                    frozen_rule_fires(pat, norm, d["params"]["dt_doc"]),
                "frozen_floor_found": found[(seed, i)][floor],
                **({"tolerant_floor_found": found[(seed, i)][tolerant]} if tolerant else {})})
    n = len(rows)
    out = {
        "defects": n,
        "stamps_changed_by_normalisation": sum(r["changed_by_normalisation"] for r in rows),
        "frozen_rule_fires_as_printed": sum(r["frozen_rule_as_printed"] for r in rows),
        "frozen_rule_fires_after_normalisation":
            sum(r["frozen_rule_after_normalisation"] for r in rows),
        "frozen_floor_found": sum(r["frozen_floor_found"] for r in rows),
        "as_printed_agrees_with_frozen_floor":
            sum(r["frozen_rule_as_printed"] == r["frozen_floor_found"] for r in rows),
        "shapes": H.Counter(r["shape"] for r in rows),
        "normalised_shapes": H.Counter(r["normalised_shape"] for r in rows),
    }
    if tolerant:
        out["tolerant_floor_found"] = sum(r["tolerant_floor_found"] for r in rows)
        out["after_normalisation_agrees_with_tolerant_floor"] = sum(
            r["frozen_rule_after_normalisation"] == r["tolerant_floor_found"] for r in rows)
    return out


# ---------------------------------------------------------------------------
# joint resampling: the registered index stream, every term on the same resample
# ---------------------------------------------------------------------------
def joint_means(terms: dict[str, dict[int, Decimal]]) -> dict[str, list[float]]:
    """Per resample, the mean of every term over the same resampled worlds. The
    stream is the one of `build_v2_tables.paired_bootstrap` (same seed, same
    draws), so a term that is a registered contrast gets its registered interval."""
    shared = sorted(next(iter(terms.values())))
    assert all(sorted(v) == shared for v in terms.values())
    rng = random.Random(B.BOOTSTRAP_SEED)
    out: dict[str, list[float]] = {k: [] for k in terms}
    for _ in range(B.N_RESAMPLES):
        idx = [rng.choice(shared) for _ in shared]
        for k, v in terms.items():
            out[k].append(float(sum(v[i] for i in idx) / len(idx)))
    return out


def pct_ci(vals: list[float]) -> list[float]:
    """The percentile interval as `paired_bootstrap` reads it."""
    s = sorted(vals)
    assert len(s) == B.N_RESAMPLES
    return [s[int(0.025 * len(s))], s[int(0.975 * len(s))]]


def ratio_stats(num: list[float], den: list[float], point: float | None) -> dict:
    """num/den per resample. Resamples whose denominator is not positive are counted
    and left out; with any left out the interval is of the rest and says so."""
    ok = [(n, d) for n, d in zip(num, den, strict=True) if d > 0]
    r = sorted(n / d for n, d in ok)
    return {"point": point, "n_resamples": len(num),
            "n_resamples_denominator_not_positive": len(num) - len(ok),
            "ci95": [T._pct(r, 0.025), T._pct(r, 0.975)] if r else None,
            "share_of_resamples_at_least_one": sum(x >= 1 for x in r) / len(r) if r else None,
            "share_of_resamples_above_one_half": sum(x > 0.5 for x in r) / len(r) if r else None}


def stat(c: dict[int, Decimal], strata: dict[int, str]) -> dict:
    """A term's mean per world with the intervals of a registered contrast (the term
    against zero), plus the stratified interval `paired_stats` computes."""
    zero = {s: ZERO for s in c}
    st = T.paired_stats(c, zero, strata)
    assert st is not None
    return {**P.paired(c, zero, strata), "ci95_stratified": st["ci95_stratified"],
            "n_strata": st["n_strata"]}


# ---------------------------------------------------------------------------
# 3. recall under both wordings, world-cluster bootstrap
# ---------------------------------------------------------------------------
def recall_units(led: list[dict], arm: str, seeds: list[int]) -> dict[int, dict[str, list]]:
    """seed -> class -> [found, n, found exposure, exposure] for the semantic classes."""
    out = {s: {c: [0, 0, ZERO, ZERO] for c in SEMANTIC} for s in seeds}
    for e in led:
        if e["defect_class"] in SEMANTIC:
            u = out[e["seed"]][e["defect_class"]]
            u[1] += 1
            u[3] += e["exposure"]
            if e["found"][arm]:
                u[0] += 1
                u[2] += e["exposure"]
    return out


def recall_of(units: dict[int, dict[str, list]], idx: list[int]) -> dict[str, float | None]:
    tot = {c: [0, 0, ZERO, ZERO] for c in SEMANTIC}
    for s in idx:
        for c in SEMANTIC:
            for j in range(4):
                tot[c][j] += units[s][c][j]
    f, n = sum(t[0] for t in tot.values()), sum(t[1] for t in tot.values())
    fe, e = sum((t[2] for t in tot.values()), ZERO), sum((t[3] for t in tot.values()), ZERO)
    out: dict[str, float | None] = {"count": f / n if n else None,
                                    "exposure": float(fe / e) if e else None}
    for c in SEMANTIC:
        out[f"count|{c}"] = tot[c][0] / tot[c][1] if tot[c][1] else None
    per = [out[f"count|{c}"] for c in SEMANTIC]
    out["count_equal_class_weights"] = None if None in per else sum(per) / len(per)
    return out


def recall_bootstrap(orig: dict[int, dict], rew: dict[int, dict]) -> dict:
    """Independent world resamples of the two pools (different worlds, unpaired), one
    stream, the original pool drawn first in every resample."""
    so, sr = sorted(orig), sorted(rew)
    keys = list(recall_of(rew, sr))
    point = {"original": recall_of(orig, so), "reworded": recall_of(rew, sr)}
    rng = random.Random(B.BOOTSTRAP_SEED)
    draws: dict[str, dict[str, list]] = {k: {"original": [], "reworded": [], "change": []}
                                         for k in keys}
    undefined = {k: 0 for k in keys}
    for _ in range(B.N_RESAMPLES):
        o = recall_of(orig, [rng.choice(so) for _ in so])
        r = recall_of(rew, [rng.choice(sr) for _ in sr])
        for k in keys:
            if o[k] is None or r[k] is None:
                undefined[k] += 1          # a class with no defect in the resampled worlds
                continue
            draws[k]["original"].append(o[k])
            draws[k]["reworded"].append(r[k])
            draws[k]["change"].append(r[k] - o[k])

    def ci(v: list[float]) -> list[float]:
        s = sorted(v)
        return [T._pct(s, 0.025), T._pct(s, 0.975)]

    out = {}
    for k in keys:
        ch = point["reworded"][k] - point["original"][k]
        c = ci(draws[k]["change"])
        out[k] = {
            "original": {"point": point["original"][k], "ci95": ci(draws[k]["original"])},
            "reworded": {"point": point["reworded"][k], "ci95": ci(draws[k]["reworded"])},
            "change_reworded_minus_original": {
                "point": ch, "ci95": c,
                "reading": ("lower_under_rewording" if c[1] < 0 else
                            "higher_under_rewording" if c[0] > 0 else "not_resolved")},
            "n_resamples_used": len(draws[k]["change"]),
            "n_resamples_undefined": undefined[k]}
    return out


# ---------------------------------------------------------------------------
def analyse() -> dict:
    by_pool = R.load_pool_rows(EPISODES)
    reg = json.loads(REGISTERED.read_text())
    hd = json.loads(H5_ART.read_text())
    da = json.loads(DATE_ART.read_text())
    dp = json.loads(DEPTH_ART.read_text())
    h5 = reg["hypotheses"]["H5"]
    p = h5["primary"]
    a, b, pool, noise = p["a"], p["b"], p["pool"], p["noise"]
    comp = h5["companion"]["contrast"]
    assert (comp["a"], comp["b"]) == (a, b)
    cf = [json.loads(ln) for ln in DATE_ROWS.read_text().splitlines() if ln.strip()]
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
    crow = by_pool[comp["pool"]]
    ccells = {arm: cell(crow, arm, comp["noise"]) for arm in (a, b)}
    cseeds = sorted(ccells[a])

    led = P.ledger(cells)
    cled = P.ledger(ccells)
    # the ledger is the one D126 committed
    assert json.loads(P._json({"e": led}))["e"] == dp["ledger"]["entries"], \
        "the ledger differs from results/v22/posthoc_h5_depth/h5_depth.json"

    def con(x, y, cls=None, sd=None, **kw):
        sel = [r for r in rows if r["noise"] == noise and r["arm"] in (x, y)
               and (sd is None or r["seed"] in sd)]
        wm = B.world_means(sel, kw.get("profile", T.PRIMARY_PROFILE),
                           kw.get("rework", T.PRIMARY_REWORK), class_filter=cls)
        am, bm = wm[f"{x}|{noise}"], wm[f"{y}|{noise}"]
        st = T.paired_stats(am, bm, {s: strata[s] for s in am})
        return {**P.paired(am, bm, strata), "ci95_stratified": st["ci95_stratified"],
                "n_strata": st["n_strata"]}

    registered_again = con(a, b)
    assert abs(registered_again["point"] - p["point"]) < 1e-6
    assert registered_again["ci95"] == p["ci95"]

    # ---- 1. normalisation only ------------------------------------------------------------
    pat = P.frozen_pattern()
    st_rew = stamp_table(pat, cells, led, a, TOLERANT)
    st_orig = stamp_table(pat, ccells, cled, a, None)

    full = lambda arm: {s: P.score(cells[arm][s], T.PRIMARY_REWORK)[0] for s in seeds}
    fa, ft, fb = full(a), full(TOLERANT), full(b)
    fpn = {arm: {s: P.score(cells[arm][s])[1]["fp"] for s in seeds} for arm in cells}

    def by_seed(test) -> dict[int, Decimal]:
        out = {s: ZERO for s in seeds}
        for e in led:
            out[e["seed"]] += test(e)
        return out

    sign = lambda e, x, y: e["exposure"] * (int(e["found"][x]) - int(e["found"][y]))
    terms = {
        "registered_margin": {s: fa[s] - fb[s] for s in seeds},
        "parser_term": {s: fa[s] - ft[s] for s in seeds},
        "residual": {s: ft[s] - fb[s] for s in seeds},
        **{f"residual_recall_{k}": by_seed(lambda e, k=k: sign(e, b, TOLERANT)
                                           if e["kind"] == k else ZERO) for k in KINDS},
        "residual_false_positives": {s: T.PRIMARY_REWORK * (fpn[TOLERANT][s] - fpn[b][s])
                                     for s in seeds},
    }
    parts = ["residual_recall_surface_form", "residual_recall_semantic", "residual_recall_other",
             "residual_false_positives"]
    for s in seeds:                                   # exact, in every world
        assert terms["parser_term"][s] + terms["residual"][s] == terms["registered_margin"][s]
        assert sum((terms[k][s] for k in parts), ZERO) == terms["residual"][s], s
        # the parser term is the exposure of the date defects the tolerant floor adds
        assert terms["parser_term"][s] == sum(
            (sign(e, TOLERANT, a) for e in led if e["seed"] == s and e["kind"] == "surface_form"),
            ZERO), s
        assert fpn[a][s] == fpn[TOLERANT][s], "the tolerant floor adds no false positive"

    jm = joint_means(terms)
    assert pct_ci(jm["registered_margin"]) == p["ci95"], \
        "the joint stream does not reproduce the registered interval"
    term_stats = {}
    for k, v in terms.items():
        st = stat(v, strata)
        assert pct_ci(jm[k]) == st["ci95"], k         # same stream as the scoring path
        term_stats[k] = st
    tol_all = da["variants"][TOLERANT]["contrasts_vs_agent"]["all_classes"]
    assert term_stats["residual"]["ci95"] == tol_all["ci95"]      # the residual is D065
    point = lambda k: term_stats[k]["point"]
    shares = {
        "parser_term_over_registered_margin": ratio_stats(
            jm["parser_term"], jm["registered_margin"],
            point("parser_term") / point("registered_margin")),
        "semantic_recall_over_registered_margin": ratio_stats(
            jm["residual_recall_semantic"], jm["registered_margin"],
            point("residual_recall_semantic") / point("registered_margin")),
        "semantic_recall_over_parser_term": ratio_stats(
            jm["residual_recall_semantic"], jm["parser_term"],
            point("residual_recall_semantic") / point("parser_term")),
    }
    n_res = B.N_RESAMPLES
    joint = {
        "resamples_residual_positive":
            sum(x > 0 for x in jm["residual"]) / n_res,
        "resamples_semantic_recall_above_parser_term":
            sum(s > q for s, q in zip(jm["residual_recall_semantic"], jm["parser_term"],
                                      strict=True)) / n_res,
        "resamples_semantic_recall_above_its_offsets": sum(
            s + o + f > 0 for s, o, f in zip(jm["residual_recall_semantic"],
                                             jm["residual_recall_other"],
                                             jm["residual_false_positives"], strict=True)) / n_res,
    }
    normalisation = {
        "what": ("the injected date stamps rewritten to the slashed form by a typed table of "
                 "month abbreviations, then the frozen pattern and the frozen predicate; "
                 "compared with what the frozen floor and the D065 tolerant floor found in the "
                 "worlds. Told where the defects are: an analysis, not an arm"),
        "frozen_pattern": {"pattern": P.FROZEN_STAMP_PATTERN, "source": "src/malha/eval/arms.py"},
        "month_abbreviations_typed_here": MONTH_ABBR,
        "stamps": {"reworded": {"pool": pool, "noise": noise, "n_worlds": n_w, **st_rew},
                   "original": {"pool": comp["pool"], "noise": comp["noise"],
                                "n_worlds": len(cseeds), **st_orig}},
        "decomposition": {
            "what": ("per world and exactly: registered margin = parser term + residual; "
                     "parser term = loss(frozen floor) - loss(tolerant floor); residual = "
                     "loss(tolerant floor) - loss(agent) = recall on the date class + recall on "
                     "the semantic classes + recall on the classes not reworded + false "
                     "positives. Each term is a mean per world with the interval of a registered "
                     "contrast; the residual is the D065 contrast"),
            "terms": term_stats,
            "false_positives": {"frozen_floor": sum(fpn[a].values()),
                                "tolerant_floor": sum(fpn[TOLERANT].values()),
                                "agent": sum(fpn[b].values())},
            "shares": shares,
            "joint_resamples": {"n": n_res, **joint},
        },
    }

    # ---- 2. class excluded ----------------------------------------------------------------
    classes = sorted({d["defect_class"] for r in cells[a].values() for d in r["defects"]}
                     | {f["defect_class"] for arm in (a, b) for r in cells[arm].values()
                        for f in r["findings"]})
    assert con(a, b, set(classes))["ci95"] == p["ci95"]
    wm_x = B.world_means([r for arm in (a, b) for r in cells[arm].values()],
                         T.PRIMARY_PROFILE, T.PRIMARY_REWORK,
                         class_filter=set(classes) - {SURFACE})
    dx = {s: wm_x[f"{a}|{noise}"][s] - wm_x[f"{b}|{noise}"][s] for s in seeds}
    dn = terms["residual"]
    excl = con(a, b, set(classes) - {SURFACE})
    ref = hd["contrasts"]["without_surface_form_class"]
    assert abs(excl["point"] - ref["point"]) < 1e-6 and excl["ci95"] == ref["ci95"]
    injected = {e["defect_class"] for e in led}
    loo_class = {}
    for c in classes:
        r = con(a, b, set(classes) - {c})
        loo_class[c] = {**r, "kind": H.kind_of(c), "has_injected_defects": c in injected,
                        "reading_differs_from_registered":
                            r["decision"] != registered_again["decision"]}
    class_excluded = {
        "what": ("defects and findings of one class removed from both arms; nothing is "
                 "repaired. Without the date class is the contrast of D058"),
        "without_date_class": excl,
        "date_class_only": con(a, b, {SURFACE}),
        "against_normalisation_only": {
            "what": ("the class-excluded delta and the normalisation-only residual, world by "
                     "world. They are the same number in a world when the agent finds every "
                     "date defect there and neither arm has a false positive of the class"),
            "n_worlds": n_w,
            "n_worlds_equal": sum(dx[s] == dn[s] for s in seeds),
            "largest_absolute_difference": max(abs(dx[s] - dn[s]) for s in seeds),
            "agent_date_defects_found": sum(e["found"][b] for e in led
                                            if e["kind"] == "surface_form"),
            "date_defects": sum(e["kind"] == "surface_form" for e in led)},
        "each_class_excluded_in_turn": loo_class,
        "classes_whose_exclusion_changes_the_registered_reading":
            sorted(c for c, v in loo_class.items() if v["reading_differs_from_registered"]),
    }

    # ---- 3. semantic only -----------------------------------------------------------------
    semset = set(SEMANTIC)
    sem = con(a, b, semset)
    ref = hd["contrasts"]["semantic_classes_only"]
    assert abs(sem["point"] - ref["point"]) < 1e-6 and sem["ci95"] == ref["ci95"]
    with_date = {e["seed"] for e in led if e["defect_class"] == SURFACE}
    half = {s: "with_date_defect" if s in with_date else "without_date_defect" for s in seeds}
    wm_s = B.world_means([r for arm in (a, b) for r in cells[arm].values()],
                         T.PRIMARY_PROFILE, T.PRIMARY_REWORK, class_filter=semset)
    am, bm = wm_s[f"{a}|{noise}"], wm_s[f"{b}|{noise}"]
    st_half = T.paired_stats(am, bm, half)
    sem_fp = {arm: {s: B._score_row(cells[arm][s], T.PRIMARY_PROFILE, ZERO,
                                    class_filter=semset)[1]["fp"] for s in seeds}
              for arm in (a, b)}
    sem_terms = {
        "agent_recovered_exposure": by_seed(
            lambda e: e["exposure"] if e["kind"] == "semantic" and e["found"][b] else ZERO),
        "floor_recovered_exposure": by_seed(
            lambda e: e["exposure"] if e["kind"] == "semantic" and e["found"][a] else ZERO),
        "agent_false_positive_charge": {s: T.PRIMARY_REWORK * sem_fp[b][s] for s in seeds},
        "floor_false_positive_charge": {s: T.PRIMARY_REWORK * sem_fp[a][s] for s in seeds},
    }
    for s in seeds:
        assert am[s] - bm[s] == (sem_terms["agent_recovered_exposure"][s]
                                 - sem_terms["floor_recovered_exposure"][s]
                                 - sem_terms["agent_false_positive_charge"][s]
                                 + sem_terms["floor_false_positive_charge"][s]), s
    recall = recall_bootstrap(recall_units(cled, b, cseeds), recall_units(led, b, seeds))
    floor_recall = {
        "original": {k: v for k, v in recall_of(recall_units(cled, a, cseeds), cseeds).items()
                     if k in ("count", "exposure")},
        "reworded": {k: v for k, v in recall_of(recall_units(led, a, seeds), seeds).items()
                     if k in ("count", "exposure")}}
    n_sem = {"original": sum(e["kind"] == "semantic" for e in cled),
             "reworded": sum(e["kind"] == "semantic" for e in led)}
    semantic_only = {
        "what": ("the three semantic classes only: defects and findings of other classes "
                 "removed from both arms (the slice of D058)"),
        "contrast": sem,
        "stratified_by_date_defect_presence": {
            "what": ("the same contrast with worlds resampled inside the half that holds a "
                     "date defect and inside the half that does not"),
            "ci95_stratified": st_half["ci95_stratified"], "n_strata": st_half["n_strata"],
            "decision": R.decide("H5", st_half, "ci95_stratified"),
            "worlds_with_date_defect": con(a, b, semset, with_date),
            "worlds_without_date_defect": con(a, b, semset, set(seeds) - with_date)},
        "decision_by_interval": {
            "percentile": sem["decision"],
            "bca": R.decide("H5", sem, "ci95_bca"),
            "stratified_by_scan_class_signature": R.decide("H5", sem, "ci95_stratified"),
            "stratified_by_date_defect_presence": R.decide("H5", st_half, "ci95_stratified")},
        "accounting": {
            "what": ("the slice's delta in every world = exposure the agent recovered - exposure "
                     "the floor recovered - the agent's false positives of these classes at the "
                     "rework price + the floor's. Means per world"),
            "terms": {k: stat(v, strata) for k, v in sem_terms.items()},
            "false_positives_naming_a_semantic_class": {
                "floor": sum(sem_fp[a].values()), "agent": sum(sem_fp[b].values())}},
        "recall_under_both_wordings": {
            "what": ("the agent's recall on the semantic classes, original wording (companion "
                     "cell) against reworded (H5 cell): pooled by count, pooled by exposure, per "
                     "class, and by count with the three classes weighted equally (the class "
                     "mix differs between the pools). Worlds resampled, the two pools "
                     "independently. Different worlds: unpaired, descriptive"),
            "pools": {"original": {"pool": comp["pool"], "noise": comp["noise"],
                                   "n_worlds": len(cseeds), "semantic_defects": n_sem["original"]},
                      "reworded": {"pool": pool, "noise": noise, "n_worlds": n_w,
                                   "semantic_defects": n_sem["reworded"]}},
            "agent": recall,
            "frozen_floor": floor_recall},
    }

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": f"docs/DECISIONS.md {DECISION}",
        "not_a_registered_reading": (
            "H5 as registered is unchanged (registered_analysis.json). Every view here was "
            "chosen after the registered result, D058, D065, D086 and D126 were known; "
            "per-class contrasts on this slice are descriptive (PRE-REGISTRATION-V3.md s.9.4)."),
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in INPUTS},
        "cell": {"pool": pool, "noise": noise, "n_worlds": n_w, "floor": a, "agent": b,
                 "tolerant_floor": TOLERANT, "profile": T.PRIMARY_PROFILE,
                 "fp_rework_brl": str(T.PRIMARY_REWORK), "scorer_mode": "permissive",
                 "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES}},
        "convention": ("Delta = EL(a) - EL(b), BRL per world, a the floor and b the agent: "
                       "positive means the agent is cheaper. Exposure of a defect = the loss of "
                       "missing it alone under the primary profile"),
        "registered_h5": {**registered_again, "status": "registered (H5)"},
        "normalisation_only": normalisation,
        "class_excluded": class_excluded,
        "semantic_only": semantic_only,
        "limits": [
            "post hoc: every view was chosen after the registered result and D058/D065/D086/D126",
            f"one cell, {noise} scans, one agent arm, one episode per world, {n_w} worlds",
            ("the normalisation reads the defect records to know which stamps to rewrite: it is "
             "not an arm and cannot raise a false positive; the false positives of a parsing "
             "floor are the measurement of D065 (which was written knowing the stamp format)"),
            ("the month table and the tolerant floor were both written knowing the reworded "
             "format; neither says what a floor written before the rewording would have read"),
            ("the frozen floor finds no reworded semantic defect, so the semantic slice measures "
             "what the agent recovers there against a rule that recovers nothing, not against a "
             "rule repaired for the new wording; no such rule exists in the tree"),
            "the wording comparison is across different worlds and class mixes, unpaired",
            f"shares are ratios of resampled means; an interval of a ratio is wide at {n_w} worlds",
            "false positives were not audited by hand (D064, D116)"],
    }


# ---------------------------------------------------------------------------
# rendering (reads the artifact as written)
# ---------------------------------------------------------------------------
_f, _pct = P._f, P._pct


def _ci(c: dict, key: str = "ci95") -> str:
    return f"{_f(c['point'])} [{_f(c[key][0])}, {_f(c[key][1])}]"


def _iv(v: list[float]) -> str:
    return f"[{_f(v[0])}, {_f(v[1])}]"


def _r(x) -> str:
    return f"{float(x):.2f}"


def _rci(s: dict) -> str:
    return f"{_r(s['point'])} [{_r(s['ci95'][0])}, {_r(s['ci95'][1])}]"


def _pci(s: dict) -> str:
    return f"{_pct(s['point'])} [{_pct(s['ci95'][0])}, {_pct(s['ci95'][1])}]"


TERM_LABEL = {
    "registered_margin": "registered margin (frozen floor - agent)",
    "parser_term": "parser term (frozen floor - tolerant floor)",
    "residual": "residual (tolerant floor - agent)",
    "residual_recall_surface_form": "residual: recall, date class",
    "residual_recall_semantic": "residual: recall, semantic classes",
    "residual_recall_other": "residual: recall, classes not reworded",
    "residual_false_positives": "residual: false positives",
}
RECALL_LABEL = {"count": "pooled, by count", "exposure": "pooled, by exposure",
                "count_equal_class_weights": "by count, classes weighted equally"}


def summary_md(h: dict) -> str:
    c, n, x, s = h["cell"], h["normalisation_only"], h["class_excluded"], h["semantic_only"]
    d = n["decomposition"]
    sr, so = n["stamps"]["reworded"], n["stamps"]["original"]
    L = [
        f"# POST HOC — the H5 margin split into a parser term and a residual ({DECISION})",
        "",
        (f"Generated by `{SCRIPT}` from the committed rows and the committed artifacts of D058, "
        f"D065 and D126. Not a registered reading: {h['not_a_registered_reading']}"),
        "",
        (f"Cell: `{c['pool']}`, {c['noise']} scans, {c['n_worlds']} worlds, floor `{c['floor']}`, "
        f"agent `{c['agent']}`. Registered H5: {_ci(h['registered_h5'])}, "
        f"{h['registered_h5']['decision']}. {h['convention']}."),
        "",
        "## 1. Normalisation only",
        "",
        (f"- Reworded slice: {sr['defects']} injected date defects; the frozen rule fires on "
        f"{sr['frozen_rule_fires_as_printed']} stamps as printed (shapes {sr['shapes']}) and on "
        f"{sr['frozen_rule_fires_after_normalisation']} once the month abbreviation is rewritten "
        f"(shapes {sr['normalised_shapes']}). The frozen floor found {sr['frozen_floor_found']} "
        f"in the worlds and the D065 tolerant floor {sr['tolerant_floor_found']}; the rule after "
        f"normalisation agrees with the tolerant floor on "
        f"{sr['after_normalisation_agrees_with_tolerant_floor']} of {sr['defects']} defects."),
        (f"- Original wording: {so['defects']} date defects; the rule fires on "
        f"{so['frozen_rule_fires_as_printed']} as printed, the normalisation changes "
        f"{so['stamps_changed_by_normalisation']} stamps, and the rule as printed agrees with "
        f"the frozen floor on {so['as_printed_agrees_with_frozen_floor']}."),
        "",
        ("The registered margin, split exactly in every world (means per world; each interval "
        "is the one a registered contrast gets, on the same resamples):"),
        "",
        "| term | BRL per world [95%] | reading against zero | stratified interval |",
        "|---|---|---|---|",
    ]
    for k, lab in TERM_LABEL.items():
        t = d["terms"][k]
        L.append(f"| {lab} | {_ci(t)} | {t['decision']} | {_iv(t['ci95_stratified'])} |")
    sh, j = d["shares"], d["joint_resamples"]
    fp = d["false_positives"]
    p1 = sh["parser_term_over_registered_margin"]
    p2 = sh["semantic_recall_over_registered_margin"]
    p3 = sh["semantic_recall_over_parser_term"]
    L += [
        "",
        (f"- Parser term over the registered margin: {_rci(p1)}; at least 1 in "
        f"{_pct(p1['share_of_resamples_at_least_one'])} of the resamples "
        f"(resamples left out because the margin was not positive: "
        f"{p1['n_resamples_denominator_not_positive']} of {p1['n_resamples']})."),
        (f"- Recall on the semantic classes over the registered margin: {_rci(p2)}; over the "
        f"parser term: {_rci(p3)}. It exceeds the parser term in "
        f"{_pct(j['resamples_semantic_recall_above_parser_term'])} of the resamples."),
        (f"- The residual is positive in {_pct(j['resamples_residual_positive'])} of the "
        f"resamples; recall on the semantic classes outweighs the recall lost on the classes "
        f"that were not reworded plus the false positives in "
        f"{_pct(j['resamples_semantic_recall_above_its_offsets'])}."),
        (f"- False positives: frozen floor {fp['frozen_floor']}, tolerant floor "
        f"{fp['tolerant_floor']}, agent {fp['agent']}."),
        "",
        "## 2. Class excluded",
        "",
    ]
    an = x["against_normalisation_only"]
    L += [
        (f"- Without the date class (D058): {_ci(x['without_date_class'])}, "
        f"{x['without_date_class']['decision']}. The date class alone: "
        f"{_ci(x['date_class_only'])}, {x['date_class_only']['decision']}."),
        (f"- Against normalisation only: the class-excluded delta equals the residual of section "
        f"1 in {an['n_worlds_equal']} of {an['n_worlds']} worlds (largest difference "
        f"{_f(an['largest_absolute_difference'], False)} BRL); the agent found "
        f"{an['agent_date_defects_found']} of {an['date_defects']} date defects."),
        (f"- Classes whose exclusion changes the registered reading: "
        f"{x['classes_whose_exclusion_changes_the_registered_reading']}."),
        "",
        "| class excluded | kind | injected in this cell | delta without it [95%] | reading |",
        "|---|---|---|---|---|",
    ]
    for cls, v in x["each_class_excluded_in_turn"].items():
        L.append(f"| `{cls}` | {v['kind'].replace('_', ' ')} | "
                 f"{'yes' if v['has_injected_defects'] else 'no'} | {_ci(v)} | {v['decision']} |")
    st = s["stratified_by_date_defect_presence"]
    ac = s["accounting"]
    L += [
        "",
        "## 3. Semantic classes only",
        "",
        "| interval | BRL per world | reading |",
        "|---|---|---|",
        f"| percentile (D058) | {_ci(s['contrast'])} | {s['decision_by_interval']['percentile']} |",
        f"| BCa | {_iv(s['contrast']['ci95_bca'])} | {s['decision_by_interval']['bca']} |",
        (f"| stratified by scan-class signature ({s['contrast']['n_strata']} strata) | "
        f"{_iv(s['contrast']['ci95_stratified'])} | "
        f"{s['decision_by_interval']['stratified_by_scan_class_signature']} |"),
        (f"| stratified by date-defect presence ({st['n_strata']} strata) | "
        f"{_iv(st['ci95_stratified'])} | {st['decision']} |"),
        "",
        (f"- Worlds with a date defect: {_ci(st['worlds_with_date_defect'])} "
        f"({st['worlds_with_date_defect']['decision']}, "
        f"{st['worlds_with_date_defect']['n_worlds']} worlds); without: "
        f"{_ci(st['worlds_without_date_defect'])} "
        f"({st['worlds_without_date_defect']['decision']}, "
        f"{st['worlds_without_date_defect']['n_worlds']} worlds)."),
        (f"- What the slice is made of, per world: exposure the agent recovered "
        f"{_ci(ac['terms']['agent_recovered_exposure'])}; exposure the floor recovered "
        f"{_ci(ac['terms']['floor_recovered_exposure'])}; the agent's false positives of these "
        f"classes {_ci(ac['terms']['agent_false_positive_charge'])} "
        f"({ac['false_positives_naming_a_semantic_class']['agent']} findings; floor "
        f"{ac['false_positives_naming_a_semantic_class']['floor']})."),
        "",
    ]
    rw = s["recall_under_both_wordings"]
    po, pr = rw["pools"]["original"], rw["pools"]["reworded"]
    L += [
        (f"The agent's recall on the semantic classes, original wording (`{po['pool']}`, "
        f"{po['n_worlds']} worlds, {po['semantic_defects']} defects) against reworded "
        f"(`{pr['pool']}`, {pr['n_worlds']} worlds, {pr['semantic_defects']} defects); worlds "
        f"resampled, pools independent, unpaired:"),
        "",
        ("| recall | original [95%] | reworded [95%] | change [95%] | reading | resamples left "
        "out |"),
        "|---|---|---|---|---|---|",
    ]
    for k, v in rw["agent"].items():
        lab = RECALL_LABEL.get(k) or f"`{k.split('|')[1]}`, by count"
        ch = v["change_reworded_minus_original"]
        L.append(
            f"| {lab} | {_pci(v['original'])} | {_pci(v['reworded'])} | "
            f"{100 * ch['point']:+.0f} [{100 * ch['ci95'][0]:+.0f}, {100 * ch['ci95'][1]:+.0f}] "
            f"points | {ch['reading']} | {v['n_resamples_undefined']} |")
    fr = rw["frozen_floor"]
    L += [
        "",
        (f"- The frozen floor on the same defects: {_pct(fr['original']['count'])} by count under "
        f"the original wording, {_pct(fr['reworded']['count'])} under the rewording."),
        "",
        "Limits:",
        *[f"- {x}" for x in h["limits"]],
    ]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# guards: the directions `docs/DECISIONS.md` D150 states in words
# ---------------------------------------------------------------------------
# One entry per stated direction. `kind` says what sort of reading it is, and so what
# moves it (see `GUARD_KINDS`); `message` is what the build prints when it no longer
# holds; `holds` reads the artifact as written and nothing else. Since the entry that
# introduces `scripts/posthoc_h5_guard_sensitivity.py`:
#   - a field a guard reads that is absent, null or of another type is that guard not
#     holding (named in the message), not a traceback;
#   - a count guard does not hold over an empty slice (no date defect, no world);
#   - the sentence "under each of the four intervals" has a guard of its own.
# No guard was removed or loosened, and none can be switched off in a build that writes.
GUARD_KINDS = {
    "cell_fact": ("an exact count over the defects or worlds of this cell; one defect or "
                  "one world reading otherwise is enough to move it"),
    "interval_reading": ("the reading of a resampled interval against zero; it moves when "
                         "an end of the interval crosses zero"),
    "point_or_bound": ("the sign of a point or an end of a ratio's interval against a "
                       "stated threshold"),
}
GUARD_ROUTE = (
    "A guard that does not hold means docs/DECISIONS.md D150 states a direction this build "
    "no longer gives. Nothing is written. The readings stay post hoc either way and the "
    "registered H5 is not touched. The route is a new dated entry that states the new "
    "reading and changes the guard with it; `--no-guards` prints the summary and the "
    "guards that fail and writes nothing.")
SEM_INTERVALS = ("percentile", "bca", "stratified_by_scan_class_signature",
                 "stratified_by_date_defect_presence")


def _guard_table() -> list[dict]:
    N = lambda h: h["normalisation_only"]
    SR = lambda h: N(h)["stamps"]["reworded"]
    SO = lambda h: N(h)["stamps"]["original"]
    TM = lambda h: N(h)["decomposition"]["terms"]
    SH = lambda h: N(h)["decomposition"]["shares"]
    AN = lambda h: h["class_excluded"]["against_normalisation_only"]
    SM = lambda h: h["semantic_only"]
    RA = lambda h: SM(h)["recall_under_both_wordings"]["agent"]
    g = lambda i, kind, message, holds: {"id": i, "kind": kind, "message": message,
                                         "holds": holds}
    return [
        g("stamps_none_to_all", "cell_fact",
          "normalisation no longer takes the frozen rule from none to all reworded stamps",
          lambda h: SR(h)["defects"] > 0 and SR(h)["frozen_rule_fires_as_printed"] == 0
          and SR(h)["frozen_rule_fires_after_normalisation"] == SR(h)["defects"]),
        g("normalised_rule_is_tolerant_floor", "cell_fact",
          "the rule after normalisation no longer agrees with the tolerant floor",
          lambda h: SR(h)["defects"] > 0
          and SR(h)["after_normalisation_agrees_with_tolerant_floor"] == SR(h)["defects"]),
        g("original_stamps_untouched", "cell_fact",
          "the normalisation changes an original stamp, or the rule as printed "
          "disagrees with the frozen floor there",
          lambda h: SO(h)["defects"] > 0 and SO(h)["stamps_changed_by_normalisation"] == 0
          and SO(h)["as_printed_agrees_with_frozen_floor"] == SO(h)["defects"]),
        g("parser_term_excludes_zero", "interval_reading",
          "the parser term no longer excludes zero",
          lambda h: TM(h)["parser_term"]["decision"] == "supported_direction"),
        g("residual_unresolved_negative", "interval_reading",
          "the residual is no longer unresolved with a negative point",
          lambda h: TM(h)["residual"]["decision"] == "not_resolved"
          and TM(h)["residual"]["point"] < 0),
        g("parser_share_point_above_one", "point_or_bound",
          "the parser term is no longer larger than the registered margin",
          lambda h: SH(h)["parser_term_over_registered_margin"]["point"] > 1),
        g("parser_share_lower_end_above_half", "point_or_bound",
          "the parser term's share interval no longer sits above one half",
          lambda h: SH(h)["parser_term_over_registered_margin"]["ci95"][0] > 0.5),
        g("semantic_recall_term_positive", "interval_reading",
          "recall on the semantic classes is no longer positive in the residual",
          lambda h: TM(h)["residual_recall_semantic"]["decision"] == "supported_direction"),
        g("other_recall_term_against_agent", "interval_reading",
          "recall on the classes not reworded no longer goes against the agent",
          lambda h: TM(h)["residual_recall_other"]["decision"] == "opposite_direction"),
        g("semantic_over_parser_upper_end_below_one", "point_or_bound",
          "the semantic recall term is no longer smaller than the parser term",
          lambda h: SH(h)["semantic_recall_over_parser_term"]["ci95"][1] < 1),
        g("exclusion_equals_normalisation_every_world", "cell_fact",
          "class exclusion and normalisation no longer agree in every world",
          lambda h: AN(h)["n_worlds"] > 0 and AN(h)["n_worlds_equal"] == AN(h)["n_worlds"]),
        g("date_class_only_class_that_changes_reading", "cell_fact",
          "the date class is no longer the one class whose exclusion changes the reading",
          lambda h: h["class_excluded"][
              "classes_whose_exclusion_changes_the_registered_reading"] == [SURFACE]),
        g("semantic_slice_favours_agent", "interval_reading",
          "the semantic slice no longer favours the agent",
          lambda h: SM(h)["decision_by_interval"]["percentile"] == "supported_direction"),
        g("semantic_slice_every_interval", "interval_reading",
          "the semantic slice no longer favours the agent under each of the four intervals",
          lambda h: all(SM(h)["decision_by_interval"][k] == "supported_direction"
                        for k in SEM_INTERVALS)),
        g("floor_recovers_no_semantic_defect", "cell_fact",
          "the frozen floor recovers a reworded semantic defect",
          lambda h: SM(h)["accounting"]["terms"]["floor_recovered_exposure"]["point"] == 0),
        g("semantic_recall_by_exposure_lower", "interval_reading",
          "the agent's semantic recall by exposure is no longer lower under rewording",
          lambda h: RA(h)["exposure"]["change_reworded_minus_original"]["reading"]
          == "lower_under_rewording"),
        g("semantic_recall_by_count_point_lower", "point_or_bound",
          "the agent's semantic recall by count is no longer lower under rewording",
          lambda h: RA(h)["count"]["change_reworded_minus_original"]["point"] < 0),
    ]


GUARDS = _guard_table()


def guard_report(h: dict) -> list[dict]:
    """Every guard on one artifact: whether it holds, and when a field it reads is
    absent or malformed, which (the guard then does not hold)."""
    out = []
    for g in GUARDS:
        unreadable = None
        try:
            ok = g["holds"](h)
            if not isinstance(ok, bool):
                ok, unreadable = False, f"not a truth value: {type(ok).__name__}"
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
            ok, unreadable = False, f"{type(e).__name__}: {e}"
        out.append({"id": g["id"], "kind": g["kind"], "message": g["message"],
                    "holds": ok, "unreadable": unreadable})
    return out


def guards(h: dict) -> list[str]:
    """The directions `docs/DECISIONS.md` D150 states in words. A build that no longer
    gives them stops here, so the entry cannot stay in place over other numbers."""
    return [r["message"] + (f" (the field it reads is unreadable: {r['unreadable']})"
                            if r["unreadable"] else "")
            for r in guard_report(h) if not r["holds"]]


def guard_failure_text(report: list[dict]) -> str:
    """What a stopped build prints: each failing guard with its id and kind, then the route."""
    bad = [r for r in report if not r["holds"]]
    lines = ["prose guard: " + "; ".join(
        r["message"] + (f" (the field it reads is unreadable: {r['unreadable']})"
                        if r["unreadable"] else "") for r in bad)]
    lines += [f"  - {r['id']} [{r['kind']}: {GUARD_KINDS[r['kind']]}]" for r in bad]
    lines.append(GUARD_ROUTE)
    return "\n".join(lines)


def outputs() -> dict[Path, str]:
    text = P._json(analyse())
    h = json.loads(text)
    report = guard_report(h)
    if not all(r["holds"] for r in report):
        raise SystemExit(guard_failure_text(report))
    return {OUT: text, SUMMARY: summary_md(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    ap.add_argument("--no-guards", action="store_true",
                    help="print the summary and any guard failure; write nothing")
    a = ap.parse_args(argv)
    if a.no_guards:
        h = json.loads(P._json(analyse()))
        print(summary_md(h))
        print("guards:", guards(h))
        return 0
    outs = outputs()
    if a.check:
        stale = [H.rel(p) for p, s in outs.items() if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc h5 counterfactual: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {H.rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
