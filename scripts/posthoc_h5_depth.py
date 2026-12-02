"""POST HOC: the H5 cell taken apart by defect, and the date-format reading stress-tested.

    uv run python scripts/posthoc_h5_depth.py            # artifact, summary, tables, macros
    uv run python scripts/posthoc_h5_depth.py --check    # write nothing; fail if stale

Why this exists (docs/DECISIONS.md D121). D058 reported H5 by class and found the
registered margin on the date-format class; D065 measured a floor that parses the
new stamp; D086 matched the margin with a guess. Three questions were left that
the committed rows can answer and that no artifact asked:

  1. how much of the agent's gain on the semantic classes is *defects* and how
     much is *money*: the per-class rows give recall in counts, the contrast is
     in BRL, and the two need not agree;
  2. how firm the one remaining slice in the agent's favour is (the three
     semantic classes): which worlds and which class carry it, and what it
     reads when the agent's other false positives are charged to it;
  3. whether the explanation "the floor's pattern stops matching" survives the
     checks that could contradict it: the stamps themselves, the agent's recall
     under both wordings, the tolerant floor on the worlds that hold a date
     defect, and how many of the parser misses the registered reading needs.

What it is NOT. Nothing here is a registered reading and no registered number
changes. By PRE-REGISTRATION-V3.md s.9.4 every per-class contrast on this slice
is descriptive; the slices, the ledger and the swap curve were all chosen after
the registered result, D058, D065 and D086 were known. No episode is run and no
world is read: inputs are the committed episode rows, the committed post hoc
rows of D065, and the committed artifacts of D058 and D065.

One scoring path: every loss comes from `build_v2_tables._score_row`, every
interval from `build_v22_tables.paired_stats`, every reading from
`build_v22_registered.decide`. The per-defect ledger is asserted to add up to
the scored loss of every row it describes, and its class totals to
results/v22/h5_decomposition.json.

No number is typed here.
"""
from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import math
import re
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_depth.py"
SCHEMA = "malha-v22-posthoc-h5-depth-1"
DECISION = "D121"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_h5_depth"
OUT = OUT_DIR / "h5_depth.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
PT = REPO / "paper" / "tables"
TABLE_LEDGER = PT / "v22_h5_depth_ledger.tex"
TABLE_SWAP = PT / "v22_h5_depth_swap.tex"
MACROS = PT / "v22_h5_depth_macros.tex"
EPISODES = V22 / "episodes_v22.jsonl"
REGISTERED = V22 / "registered_analysis.json"
H5_ART = V22 / "h5_decomposition.json"
DATE_ROWS = V22 / "posthoc_date_floor" / "episodes_date_floor.jsonl"
DATE_ART = V22 / "posthoc_date_floor" / "date_floor_counterfactual.json"
ARMS_SRC = REPO / "src" / "malha" / "eval" / "arms.py"
ZERO = Decimal(0)

TOLERANT = "ocr_rules_book4_datetol"          # D065, post hoc
# the frozen floor's stamp pattern, quoted; `frozen_pattern()` requires this exact
# literal to be in the frozen source, which is read and never edited
FROZEN_STAMP_PATTERN = r"0[1-9]/01/(\d{4})"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


H = _load("build_v22_h5")
R = H.R
T = H.T
B = T.B
SURFACE, SEMANTIC, LEXICAL = H.SURFACE, H.SEMANTIC, H.LEXICAL
KINDS = ["surface_form", "semantic", "other"]


def frozen_pattern() -> re.Pattern:
    src = ARMS_SRC.read_text()
    assert f'_re.compile(r"{FROZEN_STAMP_PATTERN}")' in src, \
        "the stamp pattern quoted here is no longer the one in src/malha/eval/arms.py"
    return re.compile(FROZEN_STAMP_PATTERN)


def shape(s: str) -> str:
    """Character-class shape of a stamp: digits -> 9, letters -> A."""
    return re.sub(r"[^\W\d_]", "A", re.sub(r"\d", "9", s))


# ---------------------------------------------------------------------------
# per-defect ledger
# ---------------------------------------------------------------------------
def score(row: dict, rework: Decimal = ZERO):
    return B._score_row(row, T.PRIMARY_PROFILE, rework)


def ledger(cells: dict[str, dict[int, dict]]) -> list[dict]:
    """One entry per injected defect of the cell: class, exposure (the loss of
    missing that defect alone, primary profile), and which arm matched it.

    `cells` is arm -> seed -> row. Asserted: every arm's scored loss equals the
    exposure of the defects it did not match plus the rework price of its false
    positives, so the ledger is an exact account of the registered scoring."""
    arms = list(cells)
    seeds = sorted(cells[arms[0]])
    out = []
    for seed in seeds:
        base = cells[arms[0]][seed]
        matched = {}
        for arm in arms:
            r = cells[arm][seed]
            assert r["defects"] == base["defects"], (arm, seed)
            matched[arm] = set(score(r)[1]["matched_defects"])
        exposure = [score({**base, "defects": [d], "findings": []})[0]
                    for d in base["defects"]]
        for arm in arms:
            loss, s = score(cells[arm][seed], T.PRIMARY_REWORK)
            missed = sum((e for i, e in enumerate(exposure) if i not in matched[arm]), ZERO)
            assert loss == missed + T.PRIMARY_REWORK * s["fp"], (arm, seed, loss, missed)
        for i, d in enumerate(base["defects"]):
            out.append({"seed": seed, "index": i, "defect_class": d["defect_class"],
                        "kind": H.kind_of(d["defect_class"]), "exposure": exposure[i],
                        "found": {arm: i in matched[arm] for arm in arms}})
    return out


def subset_p_low(values: list[Decimal], k: int, observed: Decimal) -> dict | None:
    """Exact share of the size-k subsets whose total is at most `observed`."""
    n = len(values)
    if not 0 < k < n or math.comb(n, k) > 200_000:
        return None
    hits = sum(1 for c in itertools.combinations(values, k) if sum(c, ZERO) <= observed)
    return {"n_subsets": math.comb(n, k), "n_at_most_observed": hits,
            "share": hits / math.comb(n, k)}


