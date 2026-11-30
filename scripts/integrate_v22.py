"""v2.2 integration: lane outputs -> one merged, provenance-checked episode file.

    uv run python scripts/integrate_v22.py merge
    uv run python scripts/integrate_v22.py inventory   # only with the pool worlds on disk

Inputs (written by the measurement lanes, never edited here):
  results/v22/floor_shards/inworld/**            in-world deterministic floors
  results/v22/floor_shards/external/episodes_*   Tesseract external-transcript floors
  results/v22/vlm_ocr_shards/**/episodes_*       stateless VLM-OCR floors
  results/v22/glm_agent_shards/**                registered glm-flash agent arms
  results/v22/frontier_shards/**                 non-registered deepseek lane

Outputs:
  results/v22/merged/external_normalized.jsonl   external rows with pool/gen fields
  results/v22/merged/INTEGRATION_CHECKS.json     what was dropped, and why
  results/v22/episodes_v22.jsonl (+ .manifest)   registered-arm rows, all pools
  results/v22/episodes_frontier.jsonl (+ .manifest)  exploratory lane, kept apart

Rules:
  * External episode files re-score reference arms (`ocr_rules`,
    `ocr_rules_book4`, `malha_rules_book4`) that the in-world shards already
    hold. They are compared finding-for-finding with the in-world rows and
    dropped; a mismatch is fatal.
  * A `_vlm` row is ingested only from a cell whose transcript cache is
    complete (every scan of every world transcribed, none failed), recomputed
    here from the cache directory, not taken from a status file. Rows of an
    incomplete cell would score partial transcripts as if they were the arm.
  * Tesseract external arms are taken from floor_shards (all nine cells); the
    copies the VLM lane re-scored are compared and dropped.
  * Scan completeness is counted against the pool worlds when they are on disk
    (they are regenerated, not committed) and written to the committed
    results/v22/merged/SCAN_INVENTORY.json. In a clone without the worlds the
    committed inventory is used instead, so the same completeness rule applies;
    a pool directory that is present must agree with the inventory, and a cell
    with neither worlds nor an inventory entry is fatal (never "zero scans").
  * A cell that has a successful episode after an error row that is not a
    provider error (quota / transient) is a retry. Retries are listed in
    INTEGRATION_CHECKS.json so the registered analysis can report each affected
    contrast with and without that world (docs/DECISIONS.md D054, D057).
  * Nothing is scored here. Scores are recomputed from findings + defects by
    scripts/build_v22_tables.py and scripts/build_v22_registered.py.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"
POOL_ROOTS = {"v22": REPO / "results/v22/pool/confirmatory",
              "v22_subtle": REPO / "results/v22/pool/subtle",
              "legacy_v2": REPO / "results/v2/pool"}
POOL_OF_TAG = {"v22": "v22", "v22_subtle": "v22_subtle", "legacy_v2": "legacy_v2",
               "confirmatory": "v22", "subtle": "v22_subtle", "legacy_v21": "legacy_v2"}
TESS_EXTERNAL = {"ocr_rules_reocr", "ocr_rules_book4_reocr", "ocr_rules_deskew",
                 "ocr_rules_book4_deskew"}
VLM_EXTERNAL = {"ocr_rules_vlm", "ocr_rules_book4_vlm"}
REFERENCE = {"ocr_rules", "ocr_rules_book4", "malha_rules_book4"}
FLOOR_EXTERNAL = [V22 / "floor_shards/external" / f"episodes_{t}.jsonl"
                  for t in ("legacy_v2", "v22", "v22_subtle")]
VLM_EPISODES = [(V22 / "vlm_ocr_shards/episodes_confirmatory.jsonl",
                 V22 / "vlm_ocr_shards/cache/confirmatory"),
                (V22 / "vlm_ocr_shards/episodes_subtle.jsonl",
                 V22 / "vlm_ocr_shards/cache/subtle"),
                (V22 / "vlm_ocr_shards/legacy_v21/episodes_legacy_v21.jsonl",
                 REPO / "results/v2/vlm_ocr/cache/legacy_v21")]


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return p.resolve().relative_to(REPO).as_posix() if p.resolve().is_relative_to(REPO) \
        else p.as_posix()


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(ln) for ln in p.read_text().splitlines() if ln.strip()]


def result_sig(r: dict) -> str:
    return json.dumps([r["findings"], r["defects"], r["receita_bruta"]], sort_keys=True,
                      default=str)


SCAN_INVENTORY = V22 / "merged" / "SCAN_INVENTORY.json"
PROVIDER_ERROR_KINDS = {"quota", "transient"}
_inventory_cache: dict[str, dict] = {}


def scans_on_disk(pool: str, noise: str) -> dict[str, list[str]] | None:
    """seed -> scan document ids of one cell, from the pool worlds; None when the
    cell's worlds are not on disk (a clone: the worlds are regenerated)."""
    root = POOL_ROOTS[pool] / noise
    seeds = sorted(int(p.name[4:]) for p in root.glob("seed*"))
    if not seeds:
        return None
    return {str(seed): sorted(p.stem for p in
                              (root / f"seed{seed}" / "docs" / "scans").glob("*.png"))
            for seed in seeds}


