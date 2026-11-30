"""Statistical robustness of the registered v2.2 contrasts (post hoc; D059-W1-STATS).

    uv run python scripts/build_v22_robustness.py [--check] [--no-figures]

Reads results/v22/episodes_v22.jsonl and the frozen contrast list
(results/v22/prereg_v3_contrasts.json). Writes, under results/v22/robustness/:

  robustness.json   every number below
  ROBUSTNESS.md     the same numbers as tables (generated text, no typed number)
  figures/*.pdf|png world-level deltas, jackknife influence, trimming paths,
                    interval-method comparison, price sensitivity

Nothing here is a registered reading and nothing here changes one. The
registered verdicts stay in results/v22/registered_analysis.json. Per-world
losses come from scripts/build_v22_registered.py `cell_means` (the registered
scoring path) and the registered interval from scripts/build_v22_tables.py
`paired_stats`; the script stops if either disagrees with the committed
registered artifact. Sections, per registered contrast (H1-H5 and the H5
companion cell):

  worlds        the paired per-world differences that every interval is built on
  jackknife     leave-one-world-out point, influence value, jackknife SE and
                acceleration; the interval and decision recomputed without
                each world
  trimming      worlds removed in order of how much they help (or hurt) the
                observed sign: after how many does the sign, or the decision,
                change
  intervals     percentile / BCa / stratified (registered stream) next to
                basic, studentized and normal intervals, Monte-Carlo spread of
                percentile and BCa endpoints over bootstrap seeds, and a
                resampling calibration of each method's miss rates at this n
                and this shape of differences
  price         the difference as a function of the false-positive rework
                price (exactly affine per world) for the three frozen
                P(autuacao) profiles and the four scorer modes, plus the
                P(autuacao) x rework map by affine interpolation between the
                frozen profiles (the residual of that interpolation at the
                third profile is reported)

Extra bootstrap streams use numpy's PCG64 with the seeds written in the
artifact; the registered stream (Python `random`, seed 11) is untouched.
`--check` rebuilds robustness.json in memory and exits 1 if the file differs.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import statistics
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_robustness.py"
SCHEMA = "malha-v22-robustness-1"
V22 = Path("results/v22")
OUT = V22 / "robustness"
SEED = 11                      # same integer as the registered stream; a different generator
N_BOOT = 10_000
N_SEEDS = 200                  # bootstrap seeds for the Monte-Carlo spread
CAL_REPS, CAL_BOOT, CAL_SEED = 2000, 2000, 2611
REWORK_GRID = list(range(0, 3001, 50))
P_GRID = [round(0.05 + 0.025 * i, 3) for i in range(15)]   # 0.05 .. 0.40
P_OF = {"conservative": 0.05, "neutral": 0.15, "aggressive": 0.40}
TRIM_MAX = 10
ND = statistics.NormalDist()
Z = ND.inv_cdf(0.975)


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


R = _load("build_v22_registered")
T = R.T


def r4(x):
    if x is None:
        return None
    if isinstance(x, (list, tuple)):
        return [r4(v) for v in x]
    return round(float(x), 4)


# --------------------------------------------------------------------------
# intervals on a vector of paired differences (numpy; deterministic per seed)
# --------------------------------------------------------------------------
def boot_means(d: np.ndarray, seed: int, n_boot: int = N_BOOT) -> tuple[np.ndarray, np.ndarray]:
    """Resample means and their within-resample standard errors."""
    n = len(d)
    x = d[np.random.default_rng(seed).integers(0, n, size=(n_boot, n))]
    return x.mean(axis=1), x.std(axis=1, ddof=1) / np.sqrt(n)


def _q(sorted_vals: np.ndarray, q: float) -> float:
    """The index rule of scripts/build_v22_tables.py `_pct`."""
    return float(sorted_vals[min(len(sorted_vals) - 1, max(0, int(q * len(sorted_vals))))])


def jackknife(d: np.ndarray) -> dict:
    n = len(d)
    loo = (d.sum() - d) / (n - 1)
    dev = loo.mean() - loo
    den = float((dev ** 2).sum())
    return {"loo": loo, "se": float(np.sqrt((n - 1) / n * den)),
            "acc": float((dev ** 3).sum() / (6 * den ** 1.5)) if den > 0 else None}


def percentile_ci(means: np.ndarray) -> list[float]:
    s = np.sort(means)
    return [_q(s, 0.025), _q(s, 0.975)]


def bca_ci(d: np.ndarray, means: np.ndarray) -> list[float] | None:
    point = float(d.mean())
    prop = float((means < point).mean())
    acc = jackknife(d)["acc"]
    if not 0 < prop < 1 or acc is None:
        return None
    z0 = ND.inv_cdf(prop)
    s = np.sort(means)
    return [_q(s, ND.cdf(z0 + (z0 + z) / (1 - acc * (z0 + z)))) for z in (-Z, Z)]


def basic_ci(d: np.ndarray, means: np.ndarray) -> list[float]:
    lo, hi = percentile_ci(means)
    p = float(d.mean())
    return [2 * p - hi, 2 * p - lo]


def studentized_ci(d: np.ndarray, means: np.ndarray, ses: np.ndarray) -> tuple[list[float], int]:
    p, se = float(d.mean()), float(d.std(ddof=1) / np.sqrt(len(d)))
    ok = ses > 0
    t = np.sort((means[ok] - p) / ses[ok])
    return [p - _q(t, 0.975) * se, p - _q(t, 0.025) * se], int((~ok).sum())


def normal_ci(d: np.ndarray) -> list[float]:
    p, se = float(d.mean()), jackknife(d)["se"]
    return [p - Z * se, p + Z * se]


def all_intervals(d: np.ndarray, seed: int, n_boot: int = N_BOOT) -> dict:
    means, ses = boot_means(d, seed, n_boot)
    stud, dropped = studentized_ci(d, means, ses)
    return {"percentile": percentile_ci(means), "bca": bca_ci(d, means),
            "basic": basic_ci(d, means), "studentized": stud,
            "normal_jackknife_se": normal_ci(d), "_studentized_degenerate_resamples": dropped}


def decide(hyp: str, ci: list[float] | None) -> str:
    return R.decide(hyp, {"ci95": ci})


# --------------------------------------------------------------------------
# sections
# --------------------------------------------------------------------------
def sec_jackknife(hyp: str, seeds: list[int], d: np.ndarray, base_dec: str) -> dict:
    n = len(d)
    jk = jackknife(d)
    point, sd = float(d.mean()), float(d.std(ddof=1))
    order = np.argsort(-np.abs(d - point), kind="stable")
    rank = {int(i): k + 1 for k, i in enumerate(order)}
    per = []
    for i in range(n):
        rest = np.delete(d, i)
        means, _ = boot_means(rest, SEED)
        pc, bc = percentile_ci(means), bca_ci(rest, means)
        per.append({"seed": seeds[i], "delta": r4(d[i]), "influence": r4(d[i] - point),
                    "influence_sd_units": r4((d[i] - point) / sd) if sd > 0 else None,
                    "influence_rank": rank[i], "loo_point": r4(jk["loo"][i]),
                    "loo_percentile": r4(pc), "loo_bca": r4(bc),
                    "loo_decision_percentile": decide(hyp, pc),
                    "loo_decision_bca": decide(hyp, bc)})
    return {"n_worlds": n, "point": r4(point), "jackknife_se": r4(jk["se"]),
            "acceleration": r4(jk["acc"]), "loo_point_range": r4([jk["loo"].min(), jk["loo"].max()]),
            "loo_sign_change": bool(jk["loo"].min() * jk["loo"].max() < 0),
            "decision_all_worlds_percentile": base_dec,
            "n_loo_decision_changes_percentile": sum(p["loo_decision_percentile"] != base_dec
                                                     for p in per),
            "seeds_changing_decision_percentile": [p["seed"] for p in per
                                                   if p["loo_decision_percentile"] != base_dec],
            "n_loo_bca_differs_from_percentile": sum(
                p["loo_decision_bca"] != p["loo_decision_percentile"] for p in per),
            "worlds": per}


def sec_trimming(hyp: str, seeds: list[int], d: np.ndarray, base_dec: str) -> dict:
    """Remove worlds one at a time, most extreme first, in each direction.

    `against`: the worlds that pull the mean towards its observed sign go first.
    `toward`:  the worlds that pull against the observed sign go first.
    """
    point = float(d.mean())
    sgn = 1.0 if point >= 0 else -1.0
    out = {"observed_sign": "+" if sgn > 0 else "-"}
    for name, key in (("against", -sgn * d), ("toward", sgn * d)):
        order = [int(i) for i in np.argsort(key, kind="stable")]
        path, k_sign, k_dec = [], None, None
        for k in range(len(d) - 4):
            rest = np.delete(d, order[:k])
            m = float(rest.mean())
            if k_sign is None and m * sgn < 0:
                k_sign = k
            if k <= TRIM_MAX:
                means, _ = boot_means(rest, SEED)
                pc, bc = percentile_ci(means), bca_ci(rest, means)
                dec = decide(hyp, pc)
                if k_dec is None and dec != base_dec:
                    k_dec = k
                path.append({"k_removed": k, "removed_seed": seeds[order[k - 1]] if k else None,
                             "removed_delta": r4(d[order[k - 1]]) if k else None,
                             "n_worlds": len(rest), "point": r4(m), "percentile": r4(pc),
                             "bca": r4(bc), "decision_percentile": dec,
                             "decision_bca": decide(hyp, bc)})
        out[name] = {"path": path, "k_to_flip_sign": k_sign,
                     "k_to_change_percentile_decision": k_dec,
                     "k_searched_for_decision": TRIM_MAX}
    return out


def sec_intervals(hyp: str, d: np.ndarray, reg: dict) -> dict:
    methods = {
        "percentile_registered": reg["ci95"], "bca_registered": reg["ci95_bca"],
        "stratified_registered": reg["ci95_stratified"],
    }
    extra = all_intervals(d, SEED)
    degenerate = extra.pop("_studentized_degenerate_resamples")
    methods.update(extra)
    table = {m: {"ci95": r4(ci), "decision": decide(hyp, ci),
                 "width": r4(ci[1] - ci[0]) if ci else None} for m, ci in methods.items()}
    # Monte-Carlo spread of the two registered methods over bootstrap seeds
    ends = {"percentile": [], "bca": []}
    for s in range(1, N_SEEDS + 1):
        means, _ = boot_means(d, s)
        ends["percentile"].append(percentile_ci(means))
        ends["bca"].append(bca_ci(d, means))
    spread = {}
    for m, v in ends.items():
        ok = [x for x in v if x is not None]
        a = np.array(ok)
        decs = [decide(hyp, x) for x in ok]
        spread[m] = {"n_seeds": len(ok),
                     "lower_min_median_max": r4([a[:, 0].min(), np.median(a[:, 0]), a[:, 0].max()]),
                     "upper_min_median_max": r4([a[:, 1].min(), np.median(a[:, 1]), a[:, 1].max()]),
                     "decision_share": {k: round(decs.count(k) / len(decs), 4)
                                        for k in sorted(set(decs))}}
    # resample count at the registered seed integer
    by_b = {str(b): {k: r4(v) for k, v in all_intervals(d, SEED, b).items()
                     if k in ("percentile", "bca")} for b in (1000, 10_000, 100_000)}
    return {"methods": table, "studentized_degenerate_resamples": degenerate,
            "seed_spread": spread, "by_resample_count": by_b,
            "percentile_vs_bca_registered_agree":
                table["percentile_registered"]["decision"] == table["bca_registered"]["decision"]}


def sec_calibration(d: np.ndarray) -> dict:
    """Miss rates of each interval when the truth is known.

    Worlds are drawn with replacement from the observed differences (so the
    true mean is the observed mean) and each method's interval is computed on
    the draw. `miss_low` is the share of draws whose lower end lies above the
    truth: the rate at which a one-sided "greater than" claim would be made
    wrongly at the boundary. Nominal is 0.025 each side. It describes the
    methods at this n and this shape, not the registered verdict.
    """
    n, truth = len(d), float(d.mean())
    rng = np.random.default_rng(CAL_SEED)
    names = ["percentile", "bca", "basic", "studentized", "normal_jackknife_se"]
    low = dict.fromkeys(names, 0)
    high = dict.fromkeys(names, 0)
    valid = dict.fromkeys(names, 0)
    for _ in range(CAL_REPS):
        x = d[rng.integers(0, n, size=n)]
        if float(x.std()) == 0.0:
            continue
        iv = all_intervals(x, int(rng.integers(0, 2 ** 31 - 1)), CAL_BOOT)
        for m in names:
            ci = iv[m]
            if ci is None:
                continue
            valid[m] += 1
            low[m] += ci[0] > truth
            high[m] += ci[1] < truth
    return {"reps": CAL_REPS, "n_boot_inner": CAL_BOOT, "seed": CAL_SEED, "nominal_each_side": 0.025,
            "methods": {m: {"n_valid": valid[m],
                            "miss_low": round(low[m] / valid[m], 4),
                            "miss_high": round(high[m] / valid[m], 4),
                            "coverage": round(1 - (low[m] + high[m]) / valid[m], 4)}
                        for m in names if valid[m]}}


def _affine(prows, spec, mode, profile, shared) -> tuple[np.ndarray, np.ndarray]:
    """Per-world difference = d0 + rework * slope, checked exactly at 250 and 1500."""
    sl, nz = spec.get("slice", "all"), spec["noise"]

    def delta(rw: int) -> list[Decimal]:
        a = R.cell_means(prows, spec["a"], nz, mode, sl, profile=profile, rework=Decimal(rw))
        b = R.cell_means(prows, spec["b"], nz, mode, sl, profile=profile, rework=Decimal(rw))
        return [a[s] - b[s] for s in shared]

    d0, d1 = delta(0), delta(1)
    slope = [y - x for x, y in zip(d0, d1, strict=True)]
    for rw in (250, 1500):
        want = delta(rw)
        got = [x + rw * s for x, s in zip(d0, slope, strict=True)]
        if any(abs(w - g) > Decimal("1e-9") for w, g in zip(want, got, strict=True)):
            raise SystemExit(f"loss is not affine in the rework price ({spec['hypothesis']}, "
                             f"{mode}, {profile}, rework {rw})")
    return np.array([float(x) for x in d0]), np.array([float(x) for x in slope])


def sec_price(hyp: str, prows: list[dict], spec: dict, shared: list[int], primary: str) -> dict:
    n = len(shared)
    idx = np.random.default_rng(SEED).integers(0, n, size=(N_BOOT, n))
    grid = np.array(REWORK_GRID, dtype=float)

    def curve(d0: np.ndarray, sl: np.ndarray) -> dict:
        m0, ms = d0[idx].mean(axis=1), sl[idx].mean(axis=1)
        pts, los, his, decs = [], [], [], []
        for r in grid:
            s = np.sort(m0 + r * ms)
            ci = [_q(s, 0.025), _q(s, 0.975)]
            pts.append(float(d0.mean() + r * sl.mean()))
            los.append(ci[0])
            his.append(ci[1])
            decs.append(decide(hyp, ci))
        runs, start = [], 0
        for i in range(1, len(decs) + 1):
            if i == len(decs) or decs[i] != decs[start]:
                runs.append({"rework_from": REWORK_GRID[start], "rework_to": REWORK_GRID[i - 1],
                             "decision": decs[start]})
                start = i
        slope, icpt = float(sl.mean()), float(d0.mean())
        be = -icpt / slope if slope != 0 else None
        return {"intercept_mean": r4(icpt), "slope_mean_fp_difference": r4(slope),
                "break_even_rework": r4(be) if be is not None and be >= 0 else None,
                "point": r4(pts), "ci_lo": r4(los), "ci_hi": r4(his), "decision_runs": runs}

    comp: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]] = {}
    out: dict = {"rework_grid": REWORK_GRID, "frozen_reworks": [int(x) for x in T.REWORKS],
                 "by_mode_profile": {}}
    for mode in T.SCORER_MODES:
        for prof in T.PROFILES:
            comp[(mode, prof)] = _affine(prows, spec, mode, prof, shared)
            out["by_mode_profile"][f"{mode}|{prof}"] = curve(*comp[(mode, prof)])
    # P(autuacao) x rework map, primary scorer: affine interpolation between the
    # conservative and aggressive profiles; the neutral profile is the check.
    lo0, lo_s = comp[(primary, "conservative")]
    hi0, _ = comp[(primary, "aggressive")]
    w_neutral = (P_OF["neutral"] - P_OF["conservative"]) / (P_OF["aggressive"] - P_OF["conservative"])
    resid = np.abs(lo0 + w_neutral * (hi0 - lo0) - comp[(primary, "neutral")][0])
    point_map, dec_map = [], []
    for p in P_GRID:
        w = (p - P_OF["conservative"]) / (P_OF["aggressive"] - P_OF["conservative"])
        d0 = lo0 + w * (hi0 - lo0)
        m0, ms = d0[idx].mean(axis=1), lo_s[idx].mean(axis=1)
        prow, drow = [], []
        for r in grid:
            s = np.sort(m0 + r * ms)
            prow.append(float(d0.mean() + r * lo_s.mean()))
            drow.append(decide(hyp, [_q(s, 0.025), _q(s, 0.975)]))
        point_map.append(r4(prow))
        dec_map.append(drow)
    flat = [x for row in dec_map for x in row]
    out["p_autuacao_map"] = {
        "scorer_mode": primary, "p_grid": P_GRID, "frozen_p": P_OF,
        "method": ("per-world difference interpolated linearly in P(autuacao) between the "
                   "conservative and aggressive profiles; exposure is affine in P up to "
                   "cent rounding"),
        "interpolation_residual_at_neutral_max_abs_brl": r4(resid.max()),
        "interpolation_residual_at_neutral_mean_abs_brl": r4(resid.mean()),
        "point": point_map, "decision": dec_map,
        "decision_share": {k: round(flat.count(k) / len(flat), 4) for k in sorted(set(flat))}}
    return out


def grid_agreement(price: dict, primary: str, reg_grid: dict) -> dict:
    """This file's decision at each registered price point next to the registered one."""
    rows = []
    for k, g in sorted(reg_grid.items()):
        prof, rw = k.split("_r")
        c = price["by_mode_profile"][f"{primary}|{prof}"]
        i = price["rework_grid"].index(int(rw))
        here = next(r["decision"] for r in c["decision_runs"]
                    if r["rework_from"] <= int(rw) <= r["rework_to"])
        rows.append({"cell": k, "registered_decision": g["decision"], "decision_here": here,
                     "registered_point": r4(g["point"]), "point_here": c["point"][i],
                     "registered_ci95": r4(g["ci95"]), "ci95_here": [c["ci_lo"][i], c["ci_hi"][i]],
                     "same_decision": here == g["decision"],
                     "same_point": abs(g["point"] - c["point"][i]) < 0.01})
    return {"n": len(rows), "n_same_decision": sum(r["same_decision"] for r in rows),
            "n_same_point": sum(r["same_point"] for r in rows), "cells": rows}


