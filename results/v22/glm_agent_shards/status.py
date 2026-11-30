#!/usr/bin/env python3
"""Recompute STATUS.json for the measure-glm-agents lane from the shard files (no model, no API)."""
import collections, glob, json, os, statistics
from decimal import Decimal
HERE = os.path.dirname(os.path.abspath(__file__))
PLAN = {  # cell -> (seeds, k); PRE-REGISTRATION-V3 §3 table + legacy hybrid (exploratory)
    "v22/noisy_scan/agent_v2_vlm+glm-flash": (range(601, 661), 1),
    "v22/noisy_scan/agent_v2_fixed+glm-flash": (range(601, 661), 1),
    "v22/noisy_scan/agent_v2_vlm_book4+glm-flash": (range(601, 661), 1),
    "v22/clean/agent_v2_fixed+glm-flash": (range(601, 661), 1),
    "v22_subtle/clean/agent_v2_fixed+glm-flash": (range(701, 731), 1),
    "v22_subtle/noisy_scan/agent_v2_fixed+glm-flash": (range(701, 731), 1),
    "v22_subtle/noisy_scan/agent_v2_vlm+glm-flash": (range(701, 731), 1),
    "v22_subtle/noisy_scan/agent_v2_vlm_book4+glm-flash": (range(701, 731), 1),
    "legacy_v2/noisy_scan/agent_v2_vlm_book4+glm-flash": (range(501, 531), 3),
}
ok = collections.defaultdict(dict); errs = collections.defaultdict(collections.Counter)
tok = collections.Counter(); nonquota = []
for f in sorted(glob.glob(os.path.join(HERE, "**", "shard-*.jsonl"), recursive=True)):
    if f.endswith(".runs.jsonl"): continue
    cell = "/".join(os.path.relpath(f, HERE).split(os.sep)[:3])
    for line in open(f):
        try: r = json.loads(line)
        except Exception: errs[cell]["torn_line"] += 1; continue
        tok["prompt_tokens"] += r.get("prompt_tokens") or 0
        tok["completion_tokens"] += r.get("completion_tokens") or 0
        tok["cost_usd_list_price"] += r.get("cost_usd") or 0
        if r.get("error_kind") or r.get("error"):
            errs[cell][r.get("error_kind") or "error"] += 1
            if r.get("error_kind") != "quota":
                nonquota.append({"cell": cell, "seed": r["seed"], "episode": r["episode"],
                                 "error_kind": r.get("error_kind"), "error": str(r.get("error"))[:200],
                                 "ts_utc": r.get("ts_utc")})
        else:
            ok[cell][(r["seed"], r["episode"])] = r
cells = {}
for cell, (seeds, k) in PLAN.items():
    d = ok.get(cell, {}); want = [(s, e) for s in seeds for e in range(k)]
    miss = [list(x) for x in want if x not in d]
    worlds_lost = sorted({s for s in seeds if not any((s, e) in d for e in range(k))})
    losses = [Decimal(r["neutral_loss"]) for r in d.values()]
    cells[cell] = {
        "planned_episodes": len(want), "ok_episodes": len(d), "missing_episodes": miss,
        "worlds_without_success": worlds_lost, "complete": not miss,
        "error_rows_by_kind": dict(errs.get(cell, {})),
        "interim_mean_neutral_loss_over_ok_rows": (str((sum(losses) / len(losses)).quantize(Decimal("0.01"))) if losses else None),
        "interim_note": "descriptive mean over finished rows only; not a registered statistic; do not quote for an incomplete cell",
        "tp": sum(r["tp"] for r in d.values()), "fp": sum(r["fp"] for r in d.values()), "fn": sum(r["fn"] for r in d.values()),
        "gen_versions": sorted({str(r.get("gen_version")) for r in d.values()}),
        "ocr_backend_observed": sorted({tuple(r.get("ocr_backend_observed") or []) for r in d.values()}),
        "prepass": sorted({str(r.get("prepass")) for r in d.values()}),
        "response_models": sorted({m for r in d.values() for m in (r.get("response_models") or [])}),
        "median_wall_s": statistics.median([r["wall_s"] for r in d.values()]) if d else None,
    }
for nq in nonquota:
    nq["later_success_for_same_cell"] = (nq["seed"], nq["episode"]) in ok.get(nq["cell"], {})
out = {"lane": "measure-glm-agents", "cells": cells, "non_quota_error_rows": nonquota,
       "totals": {"prompt_tokens": tok["prompt_tokens"], "completion_tokens": tok["completion_tokens"],
                  "cost_usd_list_price": round(tok["cost_usd_list_price"], 4),
                  "cost_note": "tokens x TOKEN_PRICES as written by the runner on each row; the key is a usage-window subscription, so this is list-price equivalent, not an invoice"}}
json.dump(out, open(os.path.join(HERE, "STATUS.json"), "w"), indent=1, sort_keys=True, default=list)
for c, v in cells.items():
    print(f"{c}: {v['ok_episodes']}/{v['planned_episodes']} lost_worlds={v['worlds_without_success']} errs={v['error_rows_by_kind']}")
print(out["totals"])