def load_inventory(path: Path | None = None) -> dict:
    path = path or SCAN_INVENTORY
    key = str(path)
    if key not in _inventory_cache:
        _inventory_cache[key] = (json.loads(path.read_text())["cells"]
                                 if path.exists() else {})
    return _inventory_cache[key]


def cell_scans(pool: str, noise: str, inventory: dict | None = None) -> tuple[dict, str]:
    """The scan list a transcript cache must cover, and where it came from.

    Worlds on disk are authoritative and must equal the committed inventory when
    it has the cell. Without worlds the committed inventory is used. Neither is
    an error: an absent pool must never read as a cell with zero scans."""
    inv = load_inventory() if inventory is None else inventory
    disk = scans_on_disk(pool, noise)
    listed = inv.get(f"{pool}|{noise}")
    if disk is not None:
        if listed is not None and listed != disk:
            raise SystemExit(f"scan inventory of {pool}|{noise} differs from the worlds on "
                             f"disk; regenerate the pool or rerun `integrate_v22.py inventory`")
        return disk, "pool_worlds"
    if listed is None:
        raise SystemExit(
            f"no worlds under {rel(POOL_ROOTS[pool] / noise)} and no entry for {pool}|{noise} "
            f"in {rel(SCAN_INVENTORY)}: regenerate the pool (docs/V22_GENERATOR.md s.6) — "
            "completeness cannot be checked")
    return listed, "committed_inventory"


def vlm_cache_cell(cache_root: Path, pool: str, noise: str,
                   inventory: dict | None = None) -> dict:
    """Recount the VLM transcript cache of one cell against the world's scans."""
    by_seed, source = cell_scans(pool, noise, inventory)
    seeds = sorted(int(s) for s in by_seed)
    vdirs = sorted(d for d in cache_root.glob("vlm_*") if d.is_dir())
    n_scans = n_ok = n_bad = 0
    for seed in seeds:
        scans = by_seed[str(seed)]
        n_scans += len(scans)
        for doc in scans:
            hit = None
            for vd in vdirs:
                f = vd / noise / f"seed{seed}" / f"{doc}.json"
                if f.exists():
                    hit = f
                    break
            if hit is None:
                continue
            row = json.loads(hit.read_text())
            text = row.get("full_text") or row.get("text") or ""
            if row.get("status", "ok") != "ok" or not str(text).strip():
                n_bad += 1
            else:
                n_ok += 1
    return {"n_worlds": len(seeds), "n_scans": n_scans, "n_transcripts_ok": n_ok,
            "n_transcripts_bad": n_bad, "backend_dirs": [d.name for d in vdirs],
            "scan_list_source": source,
            "complete": bool(seeds) and n_ok == n_scans and n_bad == 0}


def cmd_inventory(_a) -> int:
    """Write the committed scan inventory from the pool worlds on disk."""
    cells = dict(load_inventory())
    for pool in sorted(POOL_ROOTS):
        for nz in ("mild_scan", "noisy_scan"):
            disk = scans_on_disk(pool, nz)
            if disk is not None:
                cells[f"{pool}|{nz}"] = disk
    SCAN_INVENTORY.parent.mkdir(parents=True, exist_ok=True)
    SCAN_INVENTORY.write_text(json.dumps(
        {"schema": "malha-v22-scan-inventory-1",
         "generated_by": "scripts/integrate_v22.py inventory",
         "what": ("scan document ids per world, listed from docs/scans/*.png of the "
                  "generated pool; lets a clone without the worlds apply the same VLM "
                  "transcript completeness rule"),
         "cells": dict(sorted(cells.items()))}, indent=None, sort_keys=True,
        separators=(",", ":")) + "\n")
    _inventory_cache.clear()
    print("scan inventory:", {k: (len(v), sum(len(x) for x in v.values()))
                              for k, v in sorted(cells.items())})
    return 0


