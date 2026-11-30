"""Post hoc companion to the registered v2.2 analysis: signs, floors, replication, cost.

    uv run python scripts/build_v22_posthoc.py

Reads the merged episode files, the frozen contrast list, the merge manifests
and the v2.1 analysis; writes results/v22/analysis_posthoc.json. Nothing here
is a registered reading and nothing here changes one: the registered verdicts
stay in results/v22/registered_analysis.json (scripts/build_v22_registered.py).
Every paired number is produced by that script's `contrast` function, so the
scorer, the world means, the bootstrap seed and the resample count are the
registered ones. Sections:

  registered_per_world  H1-H5 again, with what the mean hides: worlds where
                        each arm is cheaper, ties, the exact sign test, the
                        median, the mean without the three largest worlds,
                        true and false positives per arm, and the FP rework
                        price at which the mean difference is zero.
  floor_vs_agent        every measured agent arm against every measured
                        floor, per pool and noise level (AGENTS.md rule 4).
  ladder                each arm's mean EL on its own worlds and on the worlds
                        every agent arm of the cell completed.
  replication_v21       the v2.1 contrasts next to the same contrast on the
                        regenerated pool, with a two-sample bootstrap of the
                        difference between pools (PRE-REGISTRATION-V3 §10).
  completeness          worlds done / planned per cell, why worlds are missing,
                        and what a missing world could at most be worth.
  cost                  measured tokens at list price per world, per arm.

Lost worlds are never imputed (PRE-REGISTRATION-V3 §7). `missing_worlds`
reports a bound from the arm that did run (an arm's loss is never below zero);
it is a bound, not an estimate, and it is not used in any interval.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_posthoc.py"
SCHEMA = "malha-v22-posthoc-1"
V22 = Path("results/v22")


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
B = T.B

AGENTS = [T.FIXED, T.VLM, T.HYBRID]
FLOORS = ["file_as_is", "flag_everything", "malha_rules", "ocr_rules", "malha_rules_book4",
          T.FLOOR, "ocr_rules_reocr", "ocr_rules_book4_reocr", "ocr_rules_deskew",
          T.DESKEW_FLOOR, "ocr_rules_vlm", T.VLM_FLOOR]
NOISES = ["clean", "mild_scan", "noisy_scan"]
ZERO = Decimal(0)
MAIN_MANIFEST = "episodes_v22"

# v2.1 contrasts rerun on the regenerated pool. `v21_key` names the entry of
# results/v2/analysis.json that the v2.1 paper printed (None: not printed there).
REPLICATION = [
    {"id": "ocr_rules_minus_vlm_agent", "a": "ocr_rules", "b": T.VLM, "slice": "all",
     "v21_section": "contrasts", "v21_key": "ocr_minus_agent_v2_vlm+glm-flash",
     "claim": "pixel-vision agent cheaper than the naive OCR floor"},
    {"id": "ocr_rules_minus_fixed_agent", "a": "ocr_rules", "b": T.FIXED, "slice": "all",
     "v21_section": "contrasts", "v21_key": "ocr_minus_agent_v2_fixed+glm-flash",
     "claim": "text agent against the naive OCR floor"},
    {"id": "fixed_minus_vlm_agent_scan_slice", "a": T.FIXED, "b": T.VLM,
     "slice": "scan_classes", "v21_section": "scan_slice_contrasts",
     "v21_key": "fixed_minus_vlm+glm-flash",
     "claim": "pixel access cheaper than text on the scan classes (registered H3)"},
    {"id": "fixed_minus_vlm_agent", "a": T.FIXED, "b": T.VLM, "slice": "all",
     "v21_section": "contrasts", "v21_key": "fixed_minus_vlm+glm-flash",
     "claim": "pixel access cheaper than text, all classes"},
    {"id": "malha_rules_minus_vlm_agent", "a": "malha_rules", "b": T.VLM, "slice": "all",
     "v21_section": "contrasts", "v21_key": "rules_minus_agent_v2_vlm+glm-flash",
     "claim": "pixel-vision agent cheaper than the original engine"},
    {"id": "malha_rules_minus_fixed_agent", "a": "malha_rules", "b": T.FIXED, "slice": "all",
     "v21_section": "contrasts", "v21_key": "rules_minus_agent_v2_fixed+glm-flash",
     "claim": "text agent cheaper than the original engine"},
    {"id": "book4_floor_minus_vlm_agent", "a": T.FLOOR, "b": T.VLM, "slice": "all",
     "v21_section": "contrasts", "v21_key": "book4_minus_agent_v2_vlm+glm-flash",
     "claim": "pixel-vision agent against the strong floor"},
    {"id": "book4_floor_minus_fixed_agent", "a": T.FLOOR, "b": T.FIXED, "slice": "all",
     "v21_section": "contrasts", "v21_key": "book4_minus_agent_v2_fixed+glm-flash",
     "claim": "text agent against the strong floor"},
]


# ---------------------------------------------------------------------------
# per-world pieces
# ---------------------------------------------------------------------------
def world_counts(rows: list[dict], arm: str, noise: str, mode: str = "permissive",
                 slice_name: str = "all") -> dict[int, dict]:
    """seed -> mean over episodes of tp / fp / fn and of the loss from misses
    alone (rework price zero). Same scorer call as the contrasts."""
    cls = set(T.SCAN_CLASSES) if slice_name == "scan_classes" else None
    acc: dict[int, list] = defaultdict(list)
    for r in rows:
        if r["arm"] == arm and r["noise"] == noise:
            miss, s = B._score_row(r, T.PRIMARY_PROFILE, ZERO, class_filter=cls,
                                   **T.SCORER_MODES[mode])
            acc[r["seed"]].append((s["tp"], s["fp"], s["fn"], miss))
    out = {}
    for seed, eps in acc.items():
        n = len(eps)
        out[seed] = {"tp": sum(e[0] for e in eps) / n, "fp": sum(e[1] for e in eps) / n,
                     "fn": sum(e[2] for e in eps) / n, "miss_loss": sum(e[3] for e in eps) / n,
                     "episodes": n}
    return out


def direction(st: dict | None) -> str:
    """Reading of one interval for Delta = EL(a) - EL(b)."""
    if st is None or st.get("ci95") is None:
        return "no_data"
    lo, hi = st["ci95"]
    return "b_cheaper" if lo > 0 else "a_cheaper" if hi < 0 else "not_resolved"


def pair_detail(rows: list[dict], pool: str, a: str, b: str, noise: str,
                slice_name: str = "all", mode: str = "permissive",
                per_world: bool = False) -> dict:
    """R.contrast plus the per-world picture. Delta = EL(a) - EL(b)."""
    c = R.contrast(rows, pool, a, b, noise, slice_name, mode)
    if c["status"] != "ok":
        return c
    am = R.cell_means(rows, a, noise, mode, slice_name)
    bm = R.cell_means(rows, b, noise, mode, slice_name)
    shared = sorted(set(am) & set(bm))
    d = [float(am[s] - bm[s]) for s in shared]
    n = len(d)
    ca, cb = (world_counts(rows, x, noise, mode, slice_name) for x in (a, b))
    keep = sorted(d, key=abs)[:max(0, n - 3)]
    strata = {s: v for (nz, s), v in T.world_strata(rows).items() if nz == noise}
    plain = [x for s, x in zip(shared, d, strict=True) if strata.get(s, "none") == "none"]

    def tot(cnt: dict, f: str) -> float:
        return float(sum(cnt[s][f] for s in shared))

    miss = float(sum(ca[s]["miss_loss"] - cb[s]["miss_loss"] for s in shared)) / n
    fp_gap = (tot(cb, "fp") - tot(ca, "fp")) / n      # extra FPs of b per world
    # Delta(rework) = miss - rework * fp_gap, so it is zero at miss / fp_gap.
    breakeven = miss / fp_gap if fp_gap and miss / fp_gap > 0 else None
    c.update({
        "direction": direction(c),
        "n_b_cheaper": c["n_positive"], "n_a_cheaper": c["n_negative"],
        "n_tied": n - c["n_nonzero"],
        "median_delta": statistics.median(d),
        "mean_without_top3_abs": (sum(keep) / len(keep)) if keep else None,
        "no_scan_defect_worlds": {"n": len(plain),
                                  "mean_delta": (sum(plain) / len(plain)) if plain else None},
        "counts_shared_worlds": {
            "tp_a": tot(ca, "tp"), "tp_b": tot(cb, "tp"), "fp_a": tot(ca, "fp"),
            "fp_b": tot(cb, "fp"), "fn_a": tot(ca, "fn"), "fn_b": tot(cb, "fn"),
            "worlds_b_more_tp": sum(cb[s]["tp"] > ca[s]["tp"] for s in shared),
            "worlds_b_fewer_tp": sum(cb[s]["tp"] < ca[s]["tp"] for s in shared),
            "worlds_b_more_fp": sum(cb[s]["fp"] > ca[s]["fp"] for s in shared),
            "worlds_b_fewer_fp": sum(cb[s]["fp"] < ca[s]["fp"] for s in shared)},
        "delta_from_misses_alone": miss,
        "extra_fp_of_b_per_world": fp_gap,
        "breakeven_fp_rework_brl": breakeven,
        "missing_worlds": missing_bound(am, bm, R.EXPECTED[pool], d),
    })
    if per_world:
        c["per_world"] = [{"seed": s, "delta": x, "tp_a": ca[s]["tp"], "tp_b": cb[s]["tp"],
                           "fp_a": ca[s]["fp"], "fp_b": cb[s]["fp"],
                           "scan_stratum": strata.get(s, "none")}
                          for s, x in zip(shared, d, strict=True)]
    return c


def missing_bound(am: dict, bm: dict, expected: set, d: list[float]) -> dict:
    """What the worlds without a pair could at most contribute. A loss is never
    negative, so a world only `a` completed has Delta <= EL(a), and a world only
    `b` completed has Delta >= -EL(b). Bounds, not estimates; never imputed."""
    only_a = sorted((set(am) - set(bm)) & expected)
    only_b = sorted((set(bm) - set(am)) & expected)
    neither = sorted(expected - set(am) - set(bm))
    n_all = len(d) + len(only_a) + len(only_b) + len(neither)
    out = {"only_a": only_a, "only_b": only_b, "neither": neither,
           "mean_el_a_on_only_a": float(sum(am[s] for s in only_a) / len(only_a))
           if only_a else None,
           "mean_el_b_on_only_b": float(sum(bm[s] for s in only_b) / len(only_b))
           if only_b else None,
           "point_upper_bound_all_planned": None, "point_lower_bound_all_planned": None}
    if (only_a or only_b or neither) and not neither:
        if not only_b:      # every missing world has a's loss: Delta is bounded above
            out["point_upper_bound_all_planned"] = (
                sum(d) + float(sum(am[s] for s in only_a))) / n_all
        if not only_a:
            out["point_lower_bound_all_planned"] = (
                sum(d) - float(sum(bm[s] for s in only_b))) / n_all
    return out


def world_deltas(rows: list[dict], a: str, b: str, noise: str, slice_name: str) -> list[float]:
    am = R.cell_means(rows, a, noise, "permissive", slice_name)
    bm = R.cell_means(rows, b, noise, "permissive", slice_name)
    return [float(am[s] - bm[s]) for s in sorted(set(am) & set(bm))]


def two_sample_diff(d_new: list[float], d_old: list[float]) -> dict | None:
    """mean(d_new) - mean(d_old) for two pools with different worlds: each pool
    resampled on its own, percentile interval, registered seed and count."""
    if len(d_new) < 5 or len(d_old) < 5:
        return None
    rng = random.Random(B.BOOTSTRAP_SEED)
    n1, n0 = len(d_new), len(d_old)
    boots = sorted(sum(d_new[rng.randrange(n1)] for _ in range(n1)) / n1
                   - sum(d_old[rng.randrange(n0)] for _ in range(n0)) / n0
                   for _ in range(B.N_RESAMPLES))
    lo, hi = T._pct(boots, 0.025), T._pct(boots, 0.975)
    return {"point": sum(d_new) / n1 - sum(d_old) / n0, "ci95": [lo, hi],
            "excludes_zero": lo > 0 or hi < 0, "method": "two-sample percentile bootstrap"}


def replication_status(old: dict, new: dict) -> str:
    if new.get("status") != "ok":
        return "regenerated_not_run"
    if old.get("status") != "ok":
        return "legacy_not_run"
    same_sign = (old["point"] > 0) == (new["point"] > 0)
    if new["excludes_zero"]:
        return "replicated" if same_sign else "reversed"
    return "not_resolved_same_sign" if same_sign else "not_resolved_sign_changed"


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------
def registered_per_world(by_pool: dict, reg: dict) -> dict:
    out = {}
    for spec in reg["contrasts"]:
        out[spec["hypothesis"]] = pair_detail(
            by_pool.get(spec["pool"], []), spec["pool"], spec["a"], spec["b"], spec["noise"],
            spec.get("slice", "all"), reg["primary_scorer_mode"], per_world=True)
    return out


def present(rows: list[dict]) -> set[tuple[str, str]]:
    return {(r["arm"], r["noise"]) for r in rows}


def floor_vs_agent(by_pool: dict) -> dict:
    out: dict = {}
    for pool in sorted(by_pool):
        rows, have = by_pool[pool], present(by_pool[pool])
        for nz in NOISES:
            for agent in AGENTS:
                if (agent, nz) not in have:
                    continue
                cell = {f: pair_detail(rows, pool, f, agent, nz) for f in FLOORS
                        if (f, nz) in have}
                ok = {f: c for f, c in cell.items() if c["status"] == "ok"}
                best = min(ok, key=lambda f: (ok[f]["mean_a_shared"], f)) if ok else None
                out[f"{pool}|{nz}|{agent}"] = {
                    "pool": pool, "noise": nz, "agent": agent,
                    "convention": "Delta = EL(floor) - EL(agent); positive = agent cheaper",
                    "cheapest_floor_on_shared_worlds": best,
                    "floors_agent_is_cheaper_than": sorted(
                        f for f, c in ok.items() if c["direction"] == "b_cheaper"),
                    "floors_cheaper_than_agent": sorted(
                        f for f, c in ok.items() if c["direction"] == "a_cheaper"),
                    "floors_not_resolved": sorted(
                        f for f, c in ok.items() if c["direction"] == "not_resolved"),
                    "by_floor": cell}
    return out


def ladder(by_pool: dict) -> dict:
    out: dict = {}
    for pool in sorted(by_pool):
        rows, have = by_pool[pool], present(by_pool[pool])
        for nz in NOISES:
            arms = [x for x in FLOORS + AGENTS if (x, nz) in have]
            agents = [x for x in arms if x in AGENTS]
            if not arms:
                continue
            means = {x: R.cell_means(rows, x, nz, "permissive", "all") for x in arms}
            counts = {x: world_counts(rows, x, nz) for x in arms}
            common = set(R.EXPECTED[pool])
            for x in agents or arms:
                common &= set(means[x])
            entry = {"pool": pool, "noise": nz, "expected_worlds": len(R.EXPECTED[pool]),
                     "agents_in_cell": agents, "n_common_worlds": len(common),
                     "common_worlds_rule": ("worlds every agent arm of the cell completed"
                                            if agents else "worlds every arm completed"),
                     "arms": {}}
            for x in arms:
                own = means[x]
                cw = sorted(common & set(own))
                e = {"n_worlds": len(own), "mean_el": float(sum(own.values()) / len(own)),
                     "n_common": len(cw),
                     "mean_el_common": float(sum(own[s] for s in cw) / len(cw)) if cw else None}
                for f in ("tp", "fp", "fn"):
                    e[f"{f}_common"] = float(sum(counts[x][s][f] for s in cw)) if cw else None
                entry["arms"][x] = e
            ranked = sorted((x for x in arms if entry["arms"][x]["mean_el_common"] is not None
                             and entry["arms"][x]["n_common"] == len(common)),
                            key=lambda x: (entry["arms"][x]["mean_el_common"], x))
            entry["rank_on_common_worlds"] = ranked
            out[f"{pool}|{nz}"] = entry
    return out


def replication(by_pool: dict, v21: dict, new_pool: str = "v22",
                old_pool: str = "legacy_v2") -> dict:
    out: dict = {}
    for spec in REPLICATION:
        for nz in NOISES:
            old = pair_detail(by_pool.get(old_pool, []), old_pool, spec["a"], spec["b"], nz,
                              spec["slice"])
            new = pair_detail(by_pool.get(new_pool, []), new_pool, spec["a"], spec["b"], nz,
                              spec["slice"])
            if old["status"] != "ok" and new["status"] != "ok":
                continue
            printed = v21.get(spec["v21_section"], {}).get(f"{spec['v21_key']}|{nz}")
            e = {"id": spec["id"], "a": spec["a"], "b": spec["b"], "slice": spec["slice"],
                 "noise": nz, "claim": spec["claim"],
                 "v21_printed": {"file": "results/v2/analysis.json",
                                 "key": f"{spec['v21_section']}.{spec['v21_key']}|{nz}",
                                 **printed} if printed else None,
                 "legacy_recomputed": old, "regenerated": new,
                 "status": replication_status(old, new)}
            if old["status"] == "ok" and new["status"] == "ok":
                e["regenerated_minus_legacy"] = two_sample_diff(
                    *(world_deltas(by_pool[p], spec["a"], spec["b"], nz, spec["slice"])
                      for p in (new_pool, old_pool)))
                e["sign_changed"] = (old["point"] > 0) != (new["point"] > 0)
                e["legacy_point_inside_regenerated_ci"] = (
                    new["ci95"][0] <= old["point"] <= new["ci95"][1])
                e["regenerated_point_inside_legacy_ci"] = (
                    old["ci95"][0] <= new["point"] <= old["ci95"][1])
                e["regenerated_complete"] = (
                    not new["lost_worlds_a"] and not new["lost_worlds_b"])
            out[f"{spec['id']}|{nz}"] = e
    return out


def error_kind_of(err: dict) -> str:
    """The stored kind only: provider messages carry account identifiers."""
    return str(err.get("error_kind") or "unknown")


def completeness(by_pool: dict, reg: dict, manifests: dict[str, dict],
                 checks: dict | None) -> dict:
    why: dict[tuple, str] = {}
    kinds: dict[str, Counter] = {}
    for name, man in manifests.items():
        kinds[name] = Counter()
        for err in man.get("unresolved_errors", []):
            pool, arm, nz, seed = err["cell"][:4]
            kinds[name][error_kind_of(err)] += 1
            if name == MAIN_MANIFEST:      # other lanes keep their own episode file
                why[(pool, arm, nz, seed)] = error_kind_of(err)
    cells: dict = {}
    for pool in sorted(by_pool):
        seen: dict[tuple, set] = defaultdict(set)
        eps: Counter = Counter()
        for r in by_pool[pool]:
            seen[(r["arm"], r["noise"])].add(r["seed"])
            eps[(r["arm"], r["noise"])] += 1
        for k in why:                      # cells that only have error rows
            if k[0] == pool:
                seen.setdefault((k[1], k[2]), set())
        exp = R.EXPECTED[pool]
        for (arm, nz), seeds in sorted(seen.items()):
            miss = sorted(exp - seeds)
            cells[f"{pool}|{arm}|{nz}"] = {
                "pool": pool, "arm": arm, "noise": nz, "n_worlds": len(seeds & exp),
                "expected_worlds": len(exp), "n_episodes": eps[(arm, nz)],
                "complete": not miss, "missing_seeds": miss,
                "missing_by_reason": dict(sorted(Counter(
                    why.get((pool, arm, nz, s), "no_row") for s in miss).items())),
                "missing_seed_reasons": {str(s): why.get((pool, arm, nz, s), "no_row")
                                         for s in miss}}
    registered = {}
    for spec in reg["contrasts"]:
        pool, nz = spec["pool"], spec["noise"]
        planned = [(pool, nz)] + ([(spec["companion"]["pool"], spec["companion"]["noise"])]
                                  if spec.get("companion") else [])
        registered[spec["hypothesis"]] = {
            "cells": [{"pool": p, "noise": z, "arm": arm,
                       **{k: cells.get(f"{p}|{arm}|{z}", {}).get(k, d) for k, d in
                          (("n_worlds", 0), ("expected_worlds", len(R.EXPECTED[p])),
                           ("missing_by_reason", {"not_started": len(R.EXPECTED[p])}))}}
                      for p, z in planned for arm in (spec["a"], spec["b"])],
            "max_lost_allowed": R.MAX_LOST[pool]}
    out = {"cells": cells, "registered_cells": registered,
           "unresolved_error_kinds": {k: dict(sorted(v.items())) for k, v in kinds.items()}}
    if checks is not None:
        out["vlm_transcript_cells"] = {
            k: {f: v[f] for f in ("n_worlds", "n_scans", "n_transcripts_ok",
                                  "n_transcripts_bad", "complete", "rows_ingested")}
            for k, v in sorted(checks.get("vlm_cells", {}).items())}
    return out


def cost(by_pool: dict, fva: dict, usage: dict | None) -> dict:
    out: dict = {"agents": {}, "transcription": {}, "price_source":
                 "scripts/build_v2_tables.py::TOKEN_PRICES (list price; not an invoice)"}
    for pool in sorted(by_pool):
        acc: dict[tuple, dict] = {}
        for r in by_pool[pool]:
            if "+" not in r["arm"]:
                continue
            c = acc.setdefault((r["arm"], r["noise"]), {
                "episodes": 0, "worlds": set(), "prompt_tokens": 0, "completion_tokens": 0,
                "n_requests": 0, "n_tool_calls": 0, "wall_s": 0.0, "wall_rows": 0,
                "family": r.get("family") or r["arm"].split("+", 1)[1]})
            c["episodes"] += 1
            c["worlds"].add(r["seed"])
            c["prompt_tokens"] += int(r.get("prompt_tokens") or 0)
            c["completion_tokens"] += int(r.get("completion_tokens") or 0)
            c["n_requests"] += int(r.get("n_requests") or 0)
            c["n_tool_calls"] += int(r.get("n_tool_calls") or 0)
            if r.get("wall_s") is not None:
                c["wall_s"] += float(r["wall_s"])
                c["wall_rows"] += 1
        for (arm, nz), c in sorted(acc.items()):
            n_ep, n_w = c["episodes"], len(c["worlds"])
            price = B.TOKEN_PRICES.get(c["family"])
            usd = ((c["prompt_tokens"] * price[0] + c["completion_tokens"] * price[1]) / 1e6
                   if price and (c["prompt_tokens"] or c["completion_tokens"]) else None)
            e = {"pool": pool, "arm": arm, "noise": nz, "episodes": n_ep, "n_worlds": n_w,
                 "prompt_tokens_per_episode": c["prompt_tokens"] / n_ep,
                 "completion_tokens_per_episode": c["completion_tokens"] / n_ep,
                 "requests_per_episode": c["n_requests"] / n_ep,
                 "tool_calls_per_episode": c["n_tool_calls"] / n_ep,
                 "wall_s_per_episode": (c["wall_s"] / c["wall_rows"]) if c["wall_rows"]
                 else None,
                 "usd_total": round(usd, 4) if usd is not None else None,
                 "usd_per_episode": round(usd / n_ep, 4) if usd is not None else None,
                 "usd_per_world": round(usd / n_w, 4) if usd is not None else None}
            cell = fva.get(f"{pool}|{nz}|{arm}")
            if cell and usd is not None:
                e["against_floors"] = {
                    f: {"delta_el_brl_per_world": v["point"], "ci95": v["ci95"],
                        "direction": v["direction"],
                        "extra_true_positives": v["counts_shared_worlds"]["tp_b"]
                        - v["counts_shared_worlds"]["tp_a"],
                        "extra_false_positives": v["counts_shared_worlds"]["fp_b"]
                        - v["counts_shared_worlds"]["fp_a"],
                        "usd_spent_on_shared_worlds": round(usd / n_w * v["n_worlds"], 4)}
                    for f, v in cell["by_floor"].items() if v["status"] == "ok"}
            out["agents"][f"{pool}|{arm}|{nz}"] = e
    tagmap = {"confirmatory": "v22", "subtle": "v22_subtle", "legacy_v21": "legacy_v2"}
    for key, c in sorted((usage or {}).get("cells", {}).items()):
        tag, nz = key.split("|")
        nw = c.get("cache", {}).get("n_worlds") if c.get("complete") else None
        out["transcription"][f"{tagmap.get(tag, tag)}|{nz}"] = {
            "complete": bool(c.get("complete")), "billed_requests": c.get("billed_requests"),
            "prompt_tokens": c.get("prompt_tokens"),
            "completion_tokens": c.get("completion_tokens"),
            "usd_total": c.get("list_price_cost_usd"),
            "usd_per_world": round(c["list_price_cost_usd"] / nw, 4) if nw else None}
    return out


def analyse(episodes: list[Path], contrasts_json: Path, v21_analysis: Path,
            manifests: dict[str, Path], checks: Path | None, usage: Path | None) -> dict:
    by_pool, inputs = T.load_rows([str(p) for p in episodes], "legacy_v2")
    reg = json.loads(contrasts_json.read_text())
    v21 = json.loads(v21_analysis.read_text()) if v21_analysis.exists() else {}
    fva = floor_vs_agent(by_pool)

    def opt(p: Path | None):
        return json.loads(p.read_text()) if p is not None and p.exists() else None

    return {"schema": SCHEMA, "generated_by": SCRIPT,
            "status": ("post hoc: no entry is a registered reading; registered verdicts are "
                       "in results/v22/registered_analysis.json"),
            "inputs": {"episodes": inputs,
                       "contrasts": {"path": contrasts_json.as_posix(),
                                     "sha256": T.sha256_file(contrasts_json)},
                       "v21_analysis": {"path": v21_analysis.as_posix(),
                                        "sha256": T.sha256_file(v21_analysis)
                                        if v21_analysis.exists() else None}},
            "scoring": {"profile": T.PRIMARY_PROFILE, "fp_rework_brl": str(T.PRIMARY_REWORK),
                        "scorer_mode": reg["primary_scorer_mode"],
                        "bootstrap_seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES,
                        "paired_unit": "world",
                        "sign_convention": "Delta = EL(a) - EL(b); positive = b cheaper"},
            "registered_per_world": registered_per_world(by_pool, reg),
            "floor_vs_agent": fva,
            "ladder": ladder(by_pool),
            "replication_v21": replication(by_pool, v21),
            "completeness": completeness(
                by_pool, reg, {k: (opt(p) or {}) for k, p in manifests.items()}, opt(checks)),
            "cost": cost(by_pool, fva, opt(usage))}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--episodes", action="append", default=None)
    ap.add_argument("--contrasts-json", default="results/v22/prereg_v3_contrasts.json")
    ap.add_argument("--v21-analysis", default="results/v2/analysis.json")
    ap.add_argument("--out", default="results/v22/analysis_posthoc.json")
    a = ap.parse_args(argv)
    eps = a.episodes or ["results/v22/episodes_v22.jsonl", "results/v2/episodes_v21.jsonl"]
    res = analyse([Path(p) for p in eps], Path(a.contrasts_json), Path(a.v21_analysis),
                  {"episodes_v22": V22 / "episodes_v22.jsonl.manifest.json",
                   "episodes_frontier": V22 / "episodes_frontier.jsonl.manifest.json"},
                  V22 / "merged/INTEGRATION_CHECKS.json",
                  V22 / "vlm_ocr_shards/USAGE_REPORT.json")
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True, default=str) + "\n")
    for h, c in res["registered_per_world"].items():
        print(f"{h}: " + (f"{c['point']:+.0f}; b cheaper in {c['n_b_cheaper']}, a cheaper in "
                          f"{c['n_a_cheaper']}, tied {c['n_tied']} of {c['n_worlds']}"
                          if c["status"] == "ok" else c["status"]))
    for k, e in res["replication_v21"].items():
        print(f"replication {k}: {e['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
