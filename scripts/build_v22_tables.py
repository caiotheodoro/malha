"""v2.2 analysis builder — every v2.2 table generated from merged episode JSONLs.

    uv run python scripts/build_v22_tables.py \
        --episodes results/v22/episodes_v22.jsonl \
        [--episodes results/v2/episodes_scripted.jsonl --episodes results/v2/episodes_v21.jsonl \
         --default-pool legacy_v2] \
        [--expect-campaign] [--contrasts-json prereg_v3_contrasts.json] \
        [--out-dir results/v22] [--paper-tables-dir paper/tables]

Single scoring path: episodes are re-scored from RAW findings + defects with
the same functions as scripts/build_v2_tables.py (`_score_row`, `world_means`,
`paired_bootstrap`) — imported, not re-implemented. Prices come from that
module's TOKEN_PRICES. No number is typed here.

Design rules enforced by construction:
  * POOLS ARE NEVER MIXED. Every statistic is computed inside one
    (pool, noise) cell; gen 2.0 legacy rows and gen 2.2 rows cannot share a mean.
  * The paired unit is the WORLD (episodes averaged within world first).
  * A contrast "exists" only when both arms cover every expected world of the
    pool (the bootstrap would otherwise silently use the intersection, and
    provider failures correlate with world size). Incomplete contrasts are
    emitted with status "incomplete" and no interval unless --allow-incomplete.
  * Arms that were not run are WRITTEN as "not run" rows, never omitted.
  * Beyond the v2 percentile CI each contrast reports a BCa interval, a
    stratified (scan-class signature) percentile interval, the leave-one-world-
    out range, the count of non-zero-delta worlds, the share carried by the top
    three worlds, an exact sign test and a sign-flip permutation p. The Holm
    value stored here (`perm_p_holm_cell`) is over every contrast of one (pool,
    noise) cell and is descriptive; the registered H2-H5 family lives in
    scripts/build_v22_registered.py.
  * Per-class recall carries exact (Clopper-Pearson) binomial intervals.

Sign convention everywhere: "A_minus_B" = EL(A) - EL(B); positive = B better.

The DEFAULT contrast list is infrastructure, not a registration: each entry is
marked registered=false. The prereg lane supplies --contrasts-json to label
the registered family; nothing here upgrades a contrast to confirmatory.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

SCRIPT = "scripts/build_v22_tables.py"
SCHEMA = "malha-v22-analysis-1"

# One writer per table file (docs/DECISIONS.md D106). TABLES are the files this
# script writes under <out-dir>/tables/ and nobody else does. DRAFT_TABLES are
# three tables whose file names under results/v22/tables/ and paper/tables/
# belong to scripts/build_v22_paper.py, which builds them from more inputs (the
# registered analysis, the transcription usage report, the frontier lane). This
# script still has a version of each from analysis.json alone, for monitoring a
# run before those inputs exist; it writes them only with --draft-tables, into
# <out-dir>/tables/draft/, and never under the names the paper builder owns.
TABLES = ("v22_primary_grid.tex", "v22_scan_noise.tex", "v22_sensitivity.tex",
          "v22_strict_citation.tex", "v22_subtle.tex", "v22_legacy_new_arms.tex")
DRAFT_TABLES = ("v22_contrasts.tex", "v22_api_costs.tex", "v22_frontier.tex")
DRAFT_DIR = "draft"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


B = _load("build_v2_tables")  # the single scoring path + price list
PROFILES = B.PROFILES
REWORKS = B.REWORKS
SCAN_CLASSES = B.SCAN_CLASSES
PRIMARY_PROFILE = "neutral"
PRIMARY_REWORK = REWORKS[0]
PRIMARY_KEY = f"{PRIMARY_PROFILE}_r{PRIMARY_REWORK}"

SCORER_MODES: dict[str, dict] = {
    "permissive": {},
    "strict": {"strict": True},
    "strict_cap3": {"strict": True, "citation_cap": 3},
    "strict_cap1": {"strict": True, "citation_cap": 1},
}

HYBRID = "agent_v2_vlm_book4+glm-flash"
VLM = "agent_v2_vlm+glm-flash"
FIXED = "agent_v2_fixed+glm-flash"
FLOOR = "ocr_rules_book4"
VLM_FLOOR = "ocr_rules_book4_vlm"
DESKEW_FLOOR = "ocr_rules_book4_deskew"

# Row order of every arm table; arms absent from the data render as "not run".
ARM_ORDER = ["file_as_is", "flag_everything", "malha_rules", "ocr_rules",
             "malha_rules_book4", FLOOR, DESKEW_FLOOR, VLM_FLOOR, FIXED, VLM, HYBRID]
NEW_IN_V22 = [DESKEW_FLOOR, VLM_FLOOR, HYBRID]

# (A, B, label). EL(A) - EL(B); positive = B better. registered=false until a
# --contrasts-json derived from the frozen registration says otherwise.
DEFAULT_CONTRASTS = [
    (FLOOR, HYBRID, "Strong floor vs maximized hybrid"),
    (FLOOR, VLM, "Strong floor vs pixel-vision agent"),
    (FLOOR, FIXED, "Strong floor vs text agent"),
    (FLOOR, VLM_FLOOR, "Tesseract floor vs stateless VLM-OCR floor"),
    (FLOOR, DESKEW_FLOOR, "Tesseract floor vs deskewed floor"),
    (VLM_FLOOR, HYBRID, "Stateless VLM-OCR floor vs maximized hybrid"),
    (VLM_FLOOR, VLM, "Stateless VLM-OCR floor vs pixel-vision agent"),
    (VLM, HYBRID, "Pre-pass ablation: malha_rules vs book4 pre-pass"),
    (FIXED, VLM, "Vision ablation: text vs pixels"),
    ("malha_rules", FLOOR, "Original floor vs strong floor"),
    ("malha_rules", HYBRID, "Original floor vs maximized hybrid"),
]
# (arm, comparator): which defects did `arm` add / lose relative to comparator
DEFAULT_ADDED_OVER = [(HYBRID, VLM_FLOOR), (HYBRID, FLOOR), (HYBRID, "malha_rules_book4"),
                      (VLM, FLOOR), (VLM_FLOOR, FLOOR)]


# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rows(paths: list[str], default_pool: str) -> tuple[dict[str, list[dict]], list[dict]]:
    """-> (pool -> rows, input manifest). Error rows are excluded and counted.
    A cell appearing twice across inputs is fatal: merge first."""
    by_pool: dict[str, list[dict]] = defaultdict(list)
    seen: dict[tuple, str] = {}
    inputs = []
    for path in paths:
        p = Path(path)
        n = n_err = 0
        with p.open() as f:
            for ln in f:
                if not ln.strip():
                    continue
                r = json.loads(ln)
                if "error" in r:
                    n_err += 1
                    continue
                pool = r.get("pool") or default_pool
                key = (pool, r["arm"], r["noise"], r["seed"], r.get("episode", 0))
                if key in seen:
                    raise SystemExit(f"duplicate cell {key} in {path} (first seen in "
                                     f"{seen[key]}) — run scripts/merge_v22_shards.py first")
                seen[key] = path
                by_pool[pool].append(r)
                n += 1
        inputs.append({"path": p.as_posix(), "sha256": sha256_file(p), "n_rows": n,
                       "n_error_rows_excluded": n_err})
    return dict(by_pool), inputs


# ---------------------------------------------------------------------------
# statistics (deterministic: fixed seeds, sorted worlds)
# ---------------------------------------------------------------------------
def _pct(sorted_vals: list[float], q: float) -> float:
    i = min(len(sorted_vals) - 1, max(0, int(q * len(sorted_vals))))
    return sorted_vals[i]


def bootstrap_mean(vals: dict[int, Decimal]) -> dict | None:
    """Percentile CI for one arm's mean over worlds (same seed / resample count
    as the paired bootstrap)."""
    seeds = sorted(vals)
    if len(seeds) < 5:
        return None
    rng = random.Random(B.BOOTSTRAP_SEED)
    x = [float(vals[s]) for s in seeds]
    n = len(x)
    means = sorted(sum(x[rng.randrange(n)] for _ in range(n)) / n
                   for _ in range(B.N_RESAMPLES))
    return {"ci95": [_pct(means, 0.025), _pct(means, 0.975)]}


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> list[float] | None:
    """Exact two-sided binomial interval by bisection on the binomial CDF."""
    if n == 0:
        return None

    def cdf(kk: int, p: float) -> float:
        return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(kk + 1))

    def bisect(below) -> float:
        """Largest p in [0, 1] for which below(p) holds (below is monotone)."""
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if below(mid):
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    # lower: P(X >= k | p) = alpha/2 ; upper: P(X <= k | p) = alpha/2
    lower = 0.0 if k == 0 else bisect(lambda p: 1 - cdf(k - 1, p) < alpha / 2)
    upper = 1.0 if k == n else bisect(lambda p: cdf(k, p) > alpha / 2)
    return [round(lower, 4), round(upper, 4)]


def sign_test_p(n_pos: int, n_neg: int) -> float | None:
    n = n_pos + n_neg
    if n == 0:
        return None
    k = min(n_pos, n_neg)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p)


def paired_stats(a: dict[int, Decimal], b: dict[int, Decimal],
                 strata: dict[int, str]) -> dict | None:
    """Everything reported for one paired contrast over the shared worlds."""
    base = B.paired_bootstrap(a, b)  # v2 percentile CI — unchanged path
    if base is None:
        return None
    shared = sorted(set(a) & set(b))
    d = [float(a[s] - b[s]) for s in shared]
    n = len(d)
    point = sum(d) / n
    nd = statistics.NormalDist()

    # one resample stream, reused for BCa
    rng = random.Random(B.BOOTSTRAP_SEED)
    boots = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n
                   for _ in range(B.N_RESAMPLES))
    # BCa
    bca = None
    prop = sum(1 for x in boots if x < point) / len(boots)
    jack = [(sum(d) - d[i]) / (n - 1) for i in range(n)]
    jm = sum(jack) / n
    den = sum((jm - j) ** 2 for j in jack)
    if 0 < prop < 1 and den > 0:
        z0 = nd.inv_cdf(prop)
        acc = sum((jm - j) ** 3 for j in jack) / (6 * den ** 1.5)
        ends = []
        for q in (0.025, 0.975):
            z = nd.inv_cdf(q)
            adj = nd.cdf(z0 + (z0 + z) / (1 - acc * (z0 + z)))
            ends.append(_pct(boots, adj))
        bca = ends

    # stratified percentile bootstrap: resample worlds within scan-class strata
    groups: dict[str, list[float]] = defaultdict(list)
    for s, x in zip(shared, d, strict=True):
        groups[strata.get(s, "none")].append(x)
    rng = random.Random(B.BOOTSTRAP_SEED)
    glist = [groups[g] for g in sorted(groups)]
    sboots = sorted(
        sum(g[rng.randrange(len(g))] for g in glist for _ in range(len(g))) / n
        for _ in range(B.N_RESAMPLES))

    # sign-flip permutation test on the mean
    rng = random.Random(B.BOOTSTRAP_SEED)
    hits = 0
    obs = abs(point)
    for _ in range(B.N_RESAMPLES):
        m = sum(x if rng.random() < 0.5 else -x for x in d) / n
        if abs(m) >= obs - 1e-9:
            hits += 1
    perm_p = (hits + 1) / (B.N_RESAMPLES + 1)

    n_pos = sum(1 for x in d if x > 0)
    n_neg = sum(1 for x in d if x < 0)
    tot_abs = sum(abs(x) for x in d)
    top3 = sum(sorted((abs(x) for x in d), reverse=True)[:3])
    return {
        **base,
        "ci95_bca": bca,
        "ci95_stratified": [_pct(sboots, 0.025), _pct(sboots, 0.975)],
        "n_strata": len(glist),
        "loo_range": [min(jack), max(jack)],
        "n_nonzero": n_pos + n_neg, "n_positive": n_pos, "n_negative": n_neg,
        "top3_abs_share": round(top3 / tot_abs, 4) if tot_abs > 0 else None,
        "sign_test_p": sign_test_p(n_pos, n_neg),
        "perm_p": perm_p,
        "sd_delta": statistics.stdev(d) if n > 1 else 0.0,
    }


def holm(pvals: dict[str, float]) -> dict[str, float]:
    order = sorted(pvals, key=lambda k: (pvals[k], k))
    m = len(order)
    out, running = {}, 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvals[k]))
        out[k] = running
    return out


# ---------------------------------------------------------------------------
# per-pool analysis
# ---------------------------------------------------------------------------
def world_strata(rows: list[dict]) -> dict[tuple[str, int], str]:
    """(noise, seed) -> scan-class signature of the world, from stored defects."""
    out = {}
    for r in rows:
        k = (r["noise"], r["seed"])
        if k not in out:
            cls = sorted({d["defect_class"] for d in r["defects"]
                          if d["defect_class"] in SCAN_CLASSES})
            out[k] = "+".join(cls) or "none"
    return out


def spec_is_registered_here(spec: dict, pool: str | None, noise: str,
                            slice_name: str) -> bool:
    """A contrast is registered only in the cell the frozen registration names
    (PRE-REGISTRATION-V3 §5): its pool, its noise level and its class slice.
    A spec without pool/noise keys keeps the pre-D054 behaviour (every cell)."""
    if not spec.get("registered", False):
        return False
    if spec.get("pool") is not None and pool is not None and spec["pool"] != pool:
        return False
    if spec.get("noise") is not None and spec["noise"] != noise:
        return False
    return spec.get("slice", "all") == slice_name


def contrast_block(wm: dict, noises: list[str], specs: list[dict], expected: dict[str, set],
                   strata: dict, allow_incomplete: bool, full: bool = True,
                   pool: str | None = None, slice_name: str = "all") -> dict:
    out = {}
    for noise in noises:
        fam_p = {}
        exp = expected.get(noise, set())
        st = {s: v for (nz, s), v in strata.items() if nz == noise}
        for spec in specs:
            a_name, b_name = spec["a"], spec["b"]
            key = f"{a_name}_minus_{b_name}|{noise}"
            a = wm.get(f"{a_name}|{noise}", {})
            b = wm.get(f"{b_name}|{noise}", {})
            meta = {"a": a_name, "b": b_name, "noise": noise, "label": spec.get("label", ""),
                    "registered": spec_is_registered_here(spec, pool, noise, slice_name),
                    "hypothesis": spec.get("hypothesis"),
                    "n_worlds_a": len(a), "n_worlds_b": len(b),
                    "expected_worlds": len(exp)}
            if not a or not b:
                out[key] = {**meta, "status": "not_run",
                            "missing_arms": [n for n, v in ((a_name, a), (b_name, b)) if not v]}
                continue
            complete = bool(exp) and set(a) >= exp and set(b) >= exp
            meta["complete"] = complete
            if not complete and not allow_incomplete:
                out[key] = {**meta, "status": "incomplete",
                            "n_shared": len(set(a) & set(b))}
                continue
            if full:
                bt = paired_stats(a, b, st)
            else:
                bt = B.paired_bootstrap(a, b)
            if bt is None:
                out[key] = {**meta, "status": "too_few_worlds",
                            "n_shared": len(set(a) & set(b))}
                continue
            out[key] = {**meta, "status": "ok" if complete else "incomplete_reported", **bt}
            if full:
                fam_p[key] = bt["perm_p"]
        # Descriptive only: Holm over every contrast computed in this (pool,
        # noise) cell. It is NOT the registered family (H2-H5 at their own
        # cells) — that one is computed by scripts/build_v22_registered.py (D054).
        for k, p in holm(fam_p).items():
            out[k]["perm_p_holm_cell"] = p
            out[k]["holm_cell_family_size"] = len(fam_p)
    return out


def analyse_pool(pool: str, rows: list[dict], specs: list[dict], added_over: list[tuple],
                 expected_seeds: set[int] | None, allow_incomplete: bool,
                 primary_mode: str) -> dict:
    noises = sorted({r["noise"] for r in rows})
    arms = sorted({r["arm"] for r in rows})
    strata = world_strata(rows)
    seeds_by_noise: dict[str, set] = defaultdict(set)
    for r in rows:
        seeds_by_noise[r["noise"]].add(r["seed"])
    expected = {nz: (set(expected_seeds) if expected_seeds else set(seeds_by_noise[nz]))
                for nz in noises}

    # ---- provenance & completeness
    cell_eps: dict[tuple, Counter] = defaultdict(Counter)
    for r in rows:
        cell_eps[(r["arm"], r["noise"])][r["seed"]] += 1
    cells = {}
    for (arm, noise), c in sorted(cell_eps.items()):
        miss = sorted(expected[noise] - set(c))
        cells[f"{arm}|{noise}"] = {
            "n_worlds": len(c), "n_episodes": sum(c.values()),
            "episodes_per_world_min": min(c.values()),
            "episodes_per_world_max": max(c.values()),
            "expected_worlds": len(expected[noise]),
            "complete": not miss, "missing_seeds": miss}

    def count(field):
        c = Counter()
        for r in rows:
            v = r.get(field)
            c[json.dumps(v) if isinstance(v, (list, dict)) else str(v)] += 1
        return dict(sorted(c.items()))

    strata_counts: dict[str, dict] = {}
    class_worlds: dict[str, dict] = {}
    for noise in noises:
        st = {s: v for (nz, s), v in strata.items() if nz == noise}
        strata_counts[noise] = dict(sorted(Counter(st.values()).items()))
        cw = Counter()
        for sig in st.values():
            for cls in sig.split("+"):
                if cls != "none":
                    cw[cls] += 1
        class_worlds[noise] = {cls: cw.get(cls, 0) for cls in SCAN_CLASSES}
    out: dict = {
        "provenance": {
            "n_rows": len(rows), "noises": noises, "arms": arms,
            "gen_version": count("gen_version"), "scan_noise": count("scan_noise"),
            "ocr_backend": count("ocr_backend"),
            "ocr_backend_observed": count("ocr_backend_observed"),
            "runner_version": count("runner_version"), "model": count("model"),
            "prepass": count("prepass"),
            "expected_worlds_source": "explicit" if expected_seeds else "union_of_observed_seeds",
            "scan_strata_worlds": strata_counts,
            "scan_class_worlds": class_worlds,
        },
        "cells": cells,
        "primary_scorer_mode": primary_mode,
    }

    # ---- grids
    wm_cache: dict[tuple, dict] = {}

    def wm(profile=PRIMARY_PROFILE, rework=PRIMARY_REWORK, mode=primary_mode, cls=None):
        key = (profile, str(rework), mode, cls)
        if key not in wm_cache:
            wm_cache[key] = B.world_means(
                rows, profile, rework,
                class_filter=set(SCAN_CLASSES) if cls == "scan" else None,
                **SCORER_MODES[mode])
        return wm_cache[key]

    def grid_of(w: dict, with_ci: bool) -> dict:
        g = {}
        for arm_noise, sm in sorted(w.items()):
            vals = list(sm.values())
            e = {"mean_loss": float(sum(vals) / len(vals)), "n_worlds": len(vals),
                 "complete": cells[arm_noise]["complete"]}
            if with_ci:
                ci = bootstrap_mean(sm)
                e["ci95"] = ci["ci95"] if ci else None
            g[arm_noise] = e
        return g

    out["grid"] = {f"{p}_r{rw}": grid_of(wm(p, rw), p == PRIMARY_PROFILE and rw == PRIMARY_REWORK)
                   for p in PROFILES for rw in REWORKS}
    out["scorer_mode_grid_neutral_r250"] = {m: grid_of(wm(mode=m), False) for m in SCORER_MODES}
    # v2-compatible key names for the paper hooks
    out["strict_grid_neutral_r250"] = out["scorer_mode_grid_neutral_r250"]["strict"]
    out["citation_cap_grid_neutral_r250"] = {}
    for cap in (None, 3, 1):
        w = B.world_means(rows, PRIMARY_PROFILE, PRIMARY_REWORK, citation_cap=cap)
        out["citation_cap_grid_neutral_r250"]["uncapped" if cap is None else f"cap{cap}"] = {
            k: {"mean_loss": float(sum(sm.values()) / len(sm)), "n_worlds": len(sm)}
            for k, sm in sorted(w.items())}

    # ---- contrasts
    out["contrasts"] = contrast_block(wm(), noises, specs, expected, strata, allow_incomplete,
                                      pool=pool)
    out["scan_slice_contrasts"] = contrast_block(wm(cls="scan"), noises, specs, expected,
                                                 strata, allow_incomplete, pool=pool,
                                                 slice_name="scan_classes")
    out["contrasts_by_scorer_mode"] = {
        m: contrast_block(wm(mode=m), noises, specs, expected, strata, allow_incomplete,
                          full=False, pool=pool)
        for m in SCORER_MODES}
    out["sensitivity_contrasts"] = {
        f"{p}_r{rw}": contrast_block(wm(p, rw), noises, specs, expected, strata,
                                     allow_incomplete, full=False, pool=pool)
        for p in PROFILES for rw in REWORKS}

    # ---- per-class recall, loss decomposition, matched sets
    cls_stats: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    decomp: dict[str, dict] = defaultdict(lambda: {
        "n_ep": 0, "total_loss": 0.0, "fp_loss": 0.0, "tp": 0, "fp": 0, "fn": 0,
        "rejected": 0, "tool_calls": 0})
    matched_by: dict[tuple, tuple[set, int, list]] = {}
    for r in rows:
        loss, s = B._score_row(r, PRIMARY_PROFILE, PRIMARY_REWORK, **SCORER_MODES[primary_mode])
        matched = set(s["matched_defects"])
        matched_by[(r["arm"], r["noise"], r["seed"], r.get("episode", 0))] = (
            matched, s["fp"], [d["defect_class"] for d in r["defects"]])
        acc = decomp[f"{r['arm']}|{r['noise']}"]
        acc["n_ep"] += 1
        acc["total_loss"] += float(loss)
        acc["fp_loss"] += float(PRIMARY_REWORK * s["fp"])
        acc["tp"] += s["tp"]
        acc["fp"] += s["fp"]
        acc["fn"] += s["fn"]
        acc["rejected"] += int(r.get("n_rejected", 0) or 0)
        acc["tool_calls"] += int(r.get("n_tool_calls", 0) or 0)
        for i, d in enumerate(r["defects"]):
            st = cls_stats[(r["arm"], r["noise"], d["defect_class"])]
            st[1] += 1
            st[0] += i in matched
    out["per_class_recall"] = {}
    for (arm, noise, cls), (h, t) in sorted(cls_stats.items()):
        out["per_class_recall"].setdefault(f"{arm}|{noise}", {})[cls] = {
            "hit": h, "total": t, "recall": round(h / t, 4) if t else None,
            "ci95_exact": clopper_pearson(h, t)}
    out["per_class_recall_unit"] = ("defect instances over episodes; with k>1 episodes "
                                    "per world the exact interval treats repeats as "
                                    "independent and is too narrow")
    out["loss_decomposition"] = {}
    for key, v in sorted(decomp.items()):
        tot = v["total_loss"]
        out["loss_decomposition"][key] = {
            **v, "fn_loss": max(0.0, tot - v["fp_loss"]),
            "fp_share": round(v["fp_loss"] / tot, 4) if tot > 0 else 0.0,
            "fp_per_episode": round(v["fp"] / v["n_ep"], 4),
            "tool_calls_per_episode": round(v["tool_calls"] / v["n_ep"], 4)}

    # ---- what an arm adds over a comparator, defect by defect (G13)
    out["added_over"] = {}
    for noise in noises:
        for arm, comp in added_over:
            key = f"{arm}_over_{comp}|{noise}"
            acc = {"n_episode_pairs": 0, "n_worlds": 0, "added_tp": 0, "lost_tp": 0,
                   "fp_arm": 0, "fp_comparator": 0, "added_tp_by_class": Counter(),
                   "lost_tp_by_class": Counter()}
            worlds = set()
            for (a_, nz, seed, ep), (m_arm, fp_arm, classes) in sorted(matched_by.items()):
                if a_ != arm or nz != noise:
                    continue
                other = matched_by.get((comp, noise, seed, ep)) or \
                    matched_by.get((comp, noise, seed, 0))
                if other is None:
                    continue
                m_cmp, fp_cmp, _ = other
                acc["n_episode_pairs"] += 1
                worlds.add(seed)
                acc["fp_arm"] += fp_arm
                acc["fp_comparator"] += fp_cmp
                for i in m_arm - m_cmp:
                    acc["added_tp"] += 1
                    acc["added_tp_by_class"][classes[i]] += 1
                for i in m_cmp - m_arm:
                    acc["lost_tp"] += 1
                    acc["lost_tp_by_class"][classes[i]] += 1
            if not acc["n_episode_pairs"]:
                out["added_over"][key] = {"status": "not_run"}
                continue
            acc["n_worlds"] = len(worlds)
            acc["added_tp_by_class"] = dict(sorted(acc["added_tp_by_class"].items()))
            acc["lost_tp_by_class"] = dict(sorted(acc["lost_tp_by_class"].items()))
            out["added_over"][key] = {"status": "ok", **acc}

    # ---- measured-token cost rollup
    cost: dict[str, dict] = defaultdict(lambda: {
        "episodes": 0, "usage_rows": 0, "prompt_tokens": 0, "completion_tokens": 0,
        "n_requests": 0, "worlds": set(), "family": None})
    for r in rows:
        pt, ct = int(r.get("prompt_tokens") or 0), int(r.get("completion_tokens") or 0)
        if "+" not in r["arm"] and not (pt + ct):
            continue
        c = cost[f"{r['arm']}|{r['noise']}"]
        c["episodes"] += 1
        c["worlds"].add(r["seed"])
        c["family"] = r.get("family") or (r["arm"].split("+", 1)[1] if "+" in r["arm"] else None)
        if pt + ct:
            c["usage_rows"] += 1
            c["prompt_tokens"] += pt
            c["completion_tokens"] += ct
            c["n_requests"] += int(r.get("n_requests") or r.get("vlm_ocr_requests") or 0)
    out["api_costs"] = {}
    for key, c in sorted(cost.items()):
        e = {k: v for k, v in c.items() if k not in ("worlds", "family")}
        e["n_worlds"] = len(c["worlds"])
        e["family"] = c["family"]
        e["usage_coverage"] = round(c["usage_rows"] / c["episodes"], 4)
        price = B.TOKEN_PRICES.get(c["family"])
        if price and c["usage_rows"]:
            ic = c["prompt_tokens"] * price[0] / 1_000_000
            oc = c["completion_tokens"] * price[1] / 1_000_000
            e.update({"price_input_per_1m": price[0], "price_output_per_1m": price[1],
                      "total_cost_usd": round(ic + oc, 4),
                      "mean_cost_per_usage_row_usd": round((ic + oc) / c["usage_rows"], 4),
                      "mean_cost_per_world_usd": round((ic + oc) / len(c["worlds"]), 4)})
        else:
            e["price_note"] = ("no price entry for this family in "
                               "scripts/build_v2_tables.py::TOKEN_PRICES"
                               if c["usage_rows"] else "no usage captured")
        out["api_costs"][key] = e
    return out


# ---------------------------------------------------------------------------
# LaTeX (one tabular per file; first line names script + artifact)
# ---------------------------------------------------------------------------
def esc(s: str) -> str:
    return str(s).replace("_", "\\_").replace("%", "\\%").replace("&", "\\&")


def tt(s: str) -> str:
    return f"\\texttt{{{esc(s)}}}"


def header(artifact: str, note: str = "") -> str:
    return (f"% auto-generated by {SCRIPT} from {artifact} — do not hand-edit"
            + (f" ({note})" if note else ""))


def tabular(cols: str, head: list[str], body: list[list[str]], artifact: str,
            note: str = "") -> str:
    lines = [header(artifact, note), f"\\begin{{tabular}}{{{cols}}}", "\\toprule",
             " & ".join(head) + " \\\\", "\\midrule"]
    lines += [" & ".join(r) + " \\\\" for r in body]
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def fmt_ci(c: dict) -> str:
    if c.get("status") == "not_run":
        return "not run"
    if c.get("status") in ("incomplete", "too_few_worlds"):
        return f"incomplete ({c['n_worlds_a']}/{c['n_worlds_b']} of {c['expected_worlds']})"
    lo, hi = c["ci95"]
    s = f"{c['point']:+,.0f} [{lo:+,.0f}, {hi:+,.0f}]"
    return f"\\textbf{{{s}}}" if c["excludes_zero"] else s


def pool_arm_order(pa: dict) -> list[str]:
    extra = [a for a in pa["provenance"]["arms"] if a not in ARM_ORDER]
    return ARM_ORDER + extra


def tex_grid(pool: str, pa: dict, artifact: str) -> str:
    noises = pa["provenance"]["noises"]
    g = pa["grid"][PRIMARY_KEY]
    body = []
    for arm in pool_arm_order(pa):
        row = [tt(arm)]
        for nz in noises:
            e = g.get(f"{arm}|{nz}")
            c = pa["cells"].get(f"{arm}|{nz}")
            if not e:
                row += ["not run", "--"]
                continue
            ci = f" [{e['ci95'][0]:,.0f}, {e['ci95'][1]:,.0f}]" if e.get("ci95") else ""
            k = (f"{c['episodes_per_world_min']}" if c["episodes_per_world_min"]
                 == c["episodes_per_world_max"]
                 else f"{c['episodes_per_world_min']}--{c['episodes_per_world_max']}")
            row += [f"{e['mean_loss']:,.0f}{ci}",
                    f"{c['n_worlds']}/{c['expected_worlds']}$\\times${k}"]
        body.append(row)
    head = ["arm"] + [x for nz in noises
                      for x in (f"{esc(nz)}: mean EL [95\\% CI] (BRL)", "worlds$\\times k$")]
    gv = ",".join(pa["provenance"]["gen_version"])
    return tabular("l" + "rr" * len(noises), head, body, artifact,
                   f"pool {pool}, gen_version {gv}, {PRIMARY_KEY}")


def tex_contrasts(pool: str, pa: dict, artifact: str, key: str = "contrasts") -> str:
    body = []
    for c in pa[key].values():
        tag = "registered" if c["registered"] else "unregistered"
        name = f"{esc(c['label'])}: {tt(c['a'])} $-$ {tt(c['b'])} ({esc(c['noise'])})"
        if c["status"] in ("ok", "incomplete_reported"):
            bca = (f"[{c['ci95_bca'][0]:+,.0f}, {c['ci95_bca'][1]:+,.0f}]"
                   if c.get("ci95_bca") else "--")
            ph = f"{c['perm_p']:.4f}" if "perm_p" in c else "--"
            body.append([name, tag, fmt_ci(c), bca, ph,
                         f"{c['n_nonzero']}", f"{c['n_worlds']}/{c['expected_worlds']}"])
        else:
            body.append([name, tag, fmt_ci(c), "--", "--", "--",
                         f"--/{c['expected_worlds']}"])
    head = ["contrast (positive = second arm better)", "status",
            "$\\Delta$EL [95\\% CI] (BRL)", "BCa 95\\%", "perm.\\ $p$ (uncorr.)",
            "worlds $\\Delta\\neq0$", "$n$"]
    return tabular("llrrrrr", head, body, artifact, f"pool {pool}, key {key}")


def tex_scan_recall(pool: str, pa: dict, artifact: str) -> str:
    body = []
    for arm in pool_arm_order(pa):
        for nz in pa["provenance"]["noises"]:
            rec = pa["per_class_recall"].get(f"{arm}|{nz}")
            row = [tt(arm), esc(nz)]
            for cls in SCAN_CLASSES:
                e = (rec or {}).get(cls)
                if rec is None:
                    row.append("not run")
                elif e is None:
                    row.append("0 inst.")
                else:
                    lo, hi = e["ci95_exact"]
                    row.append(f"{e['hit']}/{e['total']} [{lo:.2f}, {hi:.2f}]")
            body.append(row)
    head = ["arm", "noise"] + [tt(c.replace("scan_", "")) for c in SCAN_CLASSES]
    return tabular("ll" + "r" * len(SCAN_CLASSES), head, body, artifact,
                   f"pool {pool}; hit/instances [exact 95% interval]")


def tex_sensitivity(pool: str, pa: dict, artifact: str) -> str:
    keys = [f"{p}_r{rw}" for p in PROFILES for rw in REWORKS]
    names = list(pa["contrasts"].keys())
    body = []
    for k in names:
        c0 = pa["contrasts"][k]
        row = [f"{tt(c0['a'])} $-$ {tt(c0['b'])} ({esc(c0['noise'])})"]
        for sk in keys:
            c = pa["sensitivity_contrasts"][sk][k]
            row.append(fmt_ci(c) if c["status"] in ("ok", "incomplete_reported")
                       else ("not run" if c["status"] == "not_run" else "incomplete"))
        body.append(row)
    head = ["contrast"] + [k.replace("_r", " / R\\$") for k in keys]
    return tabular("l" + "r" * len(keys), head, body, artifact, f"pool {pool}")


def tex_strict(pool: str, pa: dict, artifact: str) -> str:
    modes = list(SCORER_MODES)
    body = []
    for arm in pool_arm_order(pa):
        for nz in pa["provenance"]["noises"]:
            row = [tt(arm), esc(nz)]
            for m in modes:
                e = pa["scorer_mode_grid_neutral_r250"][m].get(f"{arm}|{nz}")
                row.append(f"{e['mean_loss']:,.0f}" if e else "not run")
            body.append(row)
    return tabular("ll" + "r" * len(modes), ["arm", "noise"] + [esc(m) for m in modes],
                   body, artifact, f"pool {pool}, mean EL (BRL), {PRIMARY_KEY}")


def tex_costs(pools: dict, artifact: str) -> str:
    body = []
    for pool, pa in pools.items():
        for key, c in pa["api_costs"].items():
            arm, nz = key.split("|")
            if "total_cost_usd" in c:
                body.append([esc(pool), tt(arm), esc(nz),
                             f"{c['usage_rows']}/{c['episodes']}",
                             f"{c['prompt_tokens'] / 1e6:.2f}",
                             f"{c['completion_tokens'] / 1e6:.2f}",
                             f"{c['price_input_per_1m']}/{c['price_output_per_1m']}",
                             f"{c['total_cost_usd']:.2f}",
                             f"{c['mean_cost_per_world_usd']:.3f}"])
            else:
                body.append([esc(pool), tt(arm), esc(nz),
                             f"{c['usage_rows']}/{c['episodes']}",
                             f"{c['prompt_tokens'] / 1e6:.2f}",
                             f"{c['completion_tokens'] / 1e6:.2f}", "unpriced", "--", "--"])
    if not body:
        body = [["\\multicolumn{9}{l}{no API episodes with captured usage — not run}"]]
    head = ["pool", "arm", "noise", "usage rows", "in (M tok)", "out (M tok)",
            "USD/1M in/out", "total USD", "USD/world"]
    return tabular("lllrrrrrr", head, body, artifact, "measured tokens x list price")


# Subtle slice columns (PRE-REGISTRATION-V3 s.8, s.9.1; docs/DECISIONS.md D058): the
# date-format class is its own column and is named as such, the three semantic
# classes follow (one of them is a book class, not a scan class), then the scan
# class that was not reworded.
SUBTLE_CLASSES = ["scan_cutoff_delivery", "scan_personal_expense",
                  "scan_ineligible_credit_desc", "expense_personal_mixed",
                  "scan_value_alteration"]
SUBTLE_NOTE = {"scan_cutoff_delivery": " (date)", "scan_personal_expense": " (sem.)",
               "scan_ineligible_credit_desc": " (sem.)", "expense_personal_mixed": " (sem.)",
               "scan_value_alteration": " (orig.)"}


def tex_subtle(pool: str, pa: dict | None, artifact: str) -> str:
    if pa is None:
        return tabular("l", ["subtle slice"],
                       [[f"not run — no rows for pool {tt(pool)}"]], artifact)
    g = pa["grid"][PRIMARY_KEY]
    body = []
    for arm in pool_arm_order(pa):
        for nz in pa["provenance"]["noises"]:
            e = g.get(f"{arm}|{nz}")
            rec = pa["per_class_recall"].get(f"{arm}|{nz}", {})
            row = [tt(arm), esc(nz)]
            if not e:
                row += ["not run"] + ["--"] * (len(SUBTLE_CLASSES) + 1)
            else:
                c = pa["contrasts"].get(f"{FLOOR}_minus_{arm}|{nz}")
                row.append(f"{e['mean_loss']:,.0f}")
                row.append(fmt_ci(c) if c else "--")
                for cls in SUBTLE_CLASSES:
                    r = rec.get(cls)
                    row.append(f"{r['hit']}/{r['total']}" if r else "0 inst.")
            body.append(row)
    head = ["arm", "noise", "mean EL (BRL)", f"{tt(FLOOR)} $-$ arm [95\\% CI]"] + \
        [tt(c.replace("scan_", "")) + SUBTLE_NOTE.get(c, "") for c in SUBTLE_CLASSES]
    return tabular("llrr" + "r" * len(SUBTLE_CLASSES), head, body, artifact,
                   f"pool {pool}; date = date-format change, sem. = semantic rewording "
                   "(PRE-REGISTRATION-V3 s.9.1), orig. = wording unchanged")


def tex_legacy_new(pool: str, pa: dict | None, artifact: str) -> str:
    if pa is None:
        return tabular("l", ["legacy locked pool"],
                       [[f"not run — no rows for pool {tt(pool)}"]], artifact)
    g = pa["grid"][PRIMARY_KEY]
    body = []
    for arm in NEW_IN_V22:
        for nz in pa["provenance"]["noises"]:
            e = g.get(f"{arm}|{nz}")
            row = [tt(arm), esc(nz), "exploratory"]
            if not e:
                row += ["not run", "--", "--", "--"]
            else:
                c1 = pa["contrasts"].get(f"{FLOOR}_minus_{arm}|{nz}")
                c2 = pa["contrasts"].get(f"{VLM}_minus_{arm}|{nz}")
                row += [f"{e['mean_loss']:,.0f}", f"{e['n_worlds']}",
                        fmt_ci(c1) if c1 else "--", fmt_ci(c2) if c2 else "--"]
            body.append(row)
    head = ["arm", "noise", "status", "mean EL (BRL)", "worlds",
            f"{tt(FLOOR)} $-$ arm", f"{tt(VLM)} $-$ arm"]
    return tabular("lllrrrr", head, body, artifact,
                   f"pool {pool}, gen_version {','.join(pa['provenance']['gen_version'])}")


def tex_frontier(pools: dict, families: list[str], artifact: str) -> str:
    body = []
    for pool, pa in pools.items():
        for key, d in pa["loss_decomposition"].items():
            arm, nz = key.split("|")
            if "+" in arm and arm.split("+", 1)[1] in families:
                e = pa["grid"][PRIMARY_KEY][key]
                body.append([esc(pool), tt(arm), esc(nz), f"{e['mean_loss']:,.0f}",
                             f"{d['fp_per_episode']:.2f}", f"{e['n_worlds']}"])
    if not body:
        fam = ", ".join(families) if families else "none configured"
        msg = f"not run — no episodes for a non-flash family ({esc(fam)})"
        body = [[f"\\multicolumn{{6}}{{l}}{{{msg}}}"]]
    return tabular("lllrrr", ["pool", "arm", "noise", "mean EL (BRL)", "FP/episode", "worlds"],
                   body, artifact)


# ---------------------------------------------------------------------------
def load_contrast_specs(path: str | None) -> tuple[list[dict], list[tuple], str]:
    if not path:
        return ([{"a": a, "b": b, "label": lab, "registered": False}
                 for a, b, lab in DEFAULT_CONTRASTS], list(DEFAULT_ADDED_OVER),
                "builtin DEFAULT_CONTRASTS (unregistered)")
    cfg = json.loads(Path(path).read_text())
    specs = cfg["contrasts"] if isinstance(cfg, dict) else cfg
    added = [tuple(x) for x in cfg.get("added_over", DEFAULT_ADDED_OVER)] \
        if isinstance(cfg, dict) else list(DEFAULT_ADDED_OVER)
    return specs, added, f"{path} sha256={sha256_file(Path(path))}"


def expected_from_campaign(config: str | None, sets: list[str]) -> dict[str, set[int]]:
    camp_mod = _load("run_v22_campaign")
    camp = camp_mod.load_campaign(config, sets)
    R = _load("run_v2_ablation")
    return {name: set(R.parse_seeds(str(p["seeds"]))) for name, p in camp["pools"].items()}


def build(episodes: list[str], default_pool: str, specs: list[dict], added: list[tuple],
          expected: dict[str, set[int]], allow_incomplete: bool,
          primary_mode: str) -> dict:
    by_pool, inputs = load_rows(episodes, default_pool)
    analysis = {
        "schema": SCHEMA, "generated_by": SCRIPT, "inputs": inputs,
        "scoring": {"primary_profile": PRIMARY_PROFILE, "primary_rework": str(PRIMARY_REWORK),
                    "primary_scorer_mode": primary_mode,
                    "bootstrap_seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES,
                    "paired_unit": "world",
                    "sign_convention": "A_minus_B = EL(A) - EL(B); positive = B better"},
        "allow_incomplete": allow_incomplete,
        "pools": {},
    }
    for pool in sorted(by_pool):
        analysis["pools"][pool] = analyse_pool(
            pool, by_pool[pool], specs, added, expected.get(pool), allow_incomplete,
            primary_mode)
    return analysis


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--episodes", action="append", required=True,
                    help="merged episodes JSONL (repeatable)")
    ap.add_argument("--default-pool", default="legacy_v2",
                    help="pool label for rows without one (legacy v2 files)")
    ap.add_argument("--out-dir", default="results/v22")
    ap.add_argument("--analysis-name", default="analysis.json")
    ap.add_argument("--paper-tables-dir", default=None,
                    help="also write v22_*.tex here (paper lane opt-in; off by default)")
    ap.add_argument("--draft-tables", action="store_true",
                    help="also write this script's analysis-only versions of v22_contrasts, "
                         "v22_api_costs and v22_frontier to <out-dir>/tables/draft/ (monitoring; "
                         "the files of those names elsewhere are scripts/build_v22_paper.py's)")
    ap.add_argument("--main-pool", default="v22")
    ap.add_argument("--subtle-pool", default="v22_subtle")
    ap.add_argument("--legacy-pool", default="legacy_v2")
    ap.add_argument("--contrasts-json", default=None)
    ap.add_argument("--expect-campaign", action="store_true",
                    help="expected worlds per pool = the campaign's seed ranges")
    ap.add_argument("--config", default=None)
    ap.add_argument("--set", action="append", default=[], dest="sets")
    ap.add_argument("--expect-seeds", action="append", default=[],
                    help="pool=601-660, repeatable (overrides the campaign)")
    ap.add_argument("--allow-incomplete", action="store_true",
                    help="report intervals for contrasts missing worlds (monitoring only)")
    ap.add_argument("--primary-scorer-mode", default="permissive", choices=list(SCORER_MODES))
    ap.add_argument("--frontier-families", default="",
                    help="comma list of non-flash families for v22_frontier.tex")
    a = ap.parse_args(argv)

    specs, added, spec_src = load_contrast_specs(a.contrasts_json)
    expected: dict[str, set[int]] = {}
    if a.expect_campaign:
        expected.update(expected_from_campaign(a.config, a.sets))
    R = _load("run_v2_ablation")
    for item in a.expect_seeds:
        pool, _, spec = item.partition("=")
        expected[pool] = set(R.parse_seeds(spec))

    analysis = build(a.episodes, a.default_pool, specs, added, expected, a.allow_incomplete,
                     a.primary_scorer_mode)
    analysis["contrast_spec_source"] = spec_src
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    apath = out_dir / a.analysis_name
    apath.write_text(json.dumps(analysis, indent=1, sort_keys=True) + "\n")

    pools = analysis["pools"]
    art = apath.as_posix()
    main_pa = pools.get(a.main_pool)
    tables: dict[str, str] = {}
    drafts: dict[str, str] = {}
    if main_pa is not None:
        tables["v22_primary_grid.tex"] = tex_grid(a.main_pool, main_pa, art)
        drafts["v22_contrasts.tex"] = tex_contrasts(a.main_pool, main_pa, art)
        tables["v22_scan_noise.tex"] = tex_scan_recall(a.main_pool, main_pa, art)
        tables["v22_sensitivity.tex"] = tex_sensitivity(a.main_pool, main_pa, art)
        tables["v22_strict_citation.tex"] = tex_strict(a.main_pool, main_pa, art)
    else:
        missing = tabular("l", ["v2.2 regenerated pool"],
                          [[f"not run — no rows for pool {tt(a.main_pool)}"]], art)
        for name in ("v22_primary_grid.tex", "v22_scan_noise.tex",
                     "v22_sensitivity.tex", "v22_strict_citation.tex"):
            tables[name] = missing
        drafts["v22_contrasts.tex"] = missing
    tables["v22_subtle.tex"] = tex_subtle(a.subtle_pool, pools.get(a.subtle_pool), art)
    tables["v22_legacy_new_arms.tex"] = tex_legacy_new(a.legacy_pool, pools.get(a.legacy_pool),
                                                       art)
    drafts["v22_api_costs.tex"] = tex_costs(pools, art)
    drafts["v22_frontier.tex"] = tex_frontier(
        pools, [f for f in a.frontier_families.split(",") if f], art)
    # the split is the contract, so a table added to one side without the other stops here
    if set(tables) != set(TABLES) or set(drafts) != set(DRAFT_TABLES):
        raise SystemExit(f"{SCRIPT}: tables written {sorted(tables)} / drafts {sorted(drafts)} "
                         "do not match TABLES / DRAFT_TABLES (docs/DECISIONS.md D106)")
    dirs = [out_dir / "tables"] + ([Path(a.paper_tables_dir)] if a.paper_tables_dir else [])
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        for name, text in tables.items():
            (d / name).write_text(text)
    if a.draft_tables:
        dd = out_dir / "tables" / DRAFT_DIR
        dd.mkdir(parents=True, exist_ok=True)
        for name, text in drafts.items():
            (dd / name).write_text(text)
        dirs.append(dd)

    print(f"analysis: {sum(i['n_rows'] for i in analysis['inputs'])} rows, "
          f"pools {sorted(pools)} -> {apath}")
    for pool, pa in pools.items():
        st = Counter(c["status"] for c in pa["contrasts"].values())
        print(f"  {pool}: contrasts {dict(sorted(st.items()))}")
    print(f"tables: {len(tables)} files"
          + (f" and {len(drafts)} drafts" if a.draft_tables else "")
          + f" -> {', '.join(str(d) for d in dirs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