def retried_cells(shard_roots: list[Path], merged_keys: set[tuple]) -> list[dict]:
    """Cells with a successful episode and an earlier error row that is not a
    provider error. Provider errors are retried by rule (PRE-REGISTRATION-V3 §7);
    anything else is a retry that has to be disclosed (D054)."""
    M = _load("merge_v22_shards")
    out: dict[tuple, dict] = {}
    for p in M.find_shards([str(r) for r in shard_roots]):
        for ln, r in enumerate(read_jsonl(p), 1):
            if "error" not in r or r.get("error_kind") in PROVIDER_ERROR_KINDS:
                continue
            k = M.cell_key(r, "unlabelled")
            if k not in merged_keys:
                continue
            e = out.setdefault(k, {"pool": k[0], "arm": k[1], "noise": k[2], "seed": k[3],
                                   "episode": k[4], "failed_attempts": []})
            e["failed_attempts"].append({
                "where": f"{rel(p)}#{ln}", "error_kind": r.get("error_kind", "unknown"),
                "error_type": str(r["error"]).split(":", 1)[0][:60],
                "ts_utc": r.get("ts_utc")})
    return [out[k] for k in sorted(out, key=M.sort_key)]


def cmd_merge(_a) -> int:
    M = _load("merge_v22_shards")
    out_dir = V22 / "merged"
    out_dir.mkdir(parents=True, exist_ok=True)
    checks: dict = {"schema": "malha-v22-integration-1", "generated_by":
                    "scripts/integrate_v22.py merge", "inputs": [], "reference_arm_check": {},
                    "vlm_cells": {}, "tess_copy_check": {}, "dropped": Counter()}

    # in-world rows: the reference for de-duplication and for gen_version
    inworld: dict[tuple, dict] = {}
    for p in M.find_shards([str(V22 / "floor_shards/inworld")]):
        for r in read_jsonl(p):
            if "error" not in r:
                inworld[(r["pool"], r["arm"], r["noise"], r["seed"])] = r
    gen_of_pool = {}
    for (pool, _arm, _nz, _seed), r in inworld.items():
        gen_of_pool.setdefault(pool, set()).add(str(r["gen_version"]))
    assert all(len(v) == 1 for v in gen_of_pool.values()), gen_of_pool
    gen_of_pool = {k: next(iter(v)) for k, v in gen_of_pool.items()}

    kept: dict[tuple, dict] = {}

    def ref_check(r: dict, pool: str, src: str) -> None:
        k = (pool, r["arm"], r["noise"], r["seed"])
        c = checks["reference_arm_check"].setdefault(src, {"compared": 0, "identical": 0})
        c["compared"] += 1
        if k not in inworld or result_sig(inworld[k]) != result_sig(r):
            raise SystemExit(f"reference arm row {k} in {src} differs from the in-world shard")
        c["identical"] += 1

    def norm(r: dict, pool: str, src: str, kind: str) -> dict:
        out = dict(r)
        out.update({"pool": pool, "gen_version": gen_of_pool[pool], "scan_noise": r["noise"],
                    "arm_kind": kind, "source_file": src, "pool_tag_original": r["pool_tag"]})
        return out

    for p in FLOOR_EXTERNAL:
        src = rel(p)
        checks["inputs"].append({"path": src, "sha256": sha256_file(p)})
        for r in read_jsonl(p):
            pool = POOL_OF_TAG[r["pool_tag"]]
            if r["arm"] in REFERENCE:
                ref_check(r, pool, src)
                checks["dropped"]["reference_arm_duplicate"] += 1
            elif r["arm"] in TESS_EXTERNAL:
                kept[(pool, r["arm"], r["noise"], r["seed"])] = norm(r, pool, src,
                                                                    "external_transcript")
            else:
                raise SystemExit(f"unexpected arm {r['arm']} in {src}")

    for p, cache_root in VLM_EPISODES:
        src = rel(p)
        checks["inputs"].append({"path": src, "sha256": sha256_file(p)})
        cell_state: dict[tuple, dict] = {}
        for r in read_jsonl(p):
            pool = POOL_OF_TAG[r["pool_tag"]]
            k = (pool, r["arm"], r["noise"], r["seed"])
            if r["arm"] in REFERENCE:
                ref_check(r, pool, src)
                checks["dropped"]["reference_arm_duplicate"] += 1
            elif r["arm"] in TESS_EXTERNAL:
                c = checks["tess_copy_check"].setdefault(src, {"compared": 0, "identical": 0})
                c["compared"] += 1
                if k not in kept or result_sig(kept[k]) != result_sig(r):
                    raise SystemExit(f"Tesseract external row {k} in {src} differs from "
                                     "floor_shards/external")
                c["identical"] += 1
                checks["dropped"]["tesseract_external_duplicate"] += 1
            elif r["arm"] in VLM_EXTERNAL:
                ck = (pool, r["noise"])
                if ck not in cell_state:
                    cell_state[ck] = vlm_cache_cell(cache_root, pool, r["noise"])
                    checks["vlm_cells"][f"{pool}|{r['noise']}"] = {
                        **cell_state[ck], "episodes_file": src, "rows_ingested": 0}
                if cell_state[ck]["complete"]:
                    kept[k] = norm(r, pool, src, "external_transcript_vlm")
                    checks["vlm_cells"][f"{pool}|{r['noise']}"]["rows_ingested"] += 1
                else:
                    checks["dropped"]["vlm_row_from_incomplete_cache"] += 1
            else:
                raise SystemExit(f"unexpected arm {r['arm']} in {src}")
        # cells the lane never scored still get a recount, so the table can say why
        for pool in {POOL_OF_TAG[r["pool_tag"]] for r in read_jsonl(p)}:
            for nz in ("mild_scan", "noisy_scan"):
                key = f"{pool}|{nz}"
                if key not in checks["vlm_cells"]:
                    checks["vlm_cells"][key] = {**vlm_cache_cell(cache_root, pool, nz),
                                                "episodes_file": src, "rows_ingested": 0}

    ext_path = out_dir / "external_normalized.jsonl"
    keys = sorted(kept)
    ext_path.write_text("".join(json.dumps(kept[k], sort_keys=True) + "\n" for k in keys))
    # where the scan list came from differs between the VM and a clone; the
    # artifact must not (it is byte-compared and its digest is pinned downstream)
    sources = {k: v.pop("scan_list_source", None) for k, v in checks["vlm_cells"].items()}
    print("scan lists from:", dict(sorted(Counter(sources.values()).items())))
    checks["dropped"] = dict(sorted(checks["dropped"].items()))
    checks["external_rows_kept"] = len(keys)
    checks["external_rows_by_arm"] = dict(sorted(Counter(k[1] for k in keys).items()))
    checks["gen_version_by_pool"] = gen_of_pool
    (out_dir / "INTEGRATION_CHECKS.json").write_text(
        json.dumps(checks, indent=1, sort_keys=True) + "\n")

    rc = 0
    for name, shards, expect in (
            ("episodes_v22.jsonl",
             [str(V22 / "floor_shards/inworld"), str(V22 / "glm_agent_shards"), str(ext_path)],
             {"v22": "2.2", "v22_subtle": "2.2", "legacy_v2": "2.0"}),
            ("episodes_frontier.jsonl", [str(V22 / "frontier_shards")], {"v22": "2.2"})):
        files = [Path(rel(q)) for q in M.find_shards(shards)]
        merged, manifest = M.merge(files, "unlabelled", expect)
        if name == "episodes_v22.jsonl":
            keys_ok = {M.cell_key(r, "unlabelled") for r in merged}
            retried = retried_cells([V22 / "glm_agent_shards"], keys_ok)
            for e in retried:
                win = next(r for r in merged if M.cell_key(r, "unlabelled") ==
                           (e["pool"], e["arm"], e["noise"], e["seed"], e["episode"]))
                e["success_ts_utc"] = win.get("ts_utc")
            checks["retried_after_non_provider_error"] = retried
            (out_dir / "INTEGRATION_CHECKS.json").write_text(
                json.dumps(checks, indent=1, sort_keys=True) + "\n")
        text = M.render(merged)
        out = V22 / name
        manifest["out"] = rel(out)
        manifest["out_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        out.write_text(text)
        out.with_name(name + ".manifest.json").write_text(
            json.dumps(manifest, indent=1, sort_keys=True) + "\n")
        bad = (len(manifest["conflicts"]), len(manifest["provenance_problems"]),
               manifest["n_corrupt_lines"])
        print(f"{name}: {manifest['n_merged_rows']} rows, {manifest['n_input_files']} inputs, "
              f"conflicts={bad[0]} provenance_problems={bad[1]} corrupt={bad[2]} "
              f"duplicates={manifest['n_duplicate_success_rows']} "
              f"unresolved_errors={len(manifest['unresolved_errors'])}")
        if any(bad):
            rc = 1
    print("vlm cells:", {k: (v["complete"], v["n_transcripts_ok"], v["n_scans"])
                         for k, v in sorted(checks["vlm_cells"].items())})
    print("retried after a non-provider error:",
          [(e["arm"], e["noise"], e["seed"]) for e in checks["retried_after_non_provider_error"]])
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("merge")
    sub.add_parser("inventory")
    a = ap.parse_args(argv)
    return {"merge": cmd_merge, "inventory": cmd_inventory}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