# --------------------------------------------------------------------------
def cells(reg: dict) -> list[tuple[str, dict]]:
    out = []
    for spec in reg["contrasts"]:
        out.append((spec["hypothesis"], spec))
        if spec.get("companion"):
            c = {**spec, **{k: spec["companion"][k] for k in ("pool", "noise")},
                 "label": spec["label"] + " [companion cell]"}
            out.append((spec["hypothesis"] + "_companion", c))
    return out


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return p.name


def analyse(episodes: Path, contrasts_json: Path, registered_json: Path | None,
            calibrate: bool = True) -> dict:
    rows = R.load_pool_rows(episodes)
    reg = json.loads(contrasts_json.read_text())
    primary = reg["primary_scorer_mode"]
    committed = (json.loads(registered_json.read_text())["hypotheses"]
                 if registered_json is not None and registered_json.exists() else None)
    res: dict = {}
    for key, spec in cells(reg):
        hyp = spec["hypothesis"]
        pool, nz, sl = spec["pool"], spec["noise"], spec.get("slice", "all")
        prows = rows.get(pool, [])
        am = R.cell_means(prows, spec["a"], nz, primary, sl)
        bm = R.cell_means(prows, spec["b"], nz, primary, sl)
        shared = sorted(set(am) & set(bm))
        entry = {"hypothesis": hyp, "label": spec["label"], "a": spec["a"], "b": spec["b"],
                 "pool": pool, "noise": nz, "slice": sl, "scorer_mode": primary,
                 "is_companion_cell": key.endswith("_companion")}
        if len(shared) < 5:
            res[key] = {**entry, "status": "too_few_worlds", "n_worlds": len(shared)}
            continue
        strata = {s: v for (n_, s), v in T.world_strata(prows).items() if n_ == nz}
        st = T.paired_stats(am, bm, strata)
        if committed is not None:
            ref = (committed[hyp]["companion"]["contrast"] if key.endswith("_companion")
                   else committed[hyp]["primary"])
            for k in ("point", "ci95", "ci95_bca", "n_worlds"):
                if ref[k] != st[k]:
                    raise SystemExit(f"{key}: {k} differs from {registered_json}: "
                                     f"{st[k]} vs {ref[k]}")
        d = np.array([float(am[s] - bm[s]) for s in shared])
        base = decide(hyp, st["ci95"])
        entry.update({
            "status": "ok", "n_worlds": len(shared),
            "matches_registered_artifact": committed is not None,
            "registered": {"point": r4(st["point"]), "ci95": r4(st["ci95"]),
                           "ci95_bca": r4(st["ci95_bca"]), "decision_percentile": base,
                           "decision_bca": decide(hyp, st["ci95_bca"])},
            "worlds": [{"seed": s, "el_a": r4(am[s]), "el_b": r4(bm[s]), "delta": r4(am[s] - bm[s]),
                        "stratum": strata.get(s, "none")} for s in shared],
            "distribution": {
                "mean": r4(d.mean()), "median": r4(np.median(d)), "sd": r4(d.std(ddof=1)),
                "min": r4(d.min()), "max": r4(d.max()),
                "n_positive": int((d > 0).sum()), "n_negative": int((d < 0).sum()),
                "n_zero": int((d == 0).sum()),
                "skewness": r4(((d - d.mean()) ** 3).mean() / d.std() ** 3) if d.std() > 0 else None,
                "excess_kurtosis": (r4(((d - d.mean()) ** 4).mean() / d.std() ** 4 - 3)
                                    if d.std() > 0 else None)},
            "jackknife": sec_jackknife(hyp, shared, d, base),
            "trimming": sec_trimming(hyp, shared, d, base),
            "intervals": sec_intervals(hyp, d, st),
            "price": sec_price(hyp, prows, spec, shared, primary),
        })
        if calibrate:
            entry["intervals"]["calibration"] = sec_calibration(d)
        if committed is not None and not key.endswith("_companion"):
            entry["price"]["registered_grid_agreement"] = grid_agreement(
                entry["price"], primary, committed[hyp].get("grid", {}))
        res[key] = entry
    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "post_hoc": True,
        "note": ("Post hoc robustness of the registered contrasts. No registered verdict is "
                 "changed by this file; see results/v22/registered_analysis.json."),
        "convention": reg["convention"],
        "inputs": {"episodes": {"path": _rel(episodes), "sha256": T.sha256_file(episodes)},
                   "contrasts": {"path": _rel(contrasts_json),
                                 "sha256": T.sha256_file(contrasts_json)}},
        "settings": {"registered_stream": {"generator": "python random", "seed": T.B.BOOTSTRAP_SEED,
                                           "n_resamples": T.B.N_RESAMPLES},
                     "extra_streams": {"generator": "numpy PCG64", "seed": SEED,
                                       "n_resamples": N_BOOT, "seed_spread_seeds": [1, N_SEEDS]},
                     "calibration": {"reps": CAL_REPS, "n_boot_inner": CAL_BOOT,
                                     "seed": CAL_SEED} if calibrate else None,
                     "trim_max_for_intervals": TRIM_MAX},
        "contrasts": res,
    }


