"""Backtest of the token / list-price estimator of scripts/v22_missing_cells.py
(docs/DECISIONS.md D070). No model call, no credential, no pool world.

The plan estimates an unmeasured cell as  missing x (mean | max per unit of a
reference cell).  Each open cell uses one of four reference patterns. This
script replays every pattern on cells that ARE measured and committed, so the
prediction can be compared with the measured total:

  cross_pool      same arm and noise, regenerated pool -> subtle slice
  cross_variant   another variant of the same model, same pool and noise
  own_prefix      the first k successful episodes of a cell (seed order) -> the rest
  vlm_own_prefix  the first share of a transcript cell's successful requests
                  (usage-file order) -> the rest

It writes
  results/v22/missing_cells/ESTIMATE_BACKTEST.json
  docs/V22_MISSING_CELLS_BACKTEST.md
`--check` exits 1 when either file is stale.

Every figure is computed from committed measured rows. The backtest measures
the estimator on analogue cells; it measures no missing cell, and nothing here
enters an episode file, a table or the paper.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = Path("results/v22/missing_cells/ESTIMATE_BACKTEST.json")
DOC = Path("docs/V22_MISSING_CELLS_BACKTEST.md")
GLM_FLASH_NOISY = ("agent_v2_fixed", "agent_v2_vlm", "agent_v2_vlm_book4")


def _plan_module():
    s = importlib.util.spec_from_file_location(
        "_malha_v22_missing_cells", REPO / "scripts" / "v22_missing_cells.py")
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


M = _plan_module()


def agent_units(rel_dir: str) -> list[dict]:
    """Successful episode rows of a measured cell, in (seed, episode) order."""
    rows = [r for f in sorted((REPO / rel_dir).glob("shard-*.jsonl"))
            if not f.name.endswith(".runs.jsonl") for r in M.read_rows(f) if not M.is_error(r)]
    rows.sort(key=lambda r: (r["seed"], r.get("episode", 0)))
    return [{"tokens": (r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0),
             "usd": r.get("cost_usd")} for r in rows]


def vlm_units(tag: str, noise: str, prices: dict) -> list[dict]:
    """Successful transcript requests of a cell, in usage-file order."""
    p_in, p_out = prices["glm-flash"]
    out = []
    for r in M.read_rows(REPO / M.VLM_ROOT / f"usage_{tag}.jsonl"):
        if r.get("noise") == noise and r.get("status") == "ok":
            p, c = r.get("prompt_tokens") or 0, r.get("completion_tokens") or 0
            out.append({"tokens": p + c, "usd": (p * p_in + c * p_out) / 1e6})
    return out


def guard_replay(ref: list[dict], target: list[dict], batch: int) -> dict:
    """The budget guard admits a batch when spend + batch x reference max fits
    the cap. Replayed on the target units in order: a batch whose measured
    tokens exceed that charge can carry the run past a cap by the difference."""
    mx = max(u["tokens"] for u in ref)
    over = []
    for i in range(0, len(target), batch):
        b = target[i:i + batch]
        over.append(sum(u["tokens"] for u in b) - len(b) * mx)
    worst = max(over)
    return {"batch_units": batch, "batches": len(over),
            "batches_above_guard_charge": sum(1 for o in over if o > 0),
            "largest_overshoot_tokens": max(0, worst),
            "largest_overshoot_in_reference_max_units": round(max(0, worst) / mx, 3)}


def compare(ref: list[dict], target: list[dict], batch: int = 4) -> dict:
    """The plan's estimate (n x reference mean, n x reference max) against the
    measured total of the target units."""
    n = len(target)
    res: dict = {"n_reference_units": len(ref), "n_target_units": n,
                 "guard_replay": guard_replay(ref, target, batch)}
    for key in ("tokens", "usd"):
        rv, tv = [u[key] for u in ref], [u[key] for u in target]
        if not rv or not tv or any(v is None for v in rv + tv):
            res[key] = None
            continue
        mean, mx = sum(rv) / len(rv), max(rv)
        measured = sum(tv)
        digits = 0 if key == "tokens" else 4
        res[key] = {
            "predicted_total_at_reference_mean": round(n * mean, digits),
            "predicted_total_at_reference_max": round(n * mx, digits),
            "measured_total": round(measured, digits),
            "measured_over_predicted_mean": round(measured / (n * mean), 4),
            "measured_within_reference_max_total": measured <= n * mx,
            "target_units_above_reference_max": sum(1 for v in tv if v > mx),
            "largest_target_unit_over_reference_max": round(max(tv) / mx, 4),
        }
    return res


def build() -> dict:
    prices = M.token_prices()
    glm = str(M.GLM)
    tests = []

    ref_d, tgt_d = (f"{glm}/v22/clean/agent_v2_fixed+glm-flash",
                    f"{glm}/v22_subtle/clean/agent_v2_fixed+glm-flash")
    tests.append({"pattern": "cross_pool", "reference": ref_d, "target": tgt_d,
                  "note": "clean noise; the open cells are noisy_scan",
                  **compare(agent_units(ref_d), agent_units(tgt_d))})

    for a in GLM_FLASH_NOISY:
        for b in GLM_FLASH_NOISY:
            if a != b:
                ra, rb = (f"{glm}/v22/noisy_scan/{v}+glm-flash" for v in (a, b))
                tests.append({"pattern": "cross_variant", "reference": ra, "target": rb,
                              "note": "glm-flash variants; the open cell is deepseek "
                                      "ledger -> sql",
                              **compare(agent_units(ra), agent_units(rb))})

    frontier = next(c for c in M.CELLS if c["id"].endswith("agent_v2_ledger+deepseek"))
    k = M.agent_cell(frontier)["reference"]["n_ok_rows"]
    cells = [f"{glm}/v22/clean/agent_v2_fixed+glm-flash",
             f"{glm}/v22_subtle/clean/agent_v2_fixed+glm-flash",
             *(f"{glm}/v22/noisy_scan/{v}+glm-flash" for v in GLM_FLASH_NOISY)]
    for d in cells:
        u = agent_units(d)
        tests.append({"pattern": "own_prefix", "reference": f"{d} [first {k} in seed order]",
                      "target": f"{d} [the rest]", "prefix_units": k,
                      "note": "glm-flash cells; the open cell is deepseek",
                      **compare(u[:k], u[k:])})

    # D087: the prefix shares are those of the lane files as they were sealed. A cell
    # completed after the freeze (D081) would otherwise have a share of one and no target,
    # and dropping it would narrow the range reported for the cell that is still open.
    open_vlm = [M.vlm_cell(c, prices, measured=False) for c in M.CELLS if c["kind"] == "vlm"]
    shares = sorted({(c["id"], c["ok"], c["planned"]) for c in open_vlm})
    for tag, noise in (("subtle", "mild_scan"), ("confirmatory", "noisy_scan")):
        u = vlm_units(tag, noise, prices)
        for cid, ok, planned in shares:
            cut = len(u) * ok // planned
            tests.append({"pattern": "vlm_own_prefix",
                          "reference": f"vlm/{tag}/{noise} [first {cut} ok requests]",
                          "target": f"vlm/{tag}/{noise} [the rest]", "prefix_units": cut,
                          "note": f"prefix share {ok}/{planned}, as in open cell `{cid}`",
                          **compare(u[:cut], u[cut:], batch=20)})

    by_pattern: dict = {}
    for t in tests:
        s = by_pattern.setdefault(t["pattern"], {
            "n_backtests": 0, "batches": 0, "batches_above_guard_charge": 0,
            "largest_overshoot_in_reference_max_units": 0.0})
        s["n_backtests"] += 1
        g = t["guard_replay"]
        s["batches"] += g["batches"]
        s["batches_above_guard_charge"] += g["batches_above_guard_charge"]
        s["largest_overshoot_in_reference_max_units"] = max(
            s["largest_overshoot_in_reference_max_units"],
            g["largest_overshoot_in_reference_max_units"])
        for key in ("tokens", "usd"):
            if t[key] is None:
                continue
            r = t[key]["measured_over_predicted_mean"]
            d = s.setdefault(key, {"ratio_min": r, "ratio_max": r, "max_total_held": 0,
                                   "max_total_exceeded": 0, "target_units_above_reference_max": 0,
                                   "target_units": 0})
            d["ratio_min"], d["ratio_max"] = min(d["ratio_min"], r), max(d["ratio_max"], r)
            d["max_total_held" if t[key]["measured_within_reference_max_total"]
              else "max_total_exceeded"] += 1
            d["target_units_above_reference_max"] += t[key]["target_units_above_reference_max"]
            d["target_units"] += t["n_target_units"]

    pattern_of = {
        "vlm": "vlm_own_prefix",
        "agent/legacy_v2/noisy_scan/agent_v2_vlm_book4+glm-flash": None,
        "agent/v22/noisy_scan/agent_v2_ledger+deepseek": "own_prefix",
        "agent/v22/noisy_scan/agent_v2_sql+deepseek": "cross_variant",
    }
    open_cells = []
    for c in M.plan_cells():
        if c["complete"]:
            continue
        pat = pattern_of["vlm"] if c["kind"] == "vlm" else pattern_of.get(c["id"], "cross_pool")
        est = c["estimate"] or {}
        row = {"id": c["id"], "pattern": pat, "plan_tokens_mean": est.get("tokens_mean"),
               "plan_list_price_usd_mean": est.get("list_price_usd_mean")}
        if pat is None:
            row["not_backtested"] = ("no measured cell pairs a k=1 reference on the regenerated "
                                     "pool with a k=3 target on the legacy pool")
        else:
            s = by_pattern[pat]
            lo, hi = s["tokens"]["ratio_min"], s["tokens"]["ratio_max"]
            row["tokens_at_backtest_ratio_range"] = [round(est["tokens_mean"] * lo),
                                                     round(est["tokens_mean"] * hi)]
            if est.get("list_price_usd_mean") is not None and "usd" in s:
                row["list_price_usd_at_backtest_ratio_range"] = [
                    round(est["list_price_usd_mean"] * s["usd"]["ratio_min"], 4),
                    round(est["list_price_usd_mean"] * s["usd"]["ratio_max"], 4)]
        open_cells.append(row)

    return {
        "schema": "malha.v22.missing_cells.estimate_backtest/1",
        "generated_by": "scripts/v22_missing_cells_backtest.py",
        "what": "replay of the plan's estimator on measured, committed cells; estimates of "
                "missing cells stay estimates and enter no table",
        "backtests": tests, "by_pattern": by_pattern, "open_cells": open_cells,
        "limits": [
            ("analogue cells only: no backtest uses the model, noise and pool of the open cell "
            "it stands for, except the transcript prefixes (same model, another cell)"),
            "cross_pool has one analogue pair, at clean noise",
            "own_prefix and cross_variant analogues are glm-flash; the open cells are deepseek",
            "the legacy-pool k=3 cell has no analogue and is not backtested",
            "a ratio range over a handful of backtests is a description, not an interval",
            "list price is a comparison figure; the key used so far is a subscription allowance",
        ],
    }


def _n(x) -> str:
    return "n/a" if x is None else f"{x:,.0f}"


def render(b: dict) -> str:
    L = [
        "# v2.2 missing cells: backtest of the cost estimator (generated)",
        "",
        ("Generated by `scripts/v22_missing_cells_backtest.py` from committed measured rows; "
        "the machine-readable form is `results/v22/missing_cells/ESTIMATE_BACKTEST.json`. Do "
        "not hand-edit; rerun the command. Decision record: `docs/DECISIONS.md` D070. The "
        "ledger it tests is `docs/V22_MISSING_CELLS.md`."),
        "",
        ("No missing cell was measured: no provider credential was available where this was "
        "generated. The plan estimates a missing cell as *missing units x per-unit usage of a "
        "reference cell* (mean, and max as the worst case the budget guard charges). This page "
        "replays each reference pattern on cells that are already measured, and compares the "
        "prediction with the measured total. **The figures below are measured on analogue "
        "cells; applied to an open cell they remain estimates** and enter no table."),
        "",
        "## By reference pattern",
        "",
        ("| pattern | backtests | measured / predicted-at-mean, tokens (min to max) | same, list "
        "price | total within n x reference max | target units above the reference max | "
        "guard batches above their charge | largest overshoot (reference-max units) |"),
        "|---|---|---|---|---|---|---|---|",
    ]
    for pat, s in b["by_pattern"].items():
        t, u = s["tokens"], s.get("usd")
        L.append(
            f"| `{pat}` | {s['n_backtests']} | {t['ratio_min']:.3f} to {t['ratio_max']:.3f} | "
            + (f"{u['ratio_min']:.3f} to {u['ratio_max']:.3f}" if u else "n/a")
            + f" | {t['max_total_held']} of {t['max_total_held'] + t['max_total_exceeded']} | "
            f"{t['target_units_above_reference_max']} of {t['target_units']} | "
            f"{s['batches_above_guard_charge']} of {s['batches']} | "
            f"{s['largest_overshoot_in_reference_max_units']:.3f} |")
    L += [
        "",
        ("A ratio above 1 means the plan's mean figure under-predicted the measured total. "
        "\"Target units above the reference max\" counts single episodes or requests that "
        "used more tokens than any reference unit. The last two columns replay the budget "
        "guard (batches of 4 episodes or 20 requests, as the `run` default): it charges "
        "*batch x reference max* before a launch, so a batch that measured more than that "
        "can carry a run past its cap by the difference, given in multiples of one "
        "reference-max unit. The guard then stops before the next batch, since it adds "
        "measured spend. Where the count is not zero, set the cap with that margin."),
        "",
        "## Every backtest",
        "",
        ("| pattern | reference | target | n ref / n target | predicted tokens, mean / max | "
        "measured tokens | ratio | predicted list price, mean / max | measured list price | "
        "units above ref max |"),
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in b["backtests"]:
        k, u = t["tokens"], t["usd"]
        L.append(
            f"| `{t['pattern']}` | `{t['reference']}` | `{t['target']}` | "
            f"{t['n_reference_units']} / {t['n_target_units']} | "
            f"{_n(k['predicted_total_at_reference_mean'])} / "
            f"{_n(k['predicted_total_at_reference_max'])} | {_n(k['measured_total'])} | "
            f"{k['measured_over_predicted_mean']:.3f} | "
            + (f"${u['predicted_total_at_reference_mean']:.2f} / "
               f"${u['predicted_total_at_reference_max']:.2f} | ${u['measured_total']:.2f}"
               if u else "n/a | n/a")
            + f" | {k['target_units_above_reference_max']} |")
    L += [
        "",
        "## What this says about the open cells",
        "",
        ("The plan's mean figure multiplied by the smallest and largest backtest ratio of the "
        "cell's pattern. This is the estimate restated with the error observed on analogues, "
        "not a measurement and not a confidence interval."),
        "",
        ("| open cell | pattern | plan tokens (mean) | tokens at the backtest ratio range | "
        "plan list price (mean) | list price at the backtest ratio range |"),
        "|---|---|---|---|---|---|",
    ]
    for c in b["open_cells"]:
        if c["pattern"] is None:
            L.append(f"| `{c['id']}` | none | {_n(c['plan_tokens_mean'])} | not backtested: "
                     f"{c['not_backtested']} | "
                     + (f"${c['plan_list_price_usd_mean']:.2f}"
                        if c["plan_list_price_usd_mean"] is not None else "no list price")
                     + " | not backtested |")
            continue
        lo, hi = c["tokens_at_backtest_ratio_range"]
        usd = c.get("list_price_usd_at_backtest_ratio_range")
        L.append(
            f"| `{c['id']}` | `{c['pattern']}` | {_n(c['plan_tokens_mean'])} | "
            f"{_n(lo)} to {_n(hi)} | "
            + (f"${c['plan_list_price_usd_mean']:.2f}"
               if c["plan_list_price_usd_mean"] is not None else "no list price")
            + " | " + (f"${usd[0]:.2f} to ${usd[1]:.2f}" if usd else "no list price") + " |")
    L += ["", "## Limits", ""] + [f"- {x}" for x in b["limits"]] + [""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    b = build()
    js, md = json.dumps(b, indent=1, sort_keys=True) + "\n", render(b)
    if a.check:
        stale = [str(p) for p, want in ((OUT, js), (DOC, md))
                 if not (REPO / p).exists() or (REPO / p).read_text() != want]
        if stale:
            print("stale: " + ", ".join(stale), file=sys.stderr)
            return 1
        return 0
    (REPO / OUT).write_text(js)
    (REPO / DOC).write_text(md)
    print(f"wrote {OUT} and {DOC}: {len(b['backtests'])} backtests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