def tally(entries: list[dict], floor: str, agent: str, n_worlds: int) -> dict:
    """Counts and exposure of a set of defects, for the floor and the agent."""
    exp = [e["exposure"] for e in entries]
    tot = sum(exp, ZERO)
    n = len(entries)
    out: dict = {"defects": n, "exposure_total": tot,
                 "exposure_per_world": tot / n_worlds,
                 "mean_exposure_per_defect": tot / n if n else None}
    for name, arm in (("floor", floor), ("agent", agent)):
        f = [e["exposure"] for e in entries if e["found"][arm]]
        m = [e["exposure"] for e in entries if not e["found"][arm]]
        out[name] = {
            "found": len(f), "found_exposure": sum(f, ZERO),
            "recall_by_count": len(f) / n if n else None,
            "recall_by_exposure": float(sum(f, ZERO) / tot) if tot else None,
            "mean_exposure_found": sum(f, ZERO) / len(f) if f else None,
            "mean_exposure_missed": sum(m, ZERO) / len(m) if m else None}
    gained = [e["exposure"] for e in entries if e["found"][agent] and not e["found"][floor]]
    lost = [e["exposure"] for e in entries if e["found"][floor] and not e["found"][agent]]
    out["agent_only"] = {"defects": len(gained), "exposure": sum(gained, ZERO)}
    out["floor_only"] = {"defects": len(lost), "exposure": sum(lost, ZERO)}
    out["net_defects_agent_minus_floor"] = len(gained) - len(lost)
    out["net_exposure_agent_minus_floor_per_world"] = \
        (sum(gained, ZERO) - sum(lost, ZERO)) / n_worlds
    return out


def by_class_and_kind(led: list[dict], floor: str, agent: str, n_worlds: int) -> dict:
    classes = sorted({e["defect_class"] for e in led})
    pc = {c: tally([e for e in led if e["defect_class"] == c], floor, agent, n_worlds)
          for c in classes}
    pk = {k: tally([e for e in led if e["kind"] == k], floor, agent, n_worlds) for k in KINDS}
    pk["all"] = tally(led, floor, agent, n_worlds)
    return {"per_class": pc, "per_kind": pk}


# ---------------------------------------------------------------------------
# paired contrasts on arbitrary world losses
# ---------------------------------------------------------------------------
KEEP = ("point", "ci95", "ci95_bca", "n_worlds", "n_b_cheaper", "n_a_cheaper", "n_tied",
        "sign_test_p", "perm_p", "decision")


def slim(c: dict) -> dict:
    return {k: c[k] for k in KEEP}


def paired(am: dict[int, Decimal], bm: dict[int, Decimal], strata: dict[int, str]) -> dict:
    st = T.paired_stats(am, bm, strata)
    assert st is not None
    n = st["n_worlds"]
    return {"point": st["point"], "ci95": st["ci95"], "ci95_bca": st["ci95_bca"], "n_worlds": n,
            "n_b_cheaper": st["n_positive"], "n_a_cheaper": st["n_negative"],
            "n_tied": n - st["n_nonzero"], "sign_test_p": st["sign_test_p"],
            "perm_p": st["perm_p"], "decision": R.decide("H5", st)}


