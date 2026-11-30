"""Merge v2.2 runner shards into one deterministic, provenance-checked JSONL.

    uv run python scripts/merge_v22_shards.py \
        --shards results/v22/shards --out results/v22/episodes_v22.jsonl [--strict]

  * input: every *.jsonl under --shards (repeatable; files or directories),
    read in sorted path order; sidecars (*.runs.jsonl, *.lock) are ignored;
  * cell key: (pool, arm, noise, seed, episode);
  * a success row always beats an error row for the same cell; among several
    successes the FIRST in (sorted path, line) order wins and the rest are
    counted as duplicates — identical-scoring duplicates are benign, differing
    ones are reported as conflicts (an API cell run twice is two samples, and
    silently picking the better one would be selection);
  * cells whose only rows are errors are NOT in the merged file; they are
    listed in the manifest (`unresolved_errors`) so the campaign can retry;
  * provenance checks per row: required fields present, scan_noise == noise,
    one gen_version per pool (or --expect-gen-version pool=ver), one world
    signature per (pool, noise, seed), one model string per (pool, noise, arm),
    API rows must have n_requests > 0 (missing telemetry is never scored);
  * output rows are sorted by (pool, noise, arm, seed, episode) and written
    with sorted keys -> the merged file is byte-identical for the same inputs,
    whatever order lanes finished in;
  * <out>.manifest.json records input sha256s, per-cell counts, completeness
    against --expect-grid (campaign plan), and every problem found.

Exit code 0 = merged; with --strict, 1 if any conflict, provenance problem,
unresolved error, corrupt line or missing expected cell remains.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
REQUIRED = ("arm", "noise", "seed", "world_id", "findings", "defects", "receita_bruta",
            "gen_version", "scan_noise")
RESULT_FIELDS = ("findings", "defects", "receita_bruta")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def find_shards(inputs: list[str]) -> list[Path]:
    files: set[Path] = set()
    for inp in inputs:
        p = Path(inp)
        if p.is_dir():
            files.update(q for q in p.rglob("*.jsonl") if not q.name.endswith(".runs.jsonl"))
        elif p.exists():
            files.add(p)
        else:
            raise FileNotFoundError(inp)
    return sorted(files, key=lambda q: q.as_posix())


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cell_key(r: dict, default_pool: str) -> tuple:
    return (r.get("pool") or default_pool, r["arm"], r["noise"], int(r["seed"]),
            int(r.get("episode", 0)))


def sort_key(k: tuple) -> tuple:
    pool, arm, noise, seed, ep = k
    return (pool, noise, arm, seed, ep)


def _same_result(a: dict, b: dict) -> bool:
    return all(json.dumps(a.get(f), sort_keys=True, default=str)
               == json.dumps(b.get(f), sort_keys=True, default=str) for f in RESULT_FIELDS)


def merge(shards: list[Path], default_pool: str = "unlabelled",
          expect_gen: dict[str, str] | None = None) -> tuple[list[dict], dict]:
    read_rows = _load("run_v2_ablation").read_rows
    expect_gen = expect_gen or {}
    winners: dict[tuple, dict] = {}
    source: dict[tuple, str] = {}
    errors: dict[tuple, dict] = {}
    inputs, problems, conflicts = [], [], []
    n_dup = n_err_rows = n_corrupt = 0
    for p in shards:
        rows, corrupt = read_rows(p)
        n_corrupt += corrupt
        n_ok = 0
        for ln, r in enumerate(rows, 1):
            where = f"{p.as_posix()}#{ln}"
            if not all(k in r for k in ("arm", "noise", "seed")):
                problems.append({"where": where, "problem": "row without arm/noise/seed"})
                continue
            k = cell_key(r, default_pool)
            if "error" in r:
                n_err_rows += 1
                errors[k] = {"where": where, "error_kind": r.get("error_kind", "unknown"),
                             "error": str(r["error"])[:200]}
                continue
            missing = [f for f in REQUIRED if f not in r]
            if missing:
                problems.append({"where": where, "cell": list(k),
                                 "problem": f"missing fields {missing}"})
                continue
            if r["scan_noise"] is not None and r["scan_noise"] != r["noise"]:
                problems.append({"where": where, "cell": list(k),
                                 "problem": f"scan_noise {r['scan_noise']!r} != noise "
                                            f"{r['noise']!r}"})
                continue
            want = expect_gen.get(k[0])
            if want is not None and str(r["gen_version"]) != want:
                problems.append({"where": where, "cell": list(k),
                                 "problem": f"gen_version {r['gen_version']!r} != {want!r}"})
                continue
            if r.get("arm_kind") == "api" and not int(r.get("n_requests") or 0):
                # missing telemetry reads as zero cost (D041) — never scored
                problems.append({"where": where, "cell": list(k),
                                 "problem": "API row with n_requests == 0"})
                continue
            n_ok += 1
            if k in winners:
                n_dup += 1
                if not _same_result(winners[k], r):
                    conflicts.append({"cell": list(k), "kept": source[k], "dropped": where})
                continue
            winners[k] = r
            source[k] = where
        inputs.append({"path": p.as_posix(), "sha256": sha256_file(p),
                       "n_rows": len(rows), "n_ok_rows": n_ok, "n_corrupt_lines": corrupt})

    # cross-row provenance: one gen_version per pool, one signature per world
    gen_by_pool: dict[str, Counter] = defaultdict(Counter)
    sig: dict[tuple, set] = defaultdict(set)
    models: dict[tuple, set] = defaultdict(set)
    for k, r in winners.items():
        gen_by_pool[k[0]][str(r["gen_version"])] += 1
        # configured and provider-reported strings may legitimately differ in
        # prefix, so each is tracked on its own axis
        if r.get("model"):
            models[(k[0], k[2], k[1], "configured")].add(str(r["model"]))
        for m in r.get("response_models") or []:
            models[(k[0], k[2], k[1], "reported")].add(str(m))
        if r.get("world_signature"):
            sig[(k[0], k[2], k[3])].add(r["world_signature"])
    for pool, c in sorted(gen_by_pool.items()):
        if len(c) > 1:
            problems.append({"pool": pool, "problem": f"mixed gen_version in pool: {dict(c)}"})
    for (pool, noise, arm, axis), ms in sorted(models.items()):
        if len(ms) > 1:
            # provider drift: rows across a model-string change are not poolable
            problems.append({"cell": [pool, noise, arm],
                             "problem": f"more than one {axis} model string in cell: "
                                        f"{sorted(ms)}"})
    for (pool, noise, seed), sigs in sorted(sig.items()):
        if len(sigs) > 1:
            problems.append({"cell": [pool, noise, seed],
                             "problem": f"world signature differs across arms: {sorted(sigs)}"})

    keys = sorted(winners, key=sort_key)
    merged = [winners[k] for k in keys]
    unresolved = {k: e for k, e in errors.items() if k not in winners}
    cells: dict[str, dict] = {}
    for k in keys:
        c = cells.setdefault(f"{k[0]}|{k[2]}|{k[1]}", {"n_rows": 0, "seeds": set(),
                                                       "episodes": Counter()})
        c["n_rows"] += 1
        c["seeds"].add(k[3])
        c["episodes"][k[3]] += 1
    cell_summary = {
        name: {"n_rows": c["n_rows"], "n_worlds": len(c["seeds"]),
               "episodes_per_world_min": min(c["episodes"].values()),
               "episodes_per_world_max": max(c["episodes"].values())}
        for name, c in sorted(cells.items())}
    manifest = {
        "schema": "malha-v22-merge-1",
        "inputs": inputs,
        "n_input_files": len(inputs),
        "n_merged_rows": len(merged),
        "n_duplicate_success_rows": n_dup,
        "n_error_rows_seen": n_err_rows,
        "n_corrupt_lines": n_corrupt,
        "gen_versions": {p: dict(sorted(c.items())) for p, c in sorted(gen_by_pool.items())},
        "cells": cell_summary,
        "conflicts": conflicts,
        "provenance_problems": problems,
        "unresolved_errors": [{"cell": list(k), **e}
                              for k, e in sorted(unresolved.items(),
                                                 key=lambda kv: sort_key(kv[0]))],
    }
    return merged, manifest


def expected_from_campaign(config: str | None, sets: list[str]) -> set[tuple]:
    camp_mod = _load("run_v22_campaign")
    camp = camp_mod.load_campaign(config, sets)
    exp = set()
    for lane in camp_mod.expand(camp):
        if lane["optional"]:
            continue
        for arm, noise, seed, ep in camp_mod.expected_keys(lane):
            exp.add((lane["pool"], arm, noise, seed, ep))
    return exp


def render(rows: list[dict]) -> str:
    return "".join(json.dumps(r, sort_keys=True, default=str) + "\n" for r in rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--shards", action="append", required=True,
                    help="shard file or directory (repeatable)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--default-pool", default="unlabelled",
                    help="pool label for rows that carry none (legacy files)")
    ap.add_argument("--expect-gen-version", action="append", default=[],
                    help="pool=version, repeatable")
    ap.add_argument("--expect-campaign", action="store_true",
                    help="check completeness against the campaign plan")
    ap.add_argument("--config", default=None, help="campaign config for --expect-campaign")
    ap.add_argument("--set", action="append", default=[], dest="sets")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)

    expect_gen = dict(item.split("=", 1) for item in a.expect_gen_version)
    shards = find_shards(a.shards)
    out = Path(a.out)
    shards = [p for p in shards if p.resolve() != out.resolve()]
    merged, manifest = merge(shards, a.default_pool, expect_gen)
    if a.expect_campaign:
        exp = expected_from_campaign(a.config, a.sets)
        have = {cell_key(r, a.default_pool) for r in merged}
        missing = sorted(exp - have, key=sort_key)
        manifest["expected_cells"] = len(exp)
        manifest["missing_cells"] = [list(k) for k in missing]
    text = render(merged)
    manifest["out"] = out.as_posix()
    manifest["out_sha256"] = hashlib.sha256(text.encode()).hexdigest()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(out)
    man_path = out.with_name(out.name + ".manifest.json")
    man_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")

    bad = {"conflicts": len(manifest["conflicts"]),
           "provenance_problems": len(manifest["provenance_problems"]),
           "unresolved_errors": len(manifest["unresolved_errors"]),
           "corrupt_lines": manifest["n_corrupt_lines"],
           "missing_cells": len(manifest.get("missing_cells", []))}
    print(f"merged {manifest['n_merged_rows']} rows from {len(shards)} shards -> {out}")
    print("  " + " ".join(f"{k}={v}" for k, v in bad.items())
          + f" duplicates={manifest['n_duplicate_success_rows']}")
    if a.strict and any(bad.values()):
        print("STRICT: merge is not clean — see " + man_path.as_posix())
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
