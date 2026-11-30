"""Registered PRE-REGISTRATION-V3 analysis: one verdict per hypothesis, from artifacts.

    uv run python scripts/build_v22_registered.py [--paper-tables-dir paper/tables]

Reads the merged episode file (scripts/integrate_v22.py merge), the frozen
contrast list (results/v22/prereg_v3_contrasts.json) and the guard outputs
under results/v22/design/. Writes results/v22/registered_analysis.json and the
generated paper text that depends on it. It implements §5-§7 of the frozen
text as written (docs/DECISIONS.md D054 records why this lives beside
scripts/build_v22_tables.py):

  * each hypothesis is tested only in its registered cell (pool, noise, class
    slice), over the worlds where both arms have a successful episode; lost
    worlds are counted per arm, and more than 3 of 60 (2 of 30) lost for either
    arm makes the contrast exploratory (§7 completeness);
  * the deciding interval is the 95% percentile paired bootstrap of the v2
    scorer (`permissive`), 10,000 resamples, seed 11 — the same function the
    v2 tables use;
  * "supported" additionally requires the same decision under `strict_cap3`;
    otherwise "scorer-dependent" (§7 robustness);
  * H1 is tested alone at alpha 0.05. H2-H5 form one Holm family of four on
    two-sided sign-flip permutation p-values. A hypothesis with no data keeps
    its slot: the family size stays four, which is conservative;
  * H5 needs both halves: the subtle-pool contrast and the confirmatory-pool
    point estimate <= 0;
  * a failed guard (§6) makes every claim on that pool exploratory;
  * BCa disagreement or a leave-one-world-out sign change is "fragile";
  * a world whose successful episode is a retry after a failure that was not a
    provider error (listed by scripts/integrate_v22.py merge) stays in the
    registered contrast, and the contrast is also reported without that world
    (`retry_sensitivity`, post hoc; docs/DECISIONS.md D054 and D057).

No number is typed here. Scores are recomputed from findings and defects.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_registered.py"
V22 = Path("results/v22")
GUARD_SLICE = {"v22": "confirmatory", "v22_subtle": "subtle"}
EXPECTED = {"v22": set(range(601, 661)), "v22_subtle": set(range(701, 731)),
            "legacy_v2": set(range(501, 531))}
MAX_LOST = {"v22": 3, "v22_subtle": 2, "legacy_v2": 2}
ALPHA = 0.05
HOLM_FAMILY = ["H2", "H3", "H4", "H5"]
TWO_SIDED = {"H4"}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


T = _load("build_v22_tables")
B = T.B


def load_pool_rows(path: Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for ln in path.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            if "error" not in r:
                out.setdefault(r["pool"], []).append(r)
    return out


def cell_means(rows: list[dict], arm: str, noise: str, mode: str, slice_name: str,
               profile: str = "neutral", rework: Decimal = Decimal(250)) -> dict[int, Decimal]:
    sel = [r for r in rows if r["arm"] == arm and r["noise"] == noise]
    if not sel:
        return {}
    wm = B.world_means(sel, profile, rework,
                       class_filter=set(T.SCAN_CLASSES) if slice_name == "scan_classes" else None,
                       **T.SCORER_MODES[mode])
    return wm.get(f"{arm}|{noise}", {})


def decide(hyp: str, st: dict | None, ci_key: str = "ci95") -> str:
    """Decision read off one interval. Delta = EL(a) - EL(b)."""
    if st is None or st.get(ci_key) is None:
        return "no_data"
    lo, hi = st[ci_key]
    if hyp in TWO_SIDED:
        return "effect_detected" if (lo > 0 or hi < 0) else "not_resolved"
    if lo > 0:
        return "supported_direction"
    if hi < 0:
        return "opposite_direction"
    return "not_resolved"


def guard_state(pool: str) -> dict:
    sl = GUARD_SLICE.get(pool)
    if sl is None:
        return {"applies": False}
    og = json.loads((V22 / f"design/oracle_gate_{sl}.json").read_text())
    inv = json.loads((V22 / f"design/scan_inventory_shape_{sl}.json").read_text())
    failed_seeds = sorted({w["seed"] for nz in ("clean", "mild_scan", "noisy_scan")
                           for w in og[nz]["worlds"] if w["missed"]})
    return {"applies": True,
            "oracle_gate_file": f"results/v22/design/oracle_gate_{sl}.json",
            "oracle_pass": bool(og["pass"]),
            "oracle_found_total": {nz: [og[nz]["defects_found"], og[nz]["defects_total"]]
                                   for nz in ("clean", "mild_scan", "noisy_scan")},
            "oracle_failed_seeds": failed_seeds,
            "oracle_missed": sorted({(w["seed"], json.dumps(w["missed"], sort_keys=True))
                                     for nz in ("clean", "mild_scan", "noisy_scan")
                                     for w in og[nz]["worlds"] if w["missed"]}),
            "inventory_file": f"results/v22/design/scan_inventory_shape_{sl}.json",
            "inventory_pass": bool(inv["pass"])}


def contrast(rows: list[dict], pool: str, a: str, b: str, noise: str, slice_name: str,
             mode: str, exclude: set[int] = frozenset(), **kw) -> dict:
    am = {s: v for s, v in cell_means(rows, a, noise, mode, slice_name, **kw).items()
          if s not in exclude}
    bm = {s: v for s, v in cell_means(rows, b, noise, mode, slice_name, **kw).items()
          if s not in exclude}
    exp = EXPECTED[pool] - set(exclude)
    out = {"a": a, "b": b, "pool": pool, "noise": noise, "slice": slice_name, "mode": mode,
           "expected_worlds": len(exp), "n_worlds_a": len(am), "n_worlds_b": len(bm),
           "lost_worlds_a": sorted(exp - set(am)), "lost_worlds_b": sorted(exp - set(bm))}
    if not am or not bm:
        out["status"] = "not_run"
        out["missing_arms"] = [n for n, v in ((a, am), (b, bm)) if not v]
        return out
    strata = {s: v for (nz, s), v in T.world_strata(rows).items() if nz == noise}
    st = T.paired_stats(am, bm, strata)
    if st is None:
        out["status"] = "too_few_worlds"
        return out
    shared = sorted(set(am) & set(bm))
    out.update({"status": "ok", **st,
                "mean_a_shared": float(sum(am[s] for s in shared) / len(shared)),
                "mean_b_shared": float(sum(bm[s] for s in shared) / len(shared))})
    return out


def retries_for(retried: list[dict], pool: str, noise: str, arms: tuple[str, str]) -> list[dict]:
    return [e for e in retried
            if e["pool"] == pool and e["noise"] == noise and e["arm"] in arms]


def retry_sensitivity(prows: list[dict], h: str, spec: dict, primary: str,
                      retried: list[dict]) -> dict | None:
    """The contrast with and without each world that entered after a retry."""
    pool, noise, sl = spec["pool"], spec["noise"], spec.get("slice", "all")
    hits = retries_for(retried, pool, noise, (spec["a"], spec["b"]))
    if not hits:
        return None

    def view(ex: set[int]) -> dict:
        c = contrast(prows, pool, spec["a"], spec["b"], noise, sl, primary, exclude=ex)
        ok = c["status"] == "ok"
        return {"excluded_seeds": sorted(ex), "point": c.get("point"), "ci95": c.get("ci95"),
                "n_worlds": c.get("n_worlds"), "perm_p": c.get("perm_p"),
                "decision": decide(h, c if ok else None)}

    seeds = sorted({e["seed"] for e in hits})
    with_all = view(set())
    without = {str(s): view({s}) for s in seeds}
    if len(seeds) > 1:
        without["all"] = view(set(seeds))
    return {"post_hoc": True,
            "rule": ("the retried world stays in the registered contrast; the contrast is "
                     "also shown without it (docs/DECISIONS.md D054, D057)"),
            "retried": [{"arm": e["arm"], "seed": e["seed"],
                         "failed_attempts": e["failed_attempts"],
                         "success_ts_utc": e.get("success_ts_utc")} for e in hits],
            "with_retried_worlds": with_all, "without": without,
            "decision_changes": any(v["decision"] != with_all["decision"]
                                    for v in without.values())}


def analyse(episodes: Path, contrasts_json: Path, checks_json: Path | None = None) -> dict:
    rows = load_pool_rows(episodes)
    reg = json.loads(contrasts_json.read_text())
    retried = (json.loads(checks_json.read_text()).get("retried_after_non_provider_error", [])
               if checks_json is not None and checks_json.exists() else [])
    primary, robust = reg["primary_scorer_mode"], reg["robustness_scorer_mode"]
    guards = {p: guard_state(p) for p in ("v22", "v22_subtle")}
    hyps: dict[str, dict] = {}
    for spec in reg["contrasts"]:
        h, pool, noise = spec["hypothesis"], spec["pool"], spec["noise"]
        sl = spec.get("slice", "all")
        prows = rows.get(pool, [])
        by_mode = {m: contrast(prows, pool, spec["a"], spec["b"], noise, sl, m)
                   for m in T.SCORER_MODES}
        c = by_mode[primary]
        e: dict = {"hypothesis": h, "label": spec["label"], "role": spec["role"],
                   "two_sided": h in TWO_SIDED, "primary": c,
                   "by_scorer_mode": {m: {k: v[k] for k in
                                          ("status", "point", "ci95", "n_worlds", "perm_p")
                                          if k in v} for m, v in by_mode.items()}}
        ok = c["status"] == "ok"
        e["decision_primary"] = decide(h, c if ok else None)
        e["decision_strict_cap3"] = decide(
            h, by_mode[robust] if by_mode[robust]["status"] == "ok" else None)
        e["decision_bca"] = decide(h, c if ok else None, "ci95_bca")
        e["loo_sign_change"] = bool(ok and c["loo_range"][0] * c["loo_range"][1] < 0)
        e["fragile"] = bool(ok and (e["decision_bca"] != e["decision_primary"]
                                    or e["loo_sign_change"]))
        # completeness (§7)
        lim = MAX_LOST[pool]
        lost = max(len(c["lost_worlds_a"]), len(c["lost_worlds_b"]))
        e["completeness"] = {"max_lost_allowed": lim,
                             "lost_a": len(c["lost_worlds_a"]), "lost_b": len(c["lost_worlds_b"]),
                             "within_limit": bool(ok and lost <= lim)}
        # grid (§7): P(autuacao) profile x FP rework, where both arms were run
        e["grid"] = {}
        if ok:
            for p in T.PROFILES:
                for rw in T.REWORKS:
                    g = contrast(prows, pool, spec["a"], spec["b"], noise, sl, primary,
                                 profile=p, rework=rw)
                    e["grid"][f"{p}_r{rw}"] = {"point": g["point"], "ci95": g["ci95"],
                                               "decision": decide(h, g)}
        # companion (H5)
        comp = spec.get("companion")
        if comp:
            cc = contrast(rows.get(comp["pool"], []), comp["pool"], spec["a"], spec["b"],
                          comp["noise"], sl, primary)
            e["companion"] = {"condition": comp["condition"], "contrast": cc,
                              "holds": (cc["point"] <= 0) if cc["status"] == "ok" else None}
        # post hoc sensitivity: drop the worlds where the oracle guard failed
        g = guards.get(pool, {})
        if ok and g.get("oracle_failed_seeds"):
            ex = set(g["oracle_failed_seeds"])
            cx = contrast(prows, pool, spec["a"], spec["b"], noise, sl, primary, exclude=ex)
            e["excluding_oracle_failed_worlds"] = {
                "post_hoc": True, "excluded_seeds": sorted(ex),
                "point": cx.get("point"), "ci95": cx.get("ci95"),
                "n_worlds": cx.get("n_worlds"), "decision": decide(h, cx if cx["status"] == "ok"
                                                                   else None)}
        if ok:
            rs = retry_sensitivity(prows, h, spec, primary, retried)
            if rs:
                e["retry_sensitivity"] = rs
        e["guards"] = {"pool": g, **({"companion_pool": guards.get(comp["pool"])}
                                     if comp else {})}
        hyps[h] = e

    # Holm over H2-H5, family size fixed at four
    pvals = {h: hyps[h]["primary"]["perm_p"] for h in HOLM_FAMILY
             if hyps[h]["primary"]["status"] == "ok"}
    m = len(HOLM_FAMILY)
    running = 0.0
    for i, h in enumerate(sorted(pvals, key=lambda k: (pvals[k], k))):
        running = max(running, min(1.0, (m - i) * pvals[h]))
        hyps[h]["holm"] = {"perm_p": pvals[h], "perm_p_holm": running, "family_size": m,
                           "family": HOLM_FAMILY, "n_with_data": len(pvals),
                           "rejects_at_0.05": running < ALPHA}

    for h, e in hyps.items():
        reasons = []
        gs = [e["guards"]["pool"]] + ([e["guards"]["companion_pool"]]
                                      if "companion_pool" in e["guards"] else [])
        for g in gs:
            if g and g.get("applies") and not g["oracle_pass"]:
                reasons.append(f"guard 6.1 failed ({g['oracle_gate_file']})")
            if g and g.get("applies") and not g["inventory_pass"]:
                reasons.append(f"guard 6.2 failed ({g['inventory_file']})")
        c = e["primary"]
        if c["status"] != "ok":
            verdict = "not_run"
            reasons.append("cell not run: " + ", ".join(c.get("missing_arms", [])))
        else:
            if not e["completeness"]["within_limit"]:
                reasons.append(
                    f"completeness: {e['completeness']['lost_a']} / "
                    f"{e['completeness']['lost_b']} worlds lost (limit "
                    f"{e['completeness']['max_lost_allowed']})")
            d = e["decision_primary"]
            positive = d in ("supported_direction", "effect_detected")
            holm_ok = True if h == "H1" else bool(e.get("holm", {}).get("rejects_at_0.05"))
            if positive and "companion" in e:
                if e["companion"]["holds"] is None:
                    verdict = "half_tested"
                    reasons.append("companion cell not run")
                    positive = False
                elif not e["companion"]["holds"]:
                    verdict = "not_supported_companion_fails"
                    positive = False
            if positive:
                if not holm_ok:
                    verdict = "not_supported_after_holm"
                elif e["decision_strict_cap3"] != d:
                    verdict = "scorer_dependent"
                else:
                    verdict = "supported"
            elif d == "opposite_direction":
                verdict = "opposite_direction"
            elif d == "not_resolved":
                verdict = "not_resolved"
        e["verdict"] = verdict
        e["evidential_status"] = ("not_run" if verdict == "not_run" else
                                  "exploratory" if reasons else "confirmatory")
        e["exploratory_reasons"] = reasons

    return {"schema": "malha-v22-registered-1", "generated_by": SCRIPT,
            "registration": reg["registration"], "tag": reg["tag"],
            "inputs": {"episodes": {"path": episodes.as_posix(),
                                    "sha256": T.sha256_file(episodes)},
                       "contrasts": {"path": contrasts_json.as_posix(),
                                     "sha256": T.sha256_file(contrasts_json)},
                       **({"integration_checks": {"path": checks_json.as_posix(),
                                                  "sha256": T.sha256_file(checks_json)}}
                          if checks_json is not None and checks_json.exists() else {})},
            "convention": reg["convention"], "primary_scorer_mode": primary,
            "robustness_scorer_mode": robust, "alpha": ALPHA,
            "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES},
            "retried_after_non_provider_error": retried,
            "guards": guards, "hypotheses": hyps}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--episodes", default="results/v22/episodes_v22.jsonl")
    ap.add_argument("--contrasts-json", default="results/v22/prereg_v3_contrasts.json")
    ap.add_argument("--out", default="results/v22/registered_analysis.json")
    ap.add_argument("--integration-checks", default="results/v22/merged/INTEGRATION_CHECKS.json",
                    help="lists retries after a non-provider error (integrate_v22.py merge)")
    a = ap.parse_args(argv)
    res = analyse(Path(a.episodes), Path(a.contrasts_json), Path(a.integration_checks))
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True, default=str) + "\n")
    for h, e in res["hypotheses"].items():
        c = e["primary"]
        tail = (f"point {c['point']:+.2f} CI [{c['ci95'][0]:+.2f}, {c['ci95'][1]:+.2f}] "
                f"n={c['n_worlds']}") if c["status"] == "ok" else c["status"]
        print(f"{h}: {e['verdict']} / {e['evidential_status']} — {tail}")
        for seed, v in (e.get("retry_sensitivity") or {}).get("without", {}).items():
            print(f"   without retried world {seed}: point {v['point']:+.2f} CI "
                  f"[{v['ci95'][0]:+.2f}, {v['ci95'][1]:+.2f}] n={v['n_worlds']} {v['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