# ---------------------------------------------------------------------------
def analyse() -> dict:
    by_pool = R.load_pool_rows(EPISODES)
    reg = json.loads(REGISTERED.read_text())
    hd = json.loads(H5_ART.read_text())
    da = json.loads(DATE_ART.read_text())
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

    def con(x, y, cls=None, sd=None, **kw):
        return slim(H.sliced_contrast(rows, x, y, noise, cls, sd, **kw))

    registered_again = con(a, b)
    assert abs(registered_again["point"] - p["point"]) < 1e-6
    assert registered_again["ci95"] == p["ci95"]

    # ---- 1. the ledger: one row per defect of the H5 cell --------------------------------
    led = ledger(cells)
    acct = by_class_and_kind(led, a, b, n_w)
    for cls, v in hd["per_class"].items():           # equals the committed by-class artifact
        if v["defects"]:
            t = acct["per_class"][cls]
            assert (t["defects"], t["floor"]["found"], t["agent"]["found"]) == \
                (v["defects"], v["tp_a"], v["tp_b"]), cls
            assert abs(float(t["net_exposure_agent_minus_floor_per_world"])
                       - v["exposure_recovered_by_b_over_a_per_world"]) < 1e-6, cls
    allk = acct["per_kind"]["all"]
    fp = {arm: sum(score(r)[1]["fp"] for r in cells[arm].values()) for arm in cells}
    fp_cost = T.PRIMARY_REWORK * (fp[a] - fp[b]) / n_w
    assert abs(float(allk["net_exposure_agent_minus_floor_per_world"] + fp_cost)
               - p["point"]) < 1e-6                  # recall term + FP term = registered H5

    def price_split(t: dict) -> dict:
        """agent-only exposure = defects gained x their mean exposure, and the same
        defects at the class's own mean exposure per defect."""
        g = t["agent_only"]
        return {"agent_only_defects": g["defects"],
                "mean_exposure_of_agent_only_defect":
                    g["exposure"] / g["defects"] if g["defects"] else None,
                "mean_exposure_of_a_defect_of_the_group": t["mean_exposure_per_defect"],
                "agent_only_exposure_per_world": g["exposure"] / n_w,
                "agent_only_exposure_per_world_at_group_mean":
                    t["mean_exposure_per_defect"] * g["defects"] / n_w
                    if g["defects"] else ZERO}

    sur, sem, _oth = (acct["per_kind"][k] for k in KINDS)
    count_vs_price = {
        "what": ("the same gain counted in defects and in BRL. agent_only = defects the "
                 "agent matched and the frozen floor did not; floor_only = the reverse"),
        "by_kind": {k: price_split(acct["per_kind"][k]) for k in KINDS},
        "by_semantic_class": {c: price_split(acct["per_class"][c]) for c in SEMANTIC},
        "net_defects": {k: acct["per_kind"][k]["net_defects_agent_minus_floor"] for k in KINDS},
        "net_exposure_per_world": {k: acct["per_kind"][k]["net_exposure_agent_minus_floor_per_world"]
                                   for k in KINDS},
        "false_positive_term_per_world": fp_cost,
        "false_positives": {"floor": fp[a], "agent": fp[b]},
        "semantic_to_date_ratio": {
            "in_defects_gained": sem["agent_only"]["defects"] / sur["agent_only"]["defects"],
            "in_exposure_gained": float(sem["agent_only"]["exposure"]
                                        / sur["agent_only"]["exposure"])},
    }
    # within a class: are the defects the agent found the cheap ones?
    within = {}
    for cls in SEMANTIC:
        es = sorted((e for e in led if e["defect_class"] == cls), key=lambda e: e["exposure"])
        vals = [e["exposure"] for e in es]
        found = [e["exposure"] for e in es if e["found"][b]]
        within[cls] = {
            "defects": len(es), "agent_found": len(found),
            "ranks_of_found_by_exposure_ascending":
                [i + 1 for i, e in enumerate(es) if e["found"][b]],
            "found_exposure": sum(found, ZERO),
            "exact_share_of_equal_size_subsets_with_exposure_at_most_found":
                subset_p_low(vals, len(found), sum(found, ZERO))}

    # ---- 2. the semantic slice, stress-tested -------------------------------------------
    semset = set(SEMANTIC)
    sem_base = con(a, b, semset)
    ref = hd["contrasts"]["semantic_classes_only"]
    assert abs(sem_base["point"] - ref["point"]) < 1e-6 and sem_base["ci95"] == ref["ci95"]
    loo = {s: con(a, b, semset, set(seeds) - {s}) for s in seeds}
    zero_in = sorted(s for s, c in loo.items() if c["decision"] != sem_base["decision"])
    by_class = {c: con(a, b, {c}) for c in SEMANTIC}
    drop_class = {c: con(a, b, semset - {c}) for c in SEMANTIC}
    grid = {f"{prof}_r{rw}": con(a, b, semset, profile=prof, rework=rw)
            for prof in T.PROFILES for rw in T.REWORKS}
    strict = con(a, b, semset, mode=reg["robustness_scorer_mode"])

    # the slice charges only false positives that name a semantic class; an agent
    # cannot be run with its other false positives switched off, so charge them all
    def sem_plus_all_fp(arm: str, rework: Decimal) -> dict[int, Decimal]:
        out = {}
        for s in seeds:
            r = cells[arm][s]
            miss, _ = B._score_row(r, T.PRIMARY_PROFILE, ZERO, class_filter=semset)
            out[s] = miss + rework * score(r)[1]["fp"]
        return out

    all_fp = {f"r{rw}": paired(sem_plus_all_fp(a, rw), sem_plus_all_fp(b, rw), strata)
              for rw in T.REWORKS}
    wm = B.world_means([r for arm in (a, b) for r in cells[arm].values()],
                       T.PRIMARY_PROFILE, T.PRIMARY_REWORK, class_filter=semset)
    dw = {s: wm[f"{a}|{noise}"][s] - wm[f"{b}|{noise}"][s] for s in seeds}
    pos = sorted((x for x in dw.values() if x > 0), reverse=True)
    semantic_stress = {
        "what": ("the three semantic classes only: defects and findings of other classes "
                 "removed from both arms (the slice of D058), then perturbed"),
        "base": sem_base,
        "leave_one_world_out": {
            "n": len(loo),
            "point_range": [min(c["point"] for c in loo.values()),
                            max(c["point"] for c in loo.values())],
            "ci95_low_range": [min(c["ci95"][0] for c in loo.values()),
                               max(c["ci95"][0] for c in loo.values())],
            "worlds_whose_removal_changes_the_reading": zero_in,
            "decisions": H.Counter(c["decision"] for c in loo.values())},
        "world_deltas": {
            "n_agent_cheaper": sum(x > 0 for x in dw.values()),
            "n_floor_cheaper": sum(x < 0 for x in dw.values()),
            "n_tied": sum(x == 0 for x in dw.values()),
            "sum_positive": sum(pos, ZERO), "sum_negative": sum((x for x in dw.values() if x < 0), ZERO),
            "largest_positive_worlds": [{"seed": s, "delta": dw[s]} for s in
                                        sorted(seeds, key=lambda s: -dw[s])[:3]],
            "share_of_positive_sum_in_top_3": float(sum(pos[:3], ZERO) / sum(pos, ZERO))},
        "one_class_at_a_time": by_class,
        "without_one_class": drop_class,
        "price_grid": grid,
        "grid_decisions": H.Counter(g["decision"] for g in grid.values()),
        "strict_cap3": strict,
        "with_every_false_positive_charged": {
            "what": ("semantic misses of each arm plus the rework price of ALL its false "
                     "positives, whatever class they name; neutral profile"),
            **all_fp},
    }

    # ---- 3. the regex reading, and what could contradict it ------------------------------
    pat = frozen_pattern()
    crow = by_pool[comp["pool"]]
    ccells = {arm: cell(crow, arm, comp["noise"]) for arm in (a, b)}
    cled = ledger(ccells)
    cacct = by_class_and_kind(cled, a, b, len(ccells[a]))
    for cls, v in hd["companion_cell_per_class"]["per_class"].items():
        t = cacct["per_class"][cls]
        assert (t["defects"], t["floor"]["found"], t["agent"]["found"]) == \
            (v["defects"], v["tp_a"], v["tp_b"]), cls

    def stamps(cs: dict[int, dict]) -> dict:
        st = [d["params"]["delivery_stamp"] for s in sorted(cs) for d in cs[s]["defects"]
              if d["defect_class"] == SURFACE]
        return {"defects": len(st),
                "stamps_the_frozen_pattern_matches": sum(bool(pat.search(x)) for x in st),
                "shapes": H.Counter(shape(x) for x in st)}

    def rec(acc: dict, key: str) -> dict:
        t = acc["per_kind"].get(key) or acc["per_class"][key]
        return {"defects": t["defects"],
                **{who: {"found": t[who]["found"], "recall_by_count": t[who]["recall_by_count"],
                         "recall_by_exposure": t[who]["recall_by_exposure"]}
                   for who in ("floor", "agent")}}

    wording = {
        "what": ("recall of the frozen floor and of the agent on the reworded classes, "
                 "original wording (companion cell) against reworded (H5 cell). Different "
                 "worlds and a different class mix: descriptive, unpaired, no interval"),
        "original": {"pool": comp["pool"], "noise": comp["noise"], "n_worlds": len(ccells[a]),
                     **{k: rec(cacct, k) for k in ("surface_form", "semantic", *LEXICAL)}},
        "reworded": {"pool": pool, "noise": noise, "n_worlds": n_w,
                     **{k: rec(acct, k) for k in ("surface_form", "semantic", *LEXICAL)}},
    }

    with_date = {e["seed"] for e in led if e["defect_class"] == SURFACE}
    without_date = set(seeds) - with_date
    assert sorted(with_date) == hd["contrasts"]["worlds_with_surface_form_defect"]["seeds"]

    # swap curve: the floor's loss is the tolerant floor's in k of the date-defect worlds
    full = lambda arm: {s: score(cells[arm][s], T.PRIMARY_REWORK)[0] for s in seeds}
    fa, ft, fb = full(a), full(TOLERANT), full(b)
    gain = {s: fa[s] - ft[s] for s in seeds}
    date_exp = {s: sum((e["exposure"] for e in led
                        if e["seed"] == s and e["defect_class"] == SURFACE), ZERO) for s in seeds}
    assert gain == date_exp, "the tolerant floor differs from the frozen one by the date defects only"
    order_hi = sorted(with_date, key=lambda s: (-gain[s], s))    # least favourable to H5 first
    order_lo = sorted(with_date, key=lambda s: (gain[s], s))     # most favourable first

    def swapped(order: list[int], k: int) -> dict:
        sw = set(order[:k])
        return paired({s: ft[s] if s in sw else fa[s] for s in seeds}, fb, strata)

    curve = []
    for k in range(len(with_date) + 1):
        curve.append({"k": k,
                      "largest_exposure_first": swapped(order_hi, k),
                      "smallest_exposure_first": swapped(order_lo, k),
                      "mean_point_over_all_subsets":
                          float(sum(fa.values(), ZERO) / n_w - sum(fb.values(), ZERO) / n_w
                                - sum(gain.values(), ZERO) * k / len(with_date) / n_w)})
    assert curve[0]["largest_exposure_first"]["ci95"] == p["ci95"]
    tol_all = da["variants"][TOLERANT]["contrasts_vs_agent"]["all_classes"]
    assert curve[-1]["largest_exposure_first"]["ci95"] == tol_all["ci95"]

    def first_k(key: str, test) -> int | None:
        return next((c["k"] for c in curve if test(c[key])), None)

    not_sup = lambda c: c["decision"] != "supported_direction"
    swap = {
        "what": ("the frozen floor's loss is replaced by the D065 tolerant floor's in k of the "
                 "worlds that hold a date-format defect (one defect per such world); k = 0 is "
                 "the registered H5, k = all is D065. The two orders bracket the point of every "
                 "subset of size k; the intervals and readings are those of the two orders"),
        "n_date_worlds": len(with_date), "curve": curve,
        "first_k_not_supported": {
            "largest_exposure_first": first_k("largest_exposure_first", not_sup),
            "smallest_exposure_first": first_k("smallest_exposure_first", not_sup)},
        "first_k_point_not_positive": {
            "largest_exposure_first": first_k("largest_exposure_first", lambda c: c["point"] <= 0),
            "smallest_exposure_first": first_k("smallest_exposure_first", lambda c: c["point"] <= 0)},
    }

    dv = da["variants"][TOLERANT]
    regex = {
        "reading_under_test": ("the registered margin exists because the frozen floor's stamp "
                               "pattern does not match the reworded date format, not because "
                               "the agent reads delivery stamps better than a rule can"),
        "frozen_pattern": {"pattern": FROZEN_STAMP_PATTERN, "source": "src/malha/eval/arms.py",
                           "quoted_literal_found_in_source": True},
        "stamps_of_the_injected_defects": {"original": stamps(ccells[a]),
                                           "reworded": stamps(cells[a])},
        "recall_under_both_wordings": wording,
        "tolerant_floor_from_d065": {
            "source": H.rel(DATE_ART),
            "findings_added_on_h5_cell": dv["n_added_findings"],
            "class_false_positives": dv["date_class"]["date_tolerant_floor"]["fp"],
            "original_wording_worlds_with_identical_findings":
                da["original_wording_pool_no_regression"][TOLERANT]["worlds_with_identical_findings"],
            "original_wording_worlds": da["original_wording_pool_no_regression"]["n_worlds"]},
        "tolerant_floor_vs_agent_by_world_split": {
            "worlds_with_date_defect": con(TOLERANT, b, None, with_date),
            "worlds_without_date_defect": con(TOLERANT, b, None, without_date),
            "frozen_floor_same_split": {
                k: {x: hd["contrasts"][f"worlds_{k}_surface_form_defect"][x]
                    for x in ("point", "ci95", "decision", "n_worlds")}
                for k in ("with", "without")}},
        "swap_curve": swap,
    }

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": f"docs/DECISIONS.md {DECISION}",
        "not_a_registered_reading": (
            "H5 as registered is unchanged (registered_analysis.json). Every slice, the ledger "
            "and the swap curve were chosen after the registered result, D058, D065 and D086 "
            "were known; per-class contrasts on this slice are descriptive "
            "(PRE-REGISTRATION-V3.md s.9.4)."),
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in (("episodes", EPISODES), ("registered_analysis", REGISTERED),
                                      ("h5_decomposition", H5_ART), ("date_floor_rows", DATE_ROWS),
                                      ("date_floor_counterfactual", DATE_ART))},
        "cell": {"pool": pool, "noise": noise, "n_worlds": n_w, "floor": a, "agent": b,
                 "tolerant_floor": TOLERANT, "profile": T.PRIMARY_PROFILE,
                 "fp_rework_brl": str(T.PRIMARY_REWORK), "scorer_mode": "permissive",
                 "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES}},
        "convention": ("Delta = EL(a) - EL(b), BRL per world, a the floor and b the agent: "
                       "positive means the agent is cheaper. Exposure of a defect = the loss of "
                       "missing it alone under the primary profile"),
        "registered_h5": {**registered_again, "status": "registered (H5)"},
        "ledger": {"n_defects": len(led),
                   "checks": [("every arm's scored loss = exposure of its unmatched defects + "
                              "rework price x its false positives, in every world"),
                              "class counts and recovered exposure equal h5_decomposition.json",
                              "recall term + false-positive term = the registered H5 point"],
                   "entries": led, **acct},
        "count_vs_price": count_vs_price,
        "within_class_exposure_of_found_defects": {
            "what": ("for each semantic class, where the defects the agent found sit when the "
                     "class's defects are ordered by exposure, and the exact share of subsets of "
                     "the same size whose exposure is at most theirs. Descriptive; three looks"),
            "per_class": within},
        "semantic_slice_stress": semantic_stress,
        "regex_reading_stress": regex,
        "limits": [
            "post hoc: every slice was chosen after the registered result and D058/D065/D086",
            "one cell, clean scans, one agent arm, one episode per world, 30 worlds",
            "the tolerant floor of D065 was written knowing the stamp format",
            "the wording comparison is across different worlds and class mixes, unpaired",
            "exposure is the registered price of a miss; a count is not a registered endpoint",
            "false positives were not audited by hand (D064, D116)"],
    }


