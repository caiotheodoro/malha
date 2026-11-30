"""Validate the scripted-floor shards under results/v22/floor_shards and write
FLOOR_SUMMARY.json next to this file. No model call; reads rows, worlds'
world.json/defects.json and the external OCR caches.

  .venv/bin/python results/v22/floor_shards/validate_floor_shards.py [--strict]

Exit 1 with --strict when any required cell is missing or any check fails.
Every number in the lane report is a field of FLOOR_SUMMARY.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "src"))
from malha.eval.scorer import score  # noqa: E402

POOLS = {
    "v22": {"root": "results/v22/pool/confirmatory", "seeds": list(range(601, 661)), "gen": "2.2"},
    "v22_subtle": {"root": "results/v22/pool/subtle", "seeds": list(range(701, 731)), "gen": "2.2"},
    "legacy_v2": {"root": "results/v2/pool", "seeds": list(range(501, 531)), "gen": "2.0"},
}
NOISES = ("clean", "mild_scan", "noisy_scan")
INWORLD = ("file_as_is", "flag_everything", "malha_rules", "ocr_rules",
           "malha_rules_book4", "ocr_rules_book4")
BOOK_ONLY = ("file_as_is", "flag_everything", "malha_rules", "malha_rules_book4")
EXTERNAL = {"ocr_rules_reocr": "tess_raw", "ocr_rules_book4_reocr": "tess_raw",
            "ocr_rules_deskew": "tess_deskew", "ocr_rules_book4_deskew": "tess_deskew"}
EXT_REFERENCE = ("malha_rules_book4", "ocr_rules", "ocr_rules_book4")
NOT_RUN_HERE = ("ocr_rules_vlm", "ocr_rules_book4_vlm")   # paid transcription: not this lane
SCAN_CLASSES = ("scan_personal_expense", "scan_cutoff_delivery", "scan_value_alteration",
                "scan_ineligible_credit_desc")


def jl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    problems: list[str] = []
    missing: list[dict] = []
    cells: dict[str, dict] = {}
    files: dict[str, dict] = {}
    rows: dict[tuple, dict] = {}         # (pool, noise, arm, seed) -> row (primary source)
    ext_ref: dict[tuple, dict] = {}      # reference arms as re-scored by run_vlm_ocr_floor.py eval

    for pool in POOLS:
        for noise in NOISES:
            p = HERE / "inworld" / pool / noise / "shard-00-of-01.jsonl"
            rs = jl(p)
            if p.exists():
                files[str(p.relative_to(REPO))] = {"sha256": sha(p), "rows": len(rs)}
            for r in rs:
                if r.get("error"):
                    problems.append(f"error row {pool}/{noise}/{r.get('arm')}/{r.get('seed')}: {r.get('error_kind')}")
                    continue
                k = (pool, noise, r["arm"], r["seed"])
                if k in rows:
                    problems.append(f"duplicate {k}")
                if r.get("pool") != pool or r.get("noise") != noise or r.get("scan_noise") != noise:
                    problems.append(f"provenance {k}: pool/noise/scan_noise")
                if r.get("gen_version") != POOLS[pool]["gen"]:
                    problems.append(f"provenance {k}: gen_version {r.get('gen_version')}")
                want = ["perfect_layout"] if noise == "clean" else ["tesseract"]
                if r.get("ocr_backend_observed") != want:
                    problems.append(f"provenance {k}: ocr_backend_observed {r.get('ocr_backend_observed')}")
                rows[k] = r
        p = HERE / "external" / f"episodes_{pool}.jsonl"
        rs = jl(p)
        if p.exists():
            files[str(p.relative_to(REPO))] = {"sha256": sha(p), "rows": len(rs)}
        for r in rs:
            k = (pool, r["noise"], r["arm"], r["seed"])
            if r.get("pool_tag") != pool:
                problems.append(f"external pool_tag {k}")
            if r["arm"] in EXTERNAL:
                if k in rows:
                    problems.append(f"duplicate {k}")
                rows[k] = r
            elif r["arm"] in EXT_REFERENCE:
                ext_ref[k] = r
            else:
                problems.append(f"unexpected external arm {k}")
        for extra in ("summary", "fidelity"):
            q = HERE / "external" / f"{extra}_{pool}.json"
            if q.exists():
                files[str(q.relative_to(REPO))] = {"sha256": sha(q)}

    # 1. stored score == recomputed score, every row; defects == world defects.json
    rescored = 0
    world_defects: dict[tuple, list] = {}
    for k, r in sorted(rows.items()):
        pool, noise, arm, seed = k
        s = score(r["defects"], r["findings"], Decimal(r["receita_bruta"]), "neutral")
        if (str(s["expected_loss_brl"]), s["tp"], s["fp"], s["fn"]) != \
                (str(r["neutral_loss"]), r["tp"], r["fp"], r["fn"]):
            problems.append(f"stored score != recomputed {k}")
        rescored += 1
        wk = (pool, noise, seed)
        if wk not in world_defects:
            w = REPO / POOLS[pool]["root"] / noise / f"seed{seed}"
            world_defects[wk] = json.loads((w / "defects.json").read_text())
        if r["defects"] != world_defects[wk]:
            problems.append(f"row defects != world defects.json {k}")

    # 2. in-world reference arms re-scored by the external script agree with the lane runner
    ref_agree = ref_total = 0
    for k, r in ext_ref.items():
        ref_total += 1
        o = rows.get(k)
        if o and o["findings"] == r["findings"] and str(o["neutral_loss"]) == str(r["neutral_loss"]):
            ref_agree += 1
        else:
            problems.append(f"reference arm disagrees between runners {k}")

    # 3. noise invariants: same defect list per seed across noise; book-only arms noise-invariant
    for pool, spec in POOLS.items():
        for seed in spec["seeds"]:
            ds = [json.dumps([(d["defect_class"]) for d in world_defects.get((pool, n, seed), [])])
                  for n in NOISES if (pool, n, seed) in world_defects]
            if len(set(ds)) > 1:
                problems.append(f"defect classes differ across noise {pool}/{seed}")
            for arm in BOOK_ONLY:
                got = {str(rows[(pool, n, arm, seed)]["neutral_loss"]) for n in NOISES
                       if (pool, n, arm, seed) in rows}
                if len(got) > 1:
                    problems.append(f"book-only arm varies with noise {pool}/{arm}/{seed}")

    # 4. cells
    for pool, spec in POOLS.items():
        for noise in NOISES:
            for arm in (*INWORLD, *EXTERNAL):
                per = {s: rows[(pool, noise, arm, s)] for s in spec["seeds"]
                       if (pool, noise, arm, s) in rows}
                miss = [s for s in spec["seeds"] if s not in per]
                key = f"{pool}|{noise}|{arm}"
                if miss:
                    missing.append({"cell": key, "n_missing": len(miss), "missing_seeds": miss})
                if not per:
                    cells[key] = {"n_worlds": 0, "expected": len(spec["seeds"]), "complete": False}
                    continue
                cls = {c: [0, 0] for c in SCAN_CLASSES}
                allc: dict[str, list[int]] = {}
                for r in per.values():
                    s = score(r["defects"], r["findings"], Decimal(r["receita_bruta"]), "neutral")
                    for i, d in enumerate(r["defects"]):
                        hit = int(i in s["matched_defects"])
                        allc.setdefault(d["defect_class"], [0, 0])
                        allc[d["defect_class"]][0] += hit
                        allc[d["defect_class"]][1] += 1
                        if d["defect_class"] in cls:
                            cls[d["defect_class"]][0] += hit
                            cls[d["defect_class"]][1] += 1
                losses = [Decimal(str(r["neutral_loss"])) for r in per.values()]
                cells[key] = {
                    "n_worlds": len(per), "expected": len(spec["seeds"]), "complete": not miss,
                    "mean_neutral_loss_brl": str((sum(losses) / len(losses)).quantize(Decimal("0.01"))),
                    "tp": sum(r["tp"] for r in per.values()),
                    "fp": sum(r["fp"] for r in per.values()),
                    "fn": sum(r["fn"] for r in per.values()),
                    "n_defects": sum(len(r["defects"]) for r in per.values()),
                    "scan_class_recall": {c: {"caught": v[0], "n": v[1]} for c, v in cls.items()},
                    "class_recall": {c: {"caught": v[0], "n": v[1]} for c, v in sorted(allc.items())},
                    "source": "external" if arm in EXTERNAL else "inworld",
                }
                if arm in EXTERNAL:
                    cells[key]["transcript_backend"] = sorted(
                        {json.dumps(r.get("ocr_backend"), sort_keys=True) and
                         f"{r['ocr_backend']['name']}:{r['ocr_backend']['version']}:{r['ocr_backend']['preprocess']}"
                         for r in per.values()})
                    cells[key]["n_scans"] = sum(r["ocr_backend"]["n_scans"] for r in per.values())
                    cells[key]["n_unread_scans"] = sum(r["ocr_backend"]["n_unread"] for r in per.values())
            for arm in NOT_RUN_HERE:
                cells[f"{pool}|{noise}|{arm}"] = {
                    "n_worlds": 0, "expected": len(spec["seeds"]), "complete": False,
                    "status": "not_run_by_this_lane (paid VLM transcription; out of scope)"}

    # 5. external cache inventory
    cache = {}
    for pool, spec in POOLS.items():
        for backend in ("tess_raw", "tess_deskew"):
            for noise in NOISES:
                n_png = n_json = 0
                vers: Counter = Counter()
                for seed in spec["seeds"]:
                    w = REPO / spec["root"] / noise / f"seed{seed}"
                    n_png += len(list((w / "docs" / "scans").glob("*.png")))
                    cd = HERE / "external" / "cache" / pool / backend / noise / f"seed{seed}"
                    for f in cd.glob("*.json"):
                        n_json += 1
                        d = json.loads(f.read_text())
                        vers[f"{d.get('backend_name')}:{d.get('backend_version')}:{d.get('preprocess')}"] += 1
                cache[f"{pool}|{backend}|{noise}"] = {"world_scans": n_png, "cache_rows": n_json,
                                                      "backend_versions": dict(vers)}
                if n_png != n_json:
                    problems.append(f"cache incomplete {pool}|{backend}|{noise}: {n_json}/{n_png}")

    # 6. legacy cross-check against the committed scripted file
    old = {(r["arm"], r["noise"], r["seed"]): r for r in jl(REPO / "results/v2/episodes_scripted.jsonl")}
    lx = {"committed_rows": len(old), "compared": 0, "findings_identical": 0,
          "stored_score_identical": 0, "committed_rows_with_stale_stored_score": []}
    for (arm, noise, seed), o in sorted(old.items()):
        n = rows.get(("legacy_v2", noise, arm, seed))
        if n is None:
            continue
        lx["compared"] += 1
        lx["findings_identical"] += o["findings"] == n["findings"]
        same = (str(o["neutral_loss"]), o["tp"], o["fp"], o["fn"]) == \
               (str(n["neutral_loss"]), n["tp"], n["fp"], n["fn"])
        lx["stored_score_identical"] += same
        if not same:
            s = score(o["defects"], o["findings"], Decimal(o["receita_bruta"]), "neutral")
            lx["committed_rows_with_stale_stored_score"].append({
                "arm": arm, "noise": noise, "seed": seed,
                "committed_neutral_loss": str(o["neutral_loss"]), "committed_fp": o["fp"],
                "rescored_committed_findings_loss": str(s["expected_loss_brl"]),
                "rescored_committed_findings_fp": s["fp"],
                "this_lane_neutral_loss": str(n["neutral_loss"]), "this_lane_fp": n["fp"]})

    required_missing = [m for m in missing]
    out = {
        "what": "scripted floor shards: counts, checks, pool means (neutral profile, stored row score)",
        "pools": {k: {"root": v["root"], "n_seeds": len(v["seeds"]), "seeds": f"{v['seeds'][0]}-{v['seeds'][-1]}",
                      "gen_version": v["gen"]} for k, v in POOLS.items()},
        "rows_total": len(rows), "rows_rescored": rescored,
        "expected_cells": sum(len(v["seeds"]) for v in POOLS.values()) * len(NOISES) * (len(INWORLD) + len(EXTERNAL)),
        "missing_cells": required_missing,
        "not_run_by_this_lane": list(NOT_RUN_HERE),
        "reference_arm_cross_runner": {"agree": ref_agree, "total": ref_total},
        "problems": problems,
        "cells": cells, "external_cache": cache, "legacy_crosscheck": lx, "files": files,
    }
    (HERE / "FLOOR_SUMMARY.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    print(f"rows={len(rows)} expected={out['expected_cells']} missing_cells={len(required_missing)} problems={len(problems)}")
    for p in problems[:20]:
        print("  PROBLEM", p)
    if a.strict and (problems or required_missing):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