def render(doc: dict) -> str:
    return json.dumps(doc, indent=1, sort_keys=True) + "\n"


# --------------------------------------------------------------------------
# figures
# --------------------------------------------------------------------------
DEC_COL = {"supported_direction": "tab:green", "effect_detected": "tab:green",
           "not_resolved": "0.55", "opposite_direction": "tab:red", "no_data": "white"}


def _title(k: str, e: dict) -> str:
    return (f"{k.replace('_companion', ' companion')}: {e['pool']} {e['noise']}"
            f"{' (scan classes)' if e['slice'] != 'all' else ''}, n={e['n_worlds']}")


def figures(doc: dict, out: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    plt.rcParams.update({"font.size": 7, "pdf.fonttype": 42, "axes.titlesize": 7.5})
    meta = {"Creator": SCRIPT, "CreationDate": None, "ModDate": None, "Producer": None}
    out.mkdir(parents=True, exist_ok=True)
    items = [(k, e) for k, e in doc["contrasts"].items() if e["status"] == "ok"]
    written = []

    def grid():
        fig, axes = plt.subplots(2, 3, figsize=(10.5, 6.0))
        axes = axes.ravel()
        for ax in axes[len(items):]:
            ax.axis("off")
        return fig, axes

    def save(fig, name, foot):
        fig.text(0.005, 0.005, foot + f"  Source: {OUT.as_posix()}/robustness.json (post hoc).",
                 fontsize=5.5)
        fig.tight_layout(rect=(0, 0.025, 1, 1))
        fig.savefig(out / f"{name}.pdf", metadata=meta)
        fig.savefig(out / f"{name}.png", dpi=140, metadata={"Software": None})
        plt.close(fig)
        written.extend([f"{name}.pdf", f"{name}.png"])

    # R1 world-level differences
    fig, axes = grid()
    for ax, (k, e) in zip(axes, items, strict=False):
        w = sorted(e["worlds"], key=lambda x: x["delta"])
        y = [x["delta"] for x in w]
        ax.bar(range(len(y)), y, width=0.85,
               color=["tab:green" if v > 0 else "tab:red" if v < 0 else "0.7" for v in y])
        reg = e["registered"]
        ax.axhspan(*reg["ci95"], color="tab:blue", alpha=0.18, lw=0)
        ax.axhline(reg["point"], color="tab:blue", lw=1)
        ax.axhline(0, color="k", lw=0.5)
        ax.set_yscale("symlog", linthresh=1000)
        dd = e["distribution"]
        ax.set_title(_title(k, e))
        ax.text(0.02, 0.97, f"mean {reg['point']:+,.0f}  median {dd['median']:+,.0f}\n"
                f"+{dd['n_positive']} / -{dd['n_negative']} / 0:{dd['n_zero']}",
                transform=ax.transAxes, va="top", fontsize=6)
        ax.set_xlabel("worlds, sorted by difference")
        ax.set_ylabel("EL(a) - EL(b), BRL (symlog)")
    save(fig, "figR1_world_deltas",
         "One bar per world. Blue line and band: registered mean and 95% percentile interval. "
         "Positive = b cheaper.")

    # R2 jackknife influence
    fig, axes = grid()
    for ax, (k, e) in zip(axes, items, strict=False):
        jk = e["jackknife"]
        for i, p in enumerate(jk["worlds"]):
            col = DEC_COL[p["loo_decision_percentile"]]
            ax.plot([i, i], p["loo_percentile"], color=col, lw=1.1)
            ax.plot(i, p["loo_point"], "o", ms=2, color="k")
            if p["loo_bca"]:
                ax.plot([i, i], p["loo_bca"], "_", color="tab:purple", ms=3, lw=0)
        ax.axhline(0, color="k", lw=0.5)
        ax.axhline(jk["point"], color="tab:blue", lw=0.7)
        ax.set_title(_title(k, e))
        ax.text(0.02, 0.97, f"decision changes when one world is left out: "
                f"{jk['n_loo_decision_changes_percentile']} of {jk['n_worlds']}",
                transform=ax.transAxes, va="top", fontsize=6)
        ax.set_xlabel("world left out (seed order)")
        ax.set_ylabel("mean difference without that world, BRL")
    save(fig, "figR2_jackknife_influence",
         "Dot: leave-one-world-out mean. Bar: its 95% percentile interval (green: excludes 0 in "
         "the tested direction; grey: includes 0; red: opposite). Purple ticks: BCa ends.")

    # R3 interval methods
    order = ["percentile_registered", "bca_registered", "stratified_registered", "percentile",
             "bca", "basic", "studentized", "normal_jackknife_se"]
    fig, axes = grid()
    for ax, (k, e) in zip(axes, items, strict=False):
        iv = e["intervals"]
        for j, m in enumerate(order):
            c = iv["methods"][m]
            y = len(order) - 1 - j
            if c["ci95"] is None:
                ax.text(0, y, "undefined", fontsize=6, va="center")
                continue
            ax.plot(c["ci95"], [y, y], color=DEC_COL[c["decision"]], lw=2.2)
            sp = iv["seed_spread"].get(m)
            if sp:
                for end in ("lower_min_median_max", "upper_min_median_max"):
                    ax.plot([sp[end][0], sp[end][2]], [y - 0.3, y - 0.3], color="k", lw=0.8)
        ax.plot(e["registered"]["point"], len(order) - 0.4, "v", color="tab:blue", ms=4)
        ax.axvline(0, color="k", lw=0.5)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels(list(reversed(order)), fontsize=6)
        ax.set_title(_title(k, e))
        ax.set_xlabel("95% interval of the mean difference, BRL")
    save(fig, "figR3_interval_methods",
         f"Thick bar: interval (colour = decision). Thin black bars under percentile/bca: range of "
         f"each end over {N_SEEDS} bootstrap seeds. Triangle: point estimate.")

    # R4 price sensitivity curves
    fig, axes = grid()
    cols = {"conservative": "tab:blue", "neutral": "tab:orange", "aggressive": "tab:red"}
    mode = next(iter(items))[1]["scorer_mode"]
    for ax, (k, e) in zip(axes, items, strict=False):
        pr = e["price"]
        for prof, col in cols.items():
            c = pr["by_mode_profile"][f"{mode}|{prof}"]
            ax.fill_between(pr["rework_grid"], c["ci_lo"], c["ci_hi"], color=col, alpha=0.15, lw=0)
            ax.plot(pr["rework_grid"], c["point"], color=col, lw=1,
                    label=f"{prof} (P={P_OF[prof]})")
        for r in pr["frozen_reworks"]:
            ax.axvline(r, color="0.4", lw=0.5, ls=":")
        ax.axhline(0, color="k", lw=0.5)
        ax.set_title(_title(k, e))
        ax.set_xlabel("false-positive rework price, BRL per finding")
        ax.set_ylabel("EL(a) - EL(b), BRL per world")
    axes[0].legend(fontsize=5.5, loc="best")
    save(fig, "figR4_price_sensitivity",
         f"Mean difference and 95% percentile band against the rework price, scorer `{mode}`. "
         "Dotted: the two registered prices.")

    # R5 P(autuacao) x rework decision map
    cats = ["opposite_direction", "not_resolved", "supported_direction", "effect_detected"]
    cmap = ListedColormap(["tab:red", "0.8", "tab:green", "tab:green"])
    fig, axes = grid()
    for ax, (k, e) in zip(axes, items, strict=False):
        pm = e["price"]["p_autuacao_map"]
        z = np.array([[cats.index(x) for x in row] for row in pm["decision"]])
        rg, pg = e["price"]["rework_grid"], pm["p_grid"]
        ax.imshow(z, origin="lower", aspect="auto", cmap=cmap, vmin=0, vmax=3, alpha=0.55,
                  extent=(rg[0] - 25, rg[-1] + 25, pg[0] - 0.0125, pg[-1] + 0.0125))
        pt = np.array(pm["point"])
        if pt.min() < 0 < pt.max():
            ax.contour(rg, pg, pt, levels=[0], colors="k", linewidths=0.9)
        for p in P_OF.values():
            for r in e["price"]["frozen_reworks"]:
                ax.plot(r, p, "k+", ms=5, mew=0.8)
        ax.set_title(_title(k, e))
        ax.set_xlabel("false-positive rework price, BRL")
        ax.set_ylabel("P(autuacao), substantive")
    save(fig, "figR5_price_decision_map",
         "Green: interval excludes 0 in the tested direction; grey: includes 0; red: opposite. "
         "Line: mean = 0. Crosses: registered price points. P interpolated.")

    # R6 trimming paths
    fig, axes = grid()
    for ax, (k, e) in zip(axes, items, strict=False):
        for name, col, off in (("against", "tab:red", -0.12), ("toward", "tab:green", 0.12)):
            path = e["trimming"][name]["path"]
            x = [p["k_removed"] + off for p in path]
            ax.errorbar(x, [p["point"] for p in path],
                        yerr=[[p["point"] - p["percentile"][0] for p in path],
                              [p["percentile"][1] - p["point"] for p in path]],
                        fmt="o-", ms=2.5, lw=0.7, capsize=1.5, color=col,
                        label=f"{name} the observed sign")
        ax.axhline(0, color="k", lw=0.5)
        tr = e["trimming"]["against"]
        ax.set_title(_title(k, e))
        ax.text(0.02, 0.03, f"worlds removed to flip the sign: {tr['k_to_flip_sign']}",
                transform=ax.transAxes, fontsize=6)
        ax.set_xlabel("most extreme worlds removed")
        ax.set_ylabel("mean difference, BRL")
    axes[0].legend(fontsize=5.5, loc="best")
    save(fig, "figR6_trimming_paths",
         "Red: the worlds that most support the observed sign are removed first. Green: the worlds "
         "that most oppose it. Bars: 95% percentile interval.")
    return written


# --------------------------------------------------------------------------
# generated text
# --------------------------------------------------------------------------
def _m(x) -> str:
    return "n/a" if x is None else f"{x:+,.0f}"


def _ci(c) -> str:
    return "undefined" if c is None else f"[{c[0]:+,.0f}, {c[1]:+,.0f}]"


def markdown(doc: dict) -> str:
    items = [(k, e) for k, e in doc["contrasts"].items() if e["status"] == "ok"]
    s = doc["settings"]
    L = ["# v2.2 statistical robustness (post hoc)", "",
         (f"Generated by `{SCRIPT}` from `{doc['inputs']['episodes']['path']}`. Every number is read "
         "from `robustness.json` in this directory; do not hand-edit. Nothing here is a registered "
         "reading: the registered verdicts are in `results/v22/registered_analysis.json`."), "",
         (f"Convention: {doc['convention']}. Amounts are BRL per world. Decisions are read off a 95% "
         "interval exactly as the registered script does (`not_resolved` = the interval includes 0)."),
         "", "## Contrasts", "", "| cell | a | b | pool / noise / slice | n |", "|---|---|---|---|---|"]
    for k, e in items:
        L.append(f"| {k} | `{e['a']}` | `{e['b']}` | {e['pool']} / {e['noise']} / {e['slice']} | "
                 f"{e['n_worlds']} |")
    L += ["", "## World-level differences", "", "![world deltas](figures/figR1_world_deltas.png)", "",
          "| cell | mean | median | sd | min | max | + / - / 0 | skewness | excess kurtosis |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k, e in items:
        d = e["distribution"]
        L.append(f"| {k} | {_m(d['mean'])} | {_m(d['median'])} | {d['sd']:,.0f} | {_m(d['min'])} | "
                 f"{_m(d['max'])} | {d['n_positive']} / {d['n_negative']} / {d['n_zero']} | "
                 f"{d['skewness']:+.2f} | {d['excess_kurtosis']:+.2f} |")
    L += ["", "## Jackknife and influence", "",
          "![jackknife](figures/figR2_jackknife_influence.png)", "",
          ("Each world is left out in turn and the 95% percentile interval is recomputed "
          f"(numpy stream, seed {s['extra_streams']['seed']}, {s['extra_streams']['n_resamples']:,} "
          "resamples)."), "",
          ("| cell | decision, all worlds | leave-one-out mean range | sign changes | decision changes "
          "(of n) | worlds that change it | jackknife SE | acceleration |"),
          "|---|---|---|---|---|---|---|---|"]
    for k, e in items:
        j = e["jackknife"]
        L.append(f"| {k} | {j['decision_all_worlds_percentile']} | {_ci(j['loo_point_range'])} | "
                 f"{'yes' if j['loo_sign_change'] else 'no'} | "
                 f"{j['n_loo_decision_changes_percentile']} of {j['n_worlds']} | "
                 f"{', '.join(map(str, j['seeds_changing_decision_percentile'])) or '-'} | "
                 f"{j['jackknife_se']:,.0f} | {j['acceleration']:+.4f} |")
    L += ["", ("Three most influential worlds per cell (influence = the world's difference minus the "
          "mean):"), "", "| cell | seed | difference | influence | in sd units |", "|---|---|---|---|---|"]
    for k, e in items:
        for p in sorted(e["jackknife"]["worlds"], key=lambda x: x["influence_rank"])[:3]:
            L.append(f"| {k} | {p['seed']} | {_m(p['delta'])} | {_m(p['influence'])} | "
                     f"{p['influence_sd_units']:+.2f} |")
    L += ["", "## Trimming: how many worlds carry the result", "",
          "![trimming](figures/figR6_trimming_paths.png)", "",
          ("Worlds are removed one at a time, the most extreme first. *Against*: the worlds that most "
          "support the observed sign go first. *Toward*: the worlds that most oppose it go first. "
          f"The decision is searched up to {s['trim_max_for_intervals']} removals; `>` means it did "
          "not change within that many."), "",
          ("| cell | observed sign | removed to flip the sign (against) | removed to change the "
          "decision (against) | removed to change the decision (toward) |"), "|---|---|---|---|---|"]
    for k, e in items:
        t = e["trimming"]

        def kk(v, lim=s["trim_max_for_intervals"]):
            return f"> {lim}" if v is None else str(v)
        fs = t["against"]["k_to_flip_sign"]
        L.append(f"| {k} | {t['observed_sign']} | {'never' if fs is None else fs} | "
                 f"{kk(t['against']['k_to_change_percentile_decision'])} | "
                 f"{kk(t['toward']['k_to_change_percentile_decision'])} |")
    L += ["", "## Percentile, BCa and other intervals", "",
          "![intervals](figures/figR3_interval_methods.png)", "",
          ("The first three columns are the registered stream (Python `random`, seed "
          f"{s['registered_stream']['seed']}); the rest use the numpy stream."), "",
          ("| cell | percentile (registered) | BCa (registered) | stratified | basic | studentized | "
          "normal, jackknife SE |"), "|---|---|---|---|---|---|---|"]
    for k, e in items:
        m = e["intervals"]["methods"]
        L.append(f"| {k} | " + " | ".join(
            f"{_ci(m[x]['ci95'])} {m[x]['decision']}" for x in
            ("percentile_registered", "bca_registered", "stratified_registered", "basic",
             "studentized", "normal_jackknife_se")) + " |")
    L += ["", (f"Monte-Carlo spread over {s['extra_streams']['seed_spread_seeds'][1]} bootstrap seeds "
          "(min / median / max of each end, and the share of seeds giving each decision):"),
          "", "| cell | method | lower end | upper end | decision share |", "|---|---|---|---|---|"]
    for k, e in items:
        for meth, sp in e["intervals"]["seed_spread"].items():
            lo, hi = sp["lower_min_median_max"], sp["upper_min_median_max"]
            share = ", ".join(f"{a} {b:.1%}" for a, b in sp["decision_share"].items())
            L.append(f"| {k} | {meth} | {_m(lo[0])} / {_m(lo[1])} / {_m(lo[2])} | "
                     f"{_m(hi[0])} / {_m(hi[1])} / {_m(hi[2])} | {share} |")
    if s.get("calibration"):
        c = s["calibration"]
        L += ["", ("Calibration by resampling. Worlds are drawn with replacement from the observed "
              "differences, so the true mean is known, and each interval is computed on the draw "
              f"({c['reps']:,} draws, {c['n_boot_inner']:,} inner resamples, seed {c['seed']}). "
              "`miss low` is the share of draws whose lower end is above the truth (the error of a "
              "one-sided \"greater than\" claim); `miss high` is the mirror. Nominal is 2.5% each. "
              "This measures the methods at this sample size and this shape of differences; it is "
              "not a verdict."), "",
              "| cell | method | miss low | miss high | coverage |", "|---|---|---|---|---|"]
        for k, e in items:
            for meth, v in e["intervals"]["calibration"]["methods"].items():
                L.append(f"| {k} | {meth} | {v['miss_low']:.1%} | {v['miss_high']:.1%} | "
                         f"{v['coverage']:.1%} |")
    L += ["", "## Price sensitivity", "", "![price](figures/figR4_price_sensitivity.png)", "",
          "![price map](figures/figR5_price_decision_map.png)", "",
          ("Each world's loss is exactly affine in the false-positive rework price (the script checks "
          "this at both registered prices), so the difference is a line per world and the interval "
          "can be drawn at any price. Rework prices where each decision holds, primary scorer, by "
          "frozen P(autuacao) profile; break-even is the price at which the mean difference is zero "
          "(`-` if there is none at a non-negative price):"), "",
          ("| cell | profile | mean FP difference (a - b) | break-even rework | decision by rework "
          "range |"), "|---|---|---|---|---|"]
    for k, e in items:
        for prof in P_OF:
            c = e["price"]["by_mode_profile"][f"{e['scorer_mode']}|{prof}"]
            runs = "; ".join(f"{r['rework_from']}-{r['rework_to']}: {r['decision']}"
                             for r in c["decision_runs"])
            be = c["break_even_rework"]
            L.append(f"| {k} | {prof} | {c['slope_mean_fp_difference']:+.2f} | "
                     f"{'-' if be is None else f'{be:,.0f}'} | {runs} |")
    L += ["", ("Share of the P(autuacao) x rework grid "
          f"({len(P_GRID)} x {len(REWORK_GRID)} points, P from {P_GRID[0]} to {P_GRID[-1]}, rework "
          f"from {REWORK_GRID[0]} to {REWORK_GRID[-1]}) under each decision. P values between the "
          "frozen profiles are an affine interpolation; the last column is its largest per-world "
          "error at the neutral profile, in BRL:"), "",
          "| cell | decision share over the grid | interpolation error (max) |", "|---|---|---|"]
    for k, e in items:
        pm = e["price"]["p_autuacao_map"]
        share = ", ".join(f"{a} {b:.1%}" for a, b in pm["decision_share"].items())
        L.append(f"| {k} | {share} | {pm['interpolation_residual_at_neutral_max_abs_brl']:.2f} |")
    L += ["", ("Agreement with the registered grid (three profiles x two rework prices per "
          "hypothesis; the registered grid uses the registered stream, this file the numpy stream):"),
          "", "| cell | same decision | same point estimate |", "|---|---|---|"]
    for k, e in items:
        ga = e["price"].get("registered_grid_agreement")
        if ga:
            L.append(f"| {k} | {ga['n_same_decision']} of {ga['n']} | {ga['n_same_point']} of "
                     f"{ga['n']} |")
    L += ["", ("Scorer modes: rework ranges where the decision differs from the primary scorer at the "
          "neutral profile are in `robustness.json` under `price.by_mode_profile`."), ""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--episodes", default=str(V22 / "episodes_v22.jsonl"))
    ap.add_argument("--contrasts-json", default=str(V22 / "prereg_v3_contrasts.json"))
    ap.add_argument("--registered", default=str(V22 / "registered_analysis.json"))
    ap.add_argument("--out-dir", default=str(OUT))
    ap.add_argument("--no-figures", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out_dir)
    doc = analyse(Path(a.episodes), Path(a.contrasts_json), Path(a.registered))
    text = render(doc)
    md = markdown(doc)
    if a.check:
        bad = [p.name for p, want in ((out / "robustness.json", text), (out / "ROBUSTNESS.md", md))
               if not p.exists() or p.read_text() != want]
        print(f"stale: {bad}; rerun {SCRIPT}" if bad else f"{out} is current")
        return 1 if bad else 0
    out.mkdir(parents=True, exist_ok=True)
    (out / "robustness.json").write_text(text)
    (out / "ROBUSTNESS.md").write_text(md)
    figs = [] if a.no_figures else figures(doc, out / "figures")
    sha = hashlib.sha256(text.encode()).hexdigest()[:12]
    print(f"{out}/robustness.json sha256 {sha}; ROBUSTNESS.md; {len(figs)} figure files")
    for k, e in doc["contrasts"].items():
        if e["status"] != "ok":
            print(f"{k}: {e['status']}")
            continue
        j, t = e["jackknife"], e["trimming"]["against"]
        print(f"{k}: point {e['registered']['point']:+.2f} percentile "
              f"{e['registered']['decision_percentile']} / bca {e['registered']['decision_bca']}; "
              f"LOO decision changes {j['n_loo_decision_changes_percentile']}/{j['n_worlds']}; "
              f"worlds to flip sign {t['k_to_flip_sign']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
