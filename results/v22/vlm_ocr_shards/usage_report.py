"""Aggregate VLM-OCR transcription usage and cache completeness for every
pool/noise cell of the measure-vlm-ocr lane. Reads usage_<tag>.jsonl and the
caches; writes USAGE_REPORT.json next to this file. No model call.

  .venv/bin/python results/v22/vlm_ocr_shards/usage_report.py
"""
from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "src"))
from malha.eval import ocr_floor as of

spec = importlib.util.spec_from_file_location("b2", REPO / "scripts" / "build_v2_tables.py")
B = importlib.util.module_from_spec(spec)
sys.modules["b2"] = B
spec.loader.exec_module(B)
P_IN, P_OUT = B.TOKEN_PRICES["glm-flash"]   # USD per 1M tokens; imported, not typed

BACKEND = "vlm_glm-5.3-flash"
POOLS = {
    "legacy_v21": (REPO / "results/v2/pool", REPO / "results/v2/vlm_ocr", range(501, 531)),
    "confirmatory": (REPO / "results/v22/pool/confirmatory", HERE, range(601, 661)),
    "subtle": (REPO / "results/v22/pool/subtle", HERE, range(701, 731)),
}
NOISES = ("mild_scan", "noisy_scan")


def main() -> None:
    cells = {}
    tot = Counter()
    for tag, (pool, out, seeds) in POOLS.items():
        up = out / f"usage_{tag}.jsonl"
        rows = [json.loads(x) for x in up.read_text().splitlines() if x.strip()] if up.exists() else []
        for noise in NOISES:
            rs = [r for r in rows if r["noise"] == noise]
            st = Counter(r["status"] for r in rs)
            billed = [r for r in rs if r["status"] in ("ok", "empty", "failed")]
            pt = sum(int(r.get("prompt_tokens") or 0) for r in billed)
            ct = sum(int(r.get("completion_tokens") or 0) for r in billed)
            errs = Counter((r.get("error") or "")[:60] for r in rs if r["status"] == "error")
            fin = Counter(r.get("finish_reason") for r in billed)
            cache = {"n_worlds": 0, "n_scans": 0, "n_ok": 0, "missing": [], "stale": [], "failed": []}
            for s in seeds:
                w = pool / noise / f"seed{s}"
                if not (w / "world.json").exists():
                    cache["missing"].append(f"seed{s}:WORLD")
                    continue
                rep = of.cache_report(w, out / "cache" / tag / BACKEND / noise / f"seed{s}")
                cache["n_worlds"] += 1
                cache["n_scans"] += rep["n_scans"]
                cache["n_ok"] += rep["n_ok"]
                for k in ("missing", "stale", "failed"):
                    cache[k] += [f"seed{s}:{d}" for d in rep[k]]
            cost = (pt * P_IN + ct * P_OUT) / 1_000_000
            cells[f"{tag}|{noise}"] = {
                "usage_file": str(up.relative_to(REPO)),
                "usage_rows_by_status": dict(sorted(st.items())),
                "billed_requests": len(billed), "transport_error_rows": st.get("error", 0),
                "error_kinds": dict(errs), "finish_reasons": {str(k): v for k, v in fin.items()},
                "prompt_tokens": pt, "completion_tokens": ct,
                "list_price_cost_usd": round(cost, 4), "cache": cache,
                "complete": cache["n_scans"] > 0 and cache["n_ok"] + len(cache["failed"]) == cache["n_scans"]
                and not cache["missing"] and not cache["stale"],
            }
            tot["billed_requests"] += len(billed)
            tot["transport_error_rows"] += st.get("error", 0)
            tot["prompt_tokens"] += pt
            tot["completion_tokens"] += ct
    total = dict(tot)
    total["list_price_cost_usd"] = round(
        (tot["prompt_tokens"] * P_IN + tot["completion_tokens"] * P_OUT) / 1_000_000, 4)
    out = {"model": of.VLM_MODEL, "price_usd_per_1m_in_out": [P_IN, P_OUT],
           "price_source": "scripts/build_v2_tables.py::TOKEN_PRICES['glm-flash']",
           "why": "cost = measured tokens x list price; transport errors (no usage returned) are "
                  "counted separately and priced at 0",
           "cells": cells, "total": total}
    (HERE / "USAGE_REPORT.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    for k, c in cells.items():
        ca = c["cache"]
        print(f"{k:26s} scans={ca['n_scans']:5d} ok={ca['n_ok']:5d} missing={len(ca['missing']):4d} "
              f"failed={len(ca['failed'])} stale={len(ca['stale'])} billed={c['billed_requests']:5d} "
              f"err={c['transport_error_rows']:4d} usd={c['list_price_cost_usd']}")
    print("TOTAL", total)


if __name__ == "__main__":
    main()