def _json(h: dict) -> str:
    def enc(o):
        if isinstance(o, Decimal):
            return str(o)
        raise TypeError(type(o))
    return json.dumps(h, indent=1, sort_keys=True, default=enc) + "\n"


# ---------------------------------------------------------------------------
# rendering (reads the artifact as written: strings for Decimals)
# ---------------------------------------------------------------------------
def _f(x, sign: bool = True) -> str:
    return f"{float(x):+,.0f}" if sign else f"{float(x):,.0f}"


def _ci(c: dict) -> str:
    return f"{_f(c['point'])} [{_f(c['ci95'][0])}, {_f(c['ci95'][1])}]"


def _pct(x) -> str:
    return f"{100 * float(x):.0f}%"


def _dec(s: str) -> str:
    return s.replace("_", " ")


def _tn(x, sign: bool = True) -> str:
    return _f(x, sign).replace("-", "$-$").replace(",", "{,}")


def _tci(c: dict) -> str:
    return f"[{_tn(c['ci95'][0])}, {_tn(c['ci95'][1])}]"


def _tpct(x) -> str:
    return f"{100 * float(x):.0f}"


CLASS_LABEL = {"scan_cutoff_delivery": "date format", "scan_personal_expense": "semantic",
               "scan_ineligible_credit_desc": "semantic", "expense_personal_mixed": "semantic"}


def summary_md(h: dict) -> str:
    led, cp = h["ledger"], h["count_vs_price"]
    pk, pc = led["per_kind"], led["per_class"]
    ss, rx = h["semantic_slice_stress"], h["regex_reading_stress"]
    wi = h["within_class_exposure_of_found_defects"]["per_class"]
    sw = rx["swap_curve"]
    n = h["cell"]["n_worlds"]
    reg = h["registered_h5"]

    def row(label, t):
        ag = t["agent"]
        return (f"| {label} | {t['defects']} | {_f(t['mean_exposure_per_defect'], False)} | "
                f"{t['floor']['found']} | {ag['found']} | {_pct(ag['recall_by_count'])} | "
                f"{_pct(ag['recall_by_exposure'])} | "
                f"{_f(ag['mean_exposure_found'], False) if ag['mean_exposure_found'] else '--'} | "
                f"{_f(ag['mean_exposure_missed'], False) if ag['mean_exposure_missed'] else '--'} | "
                f"{t['net_defects_agent_minus_floor']:+d} | "
                f"{_f(t['net_exposure_agent_minus_floor_per_world'])} |")

    L = [
        f"# POST HOC — the H5 cell by defect, and the date-format reading stress-tested ({DECISION})",
        "",
        (f"Generated by `{SCRIPT}` from `{h['inputs']['episodes']['path']}`, "
         f"`{h['inputs']['date_floor_rows']['path']}` and the committed artifacts of D058 and "
         f"D065. Not a registered reading: {h['not_a_registered_reading']}"),
        "",
        (f"Cell: `{h['cell']['pool']}`, {h['cell']['noise']} scans, {n} worlds, floor "
         f"`{h['cell']['floor']}`, agent `{h['cell']['agent']}`. Registered H5: {_ci(reg)}, "
         f"{reg['decision']}. Delta = EL(floor) - EL(agent), BRL per world; positive means the "
         "agent is cheaper. Exposure of a defect = the loss of missing it alone."),
        "",
        "## 1. The same gain in defects and in BRL",
        "",
        ("| defects | n | mean exposure per defect | floor found | agent found | agent recall, "
         "count | agent recall, exposure | mean exposure, found by agent | mean exposure, missed "
         "by agent | net defects, agent - floor | net exposure per world |"),
        "|---|---|---|---|---|---|---|---|---|---|---|",
        row(f"`{SURFACE}` (date format)", pc[SURFACE]),
        *[row(f"`{c}` (semantic)", pc[c]) for c in SEMANTIC],
        row("semantic classes, total", pk["semantic"]),
        row("classes that were not reworded", pk["other"]),
        row("all classes", pk["all"]),
        "",
        (f"- Ledger: {led['n_defects']} defects; in every world and for each of the three arms the "
         "scored loss equals the exposure of the unmatched defects plus the rework price of the "
         "false positives. Recall term plus false-positive term "
         f"({_f(cp['false_positive_term_per_world'])} per world; false positives: floor "
         f"{cp['false_positives']['floor']}, agent {cp['false_positives']['agent']}) is the "
         "registered point."),
        (f"- Defects only the agent found: date format {cp['by_kind']['surface_form']['agent_only_defects']}, "
         f"semantic {cp['by_kind']['semantic']['agent_only_defects']}. The semantic gain is "
         f"{cp['semantic_to_date_ratio']['in_defects_gained']:.2f} times the date-format gain in "
         f"defects and {cp['semantic_to_date_ratio']['in_exposure_gained']:.2f} times in exposure."),
        (f"- A semantic defect the agent found carries "
         f"{_f(cp['by_kind']['semantic']['mean_exposure_of_agent_only_defect'], False)} BRL on "
         f"average; a semantic defect of the slice carries "
         f"{_f(cp['by_kind']['semantic']['mean_exposure_of_a_defect_of_the_group'], False)}. "
         "Priced at the group mean, the same count would be worth "
         f"{_f(cp['by_kind']['semantic']['agent_only_exposure_per_world_at_group_mean'])} per world "
         f"instead of {_f(cp['by_kind']['semantic']['agent_only_exposure_per_world'])}."),
        "",
        "Within each semantic class, where the found defects sit by exposure (1 = smallest):",
        "",
        "| class | found | ranks of the found defects | subsets of that size with exposure at most theirs |",
        "|---|---|---|---|",
    ]
    for c in SEMANTIC:
        w = wi[c]
        e = w["exact_share_of_equal_size_subsets_with_exposure_at_most_found"]
        ranks = w["ranks_of_found_by_exposure_ascending"]
        rk = ", ".join(map(str, ranks)) if len(ranks) <= 6 else \
            f"all but {sorted(set(range(1, w['defects'] + 1)) - set(ranks))}"
        L.append(f"| `{c}` | {w['agent_found']}/{w['defects']} | {rk} | "
                 + (f"{e['n_at_most_observed']} of {e['n_subsets']} ({e['share']:.3f})" if e else "--")
                 + " |")
    lo, wd = ss["leave_one_world_out"], ss["world_deltas"]
    fpc = ss["with_every_false_positive_charged"]
    L += [
        "",
        "## 2. The semantic slice, perturbed",
        "",
        (f"- Base (D058): {_ci(ss['base'])}, {ss['base']['decision']}; agent cheaper in "
        f"{wd['n_agent_cheaper']} worlds, floor in {wd['n_floor_cheaper']}, {wd['n_tied']} tied."),
        (f"- Leave one world out ({lo['n']} deletions): point from {_f(lo['point_range'][0])} to "
         f"{_f(lo['point_range'][1])}; lower interval end from {_f(lo['ci95_low_range'][0])} to "
         f"{_f(lo['ci95_low_range'][1])}; deletions that change the reading: "
         f"{len(lo['worlds_whose_removal_changes_the_reading'])}"
         + (f" (seeds {lo['worlds_whose_removal_changes_the_reading']})"
            if lo["worlds_whose_removal_changes_the_reading"] else "") + "."),
        (f"- The three worlds with the largest agent lead (seeds "
         f"{[w['seed'] for w in wd['largest_positive_worlds']]}) hold "
         f"{_pct(wd['share_of_positive_sum_in_top_3'])} of the sum of the agent's leads."),
        "- One class at a time: " + "; ".join(
            f"`{c}` {_ci(v)} ({v['decision']})" for c, v in ss["one_class_at_a_time"].items()) + ".",
        "- Without one class: " + "; ".join(
            f"without `{c}` {_ci(v)} ({v['decision']})"
            for c, v in ss["without_one_class"].items()) + ".",
        (f"- Registered price cells: {dict(ss['grid_decisions'])}; strict citation reading "
        f"(`strict_cap3`): {_ci(ss['strict_cap3'])} ({ss['strict_cap3']['decision']})."),
        "- With every false positive of each arm charged to the slice, not only those naming a "
        "semantic class: " + "; ".join(
            f"at R${k[1:]} {_ci(v)} ({v['decision']})"
            for k, v in sorted(fpc.items(), key=lambda kv: (len(kv[0]), kv[0])) if k != "what") + ".",
        "",
        "## 3. The reading \"the floor's pattern stops matching\", and what could contradict it",
        "",
    ]
    so, sr = (rx["stamps_of_the_injected_defects"][k] for k in ("original", "reworded"))
    w = rx["recall_under_both_wordings"]
    wo, wr = w["original"], w["reworded"]
    td = rx["tolerant_floor_from_d065"]
    sp = rx["tolerant_floor_vs_agent_by_world_split"]

    def rc(x, who):
        return f"{x[who]['found']}/{x['defects']}"
    L += [
        (f"- Stamps of the injected date defects, read from the committed rows: the frozen pattern "
         f"`{rx['frozen_pattern']['pattern']}` matches {so['stamps_the_frozen_pattern_matches']} of "
         f"{so['defects']} in the original wording (shapes {dict(so['shapes'])}) and "
         f"{sr['stamps_the_frozen_pattern_matches']} of {sr['defects']} in the reworded slice "
         f"(shapes {dict(sr['shapes'])})."),
        (f"- Tolerant floor (D065, copied): {td['findings_added_on_h5_cell']} findings added, "
         f"{td['class_false_positives']} false positives of the class, identical findings in "
         f"{td['original_wording_worlds_with_identical_findings']} of {td['original_wording_worlds']} "
         "original-wording worlds."),
        "",
        ("| class | floor, original | floor, reworded | agent, original | agent, reworded | "
        "agent recall by exposure, original | agent recall by exposure, reworded |"),
        "|---|---|---|---|---|---|---|",
    ]
    for k in ("surface_form", "semantic", *LEXICAL):
        lab = {"surface_form": "date format", "semantic": "semantic classes, total"}.get(k, f"`{k}`")
        L.append(f"| {lab} | {rc(wo[k], 'floor')} | {rc(wr[k], 'floor')} | {rc(wo[k], 'agent')} | "
                 f"{rc(wr[k], 'agent')} | {_pct(wo[k]['agent']['recall_by_exposure'])} | "
                 f"{_pct(wr[k]['agent']['recall_by_exposure'])} |")
    L += [
        "",
        (f"(original: `{wo['pool']}`, {wo['n_worlds']} worlds; reworded: `{wr['pool']}`, "
        f"{wr['n_worlds']} worlds; different worlds, unpaired, descriptive.)"),
        "",
        (f"- Tolerant floor against the agent, worlds with a date defect: "
         f"{_ci(sp['worlds_with_date_defect'])} ({sp['worlds_with_date_defect']['decision']}, "
         f"{sp['worlds_with_date_defect']['n_worlds']} worlds); worlds without: "
         f"{_ci(sp['worlds_without_date_defect'])} ({sp['worlds_without_date_defect']['decision']}). "
         f"Frozen floor, same split (D058): {_ci(sp['frozen_floor_same_split']['with'])} and "
         f"{_ci(sp['frozen_floor_same_split']['without'])}."),
        (f"- Swap curve: with the tolerant floor's loss in k of the {sw['n_date_worlds']} date-defect "
         f"worlds, the registered reading is first lost at k = "
         f"{sw['first_k_not_supported']['largest_exposure_first']} when the largest exposures are "
         f"swapped first and at k = {sw['first_k_not_supported']['smallest_exposure_first']} when the "
         "smallest are; the point is first at or below zero at k = "
         f"{sw['first_k_point_not_positive']['largest_exposure_first']} and "
         f"{sw['first_k_point_not_positive']['smallest_exposure_first']}."),
        "",
        "| k | largest exposure first | reading | smallest exposure first | reading | mean point over all subsets |",
        "|---|---|---|---|---|---|",
        *[f"| {c['k']} | {_ci(c['largest_exposure_first'])} | {c['largest_exposure_first']['decision']} | "
          f"{_ci(c['smallest_exposure_first'])} | {c['smallest_exposure_first']['decision']} | "
          f"{_f(c['mean_point_over_all_subsets'])} |" for c in sw["curve"]],
        "",
        "Limits:",
        *[f"- {x}" for x in h["limits"]],
        "",
    ]
    return "\n".join(L)


def _header(artifact: Path, note: str) -> str:
    return (f"% auto-generated by {SCRIPT} from {H.rel(artifact)} — do not hand-edit "
            f"({note}; all post hoc, {DECISION})")


def ledger_tex(h: dict) -> str:
    pk, pc = h["ledger"]["per_kind"], h["ledger"]["per_class"]

    def row(label, t):
        ag = t["agent"]
        return [label, str(t["defects"]), _tn(t["mean_exposure_per_defect"], False),
                f"{t['floor']['found']}/{t['defects']}", f"{ag['found']}/{t['defects']}",
                _tpct(ag["recall_by_count"]), _tpct(ag["recall_by_exposure"]),
                _tn(ag["mean_exposure_found"], False) if ag["mean_exposure_found"] else "--",
                _tn(ag["mean_exposure_missed"], False) if ag["mean_exposure_missed"] else "--",
                f"{t['net_defects_agent_minus_floor']:+d}".replace("-", "$-$"),
                _tn(t["net_exposure_agent_minus_floor_per_world"])]

    body = [row(f"{T.tt(SURFACE)} (date format)", pc[SURFACE])]
    body += [row(T.tt(c), pc[c]) for c in SEMANTIC]
    body += [row("\\emph{semantic classes, total}", pk["semantic"]),
             row("\\emph{classes that were not reworded}", pk["other"]),
             row("\\textbf{all classes}", pk["all"])]
    head = ["defects", "n", "exposure per defect", "floor found", "agent found",
            "agent recall, count (\\%)", "agent recall, exposure (\\%)",
            "exposure per defect, found", "exposure per defect, missed",
            "net defects", "net exposure per world"]
    lines = [_header(OUT, "exposure = loss of missing the defect alone, BRL; net = agent minus floor"),
             "\\begin{tabular}{lrrrrrrrrrr}", "\\toprule", " & ".join(head) + " \\\\", "\\midrule"]
    lines += [" & ".join(r) + " \\\\" for r in body]
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def swap_tex(h: dict) -> str:
    sw = h["regex_reading_stress"]["swap_curve"]
    head = ["date-defect worlds scored with the tolerant floor",
            "largest exposure first: $\\Delta$EL [95\\% CI]", "reading",
            "smallest exposure first: $\\Delta$EL [95\\% CI]", "reading",
            "mean point, all subsets"]
    body = []
    for c in sw["curve"]:
        hi, lo = c["largest_exposure_first"], c["smallest_exposure_first"]
        tag = " (registered H5)" if c["k"] == 0 else \
            " (D065)" if c["k"] == sw["n_date_worlds"] else ""
        body.append([f"{c['k']}{tag}", f"{_tn(hi['point'])} {_tci(hi)}", _dec(hi["decision"]),
                     f"{_tn(lo['point'])} {_tci(lo)}", _dec(lo["decision"]),
                     _tn(c["mean_point_over_all_subsets"])])
    lines = [_header(OUT, "Delta = EL(floor) - EL(agent), BRL per world; only the first row is registered"),
             "\\begin{tabular}{lrlrlr}", "\\toprule", " & ".join(head) + " \\\\", "\\midrule"]
    lines += [" & ".join(r) + " \\\\" for r in body]
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def macros_tex(h: dict) -> str:
    led, cp = h["ledger"], h["count_vs_price"]
    pk, pc = led["per_kind"], led["per_class"]
    ss, rx = h["semantic_slice_stress"], h["regex_reading_stress"]
    wi = h["within_class_exposure_of_found_defects"]["per_class"]
    sw, w = rx["swap_curve"], rx["recall_under_both_wordings"]
    so, sr = (rx["stamps_of_the_injected_defects"][k] for k in ("original", "reworded"))
    sp = rx["tolerant_floor_vs_agent_by_world_split"]
    lo, wd, fpc = ss["leave_one_world_out"], ss["world_deltas"], ss["with_every_false_positive_charged"]
    sem, sur = pk["semantic"], pk["surface_form"]
    mixed = wi["expense_personal_mixed"]
    me = mixed["exact_share_of_equal_size_subsets_with_exposure_at_most_found"]
    low, high = (f"r{rw}" for rw in T.REWORKS)
    mm = {
        "Defects": led["n_defects"],
        "SemN": sem["defects"], "SemFound": sem["agent"]["found"],
        "SemRecallCount": _tpct(sem["agent"]["recall_by_count"]),
        "SemRecallExposure": _tpct(sem["agent"]["recall_by_exposure"]),
        "SemMeanExposure": _tn(sem["mean_exposure_per_defect"], False),
        "SemMeanFound": _tn(sem["agent"]["mean_exposure_found"], False),
        "SemMeanMissed": _tn(sem["agent"]["mean_exposure_missed"], False),
        "SemGain": _tn(sem["net_exposure_agent_minus_floor_per_world"]),
        "SemGainAtMean": _tn(cp["by_kind"]["semantic"]["agent_only_exposure_per_world_at_group_mean"]),
        "DateFound": sur["agent"]["found"], "DateN": sur["defects"],
        "DateMeanExposure": _tn(sur["mean_exposure_per_defect"], False),
        "DateGain": _tn(sur["net_exposure_agent_minus_floor_per_world"]),
        "RatioDefects": f"{cp['semantic_to_date_ratio']['in_defects_gained']:.2f}",
        "RatioExposure": f"{cp['semantic_to_date_ratio']['in_exposure_gained']:.2f}",
        "RcptRecallExposure": _tpct(pc["scan_personal_expense"]["agent"]["recall_by_exposure"]),
        "RcptMeanExposure": _tn(pc["scan_personal_expense"]["mean_exposure_per_defect"], False),
        "DanfeRecallExposure": _tpct(pc["scan_ineligible_credit_desc"]["agent"]["recall_by_exposure"]),
        "DanfeMeanExposure": _tn(pc["scan_ineligible_credit_desc"]["mean_exposure_per_defect"], False),
        "MixedRecallExposure": _tpct(pc["expense_personal_mixed"]["agent"]["recall_by_exposure"]),
        "MixedMeanExposure": _tn(pc["expense_personal_mixed"]["mean_exposure_per_defect"], False),
        "MixedFound": mixed["agent_found"], "MixedN": mixed["defects"],
        "MixedSubsetsLow": me["n_at_most_observed"], "MixedSubsets": me["n_subsets"],
        "LooN": lo["n"],
        "LooPointLo": _tn(lo["point_range"][0]), "LooPointHi": _tn(lo["point_range"][1]),
        "LooCiLo": _tn(lo["ci95_low_range"][0]), "LooCiHi": _tn(lo["ci95_low_range"][1]),
        "LooChanged": len(lo["worlds_whose_removal_changes_the_reading"]),
        "SemAgentWorlds": wd["n_agent_cheaper"], "SemFloorWorlds": wd["n_floor_cheaper"],
        "SemTiedWorlds": wd["n_tied"],
        "SemTopThreePct": _tpct(wd["share_of_positive_sum_in_top_3"]),
        "SemGridSupported": ss["grid_decisions"].get("supported_direction", 0),
        "SemGridUnresolved": ss["grid_decisions"].get("not_resolved", 0),
        "SemGridOpposite": ss["grid_decisions"].get("opposite_direction", 0),
        "SemAllFPDelta": _tn(fpc[low]["point"]), "SemAllFPCI": _tci(fpc[low]),
        "SemAllFPVerdict": _dec(fpc[low]["decision"]),
        "SemAllFPHighDelta": _tn(fpc[high]["point"]), "SemAllFPHighCI": _tci(fpc[high]),
        "SemAllFPHighVerdict": _dec(fpc[high]["decision"]),
        "SemNoDanfeDelta": _tn(ss["without_one_class"]["scan_ineligible_credit_desc"]["point"]),
        "SemNoDanfeCI": _tci(ss["without_one_class"]["scan_ineligible_credit_desc"]),
        "SemNoDanfeVerdict": _dec(ss["without_one_class"]["scan_ineligible_credit_desc"]["decision"]),
        "DanfeOnlyDelta": _tn(ss["one_class_at_a_time"]["scan_ineligible_credit_desc"]["point"]),
        "DanfeOnlyCI": _tci(ss["one_class_at_a_time"]["scan_ineligible_credit_desc"]),
        "StampOrigMatch": so["stamps_the_frozen_pattern_matches"], "StampOrigN": so["defects"],
        "StampNewMatch": sr["stamps_the_frozen_pattern_matches"], "StampNewN": sr["defects"],
        "OrigSemFound": w["original"]["semantic"]["agent"]["found"],
        "OrigSemN": w["original"]["semantic"]["defects"],
        "OrigSemRecallCount": _tpct(w["original"]["semantic"]["agent"]["recall_by_count"]),
        "OrigSemRecallExposure": _tpct(w["original"]["semantic"]["agent"]["recall_by_exposure"]),
        "OrigMixedFound": w["original"]["expense_personal_mixed"]["agent"]["found"],
        "OrigMixedN": w["original"]["expense_personal_mixed"]["defects"],
        "OrigN": w["original"]["n_worlds"],
        "TolWithDelta": _tn(sp["worlds_with_date_defect"]["point"]),
        "TolWithCI": _tci(sp["worlds_with_date_defect"]),
        "TolWithVerdict": _dec(sp["worlds_with_date_defect"]["decision"]),
        "TolWithoutDelta": _tn(sp["worlds_without_date_defect"]["point"]),
        "TolWithoutCI": _tci(sp["worlds_without_date_defect"]),
        "TolWithoutVerdict": _dec(sp["worlds_without_date_defect"]["decision"]),
        "SwapN": sw["n_date_worlds"],
        "SwapLostWorst": sw["first_k_not_supported"]["largest_exposure_first"],
        "SwapLostBest": sw["first_k_not_supported"]["smallest_exposure_first"],
        "SwapZeroWorst": sw["first_k_point_not_positive"]["largest_exposure_first"],
        "SwapZeroBest": sw["first_k_point_not_positive"]["smallest_exposure_first"],
    }
    lines = [_header(OUT, "one macro per figure")]
    lines += [f"\\newcommand{{\\vhd{k}}}{{{v}}}" for k, v in mm.items()]
    return "\n".join(lines) + "\n"


def guards(h: dict) -> list[str]:
    """The paper and the decision entry state directions. If a rebuild changes one,
    stop instead of printing prose the numbers no longer support."""
    pk = h["ledger"]["per_kind"]
    cp, ss, rx = h["count_vs_price"], h["semantic_slice_stress"], h["regex_reading_stress"]
    so, sr = (rx["stamps_of_the_injected_defects"][k] for k in ("original", "reworded"))
    sw, sp = rx["swap_curve"], rx["tolerant_floor_vs_agent_by_world_split"]
    w = rx["recall_under_both_wordings"]
    sem = pk["semantic"]["agent"]
    bad = []
    if not sem["recall_by_exposure"] < sem["recall_by_count"]:
        bad.append("the agent's semantic recall by exposure is no longer below its recall by count")
    if not cp["semantic_to_date_ratio"]["in_defects_gained"] > 1 > \
            cp["semantic_to_date_ratio"]["in_exposure_gained"]:
        bad.append("semantic gain no longer exceeds the date gain in defects and trails it in BRL")
    if ss["base"]["decision"] != "supported_direction":
        bad.append("the semantic slice no longer favours the agent")
    if any(v["decision"] == "opposite_direction" for v in ss["price_grid"].values()):
        bad.append("a registered price cell puts the semantic slice against the agent")
    if so["stamps_the_frozen_pattern_matches"] != so["defects"] or \
            sr["stamps_the_frozen_pattern_matches"] != 0:
        bad.append("the frozen pattern no longer matches all original and no reworded stamps")
    if any(sp[k]["decision"] == "supported_direction"
           for k in ("worlds_with_date_defect", "worlds_without_date_defect")):
        bad.append("a world split favours the agent against the tolerant floor")
    if sw["first_k_not_supported"]["largest_exposure_first"] is None or \
            sw["first_k_not_supported"]["smallest_exposure_first"] is None:
        bad.append("the swap curve never loses the registered reading")
    if not w["reworded"]["semantic"]["agent"]["recall_by_count"] < \
            w["original"]["semantic"]["agent"]["recall_by_count"]:
        bad.append("the agent's semantic recall is no longer lower under the rewording")
    # the sentences of paper/malha.tex that state a direction without a macro
    pc = h["ledger"]["per_class"]
    rcpt, danfe, mixed = "scan_personal_expense", "scan_ineligible_credit_desc", \
        "expense_personal_mixed"
    mean = {c: float(pc[c]["mean_exposure_per_defect"]) for c in SEMANTIC}
    rec = {c: pc[c]["agent"]["recall_by_exposure"] for c in SEMANTIC}
    if min(mean, key=mean.get) != rcpt or max(rec, key=rec.get) != rcpt:
        bad.append("the receipts class is no longer both the cheapest and the best recovered")
    wm = h["within_class_exposure_of_found_defects"]["per_class"][mixed]
    if wm["ranks_of_found_by_exposure_ascending"] != list(range(1, wm["agent_found"] + 1)):
        bad.append("the private-expense narrations the agent found are no longer the smallest")
    if float(cp["by_kind"]["semantic"]["agent_only_exposure_per_world"]) >= \
            float(cp["by_kind"]["semantic"]["agent_only_exposure_per_world_at_group_mean"]):
        bad.append("the semantic defects the agent found are no longer cheaper than the group mean")
    if ss["leave_one_world_out"]["worlds_whose_removal_changes_the_reading"]:
        bad.append("leaving one world out changes the reading of the semantic slice")
    if not ss["one_class_at_a_time"][danfe]["point"] > ss["without_one_class"][danfe]["point"]:
        bad.append("the purchase-description class is no longer the larger part of the slice")
    if not ss["grid_decisions"].get("not_resolved"):
        bad.append("no registered price cell leaves the semantic slice unresolved")
    if not ss["world_deltas"]["share_of_positive_sum_in_top_3"] > 0.5:
        bad.append("three worlds no longer hold most of the agent's leads on the semantic slice")
    if len(ss["price_grid"]) != 6:
        bad.append("the registered price grid no longer has six cells")
    af = ss["with_every_false_positive_charged"]
    if any(v["decision"] == "supported_direction" for k, v in af.items() if k != "what"):
        bad.append("with every false positive charged the semantic slice favours the agent")
    wr = w["reworded"]
    if wr["surface_form"]["agent"]["found"] != wr["surface_form"]["defects"]:
        bad.append("the agent no longer finds every reworded date-format defect")
    if wr["surface_form"]["floor"]["found"] or wr["semantic"]["floor"]["found"]:
        bad.append("the frozen floor finds a defect of a reworded class")
    if not w["reworded"]["semantic"]["agent"]["recall_by_exposure"] < \
            w["original"]["semantic"]["agent"]["recall_by_exposure"]:
        bad.append("the agent's semantic recall by exposure is no longer lower under the rewording")
    return bad


def outputs() -> dict[Path, str]:
    text = _json(analyse())
    h = json.loads(text)
    bad = guards(h)
    if bad:
        raise SystemExit("prose guard: " + "; ".join(bad))
    return {OUT: text, SUMMARY: summary_md(h), TABLE_LEDGER: ledger_tex(h),
            TABLE_SWAP: swap_tex(h), MACROS: macros_tex(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    a = ap.parse_args(argv)
    outs = outputs()
    if a.check:
        stale = [H.rel(p) for p, s in outs.items() if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc h5 depth: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {H.rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
