"""Ledger, cost/quota estimate and budget-guarded resume for the v2.2 cells that
are still unmeasured (docs/DECISIONS.md D066; cells listed in D057/D058 "still
missing" and results/v22/continuation/STATUS.json `not_in_scope_and_still_unrun`).

  plan   (default) No model call, no world needed. Counts every cell from the
         committed shard files and transcript caches, estimates tokens / list-price
         cost from measured rows of a named reference cell, estimates provider
         usage windows from the committed quota history, and writes
           results/v22/missing_cells/PLAN.json
           docs/V22_MISSING_CELLS.md
         `plan --check` exits 1 when either file is stale.
  prepare  No model call, no credential. Regenerates the pool worlds the chosen
         open cells need in a scratch directory, compares each with the committed
         manifest hash (scripts/verify_pool_repro.py) and links only matching
         pools into results/v22/pool (D081).
  run    Launches the unchanged runners (scripts/run_v2_ablation.py api,
         scripts/run_vlm_ocr_floor.py transcribe) in small batches under an explicit
         budget (--max-usd and/or --max-tokens). It stops, never loops, on a provider
         usage-window 429 (exit 75), on the budget (exit 5), and on a non-provider
         error (that cell is left pending and disclosed, D054). `--max-wall-min` or
         the stop file end it between launches (exit 6, D104). It writes no episode
         row itself: every row comes from the runner; a missing credential or a
         missing pool is exit 2 with nothing written.

  journal  No model call. Summarises results/v22/missing_cells/run_journal.jsonl per
         invocation: caps, launches, spend, overshoot, and whether an `end` row
         exists. `journal --check` exits 1 on an unfinished run or a passed cap.

  window   No model call unless `--probe`. Reads what the provider itself said
         about its usage window in the committed quota error rows and probe rows
         (which window, "resets in ..."), and prints whether that statement has
         expired (exit 75 while it has not). `window --probe` sends one 1-token
         request per model of the chosen cells, journals the status, the kind of
         refusal and the reset statement (never the response body), and exits 75
         when the window is closed. The cloud wrapper runs it before any pool is
         regenerated, so a resume inside a closed window costs one request.

  provenance  No model call, nothing written. What the committed files show
         about the raw material behind each post hoc row: trajectory digests of
         agent rows, committed transcripts of VLM requests, and the class of
         every provider refusal (D128). `--verify-local` compares the
         trajectory files on this machine with the committed digests.

Since D128 `run` asks the provider once after a launch that ended on 429 rows
none of which names a usage window (an overloaded service returns the same
status), and goes on only when that request is answered; at most
`--overload-rechecks` times per invocation. `window --wait-max-min M` sends
nothing while the committed statement says the window stays closed for more
than M minutes, and otherwise waits once until the stated reset.

Since D138 `window_state` keeps one episode per usage window (statements that
agree on one reset instant) and the statement that binds is the live episode
with the latest reset, so a later statement about a shorter window does not
hide a longer one that is still closed. `run` reads that statement before it
sends anything: while it says a window is closed, a real run exits 75 with no
request, no launch and no journal row (`--ignore-window-statement` asks
anyway). The resume manifest, the journal/row reconciliation and the negative
controls are in scripts/v22_missing_cells_controller.py.

Since D147 the verdict on a launch reads every live episode, not only the
binding one: a launch is refused while any live episode states its window
closed, so an episode with a wide interval that has begun to expire does not
let a request through inside a shorter window that is still stated closed.
The comparison that decides whether a success came after a statement stays
strict: timestamps are whole seconds, and inside one second the order is not
known (see `window_episodes`).

This script computes no loss and no contrast. Estimates are estimates: they are
never written into an episode file, a table or the paper.
"""
from __future__ import annotations

import argparse
import calendar
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = Path("results/v22/missing_cells")
PLAN = OUT_DIR / "PLAN.json"
JOURNAL = OUT_DIR / "run_journal.jsonl"
# D081: rows measured after the freeze are written here, never into the lane
# directories that the sealed merged episode files were built from.
MEASURED = OUT_DIR / "measured"
MEASURED_VLM = MEASURED / "vlm_ocr_shards"
DOC = Path("docs/V22_MISSING_CELLS.md")
GLM = Path("results/v22/glm_agent_shards")
FRONTIER = Path("results/v22/frontier_shards")
VLM_ROOT = Path("results/v22/vlm_ocr_shards")
INVENTORY = Path("results/v22/merged/SCAN_INVENTORY.json")
KEY_ENV = "OPENCODE_API_KEY"
PROVIDER_KINDS = ("quota", "transient")
EXIT_OK, EXIT_USAGE, EXIT_LOCKED, EXIT_ERRORS, EXIT_BUDGET, EXIT_QUOTA = 0, 2, 3, 4, 5, 75
EXIT_STOP = 6  # D104: stopped between launches by --max-wall-min or the stop file
STOP_FILE = Path("results/generated/missing_cells.STOP")  # gitignored scratch
GEN22 = ["--expect-gen-version", "2.2", "--expect-ocr-backend", "tesseract"]

POOLS = {
    "v22": {"root": "results/v22/pool/confirmatory", "seeds": "601-660", "expect": GEN22,
            "regenerate": "uv run python scripts/generate_v22_pool.py generate --slice "
                          "confirmatory --noise {noise} --workers 8"},
    "v22_subtle": {"root": "results/v22/pool/subtle", "seeds": "701-730", "expect": GEN22,
                   "regenerate": "uv run python scripts/generate_v22_pool.py generate --slice "
                                 "subtle --noise {noise} --workers 8"},
    "legacy_v2": {"root": "results/v2/pool", "seeds": "501-530", "expect": [],
                  "regenerate": "not regenerable from this tree (gen 2.0 locked pool, "
                                "docs/V22_GENERATOR.md s.7): restore results/v2/pool from the "
                                "release archive"},
}

# Order = recommended run order (cheapest first). It is a recommendation of this
# script, not part of any registration.
CELLS = [
    {"id": "vlm/v22_subtle/noisy_scan", "kind": "vlm", "pool": "v22_subtle", "tag": "subtle",
     "noise": "noisy_scan",
     "role": "transcripts for ocr_rules_vlm / ocr_rules_book4_vlm on the subtle slice under "
             "noisy_scan; the floors are scored only from a complete cache"},
    {"id": "vlm/v22/mild_scan", "kind": "vlm", "pool": "v22", "tag": "confirmatory",
     "noise": "mild_scan",
     "role": "transcripts for ocr_rules_vlm / ocr_rules_book4_vlm on the regenerated pool "
             "under mild_scan; the floors are scored only from a complete cache"},
    *[{"id": f"agent/v22_subtle/noisy_scan/{v}+glm-flash", "kind": "agent", "launcher": "glm",
       "pool": "v22_subtle", "noise": "noisy_scan", "variant": v, "family": "glm-flash",
       "episodes": 1, "shards": [(0, 2), (1, 2)],
       "reference": f"agent/v22/noisy_scan/{v}+glm-flash",
       "reference_caveat": "same arm and noise on the regenerated pool, not the subtle slice",
       "role": "PRE-REGISTRATION-V3 s.3 table: subtle / noisy_scan, secondary (s.8); never "
               "used to declare support"}
      for v in ("agent_v2_fixed", "agent_v2_vlm", "agent_v2_vlm_book4")],
    {"id": "agent/legacy_v2/noisy_scan/agent_v2_vlm_book4+glm-flash", "kind": "agent",
     "launcher": "glm", "pool": "legacy_v2", "noise": "noisy_scan",
     "variant": "agent_v2_vlm_book4", "family": "glm-flash", "episodes": 3,
     "shards": [(0, 3), (1, 3), (2, 3)],
     "reference": "agent/v22/noisy_scan/agent_v2_vlm_book4+glm-flash",
     "reference_caveat": "same arm and noise on the regenerated pool (gen 2.2), k=1 there",
     "role": "hybrid arm on the locked legacy pool, exploratory (glm_agent_shards/resume.sh "
             "phase P2)"},
    {"id": "agent/v22/noisy_scan/agent_v2_ledger+deepseek", "kind": "agent",
     "launcher": "frontier", "pool": "v22", "noise": "noisy_scan", "variant": "agent_v2_ledger",
     "family": "deepseek", "episodes": 1, "shards": [(0, 2)],
     "reference": "agent/v22/noisy_scan/agent_v2_ledger+deepseek",
     "reference_caveat": "the cell's own successful rows (the first worlds in seed order)",
     "role": "non-registered frontier lane (frontier_shards/SPEC.md); incomplete below its "
             "own rule, no reading drawn"},
    {"id": "agent/v22/noisy_scan/agent_v2_sql+deepseek", "kind": "agent",
     "launcher": "frontier", "pool": "v22", "noise": "noisy_scan", "variant": "agent_v2_sql",
     "family": "deepseek", "episodes": 1, "shards": [(0, 2)],
     "reference": "agent/v22/noisy_scan/agent_v2_ledger+deepseek",
     "reference_caveat": "a different variant (ledger) of the same model; weak reference",
     "role": "non-registered frontier lane (frontier_shards/SPEC.md); never started"},
]
# measured cells that only serve as a token/cost reference
REFERENCE_SHARDS = {
    f"agent/v22/noisy_scan/{v}+glm-flash": str(GLM / "v22/noisy_scan" / f"{v}+glm-flash")
    for v in ("agent_v2_fixed", "agent_v2_vlm", "agent_v2_vlm_book4")
}


def _load_script(name: str):
    key = f"_malha_mc_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            key, Path(__file__).resolve().parent / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def parse_seeds(spec: str) -> list[int]:
    lo, hi = spec.split("-")
    return list(range(int(lo), int(hi) + 1))


def shard_seeds(seeds: list[int], i: int, n: int) -> list[int]:
    """Same position-based partition as scripts/run_v2_ablation.py::shard_seeds
    (tests/test_v22_missing_cells.py checks the two agree)."""
    return [s for k, s in enumerate(sorted(seeds)) if k % n == i]


def token_prices() -> dict:
    """List prices are imported from scripts/build_v2_tables.py, never transcribed."""
    return dict(_load_script("build_v2_tables").TOKEN_PRICES)


def read_rows(path: Path) -> list[dict]:
    """A torn line is skipped: its cell is simply not done."""
    rows = []
    if path.exists():
        for ln in path.read_text().splitlines():
            try:
                r = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if isinstance(r, dict):
                rows.append(r)
    return rows


def is_error(r: dict) -> bool:
    return "error" in r or bool(r.get("error_kind"))


# ------------------------------------------------------------------ agent cells
def shard_dir(cell: dict) -> Path:
    arm = f"{cell['variant']}+{cell['family']}"
    base = FRONTIER if cell["launcher"] == "frontier" else GLM
    return base / cell["pool"] / cell["noise"] / arm


def lane_file(cell: dict, i: int, n: int) -> Path:
    """The shard file of the original lane (read only since D081)."""
    return shard_dir(cell) / f"shard-{i:02d}-of-{n:02d}.jsonl"


def shard_file(cell: dict, i: int, n: int) -> Path:
    """Where the resume writes: the lane path mirrored under MEASURED."""
    return MEASURED / lane_file(cell, i, n).relative_to("results/v22")


def seed_from_lane(src: Path, dst: Path) -> bool:
    """Copy committed lane bytes to the post hoc location once, so that the
    unchanged runner sees the units the lane already finished. The lane file
    is never written. Returns True when a copy was made."""
    if dst.exists() or not src.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copyfile(src, dst)
    return True


def traj_dir(cell: dict, i: int, n: int) -> Path:
    arm = f"{cell['variant']}+{cell['family']}"
    base = "results/v22/frontier_traj" if cell["launcher"] == "frontier" else "results/v22/traj"
    return Path(base) / cell["pool"] / cell["noise"] / arm / f"shard-{i:02d}-of-{n:02d}"


def runner_argv(cell: dict, i: int, n: int, workers: int = 2) -> list[str]:
    """The arguments of the committed launchers (glm_agent_shards/run_lane.sh,
    frontier_shards/run_lane.sh), with `--quota-breaker 2` as in resume.sh."""
    pool = POOLS[cell["pool"]]
    return ["scripts/run_v2_ablation.py", "api", "--pool-root", pool["root"],
            "--pool-label", cell["pool"], "--seeds", pool["seeds"], "--shard", f"{i}/{n}",
            "--noises", cell["noise"], "--out", str(shard_file(cell, i, n)),
            "--traj-dir", str(traj_dir(cell, i, n)), "--workers", str(workers),
            *pool["expect"], "--family", cell["family"], "--variants", cell["variant"],
            "--episodes", str(cell["episodes"]), "--all-noises", "--quota-breaker", "2"]


def shard_status(cell: dict, i: int, n: int) -> dict:
    seeds = shard_seeds(parse_seeds(POOLS[cell["pool"]]["seeds"]), i, n)
    want = [(s, e) for s in seeds for e in range(cell["episodes"])]
    hist: dict[tuple, list[dict]] = {}
    measured = read_rows(REPO / shard_file(cell, i, n))
    # a seeded post hoc file starts with the lane rows: count each row once
    lane = read_rows(REPO / lane_file(cell, i, n))
    if measured[:len(lane)] == lane:
        lane = []
    for r in [*lane, *measured]:
        hist.setdefault((r.get("seed"), r.get("episode", 0)), []).append(r)
    ok = {k for k, rows in hist.items() if any(not is_error(r) for r in rows)}
    pending = [k for k in want if k not in ok]
    errs: dict[str, int] = {}
    for rows in hist.values():
        for r in rows:
            if is_error(r):
                kind = r.get("error_kind") or "error"
                errs[kind] = errs.get(kind, 0) + 1
    last_kind = {k: (hist[k][-1].get("error_kind") or "error") for k in pending if k in hist}
    return {
        "shard": f"{i}/{n}", "file": str(shard_file(cell, i, n)),
        "planned": len(want), "ok": len(ok & set(want)), "pending": [list(k) for k in pending],
        "never_started": sum(1 for k in pending if k not in hist),
        "pending_after_provider_error": sorted(
            list(k) for k, v in last_kind.items() if v in PROVIDER_KINDS),
        "pending_after_non_provider_error": sorted(
            list(k) for k, v in last_kind.items() if v not in PROVIDER_KINDS),
        "error_rows_by_kind": dict(sorted(errs.items())),
        "ok_after_error": sorted(list(k) for k in ok if any(is_error(r) for r in hist[k])),
    }


def _stats(vals: list[float]) -> dict | None:
    if not vals:
        return None
    return {"mean": round(sum(vals) / len(vals), 6), "max": round(max(vals), 6)}


def reference_usage(ref_id: str) -> dict:
    """Per-episode measured usage of the successful rows of a reference cell."""
    d = REFERENCE_SHARDS.get(ref_id)
    if d is None:
        cell = next(c for c in CELLS if c["id"] == ref_id)
        d = str(shard_dir(cell))
    rows = [r for f in sorted((REPO / d).glob("shard-*.jsonl"))
            if not f.name.endswith(".runs.jsonl") for r in read_rows(f) if not is_error(r)]
    toks = [(r.get("prompt_tokens") or 0, r.get("completion_tokens") or 0) for r in rows]
    costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    return {
        "reference_cell": ref_id, "source": d, "n_ok_rows": len(rows),
        "prompt_tokens_per_episode": _stats([float(p) for p, _ in toks]),
        "completion_tokens_per_episode": _stats([float(c) for _, c in toks]),
        "tokens_per_episode": _stats([float(p + c) for p, c in toks]),
        "cost_usd_per_episode": _stats(costs) if len(costs) == len(rows) else None,
        "models": sorted({r.get("model") for r in rows if r.get("model")}),
        "api_base_urls": sorted({r.get("api_base_url") for r in rows if r.get("api_base_url")}),
    }


def agent_cell(cell: dict) -> dict:
    shards = [shard_status(cell, i, n) for i, n in cell["shards"]]
    missing = sum(len(s["pending"]) for s in shards)
    ref = reference_usage(cell["reference"])
    est = None
    if ref["n_ok_rows"]:
        tpe, cpe = ref["tokens_per_episode"], ref["cost_usd_per_episode"]
        est = {
            "episodes": missing,
            "tokens_mean": round(missing * tpe["mean"]), "tokens_worst": round(missing * tpe["max"]),
            "list_price_usd_mean": round(missing * cpe["mean"], 4) if cpe else None,
            "list_price_usd_worst": round(missing * cpe["max"], 4) if cpe else None,
            "unpriced_reason": None if cpe else (
                f"family `{cell['family']}` has no entry in "
                "scripts/build_v2_tables.py::TOKEN_PRICES; rows carry cost_usd null"),
        }
    planned = sum(s["planned"] for s in shards)
    return {
        "id": cell["id"], "kind": "agent", "role": cell["role"], "pool": cell["pool"],
        "noise": cell["noise"], "arm": f"{cell['variant']}+{cell['family']}",
        "episodes_per_world": cell["episodes"], "planned": planned, "ok": planned - missing,
        "missing": missing, "complete": missing == 0, "shards": shards,
        "reference": {**ref, "caveat": cell["reference_caveat"]}, "estimate": est,
    }


# -------------------------------------------------------------------- vlm cells
def vlm_cache_dir(cell: dict) -> Path:
    return VLM_ROOT / "cache" / cell["tag"]


def vlm_cell(cell: dict, prices: dict, measured: bool = True) -> dict:
    """Same rule as scripts/integrate_v22.py::vlm_cache_cell (a test checks the
    totals agree): a scan is transcribed when a cache row has status ok and text."""
    inv = json.loads((REPO / INVENTORY).read_text())["cells"]
    by_seed = inv[f"{cell['pool']}|{cell['noise']}"]
    roots = [REPO / vlm_cache_dir(cell)]
    if measured:  # D081: transcripts requested after the freeze live under MEASURED
        roots.append(REPO / MEASURED_VLM / "cache" / cell["tag"])
    vdirs = sorted(d for root in roots for d in root.glob("vlm_*") if d.is_dir())
    n_scans = n_ok = n_bad = 0
    missing: dict[str, int] = {}
    for seed in sorted(by_seed, key=int):
        for doc in by_seed[seed]:
            n_scans += 1
            hit = next((vd / cell["noise"] / f"seed{seed}" / f"{doc}.json" for vd in vdirs
                        if (vd / cell["noise"] / f"seed{seed}" / f"{doc}.json").exists()), None)
            row = json.loads(hit.read_text()) if hit else None
            text = (row.get("full_text") or row.get("text") or "") if row else ""
            if row and row.get("status", "ok") == "ok" and str(text).strip():
                n_ok += 1
                continue
            n_bad += 1 if row else 0
            missing[seed] = missing.get(seed, 0) + 1
    usage = [r for r in read_rows(REPO / VLM_ROOT / f"usage_{cell['tag']}.jsonl")
             if r.get("noise") == cell["noise"]]
    okrows = [r for r in usage if r.get("status") == "ok"]
    n_missing = n_scans - n_ok
    p_in, p_out = prices["glm-flash"]
    per_req = [((r.get("prompt_tokens") or 0), (r.get("completion_tokens") or 0)) for r in okrows]
    est = None
    if per_req:
        cost = [(p * p_in + c * p_out) / 1e6 for p, c in per_req]
        tok = [float(p + c) for p, c in per_req]
        est = {"requests": n_missing,
               "tokens_mean": round(n_missing * sum(tok) / len(tok)),
               "tokens_worst": round(n_missing * max(tok)),
               "list_price_usd_mean": round(n_missing * sum(cost) / len(cost), 4),
               "list_price_usd_worst": round(n_missing * max(cost), 4), "unpriced_reason": None}
    return {
        "id": cell["id"], "kind": "vlm", "role": cell["role"], "pool": cell["pool"],
        "noise": cell["noise"], "planned": n_scans, "ok": n_ok, "missing": n_missing,
        "bad_cache_rows": n_bad, "complete": n_missing == 0,
        "worlds_with_missing_scans": {s: missing[s] for s in sorted(missing, key=int)},
        "usage_rows": {"ok": len(okrows), "error": len(usage) - len(okrows)},
        "reference": {"reference_cell": cell["id"], "n_ok_rows": len(okrows),
                      "source": str(VLM_ROOT / f"usage_{cell['tag']}.jsonl"),
                      "caveat": "the cell's own successful requests; one request per image, "
                                "error rows are transport/quota failures and carry no usage",
                      "max_tokens_per_request": max((p + c for p, c in per_req), default=None),
                      "max_cost_usd_per_request": round(max(
                          ((p * p_in + c * p_out) / 1e6 for p, c in per_req), default=0), 6)},
        "estimate": est,
    }


# ------------------------------------------------------------- provider windows
def quota_history() -> dict:
    """What the committed, timestamped agent rows show about one provider usage
    window. Lower bounds: VLM transcript requests of the same key carry no
    timestamp and are not counted."""
    rows = []
    for base in (GLM, FRONTIER):
        for f in sorted((REPO / base).rglob("shard-*.jsonl")):
            if not f.name.endswith(".runs.jsonl"):
                rows += [r for r in read_rows(f) if r.get("ts_utc")]
    quota = sorted(r["ts_utc"] for r in rows if r.get("error_kind") == "quota")
    ok = [r for r in rows if not is_error(r)]

    def seg(sel) -> dict:
        s = [r for r in ok if sel(r["ts_utc"])]
        return {"ok_episodes": len(s),
                "tokens": sum((r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0)
                              for r in s),
                "first_ts_utc": min((r["ts_utc"] for r in s), default=None),
                "last_ts_utc": max((r["ts_utc"] for r in s), default=None)}
    if not quota:
        return {"quota_error_rows": 0, "segments": {}, "tokens_per_window_lower_bound": None}
    segs = {"before_first_quota_error": seg(lambda t: t < quota[0]),
            "after_last_quota_error": seg(lambda t: t > quota[-1])}
    return {
        "quota_error_rows": len(quota), "first_quota_error_ts_utc": quota[0],
        "last_quota_error_ts_utc": quota[-1], "segments": segs,
        "tokens_per_window_lower_bound": max(s["tokens"] for s in segs.values()),
        "caveats": [
            ("timestamped agent rows only (glm_agent_shards, frontier_shards); VLM transcript "
            "requests on the same key are untimed and excluded, so each segment undercounts"),
            ("the segment after the last quota error ended because the work ended, not on a "
            "429: it is a lower bound of one window, not its size"),
            ("the provider's accounting unit is not observable; a token count across models "
            "(glm-5.3-flash, deepseek-v4-pro) is a proxy, and the allowance can change"),
            "the window is shared by every lane on the key",
        ],
    }


# ----------------------------------------------------------------------- window
# What the provider says when it closes a usage window, as it appears in the
# committed error rows: "... usage limit reached (5-hour, resets in 2h 41m)",
# "... usage limit reached (weekly, resets in 5d 17h)". Only the window name and
# the duration are kept; the rest of the message embeds an account identifier.
RESET_RE = re.compile(r"usage limit reached \(\s*([\w-]+)\s*,\s*resets in\s+([^)]{1,40})\)",
                      re.IGNORECASE)
_UNIT_S = {"d": 86400, "h": 3600, "m": 60, "s": 1}
TS_FMT = "%Y-%m-%dT%H:%M:%SZ"


def parse_reset_hint(text) -> dict | None:
    """Window name and stated time to reset from a provider message, or None.
    `resolution_s` is the smallest unit the message shows: whether the provider
    rounds or truncates is not observable, so the reset is the stated duration
    give or take one such unit."""
    m = RESET_RE.search(str(text or ""))
    if not m:
        return None
    parts = re.findall(r"(\d+)\s*([dhms])", m.group(2).lower())
    if not parts:
        return None
    return {"window": m.group(1).lower(),
            "resets_in": " ".join(f"{n}{u}" for n, u in parts),
            "resets_in_s": sum(int(n) * _UNIT_S[u] for n, u in parts),
            "resolution_s": min(_UNIT_S[u] for _, u in parts)}


RETRY_AFTER_SLACK_S = 60  # a convention, not a measurement: see refine_with_retry_after


def refine_with_retry_after(hint: dict, headers) -> tuple[dict, str]:
    """A probe's reset statement, sharpened by the `retry-after` header when the
    provider sent one (D128). The message gives the time to reset in its
    largest units ("4d 19h"); the header gives it in seconds. The header is
    used only when it is a whole number of seconds that lies inside the
    interval the message states; then the reset is the header value give or
    take RETRY_AFTER_SLACK_S, an allowance for the unmeasured delay between
    the response and the journal timestamp. A header that disagrees with the
    message is not used and is counted. Returns (hint, absent | agrees |
    disagrees | not_seconds)."""
    ra = str((headers or {}).get("retry-after", "")).strip()
    if not ra:
        return hint, "absent"
    if not ra.isdigit():
        return hint, "not_seconds"
    if abs(int(ra) - hint["resets_in_s"]) > hint["resolution_s"]:
        return hint, "disagrees"
    return {**hint, "resets_in_s": int(ra), "resolution_s": RETRY_AFTER_SLACK_S,
            "resets_in_from": "retry_after_header"}, "agrees"


def _epoch(ts: str) -> int:
    return calendar.timegm(time.strptime(ts, TS_FMT))


def _iso(epoch: float) -> str:
    return time.strftime(TS_FMT, time.gmtime(epoch))


def _agent_shard_rows() -> list[tuple[str, dict]]:
    """Timestamped agent rows of the lanes and of the post hoc resume, each
    once: a post hoc shard file starts as a copy of its lane file."""
    seen, out = set(), []
    for base in (GLM, FRONTIER, MEASURED / GLM.name, MEASURED / FRONTIER.name):
        for f in sorted((REPO / base).rglob("shard-*.jsonl")):
            if f.name.endswith(".runs.jsonl"):
                continue
            rel = str(f.relative_to(REPO / base))
            for r in read_rows(f):
                if not r.get("ts_utc"):
                    continue
                k = (rel, r.get("seed"), r.get("episode"), r["ts_utc"], bool(is_error(r)))
                if k not in seen:
                    seen.add(k)
                    out.append((str(base / rel), r))
    return out


def _statement_order(st: dict) -> tuple:
    """A total order of statements (D147). Time and stated duration came first
    before; two statements of one second with one duration and different
    resolutions (a row and a probe read with its header) were then taken in
    the order of the files, and the interval of a conflicting episode could
    depend on it. The order says nothing about which of them is right."""
    return (st["ts_utc"], st["resets_in_s"], st["resolution_s"], str(st.get("source", "")),
            st["window"])


def window_episodes(stmts: list[dict], last_ok: str | None) -> list[dict]:
    """Statements grouped per usage window into episodes (D138). Each statement
    gives an interval for the reset: its time plus the stated duration, give or
    take its resolution. Statements of one window whose intervals overlap are
    one episode and its interval is their intersection. A statement made after
    the episode's interval has passed starts a new episode. A statement made
    before that whose interval does not overlap is counted as conflicting and
    the episode then spans both intervals: the provider is not assumed to be
    right twice. An episode is `live` unless a request succeeded after its
    last statement. Nothing here is a measurement of the window: it is what
    the committed statements say and whether they agree with each other.

    The one-second tie (D142, D147). `ts_utc` is a time cut to the whole
    second, so two events t1 < t2 never get stamps in the other order, and
    stamps that differ prove the order of the events. Equal stamps prove
    nothing: the success may have come before the refusal. `live` therefore
    ends only on a strictly later stamp, and a success in the second of the
    last statement leaves the episode live. The cost of that reading is one
    probe in a later second; the cost of the other reading would be a launch
    inside a window the provider had just called closed. The order of rows in
    a file is not used as a tie-break: the stamp is taken before the write,
    and invocations on other cells append to the same journal. Statements are
    taken in `_statement_order`, so the result is a function of the set of
    statements and not of the order they were read in."""
    eps: dict[str, list[dict]] = {}
    for st in sorted(stmts, key=_statement_order):
        t = _epoch(st["ts_utc"])
        lo, hi = (t + st["resets_in_s"] - st["resolution_s"],
                  t + st["resets_in_s"] + st["resolution_s"])
        cur = eps.setdefault(st["window"], [])
        e = cur[-1] if cur else None
        if e is not None and t <= e["_hi"]:
            if lo <= e["_hi"] and hi >= e["_lo"]:
                e["_lo"], e["_hi"] = max(e["_lo"], lo), min(e["_hi"], hi)
            else:
                e["conflicting_statements"] += 1
                e["_lo"], e["_hi"] = min(e["_lo"], lo), max(e["_hi"], hi)
            e["statements"] += 1
            e["last_ts_utc"], e["source"] = st["ts_utc"], st["source"]
        else:
            cur.append({"window": st["window"], "statements": 1, "conflicting_statements": 0,
                        "first_ts_utc": st["ts_utc"], "last_ts_utc": st["ts_utc"],
                        "source": st["source"], "_lo": lo, "_hi": hi})
    out = []
    for w in sorted(eps):
        for e in eps[w]:
            lo, hi = e.pop("_lo"), e.pop("_hi")
            out.append({**e, "reset_earliest_utc": _iso(lo), "reset_latest_utc": _iso(hi),
                        "live": not (last_ok and last_ok > e["last_ts_utc"])})
    return sorted(out, key=lambda e: (e["first_ts_utc"], e["window"]))


def binding_statement(state: dict) -> dict | None:
    """The statement a launch has to respect: the live episode with the latest
    reset (D138), in the shape of `last_statement`. A state written before
    D138 has no episodes; then it is the last statement when the state is
    closed."""
    b = state.get("binding")
    if b:
        return {**b, "ts_utc": b["last_ts_utc"]}
    if "episodes" not in state and state.get("state") == "closed_as_of_last_statement":
        return state.get("last_statement")
    return None


def window_state() -> dict:
    """What the provider last said about its usage window, from committed files
    only: quota error rows of the agent shards and the probe rows of the
    journal. It is the provider's statement at a past moment, not a measurement
    of the window now: the allowance can be changed on the account, and the
    statement is silent about any other window. No clock is read here, so the
    result is a function of the tree."""
    stmts, ok_ts = [], []
    untimed = 0
    retry_after: dict[str, int] = {}
    for src, r in _agent_shard_rows():
        if not is_error(r):
            ok_ts.append(r["ts_utc"])
        elif r.get("error_kind") == "quota":
            h = parse_reset_hint(r.get("error"))
            if h:
                stmts.append({"ts_utc": r["ts_utc"], "source": src, **h})
            else:
                untimed += 1
    for r in read_rows(REPO / JOURNAL):
        if "probe_http" not in r or not r.get("ts_utc"):
            continue
        if r["probe_http"] == 200:
            ok_ts.append(r["ts_utc"])
        elif r.get("probe_reset_hint"):
            hint, ra = refine_with_retry_after(r["probe_reset_hint"],
                                               r.get("probe_rate_headers"))
            retry_after[ra] = retry_after.get(ra, 0) + 1
            stmts.append({"ts_utc": r["ts_utc"], "source": str(JOURNAL), **hint})
    by: dict[str, dict] = {}
    for st in sorted(stmts, key=lambda x: x["ts_utc"]):
        e = by.setdefault(st["window"], {"statements": 0, "first_ts_utc": st["ts_utc"]})
        e["statements"] += 1
        e["last_ts_utc"] = st["ts_utc"]
    last_ok = max(ok_ts, default=None)
    last = max(stmts, key=_statement_order, default=None)
    out = {"statements": len(stmts), "quota_rows_without_a_reset_statement": untimed,
           "by_window": dict(sorted(by.items())), "last_success_ts_utc": last_ok,
           "probe_statements_by_retry_after": dict(sorted(retry_after.items())),
           "last_statement": None, "state": "no_statement"}
    out["episodes"] = window_episodes(stmts, last_ok)
    live = [e for e in out["episodes"] if e["live"]]
    out["binding"] = max(live, key=lambda e: (e["reset_latest_utc"], e["last_ts_utc"]),
                         default=None)
    if last:
        t = _epoch(last["ts_utc"]) + last["resets_in_s"]
        out["last_statement"] = {
            **last, "reset_earliest_utc": _iso(t - last["resolution_s"]),
            "reset_latest_utc": _iso(t + last["resolution_s"])}
        out["state"] = ("succeeded_after_last_statement" if last_ok and last_ok > last["ts_utc"]
                        else "closed_as_of_last_statement")
    return out


def live_episodes(state: dict) -> list[dict] | None:
    """The live episodes of a state, or None for a state written before D138,
    which has no episodes and is read through its last statement."""
    if "episodes" not in state:
        return None
    return [e for e in state["episodes"] or [] if e.get("live")]


def closed_statement(state: dict, now_epoch: float) -> dict | None:
    """The live episode that states its window closed at `now_epoch` and reopens
    last (D147): the latest `reset_earliest_utc`, then the latest
    `reset_latest_utc`, then the window name, so equal instants do not leave
    the choice to the order of the rows. None when no live episode says closed.
    It can differ from `binding_statement`, which is the episode with the
    latest end of interval whether or not that interval has begun."""
    eps = live_episodes(state)
    if eps is None:
        b = binding_statement(state)
        eps = [b] if b else []
    closed = [e for e in eps if now_epoch < _epoch(e["reset_earliest_utc"])]
    return max(closed, key=lambda e: (e["reset_earliest_utc"], e["reset_latest_utc"],
                                      e.get("window", "")), default=None)


def window_verdict(state: dict, now_epoch: float) -> str:
    """open_unknown | closed_per_statement | statement_expiring | statement_expired.
    Only `closed_per_statement` advises against a launch; none of them is a
    measurement (use `window --probe`).

    Since D147 the verdict is taken over every live episode: closed while any
    of them states its window closed, expiring while none does and some
    interval has not ended, expired when all have ended. Adding a live episode
    can therefore only move the verdict towards closed. The instants compared
    are the stated ones: a statement stamped to the whole second was made up
    to one second later than its stamp, so a boundary can be read up to one
    second early; nothing here adds that second."""
    eps = live_episodes(state)
    if eps is None:
        b = binding_statement(state)
        eps = [b] if b else []
    if not eps:
        return "open_unknown"
    if any(now_epoch < _epoch(e["reset_earliest_utc"]) for e in eps):
        return "closed_per_statement"
    if any(now_epoch < _epoch(e["reset_latest_utc"]) for e in eps):
        return "statement_expiring"
    return "statement_expired"


# ----------------------------------------------------------------------- resume
WRAPPER = "scripts/v22_missing_cells_cloud.sh"


def resume_schedule(cells: list[dict], state: dict) -> dict:
    """When and in which order the open cells can be resumed, from committed
    files only (D128): the reset interval of the provider's last statement,
    how each open cell last stopped according to the journal, and the cells
    whose pool cannot be rebuilt by `prepare`. It schedules nothing by itself
    and reads no clock; `window --wait-max-min` is the command that waits."""
    rows = read_rows(REPO / JOURNAL)
    runs = [e for e in journal_summary(rows) if e["run_id"] is not None]
    last: dict[str, dict] = {}
    for e in runs:
        for cid, outcome in (e["outcomes"] or {}).items():
            last[cid] = {"run_id": e["run_id"], "outcome": outcome, "exit": e["exit"],
                         "ended_utc": e["ended_utc"]}
    ls = binding_statement(state)
    closed = ls is not None
    queue = []
    for c in cells:
        if c["complete"]:
            continue
        blocked = c["pool"] == "legacy_v2"
        queue.append({"cell": c["id"], "kind": c["kind"], "missing": c["missing"],
                      "status": "blocked_pool_not_reproducible_by_prepare" if blocked else "ready",
                      "last_stop": last.get(c["id"])})
    ready = [q["cell"] for q in queue if q["status"] == "ready"]
    return {
        "not_before": ({"earliest_utc": ls["reset_earliest_utc"],
                        "latest_utc": ls["reset_latest_utc"], "window": ls["window"],
                        "stated_at_utc": ls["ts_utc"], "source": ls["source"]}
                       if ls and closed else None),
        "advice": ("wait_then_probe" if ls and closed else "probe"),
        "queue": queue,
        "unfinished_runs": [e["run_id"] for e in runs if not e["finished"]],
        "command": (f"WINDOW_WAIT_MAX_MIN=<minutes> bash {WRAPPER} --cells {','.join(ready)} "
                    "--max-tokens <TOKENS> --canary" if ready else None),
        "limits": [
            ("the interval is the provider's statement at a past moment; the allowance can be "
             "changed on the account, and a probe is the only measurement"),
            "the order is the order of the ledger; nothing here ranks cells by value",
        ],
    }


# ------------------------------------------------------------------- provenance
def _post_hoc_rows(cell: dict, i: int, n: int) -> list[dict]:
    """Rows of the post hoc shard file that are not the seeded lane prefix."""
    measured = read_rows(REPO / shard_file(cell, i, n))
    lane = read_rows(REPO / lane_file(cell, i, n))
    return measured[len(lane):] if lane and measured[:len(lane)] == lane else measured


def transcript_provenance() -> dict:
    """What the committed files can show about the raw material behind each
    post hoc row (D128). Agent rows: a trajectory is not committed (D054), so a
    row is `digest` when the sidecar holds the SHA-256 of its trajectory file,
    `recorded_absent` when the sidecar says the file was not there, and
    `no_record` when no sidecar row exists (every row drawn before D118). VLM
    requests: the transcript itself is committed, so a successful usage row is
    `transcript_matches` when the committed transcript of that document carries
    the same image hash. No trajectory file is read here; `provenance
    --verify-local` compares the ones present on this machine."""
    agents, vlm = [], []
    for cell in CELLS:
        if cell["kind"] == "agent":
            tot = {"ok_rows": 0, "digest": 0, "recorded_absent": 0, "no_record": 0,
                   "provider_error_rows": 0, "refusals_by_class": {}}
            seen = False
            for i, n in cell["shards"]:
                if not (REPO / shard_file(cell, i, n)).exists():
                    continue
                seen = True
                dig = {(d.get("seed"), d.get("episode"), d.get("row_ts_utc")): d
                       for d in read_rows(REPO / traj_digest_file(cell, i, n))}
                for r in _post_hoc_rows(cell, i, n):
                    if is_error(r):
                        for x in new_refusals([r]):
                            tot["provider_error_rows"] += 1
                            k = x["class"]
                            tot["refusals_by_class"][k] = tot["refusals_by_class"].get(k, 0) + 1
                        continue
                    tot["ok_rows"] += 1
                    d = dig.get((r.get("seed"), r.get("episode"), r.get("ts_utc")))
                    tot["digest" if d and d.get("sha256") else
                        "recorded_absent" if d else "no_record"] += 1
            if seen:
                tot["refusals_by_class"] = dict(sorted(tot["refusals_by_class"].items()))
                agents.append({"cell": cell["id"], **tot})
        else:
            usage = read_rows(REPO / MEASURED_VLM / f"usage_{cell['tag']}.jsonl")
            rows = [r for r in usage if r.get("noise") == cell["noise"]]
            if not rows:
                continue
            tot = {"ok_usage_rows": 0, "transcript_matches": 0, "transcript_differs": 0,
                   "transcript_absent": 0, "error_usage_rows": 0, "refusals_by_class": {}}
            for r in rows:
                if r.get("status") != "ok":
                    tot["error_usage_rows"] += 1
                    k = refusal_fields(r.get("error"))["class"]
                    tot["refusals_by_class"][k] = tot["refusals_by_class"].get(k, 0) + 1
                    continue
                tot["ok_usage_rows"] += 1
                hits = sorted((REPO / MEASURED_VLM / "cache" / cell["tag"]).glob(
                    f"vlm_*/{cell['noise']}/seed{r.get('seed')}/{r.get('doc_id')}.json"))
                if not hits:
                    tot["transcript_absent"] += 1
                    continue
                try:
                    same = any(json.loads(h.read_text()).get("image_sha256")
                               == r.get("image_sha256") for h in hits)
                except (OSError, json.JSONDecodeError):
                    same = False
                tot["transcript_matches" if same else "transcript_differs"] += 1
            tot["refusals_by_class"] = dict(sorted(tot["refusals_by_class"].items()))
            vlm.append({"cell": cell["id"], **tot})
    return {"agent_cells": agents, "vlm_cells": vlm,
            "totals": {
                "agent_ok_rows": sum(a["ok_rows"] for a in agents),
                "agent_rows_with_trajectory_digest": sum(a["digest"] for a in agents),
                "agent_rows_recorded_absent": sum(a["recorded_absent"] for a in agents),
                "agent_rows_without_record": sum(a["no_record"] for a in agents),
                "vlm_ok_usage_rows": sum(v["ok_usage_rows"] for v in vlm),
                "vlm_rows_with_matching_committed_transcript":
                    sum(v["transcript_matches"] for v in vlm)}}


def verify_local_trajectories() -> dict:
    """Compare every trajectory file present on this machine with the digest
    committed for it. Depends on the machine, so it is printed, never written."""
    out = {"digest_rows": 0, "present_and_equal": 0, "present_and_different": [],
           "not_on_this_machine": 0}
    for cell in CELLS:
        if cell["kind"] != "agent":
            continue
        for i, n in cell["shards"]:
            for d in read_rows(REPO / traj_digest_file(cell, i, n)):
                if not d.get("sha256"):
                    continue
                out["digest_rows"] += 1
                f = REPO / d["traj_file"]
                if not f.is_file():
                    out["not_on_this_machine"] += 1
                elif hashlib.sha256(f.read_bytes()).hexdigest() == d["sha256"]:
                    out["present_and_equal"] += 1
                else:
                    out["present_and_different"].append(d["traj_file"])
    return out


def cmd_provenance(a) -> int:
    """No model call, no credential, nothing written. Prints the committed
    provenance summary; with `--verify-local` also the comparison of local
    trajectory files with their committed digests, exit 1 when one differs."""
    out = {"committed": transcript_provenance()}
    code = EXIT_OK
    if a.verify_local:
        out["local"] = verify_local_trajectories()
        code = 1 if out["local"]["present_and_different"] else EXIT_OK
    print(json.dumps(out, indent=1, sort_keys=True))
    return code


# ------------------------------------------------------------------------- plan
def unit_commands(c: dict, cell: dict) -> list[str]:
    cmds = []
    if cell["kind"] == "agent":
        for (i, n), st in zip(cell["shards"], c["shards"], strict=True):
            if st["pending"]:
                cmds.append("uv run python " + " ".join(runner_argv(cell, i, n)))
    else:
        pool = POOLS[cell["pool"]]
        cmds.append("uv run python -u scripts/run_vlm_ocr_floor.py transcribe --noise "
                    f"{cell['noise']} --pool-root {pool['root']} --pool-tag {cell['tag']} "
                    f"--out-root {MEASURED_VLM} --seeds {pool['seeds']} --workers 3"
                    f"   # after: cp -r {vlm_cache_dir(cell)} {MEASURED_VLM}/cache/ "
                    "(the guarded command does this copy itself)")
    return cmds


def plan_cells(only: set[str] | None = None) -> list[dict]:
    prices = token_prices()
    cells = []
    for cell in CELLS:
        if only is not None and cell["id"] not in only:
            continue
        c = agent_cell(cell) if cell["kind"] == "agent" else vlm_cell(cell, prices)
        pool = POOLS[cell["pool"]]
        c["prerequisites"] = {
            "credential_env": KEY_ENV,
            "pool_dir": f"{pool['root']}/{cell['noise']}",
            "pool_command": pool["regenerate"].format(noise=cell["noise"]),
        }
        c["guarded_command"] = (
            f"uv run python scripts/v22_missing_cells.py run --cells {cell['id']} "
            + ("--max-usd <USD>" if (c["estimate"] or {}).get("list_price_usd_worst") is not None
               else "--max-tokens <TOKENS>"))
        c["direct_commands"] = [] if c["complete"] else unit_commands(c, cell)
        cells.append(c)
    return cells


def build_plan() -> dict:
    prices = token_prices()
    cells = plan_cells()
    hist = quota_history()
    lb = hist.get("tokens_per_window_lower_bound")
    for c in cells:
        est = c["estimate"]
        if est and lb:
            est["provider_windows_upper_estimate"] = math.ceil(est["tokens_mean"] / lb) \
                if est["tokens_mean"] else 0
    open_cells = [c for c in cells if not c["complete"]]
    tok = sum((c["estimate"] or {}).get("tokens_mean") or 0 for c in open_cells)
    priced = [c["estimate"] for c in open_cells
              if c["estimate"] and c["estimate"]["list_price_usd_mean"] is not None]
    return {
        "schema": "malha-v22-missing-cells-1",
        "generated_by": "scripts/v22_missing_cells.py plan",
        "what": "cells of the v2.2 measurement that are not complete: counts from committed "
                "shards and transcript caches; cost and provider-window figures are estimates "
                "from named reference cells, not measurements of the missing cells",
        "prices_usd_per_1m_in_out": {k: list(v) for k, v in sorted(prices.items())},
        "cells": cells,
        "provider_window_history": hist,
        "provider_window_state": (state := window_state()),
        "resume_schedule": resume_schedule(cells, state),
        "transcript_provenance": transcript_provenance(),
        "totals": {
            "open_cells": len(open_cells),
            "missing_agent_episodes": sum(c["missing"] for c in open_cells if c["kind"] == "agent"),
            "missing_vlm_requests": sum(c["missing"] for c in open_cells if c["kind"] == "vlm"),
            "tokens_mean_estimate": tok,
            "list_price_usd_mean_priced_cells": round(sum(e["list_price_usd_mean"]
                                                          for e in priced), 4),
            "list_price_usd_worst_priced_cells": round(sum(e["list_price_usd_worst"]
                                                           for e in priced), 4),
            "cells_without_list_price": [c["id"] for c in open_cells if c["estimate"]
                                         and c["estimate"]["list_price_usd_mean"] is None],
            "provider_windows_upper_estimate": math.ceil(tok / lb) if lb and tok else None,
        },
    }


def _n(x) -> str:
    return "-" if x is None else f"{x:,}"


def _usd(x) -> str:
    return "no list price" if x is None else f"${x:,.2f}"


def render_doc(plan: dict) -> str:
    t, h = plan["totals"], plan["provider_window_history"]
    out = [
        "# v2.2 cells still unmeasured: resume plan (generated)",
        "",
        ("Generated by `scripts/v22_missing_cells.py plan` from the committed shard files, "
        "transcript caches and `results/v22/merged/SCAN_INVENTORY.json`; the machine-readable "
        "form is `results/v22/missing_cells/PLAN.json`. Do not hand-edit; rerun the command. "
        "Decision records: `docs/DECISIONS.md` D066, D070, D081, D091, D104, D118."),
        "",
        ("Every registered cell (H1 to H5) is complete; nothing on this page changes a "
        "registered reading. The cells below are secondary, exploratory or non-registered. "
        "**Counts are measured. Token, cost and window figures are estimates** taken from the "
        "reference cell named in each row; they are not results and enter no table."),
        "",
        "## Ledger",
        "",
        ("| cell | done / planned | missing | error rows so far | est. tokens (mean) | "
        "est. list price, mean / worst | est. windows | reference |"),
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in plan["cells"]:
        e = c["estimate"] or {}
        if c["kind"] == "agent":
            errs: dict[str, int] = {}
            for s in c["shards"]:
                for k, v in s["error_rows_by_kind"].items():
                    errs[k] = errs.get(k, 0) + v
            unit = "episodes"
        else:
            errs = {"transport/quota": c["usage_rows"]["error"]} if c["usage_rows"]["error"] else {}
            unit = "images"
        err = ", ".join(f"{v} {k}" for k, v in sorted(errs.items())) or "none"
        ref = c["reference"]
        out.append(
            f"| `{c['id']}` | {c['ok']:,} / {c['planned']:,} {unit} | {c['missing']:,} | {err} | "
            f"{_n(e.get('tokens_mean'))} | {_usd(e.get('list_price_usd_mean'))} / "
            f"{_usd(e.get('list_price_usd_worst'))} | "
            f"{_n(e.get('provider_windows_upper_estimate'))} | "
            f"`{ref['reference_cell']}` (n={ref['n_ok_rows']}; {ref['caveat']}) |")
    out += [
        "",
        f"Open cells: {t['open_cells']}. Missing: {t['missing_agent_episodes']:,} agent episodes "
        f"and {t['missing_vlm_requests']:,} transcript requests. Estimated list price of the "
        f"priced cells: {_usd(t['list_price_usd_mean_priced_cells'])} at the reference mean, "
        f"{_usd(t['list_price_usd_worst_priced_cells'])} if every unit cost the reference "
        "maximum. Cells without a list price: "
        + (", ".join(f"`{x}`" for x in t["cells_without_list_price"]) or "none")
        + " (token estimate only). Prices are `TOKEN_PRICES` in `scripts/build_v2_tables.py`; "
        "the key used so far is a subscription allowance, so list price is a comparison "
        "figure, not an invoice.",
        "",
        "## Provider usage window",
        "",
    ]
    if h.get("quota_error_rows"):
        b, a = h["segments"]["before_first_quota_error"], h["segments"]["after_last_quota_error"]
        out += [
            (f"The committed agent rows hold {h['quota_error_rows']} quota error rows between "
            f"{h['first_quota_error_ts_utc']} and {h['last_quota_error_ts_utc']}. Before the "
            f"first one, {b['ok_episodes']} episodes ({b['tokens']:,} tokens) succeeded; after "
            f"the last one, {a['ok_episodes']} episodes ({a['tokens']:,} tokens) succeeded "
            "without another 429. The larger figure is used as a lower bound of one window, so "
            f"\"est. windows\" is an upper estimate ({_n(t['provider_windows_upper_estimate'])} "
            "for everything open). Limits of that estimate:"),
            "",
            *[f"- {x}" for x in h["caveats"]],
        ]
    else:
        out.append("No quota error row is committed; no window estimate is made.")
    w = plan["provider_window_state"]
    ls = w["last_statement"]
    if ls:
        kinds = "; ".join(f"`{k}`: {v['statements']} between {v['first_ts_utc']} and "
                          f"{v['last_ts_utc']}" for k, v in w["by_window"].items())
        tail = {
            "closed_as_of_last_statement":
                "No successful row or probe is committed after it, so the window is closed as "
                "far as the tree knows.",
            "succeeded_after_last_statement":
                f"A request succeeded after it ({w['last_success_ts_utc']}), so that statement "
                "is superseded and the tree does not say the window is closed.",
        }[w["state"]]
        out += [
            "",
            "### What the provider last said",
            "",
            (f"The provider names the window it closes. Committed quota rows and probe rows "
             f"carry {w['statements']} such statements ({kinds}). The last one, at "
             f"{ls['ts_utc']} in `{ls['source']}`, named the `{ls['window']}` window and said "
             f"it resets in {ls['resets_in']}: between {ls['reset_earliest_utc']} and "
             f"{ls['reset_latest_utc']}, "
             + ("the `retry-after` header of the same response in seconds, which lies inside "
                "the interval the message states, give or take "
                f"{ls['resolution_s']} s for the unmeasured delay before the journal timestamp"
                if ls.get("resets_in_from") == "retry_after_header" else
                "the stated duration give or take its smallest unit, "
                "because whether the message rounds is not observable")
             + f". {tail} This is the "
             "provider's statement at that moment, not a measurement of the window now: the "
             "allowance can be changed on the account. `scripts/v22_missing_cells.py window` "
             "compares the statement with the clock (exit 75 before the earliest reset) and "
             "`window --probe` asks the provider with one 1-token request per model."),
        ]
    eps = w.get("episodes") or []
    if eps:
        bind = w.get("binding")
        out += [
            "",
            "### Do the statements agree with each other",
            "",
            ("Each statement puts the reset in an interval: its time plus the stated duration, "
             "give or take its resolution. Statements about one window whose intervals overlap "
             "are one episode, and the episode's interval is their intersection (D138). A "
             "statement whose interval does not overlap the others of a window that had not yet "
             "reset is counted as conflicting. An episode is live when no request succeeded "
             "after its last statement."),
            "",
            "| window | statements | conflicting | first | last | reset between | live |",
            "|---|---|---|---|---|---|---|",
            *[f"| `{e['window']}` | {e['statements']} | {e['conflicting_statements']} | "
              f"{e['first_ts_utc']} | {e['last_ts_utc']} | {e['reset_earliest_utc']} and "
              f"{e['reset_latest_utc']} | {'yes' if e['live'] else 'no'} |" for e in eps],
            "",
            ((f"The statement that binds a launch is the live episode with the latest reset: "
              f"the `{bind['window']}` window, {bind['reset_earliest_utc']} to "
              f"{bind['reset_latest_utc']}. ") if bind else
             "No episode is live, so no statement binds a launch. ")
            + ("A later statement about a shorter window does not replace it. While it says the "
               "window is closed, `scripts/v22_missing_cells.py run` sends nothing and writes "
               "nothing (exit 75); `--ignore-window-statement` asks anyway, and an answered "
               "`window --probe` supersedes the statement. Agreement between statements shows "
               "that the provider counted down to one instant while it was asked. It does not "
               "show that the instant will hold: the allowance can be changed on the account."),
        ]
    rs = plan["resume_schedule"]
    out += ["", "### When and how to resume", ""]
    nb = rs["not_before"]
    if nb:
        out.append(
            f"The last statement puts the reset of the `{nb['window']}` window between "
            f"{nb['earliest_utc']} and {nb['latest_utc']}. With `WINDOW_WAIT_MAX_MIN=<minutes>` "
            "the wrapper sends no request while that statement says the window is closed for "
            "longer than the given minutes (exit 75), and otherwise waits until the later bound "
            "and then asks once. Without it the wrapper asks at once, as before.")
    else:
        out.append("No committed statement says a window is closed now; the wrapper asks the "
                   "provider once before any pool is built.")
    out += ["", "| open cell | missing | status | last stop in the journal |", "|---|---|---|---|"]
    for q in rs["queue"]:
        lstop = q["last_stop"]
        out.append(f"| `{q['cell']}` | {q['missing']} | {q['status'].replace('_', ' ')} | "
                   + (f"`{lstop['outcome']}` (exit {lstop['exit']}, {lstop['ended_utc']})"
                      if lstop else "never launched by the guard") + " |")
    if rs["unfinished_runs"]:
        ids = ", ".join(f"`{x}`" for x in rs["unfinished_runs"])
        out += ["", f"Runs with no `end` row: {ids}."]
    if rs["command"]:
        out += ["", "```bash", rs["command"], "```"]
    out += ["", *[f"- {x[0].upper() + x[1:]}." for x in rs["limits"]]]
    tp = plan["transcript_provenance"]
    tt = tp["totals"]
    out += [
        "",
        "## Raw material behind the post hoc rows",
        "",
        ("Trajectories of agent episodes are not committed (D054). Since D118 the guard writes "
         "the SHA-256 of each trajectory next to the shard. Of the "
         f"{tt['agent_ok_rows']} successful agent rows drawn post hoc, "
         f"{tt['agent_rows_with_trajectory_digest']} have such a digest, "
         f"{tt['agent_rows_recorded_absent']} are recorded as having had no trajectory file, and "
         f"{tt['agent_rows_without_record']} have no record at all, because they were drawn "
         "before the digest existed and their trajectories are not on the shared machine "
         "(D118). VLM transcripts are committed: of the "
         f"{tt['vlm_ok_usage_rows']} successful post hoc requests, "
         f"{tt['vlm_rows_with_matching_committed_transcript']} have a committed transcript "
         "with the same image hash. `scripts/v22_missing_cells.py provenance --verify-local` "
         "compares the trajectory files on a machine with the committed digests."),
        "",
        "| cell | ok rows | digest | recorded absent | no record | provider error rows by class |",
        "|---|---|---|---|---|---|",
    ]
    for x in tp["agent_cells"]:
        cls = ", ".join(f"{k}: {v}" for k, v in x["refusals_by_class"].items()) or "-"
        out.append(f"| `{x['cell']}` | {x['ok_rows']} | {x['digest']} | {x['recorded_absent']} | "
                   f"{x['no_record']} | {cls} |")
    out += ["", ("| transcript cell | ok requests | transcript matches | differs | absent | "
                 "error rows by class |"), "|---|---|---|---|---|---|"]
    for x in tp["vlm_cells"]:
        cls = ", ".join(f"{k}: {v}" for k, v in x["refusals_by_class"].items()) or "-"
        out.append(f"| `{x['cell']}` | {x['ok_usage_rows']} | {x['transcript_matches']} | "
                   f"{x['transcript_differs']} | {x['transcript_absent']} | {cls} |")
    out += [
        "",
        "## Rules the resume follows",
        "",
        ("- A unit is done only when a successful row exists. Error rows and torn lines are "
        "never counted as done (`run_v2_ablation.py::_done_keys`; the same rule is recounted "
        "here). Finished units are skipped on every rerun; one writer per shard file (lane "
        "lock, exit 3)."),
        ("- A provider usage-window 429 stops the whole run with exit 75 (`--quota-breaker 2`). "
        "Nothing sleeps and retries inside a closed window. Rerun the same command after the "
        "reset."),
        ("- Work is launched in batches (`--batch`, default 4 episodes or 20 images). Before a "
        "batch the guard adds the reference maximum for every unit of the batch to the measured "
        "spend of this invocation; if that would pass `--max-usd` or `--max-tokens` it stops "
        "with exit 5. A cell with no list price needs `--max-tokens`."),
        ("- A non-provider error (anything but `quota` / `transient`) is not retried: the shard "
        "stops and the cell is listed as pending after a non-provider error. Retrying it is a "
        "disclosed decision (`--retry-nonprovider`, D054: report the contrast with and without "
        "that world)."),
        ("- No credential or no pool on disk is exit 2 with nothing written. The guard writes "
        "no episode row; rows come only from the runners. Each batch is appended to "
        f"`{JOURNAL}`."),
        "- Estimates never enter an episode file, a table or the paper.",
        (f"- Since D081 the resume writes under `{MEASURED}/`, mirroring the lane layout, and "
        "never into the lane directories: `results/v22/episodes_v22.jsonl` and "
        "`results/v22/episodes_frontier.jsonl` are sealed and `scripts/rebuild_v22.sh` must "
        "keep reproducing them. A lane that had started is copied there once before its "
        "first launch, so finished units are not drawn again. This page counts lane and post "
        "hoc rows together; what the post hoc rows say is in "
        "`docs/V22_MISSING_CELLS_MEASURED.md` "
        "(`scripts/build_v22_missing_cells_measured.py`)."),
        ("- The guard charges each unit of the next batch at the larger of the reference "
        "maximum and the largest unit this invocation has measured in the same cell, times "
        "`--headroom` (default 1, never below 1). The first batch of a cell is still charged "
        "from the reference alone. The journal records, per batch, what was charged and what "
        "it measured, and brackets every invocation with a `start` and an `end` row (caps, "
        "commit, open counts before and after, exit code); a run without an `end` row was "
        "killed."),
        ("- With `--canary` (D091) a cell is launched one unit at a time until the invocation "
        "has measured one successful unit of it, so the launch charged from the reference "
        "alone is one unit rather than one batch. The `end` row records the measured spend "
        "beyond each cap (`overshoot_usd`, `overshoot_tokens`; zero when under it). "
        "`scripts/v22_missing_cells.py journal` summarises the journal per invocation and "
        "`journal --check` exits 1 when a run has no `end` row or spent beyond a cap."),
        ("- A run can be ended without losing work (D104): `--max-wall-min <M>` stops between "
        "launches once the elapsed time plus the longest launch this invocation has seen "
        f"would pass M minutes, and so does the presence of `{STOP_FILE}` (`--stop-file`; "
        "create it to stop, remove it to run). Both are exit 6. A launch that has started is "
        "never interrupted, so no request in flight is lost and the `end` row carries the "
        "whole measured spend; terminating the runner instead loses both (D091). Each batch "
        "row carries `launch_wall_s`."),
        ("- `prepare` regenerates the pools the chosen cells need in "
        f"`{SCRATCH_POOL}/`, compares every world with the committed `POOL_MANIFEST.json` "
        "hash and links a pool only when all match. `scripts/v22_missing_cells_cloud.sh` "
        "runs environment, `prepare`, dry run, guarded run and recount in that order with no "
        "operator step."),
        ("- Asking whether the window is open costs one request and no pool (D118). "
        "`window` reads the provider's last committed statement and exits 75 while it says "
        "the window is closed; `window --probe` sends one 1-token request per model of the "
        "chosen cells and journals the status, the kind of refusal (`usage_window`, "
        "`overloaded`, `rate_limited`) and the stated reset, never the response body. The "
        "cloud wrapper probes before `prepare` and ends with exit 75 there, so a resume "
        "inside a closed window regenerates nothing. A probe that meets an overloaded "
        "service or a 429 that names no usage window is repeated at most twice; a 429 that "
        "names a window is never retried. Inside a launch the runner still files every 429 "
        "as `quota`, so an overloaded service can still end a run with exit 75."),
        ("- Trajectories are not committed (D054). After each agent launch the guard appends "
        "the SHA-256 and size of the trajectory file of every successful row to "
        "`traj_digests-<shard>.jsonl` next to the shard file, or records that the file was "
        "absent. Rows drawn before D118 have no digest."),
        ("- `run --dry-run` launches nothing and writes nothing. For each command it prints "
        "how many units the caps would admit if every unit cost the reference maximum, "
        "in run order and stopping at the first batch that does not fit, as a real run does."),
        ("- How the estimator and the guard's per-unit worst case behaved on cells that are "
        "already measured is in `docs/V22_MISSING_CELLS_BACKTEST.md` "
        "(`scripts/v22_missing_cells_backtest.py`, D070). A reference maximum taken from few "
        "rows was exceeded by later units there; give such a cell a cap with margin."),
        "",
        "## Commands",
        "",
        ("Prerequisites for every cell: `uv sync --extra dev`, Tesseract with the `por` data "
        "(pool generation and the scan arms), the credential in the environment "
        f"(`{KEY_ENV}`; never echoed, never written to a file in the tree) and the cell's pool "
        "on disk. Recount at any time, with no credential and no pool:"),
        "",
        "```bash",
        "uv run python scripts/v22_missing_cells.py plan          # rewrite this page and PLAN.json",
        "uv run python scripts/v22_missing_cells.py plan --check  # exit 1 if either is stale",
        "uv run python scripts/v22_missing_cells.py run --dry-run --max-usd 1  # commands and what the cap admits",
        "uv run python scripts/v22_missing_cells.py window         # the provider's last statement against the clock; exit 75 = closed",
        "uv run python scripts/v22_missing_cells.py window --probe # one 1-token request per model (needs the credential); journalled",
        "bash scripts/v22_missing_cells_cloud.sh --cells <id> --max-usd <USD>   # fresh machine, end to end",
        "```",
        "",
        ("The controller checks around the guard (D138; no model call, no credential, stub "
         "launchers only): the resume manifest in "
         "`results/v22/missing_cells/RESUME_MANIFEST.json`, the reconciliation of every post "
         "hoc row with the journal in `results/v22/missing_cells/MEASUREMENT_AUDIT.json`, and "
         "the negative controls in `results/v22/missing_cells/NEGATIVE_CONTROLS.json`; all "
         "three are rendered in `docs/V22_MISSING_CELLS_CONTROLLER.md`."),
        "",
        "```bash",
        "uv run python scripts/v22_missing_cells_controller.py all          # rewrite the three files and the page",
        "uv run python scripts/v22_missing_cells_controller.py all --check  # exit 1 if one is stale or does not hold",
        "uv run python scripts/v22_missing_cells_controller.py manifest --against-rev <REV>  # no measured row lost or altered since REV",
        "```",
        "",
    ]
    for c in plan["cells"]:
        if c["complete"]:
            out += [f"### `{c['id']}`: complete", ""]
            continue
        p = c["prerequisites"]
        out += [f"### `{c['id']}`", "", c["role"][0].upper() + c["role"][1:] + ".", ""]
        if c["kind"] == "agent":
            for s in c["shards"]:
                out.append(
                    f"- shard {s['shard']}: {s['ok']} / {s['planned']} done, "
                    f"{len(s['pending'])} pending ({s['never_started']} never started, "
                    f"{len(s['pending_after_provider_error'])} after a provider error, "
                    f"{len(s['pending_after_non_provider_error'])} after a non-provider error)")
        else:
            out.append(f"- {c['missing']} images in {len(c['worlds_with_missing_scans'])} worlds "
                       f"have no valid transcript; {c['bad_cache_rows']} invalid cache rows")
        out += ["", "```bash", f"# pool, if {p['pool_dir']} is absent:",
                f"#   {p['pool_command']}", "# budget-guarded (recommended):",
                c["guarded_command"], "# the same work without the budget guard:",
                *c["direct_commands"], "```", ""]
    out += [
        "## After any cell completes",
        "",
        "```bash",
        ("bash results/v22/vlm_ocr_shards/logs/finalize.sh   # only after a transcript cell: "
        "re-score floors from caches, no model call"),
        ("bash scripts/rebuild_v22.sh                        # merge, analyses, tables, prose; "
        "no model call"),
        "uv run python scripts/v22_missing_cells.py plan",
        "make validate",
        "```",
        "",
        ("New rows are a post-freeze change: record them in a dated `docs/DECISIONS.md` entry "
        "with a reversal clause, state any retried world, and keep rows of different pools "
        "apart (D054, D057). `results/v22/frontier_shards/SPEC.md` fixes its own completeness "
        "rule for the deepseek lane; an incomplete lane shows numbers and draws no reading."),
        "",
    ]
    return "\n".join(out)


def cmd_plan(a) -> int:
    plan = build_plan()
    js = json.dumps(plan, indent=1, sort_keys=True) + "\n"
    doc = render_doc(plan)
    if a.check:
        stale = [str(p) for p, txt in ((PLAN, js), (DOC, doc))
                 if not (REPO / p).exists() or (REPO / p).read_text() != txt]
        if stale:
            print("stale:", ", ".join(stale), "- rerun `scripts/v22_missing_cells.py plan`")
            return 1
        print("missing-cells plan is current")
        return EXIT_OK
    (REPO / OUT_DIR).mkdir(parents=True, exist_ok=True)
    (REPO / PLAN).write_text(js)
    (REPO / DOC).write_text(doc)
    for c in plan["cells"]:
        print(f"{c['id']}: {c['ok']}/{c['planned']} missing={c['missing']}")
    return EXIT_OK


# -------------------------------------------------------------------------- run
class Budget:
    """Spend of this invocation against explicit caps. `allows` is asked with
    the reference maximum of the next batch. A batch that costs more than its
    reference maximum can pass a cap by the difference; how often that happened
    on measured cells is in docs/V22_MISSING_CELLS_BACKTEST.md. Since D081 the
    charge follows the largest unit seen in this invocation (`worst`), which
    narrows that gap after the first expensive unit and does not close it: the
    first batch of a cell is still charged from the reference alone."""

    def __init__(self, max_usd: float | None, max_tokens: int | None, headroom: float = 1.0):
        self.max_usd, self.max_tokens = max_usd, max_tokens
        self.usd, self.tokens = 0.0, 0
        self.dry_run_stopped = False
        self.headroom = headroom
        self.seen: dict[str, tuple[float, int]] = {}  # cell -> largest unit of this run

    def observe(self, key: str, usd: float | None, tokens: int) -> None:
        u, t = self.seen.get(key, (0.0, 0))
        self.seen[key] = (max(u, usd or 0.0), max(t, tokens))

    def worst(self, key: str, ref_usd: float | None, ref_tokens: float
              ) -> tuple[float | None, float]:
        """Per-unit charge for the next batch (D081): the larger of the reference
        maximum and the largest unit this invocation has measured in the same
        cell, times `--headroom`. Never below the reference maximum."""
        u, t = self.seen.get(key, (0.0, 0))
        usd = None if ref_usd is None else max(ref_usd, u) * self.headroom
        return usd, max(ref_tokens, t) * self.headroom

    def allows(self, usd: float | None, tokens: float) -> bool:
        if self.max_tokens is not None and self.tokens + tokens > self.max_tokens:
            return False
        if self.max_usd is not None:
            if usd is None:
                return self.max_tokens is not None
            return self.usd + usd <= self.max_usd
        return True

    def add(self, usd: float | None, tokens: int) -> None:
        self.usd += usd or 0.0
        self.tokens += tokens


class Stopper:
    """Graceful stop between launches (D104). D091 ended two runs by terminating
    the runner child, which lost the requests in flight and journalled a launch
    with no measured spend. This asks before every launch instead:
      - `--max-wall-min`: stop when the time since the start of the invocation
        plus the longest launch this invocation has seen would pass the limit
        (the first launch is admitted on elapsed time alone);
      - the stop file: stop when it exists. It is never created or removed here.
    A launch that has started is never interrupted, so every row the provider
    served is written and counted before the `end` row."""

    def __init__(self, max_wall_min: float | None, stop_file: Path | None, clock=time.monotonic):
        self.max_s = None if max_wall_min is None else max_wall_min * 60.0
        self.stop_file, self.clock = stop_file, clock
        self.t0, self.longest = clock(), 0.0

    def elapsed(self) -> float:
        return self.clock() - self.t0

    def reason(self) -> str | None:
        if self.stop_file is not None and self.stop_file.exists():
            return "stop_file"
        if self.max_s is not None and self.elapsed() + self.longest > self.max_s:
            return "wall"
        return None

    def timed(self, launch, argv: list[str]) -> tuple[int, float]:
        t = self.clock()
        rc = launch(argv)
        wall = self.clock() - t
        self.longest = max(self.longest, wall)
        return rc, round(wall, 1)


def dry_run_admission(budget: Budget, units: int, batch: int, usd_per_unit: float | None,
                      tokens_per_unit: float) -> tuple[int, int]:
    """What the guard would admit if every unit cost the reference maximum:
    (units, launches). Charges that worst case to `budget` so later cells of
    the same dry run see what is left. As in a real run, the first batch that
    does not fit ends the run: nothing after it is admitted. No row, no
    journal, no model call."""
    admitted = launches = 0
    while admitted < units and not budget.dry_run_stopped:
        b = min(batch, units - admitted)
        usd = None if usd_per_unit is None else b * usd_per_unit
        if not budget.allows(usd, b * tokens_per_unit):
            budget.dry_run_stopped = True
            break
        budget.add(usd, math.ceil(b * tokens_per_unit))
        admitted, launches = admitted + b, launches + 1
    return admitted, launches


def _batch_size(a, budget: Budget, key: str, size: int, pending: int) -> int:
    """Units in the next launch. With `--canary` (D091) a cell is launched one
    unit at a time until this invocation has measured a successful unit of it,
    so the launch that is charged from the reference alone is one unit, not
    one batch; every later batch is charged from what was measured (`worst`)."""
    if getattr(a, "canary", False) and budget.seen.get(key, (0.0, 0))[1] <= 0:
        return min(1, pending)
    return min(size, pending)


def overshoot(budget: Budget) -> dict:
    """Measured spend of this invocation beyond each cap (0 when under it)."""
    return {
        "overshoot_usd": (None if budget.max_usd is None
                          else round(max(0.0, budget.usd - budget.max_usd), 6)),
        "overshoot_tokens": (None if budget.max_tokens is None
                             else max(0, budget.tokens - budget.max_tokens)),
    }


def journal_summary(rows: list[dict]) -> list[dict]:
    """One entry per invocation in the journal, in order of first appearance.
    A run with a `start` row and no `end` row was killed or is still running;
    nothing else is inferred. Rows written before run ids existed are grouped
    under `run_id` None."""
    runs: dict = {}
    for r in rows:
        if r.get("event") == "window_probe":
            continue  # a probe outside a run (`window --probe`): one row, not an invocation
        e = runs.setdefault(r.get("run_id"), {
            "run_id": r.get("run_id"), "started_utc": None, "ended_utc": None, "cells": None,
            "max_usd": None, "max_tokens": None, "head": None, "exit": None, "outcomes": None,
            "launches": 0, "new_ok": 0, "new_error_rows": 0, "spent_usd": None,
            "spent_tokens": None, "launches_over_their_charge": 0, "finished": False,
            "refusals_by_class": {}, "quota_rechecks": 0})
        if r.get("event") == "quota_recheck":
            e["quota_rechecks"] += 1
            continue
        for x in r.get("new_refusals") or []:
            k = x.get("class") or "unclassified"
            e["refusals_by_class"][k] = e["refusals_by_class"].get(k, 0) + 1
        if r.get("event") == "start":
            e.update(started_utc=r.get("ts_utc"), cells=r.get("cells"), max_usd=r.get("max_usd"),
                     max_tokens=r.get("max_tokens"), head=r.get("head"))
        elif r.get("event") == "end":
            e.update(ended_utc=r.get("ts_utc"), exit=r.get("exit"), outcomes=r.get("outcomes"),
                     spent_usd=r.get("spent_usd"), spent_tokens=r.get("spent_tokens"),
                     finished=True)
        elif "batch" in r:
            e["launches"] += 1
            e["new_ok"] += r.get("new_ok") or 0
            e["new_error_rows"] += (r["new_errors"] if "new_errors" in r
                                    else (r.get("new_rows") or 0) - (r.get("new_ok") or 0))
            over = ((r.get("batch_tokens") or 0) > (r.get("charged_tokens") or 0)
                    or (r.get("batch_usd") or 0) > (r.get("charged_usd") or float("inf")))
            e["launches_over_their_charge"] += int(over)
            if not e["finished"]:
                e["spent_usd"], e["spent_tokens"] = r.get("spent_usd"), r.get("spent_tokens")
    out = []
    for e in runs.values():
        if e["run_id"] is not None:
            b = Budget(e["max_usd"], e["max_tokens"])
            b.usd, b.tokens = e["spent_usd"] or 0.0, e["spent_tokens"] or 0
            e.update(overshoot(b))
        out.append(e)
    return out


def cmd_journal(a) -> int:
    """Print the summary of results/v22/missing_cells/run_journal.jsonl. With
    `--check`, exit 1 when a run has no `end` row or spent beyond a cap."""
    runs = journal_summary(read_rows(REPO / JOURNAL))
    print(json.dumps(runs, indent=1, sort_keys=True))
    if not a.check:
        return EXIT_OK
    bad = [e["run_id"] for e in runs if e["run_id"] is not None and (
        not e["finished"] or e.get("overshoot_usd") or e.get("overshoot_tokens"))]
    if bad:
        print(f"unfinished or over a cap: {bad}", file=sys.stderr)
    return 1 if bad else EXIT_OK


RUN_ID: str | None = None  # set by cmd_run for a real run; every journal row carries it


def journal(row: dict, ts: str | None = None) -> None:
    """One line per event, appended with a single write so that invocations
    running side by side on different cells do not interleave inside a line.
    The stamp is the real wall clock unless `ts` is given: a command whose
    clock is injected (window --now) passes its logical time so that the row
    it writes is read by `window_state` at the time the command acted, not at
    the unrelated moment the machine happened to run (D327)."""
    p = REPO / JOURNAL
    p.parent.mkdir(parents=True, exist_ok=True)
    rid = {"run_id": RUN_ID} if RUN_ID else {}
    line = json.dumps({"ts_utc": ts or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       **rid, **row}, sort_keys=True) + "\n"
    with p.open("a") as f:
        f.write(line)


def _head() -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                           text=True, check=False)
    except OSError:
        return None
    return r.stdout.strip() or None


PROBE_WAIT_S = 20.0


def classify_probe(http: int, body: str) -> tuple[str, dict | None]:
    """ok | usage_window | overloaded | rate_limited | http_error | transport,
    and the reset statement when the body carries one. A 429 is a closed usage
    window only when the provider says so; the same status is also returned for
    an overloaded service (four such rows are committed in the lane shards)."""
    if http == 200:
        return "ok", None
    if http == 0:
        return "transport", None
    if http == 429:
        hint = parse_reset_hint(body)
        if hint or "usage limit" in body.lower():
            return "usage_window", hint
        return ("overloaded" if "overloaded" in body.lower() else "rate_limited"), None
    return "http_error", None


def refusal_fields(error) -> dict:
    """What a stored provider error says, without the message itself (it embeds
    an account identifier): the class `classify_probe` gives a 429 with that
    text, and the window name and reset duration when the provider states
    them. An error that does not mention 429 is `not_429`."""
    txt = str(error or "")
    if "429" not in txt:
        return {"class": "not_429"}
    kind, hint = classify_probe(429, txt)
    return {"class": kind, **({k: hint[k] for k in ("window", "resets_in", "resets_in_s",
                                                    "resolution_s")} if hint else {})}


def new_refusals(new_rows: list[dict]) -> list[dict]:
    """One entry per provider error row of a launch (D128): which unit was
    refused, when, and what the refusal said. Journalled with the batch row, so
    the journal alone shows why a launch ended, also when the shard file is
    later rewritten by a retry of the same unit."""
    out = []
    for r in new_rows:
        if not is_error(r):
            continue
        if r.get("error_kind") not in PROVIDER_KINDS and "429" not in str(r.get("error", "")):
            continue
        key = ({"doc_id": r["doc_id"]} if "doc_id" in r else {"episode": r.get("episode")})
        out.append({"seed": r.get("seed"), **key, "row_ts_utc": r.get("ts_utc"),
                    "error_kind": r.get("error_kind"), **refusal_fields(r.get("error"))})
    return out


def quota_recheck(cell, ref, rows: list[dict], a, probe_fn, state: dict) -> bool:
    """True when a launch that ended on 429 rows may be followed by another
    launch (D128). The unchanged runner files every 429 as `quota` and stops
    the lane; an overloaded service returns the same status (D104, D118). The
    run goes on only when (1) no 429 row of the launch names a usage window,
    (2) fewer than `--overload-rechecks` rechecks were spent in this
    invocation, and (3) one 1-token request to the same model is answered. A
    refusal that names a window is never asked about again. Every recheck is
    journalled with its answer."""
    refs = new_refusals(rows)
    limit = getattr(a, "overload_rechecks", 0) or 0
    if (probe_fn is None or getattr(a, "no_probe", False) or not refs
            or any(x["class"] == "usage_window" for x in refs)
            or state.get("n", 0) >= limit):
        return False
    state["n"] = state.get("n", 0) + 1
    model = (ref.get("models") or ["opencode-go/glm-5.3-flash"])[0]
    url = (ref.get("api_base_urls") or ["https://opencode.ai/zen/v1"])[0]
    row = _probe_row(probe_fn(model, url))
    go_on = row["probe_http"] == 200
    journal({"event": "quota_recheck", "cell": cell["id"], "probe_model": model,
             "recheck": state["n"], "recheck_limit": limit,
             "refusal_classes": sorted({x["class"] for x in refs}),
             "continues": go_on, **row})
    return go_on


RATE_HEADER_RE = re.compile(r"^(retry-after|(x-)?ratelimit-[a-z0-9-]{1,40})$")
RATE_VALUE_RE = re.compile(r"^[0-9A-Za-z .,:;=+-]{1,64}$")


def rate_headers(headers) -> dict:
    """The rate-limit headers of a provider response (D128): `retry-after` and
    `ratelimit-*` / `x-ratelimit-*`, lower-cased. A value is kept only when it
    is short and made of digits, letters and date punctuation, so nothing that
    could carry an account identifier is stored. Every other header is dropped."""
    try:
        items = list(headers.items())
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for k, v in items:
        k, v = str(k).lower(), str(v).strip()
        if RATE_HEADER_RE.match(k) and RATE_VALUE_RE.match(v):
            out[k] = v
    return dict(sorted(out.items()))


def _probe_once(model: str, base_url: str) -> tuple[int, str, dict]:
    body = json.dumps({"model": model, "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions", data=body,
        headers={"Authorization": f"Bearer {os.environ[KEY_ENV]}",
                 "x-opencode-session": "malha-eval", "content-type": "application/json",
                 "user-agent": "curl/8.5.0"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, "", rate_headers(getattr(r, "headers", None))
    except urllib.error.HTTPError as e:
        hdr = rate_headers(e.headers)
        try:
            return e.code, e.read(4096).decode("utf-8", "replace"), hdr
        except Exception:  # noqa: BLE001
            return e.code, "", hdr
    except Exception:  # noqa: BLE001
        return 0, "", {}


def probe_detail(model: str, base_url: str, retries: int = 2, wait_s: float = PROBE_WAIT_S,
                 once=_probe_once, sleep=time.sleep) -> dict:
    """One 1-token request, repeated at most `retries` times and only when the
    refusal is not a closed usage window (overloaded service, other 429,
    transport failure). Nothing is retried inside a window the provider says
    is closed. The response body is parsed for the window name and the reset
    duration and then dropped: provider errors embed workspace ids."""
    attempts = 0
    while True:
        attempts += 1
        res = once(model, base_url)
        http, body = res[0], res[1]
        kind, hint = classify_probe(http, body)
        if kind in ("ok", "usage_window", "http_error") or attempts > retries:
            return {"http": http, "kind": kind, "reset_hint": hint, "attempts": attempts,
                    **({"rate_headers": res[2]} if len(res) > 2 else {})}
        sleep(wait_s)


def probe(model: str, base_url: str) -> int:
    """HTTP status of `probe_detail` (0 = transport failure)."""
    return probe_detail(model, base_url)["http"]


def _probe_row(res) -> dict:
    """Journal fields of a probe result. A bare status (the older probe
    interface) carries no kind and no statement."""
    if isinstance(res, dict):
        return {"probe_http": res["http"], "probe_kind": res["kind"],
                "probe_reset_hint": res["reset_hint"], "probe_attempts": res["attempts"],
                "probe_rate_headers": res.get("rate_headers") or {}}
    return {"probe_http": res}


def traj_digest_file(cell: dict, i: int, n: int) -> Path:
    return shard_file(cell, i, n).parent / f"traj_digests-{i:02d}-of-{n:02d}.jsonl"


def record_traj_digests(cell: dict, i: int, n: int, new_rows: list[dict]) -> int:
    """Trajectories stay on the machine that drew them (D054) and the post hoc
    resume has already lost some that way. For every successful row of a
    launch, append the SHA-256 and size of its trajectory file to a sidecar
    that is committed with the shard, so that a trajectory kept elsewhere can
    later be shown to be the one the row came from. A row whose trajectory
    file is absent is recorded as absent, never skipped."""
    arm = f"{cell['variant']}+{cell['family']}"
    out = []
    for r in new_rows:
        if is_error(r):
            continue
        name = f"{r.get('seed')}_{cell['noise']}_{arm}_ep{r.get('episode')}.jsonl"
        rel = traj_dir(cell, i, n) / name
        f = REPO / rel
        row = {"seed": r.get("seed"), "episode": r.get("episode"), "row_ts_utc": r.get("ts_utc"),
               "traj_file": str(rel), "sha256": None, "bytes": None}
        if f.is_file():
            b = f.read_bytes()
            row.update(sha256=hashlib.sha256(b).hexdigest(), bytes=len(b))
        if RUN_ID:
            row["run_id"] = RUN_ID
        out.append(row)
    if out:
        d = REPO / traj_digest_file(cell, i, n)
        d.parent.mkdir(parents=True, exist_ok=True)
        with d.open("a") as fh:
            fh.write("".join(json.dumps(x, sort_keys=True) + "\n" for x in out))
    return sum(1 for x in out if x["sha256"])


def _row_spend(rows: list[dict], prices: dict, family: str | None = None) -> tuple[float | None, int]:
    usd, tok, priced = 0.0, 0, True
    for r in rows:
        p, c = r.get("prompt_tokens") or 0, r.get("completion_tokens") or 0
        tok += p + c
        fam = family or r.get("family")
        if r.get("cost_usd") is not None:
            usd += r["cost_usd"]
        elif fam in prices:
            usd += (p * prices[fam][0] + c * prices[fam][1]) / 1e6
        elif p + c:
            priced = False
    return (usd if priced else None), tok


def run_agent_shard(cell, i, n, st, ref, a, budget, prices, launch, stopper=None,
                    probe_fn=None, rechecks: dict | None = None) -> str:
    """Returns done | budget | quota | locked | nonprovider | stalled | failed:<rc> |
    wall | stop_file."""
    stopper = stopper or Stopper(None, None)
    rechecks = {} if rechecks is None else rechecks
    path = REPO / shard_file(cell, i, n)
    worst_tok = ref["tokens_per_episode"]["max"]
    worst_usd = (ref["cost_usd_per_episode"] or {}).get("max")
    stalled = 0
    while True:
        st = shard_status(cell, i, n)
        if not st["pending"]:
            return "done"
        if st["pending_after_non_provider_error"] and not a.retry_nonprovider:
            return "nonprovider"
        batch = _batch_size(a, budget, cell["id"], a.batch, len(st["pending"]))
        argv = [*runner_argv(cell, i, n, a.workers), "--max-jobs", str(batch)]
        # an unpriced family without a token cap has no budget at all: refused below
        w_usd, w_tok = budget.worst(cell["id"], worst_usd, worst_tok)
        if a.dry_run and (worst_usd is not None or budget.max_tokens is not None):
            n_pend = len(st["pending"])
            adm, k = dry_run_admission(budget, n_pend, a.batch, w_usd, w_tok)
            print("DRY-RUN", " ".join(argv), f"# pending={n_pend}; at the reference maximum "
                  f"the caps admit {adm} of {n_pend} episodes in {k} launches")
            return "dry_run" if adm == n_pend else f"dry_run:cap_admits_{adm}_of_{n_pend}"
        if not budget.allows(None if w_usd is None else batch * w_usd, batch * w_tok):
            return "budget"
        if stopper.reason():
            return stopper.reason()
        if seed_from_lane(REPO / lane_file(cell, i, n), path):
            journal({"cell": cell["id"], "shard": f"{i}/{n}",
                     "seeded_from_lane": str(lane_file(cell, i, n))})
        before = len(read_rows(path))
        rc, wall = stopper.timed(launch, argv)
        new = read_rows(path)[before:]
        usd, tok = _row_spend(new, prices)
        budget.add(usd, tok)
        for r in new:
            budget.observe(cell["id"], *_row_spend([r], prices))
        n_ok = sum(1 for r in new if not is_error(r))
        n_traj = record_traj_digests(cell, i, n, new)
        journal({"cell": cell["id"], "shard": f"{i}/{n}", "batch": batch, "rc": rc,
                 "launch_wall_s": wall, "traj_digests": n_traj,
                 "charged_usd": None if w_usd is None else round(batch * w_usd, 6),
                 "charged_tokens": math.ceil(batch * w_tok),
                 "batch_usd": None if usd is None else round(usd, 6), "batch_tokens": tok,
                 "pending_after": len(shard_status(cell, i, n)["pending"]),
                 "new_rows": len(new), "new_ok": n_ok,
                 "new_error_kinds": sorted({r.get("error_kind") or "error"
                                            for r in new if is_error(r)}),
                 "new_refusals": new_refusals(new),
                 "spent_usd": round(budget.usd, 6), "spent_tokens": budget.tokens,
                 "retry_nonprovider": bool(a.retry_nonprovider)})
        if rc == EXIT_QUOTA:
            if quota_recheck(cell, ref, new, a, probe_fn, rechecks):
                stalled = 0 if n_ok else stalled + 1
                if stalled >= 2:
                    return "stalled"
                continue
            return "quota"
        if rc == EXIT_LOCKED:
            return "locked"
        if rc not in (EXIT_OK, EXIT_ERRORS):
            return f"failed:{rc}"
        stalled = 0 if n_ok else stalled + 1
        if stalled >= 2:
            return "stalled"


def run_vlm_cell(cell, c, a, budget, prices, launch, stopper=None) -> str:
    stopper = stopper or Stopper(None, None)
    pool = POOLS[cell["pool"]]
    usage = REPO / MEASURED_VLM / f"usage_{cell['tag']}.jsonl"
    ref = c["reference"]
    if not ref["n_ok_rows"]:
        return "failed:no_reference"
    stalled = 0
    while True:
        c = vlm_cell(cell, prices)
        if c["complete"]:
            return "done"
        batch = _batch_size(a, budget, cell["id"], a.batch * 5, c["missing"])
        argv = ["-u", "scripts/run_vlm_ocr_floor.py", "transcribe", "--noise", cell["noise"],
                "--pool-root", pool["root"], "--pool-tag", cell["tag"],
                "--out-root", str(MEASURED_VLM), "--seeds", pool["seeds"],
                "--workers", str(a.workers), "--limit", str(batch)]
        w_usd, w_tok = budget.worst(cell["id"], ref["max_cost_usd_per_request"],
                                    ref["max_tokens_per_request"])
        if a.dry_run:
            adm, k = dry_run_admission(budget, c["missing"], a.batch * 5, w_usd, w_tok)
            print("DRY-RUN", " ".join(argv), f"# missing={c['missing']}; at the reference "
                  f"maximum the caps admit {adm} of {c['missing']} requests in {k} launches")
            return "dry_run" if adm == c["missing"] else (
                f"dry_run:cap_admits_{adm}_of_{c['missing']}")
        if not budget.allows(batch * w_usd, batch * w_tok):
            return "budget"
        if stopper.reason():
            return stopper.reason()
        for vd in sorted((REPO / vlm_cache_dir(cell)).glob("vlm_*")):
            rel = Path(vd.name) / cell["noise"]
            if seed_from_lane(vd / cell["noise"], REPO / MEASURED_VLM / "cache" / cell["tag"] / rel):
                journal({"cell": cell["id"],
                         "seeded_from_lane": str(vlm_cache_dir(cell) / rel)})
        before = len(read_rows(usage))
        rc, wall = stopper.timed(launch, argv)
        new = read_rows(usage)[before:]
        okrows = [r for r in new if r.get("status") == "ok"]
        usd, tok = _row_spend(okrows, prices, "glm-flash")
        budget.add(usd, tok)
        for r in okrows:
            budget.observe(cell["id"], *_row_spend([r], prices, "glm-flash"))
        quota = any("429" in str(r.get("error", "")) for r in new)
        journal({"cell": cell["id"], "batch": batch, "rc": rc, "new_ok": len(okrows),
                 "new_refusals": new_refusals([r for r in new if r.get("status") != "ok"]),
                 "launch_wall_s": wall,
                 "charged_usd": round(batch * w_usd, 6), "charged_tokens": math.ceil(batch * w_tok),
                 "batch_usd": None if usd is None else round(usd, 6), "batch_tokens": tok,
                 "missing_after": vlm_cell(cell, prices)["missing"],
                 "new_errors": len(new) - len(okrows), "quota": quota,
                 "spent_usd": round(budget.usd, 6), "spent_tokens": budget.tokens})
        if quota:
            return "quota"
        stalled = 0 if okrows else stalled + 1
        if stalled >= 2:
            return "stalled"


def _launch(argv: list[str]) -> int:
    return subprocess.run([sys.executable, *argv], cwd=REPO, check=False).returncode


def statement_gate(now_epoch: float) -> dict:
    """What the committed statements say about a launch at `now_epoch` (D138):
    the verdict of `window_verdict` and, when a window is stated closed, which
    one and until when. Read from committed files; no request is sent."""
    st = window_state()
    verdict = window_verdict(st, now_epoch)
    b = binding_statement(st)
    c = closed_statement(st, now_epoch)
    other = c is not None and b is not None and (
        (c["window"], c["reset_earliest_utc"], c["reset_latest_utc"])
        != (b["window"], b["reset_earliest_utc"], b["reset_latest_utc"]))
    return {"as_of_utc": _iso(now_epoch), "verdict": verdict,
            "refuses_a_real_run": verdict == "closed_per_statement",
            **({"window": b["window"], "not_before_earliest_utc": b["reset_earliest_utc"],
                "not_before_latest_utc": b["reset_latest_utc"],
                "stated_at_utc": b["ts_utc"]} if b else {}),
            # D147: named only when the window that refuses is not the binding one
            **({"closed_window": {"window": c["window"],
                                  "not_before_earliest_utc": c["reset_earliest_utc"],
                                  "not_before_latest_utc": c["reset_latest_utc"],
                                  "stated_at_utc": c["last_ts_utc"]}} if other else {})}


def cmd_run(a, launch=_launch, probe_fn=probe_detail, now=time.time) -> int:
    if a.max_usd is None and a.max_tokens is None:
        print("run needs an explicit budget: --max-usd and/or --max-tokens", file=sys.stderr)
        return EXIT_USAGE
    wanted = a.cells.split(",") if a.cells else [c["id"] for c in CELLS]
    unknown = [w for w in wanted if w not in {c["id"] for c in CELLS}]
    if unknown:
        print(f"unknown cell(s): {unknown}", file=sys.stderr)
        return EXIT_USAGE
    prices = token_prices()
    plan = {c["id"]: c for c in plan_cells(set(wanted))}
    todo = [c for c in CELLS if c["id"] in wanted and not plan[c["id"]]["complete"]]
    gate = statement_gate(now())
    ignore = bool(getattr(a, "ignore_window_statement", False))
    if a.dry_run:
        print("WINDOW", json.dumps({**gate, "ignored_by_flag": ignore}, sort_keys=True))
    elif todo and gate["refuses_a_real_run"] and not ignore:
        # D138: inside a window the provider said is closed nothing is sent and
        # nothing is written; `window --probe` is the request that can reopen it.
        print(json.dumps({"refused_by_window_statement": gate, "requests_sent": 0,
                          "launches": 0, "exit": EXIT_QUOTA}, indent=1, sort_keys=True))
        return EXIT_QUOTA
    if not a.dry_run:
        if not os.environ.get(KEY_ENV):
            print(f"{KEY_ENV} is not set: nothing run, nothing written", file=sys.stderr)
            return EXIT_USAGE
        for cell in todo:
            p = plan[cell["id"]]["prerequisites"]
            if not any((REPO / p["pool_dir"]).glob("seed*")):
                print(f"pool missing for {cell['id']}: {p['pool_dir']}\n  {p['pool_command']}\n"
                      "nothing run, nothing written", file=sys.stderr)
                return EXIT_USAGE
            est = plan[cell["id"]]["estimate"]
            if est and est["list_price_usd_mean"] is None and a.max_tokens is None:
                print(f"{cell['id']} has no list price: give --max-tokens", file=sys.stderr)
                return EXIT_USAGE
    headroom = getattr(a, "headroom", 1.0)
    if headroom < 1.0:
        print("--headroom must be >= 1: the charge is never below the reference maximum",
              file=sys.stderr)
        return EXIT_USAGE
    budget = Budget(a.max_usd, a.max_tokens, headroom)
    max_wall = getattr(a, "max_wall_min", None)
    if max_wall is not None and max_wall <= 0:
        print("--max-wall-min must be positive", file=sys.stderr)
        return EXIT_USAGE
    stop_file = getattr(a, "stop_file", None)
    stop_file = REPO / (stop_file or STOP_FILE)
    stopper = Stopper(max_wall, stop_file, getattr(a, "clock", time.monotonic))
    global RUN_ID
    RUN_ID = None
    if not a.dry_run:
        RUN_ID = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
        journal({"event": "start", "cells": [c["id"] for c in todo], "max_usd": a.max_usd,
                 "max_tokens": a.max_tokens, "headroom": headroom, "batch_size": a.batch,
                 "workers": a.workers, "retry_nonprovider": bool(a.retry_nonprovider),
                 "canary": bool(getattr(a, "canary", False)), "head": _head(),
                 "max_wall_min": max_wall,
                 "overload_rechecks": getattr(a, "overload_rechecks", 0) or 0,
                 "window_verdict": gate["verdict"], "ignore_window_statement": ignore,
                 "open_before": {c["id"]: plan[c["id"]]["missing"] for c in todo}})
    probed: set[str] = set()
    rechecks: dict = {}  # D128: overload rechecks spent in this invocation
    outcomes: dict[str, str] = {}
    code = EXIT_OK
    for cell in todo:
        c = plan[cell["id"]]
        ref = c["reference"]
        if not a.dry_run and not a.no_probe:
            model = (ref.get("models") or ["opencode-go/glm-5.3-flash"])[0]
            url = (ref.get("api_base_urls") or ["https://opencode.ai/zen/v1"])[0]
            if model not in probed:
                row = _probe_row(probe_fn(model, url))
                http = row["probe_http"]
                journal({"cell": cell["id"], "probe_model": model, **row})
                if http != 200:
                    kind = f" ({row['probe_kind']})" if row.get("probe_kind") else ""
                    print(f"probe for {model} returned HTTP {http}{kind}: "
                          "stopping before any episode")
                    outcomes[cell["id"]] = "quota" if http == 429 else f"probe_http_{http}"
                    code = EXIT_QUOTA if http == 429 else EXIT_ERRORS
                    break
                probed.add(model)
        if cell["kind"] == "vlm":
            res = run_vlm_cell(cell, c, a, budget, prices, launch, stopper)
        else:
            if not ref["n_ok_rows"]:
                res = "failed:no_reference"
            else:
                res = "done"
                for (i, n), st in zip(cell["shards"], c["shards"], strict=True):
                    r = run_agent_shard(cell, i, n, st, ref, a, budget, prices, launch, stopper,
                                        probe_fn, rechecks)
                    if r.startswith("dry_run:"):
                        res = r if res in ("done", "dry_run") else res + "+" + r.split(":")[1]
                    elif r not in ("done", "dry_run"):
                        res = r
                        if r in ("budget", "quota", "locked", "wall", "stop_file"):
                            break
        outcomes[cell["id"]] = res
        if res in ("quota", "budget", "locked", "wall", "stop_file"):
            code = {"quota": EXIT_QUOTA, "budget": EXIT_BUDGET, "locked": EXIT_LOCKED,
                    "wall": EXIT_STOP, "stop_file": EXIT_STOP}[res]
            break
        if a.dry_run and res == "done":
            res = outcomes[cell["id"]] = "dry_run"
        if res not in ("done", "dry_run") and not res.startswith("dry_run:"):
            code = EXIT_ERRORS
    if not a.dry_run:
        after = {c["id"]: c["missing"] for c in plan_cells({c["id"] for c in todo})}
        journal({"event": "end", "outcomes": outcomes, "exit": code, "open_after": after,
                 "spent_usd": round(budget.usd, 6), "spent_tokens": budget.tokens,
                 "wall_s": round(stopper.elapsed(), 1), **overshoot(budget)})
        RUN_ID = None
    spent = ("dry_run_charged_at_reference_max" if a.dry_run else "spent")
    print(json.dumps({"outcomes": outcomes, f"{spent}_usd_this_run": round(budget.usd, 6),
                      f"{spent}_tokens_this_run": budget.tokens, "exit": code}, indent=1))
    return code


# ----------------------------------------------------------------------- window
def cmd_window(a, probe_fn=probe_detail, now=time.time, sleep=time.sleep) -> int:
    """Without `--probe`: no model call, no credential. Prints the provider's
    last committed statement about its window and how it compares with the
    clock; exit 75 while the statement says the window is closed, 0 otherwise.
    With `--probe`: one 1-token request per model of the chosen open cells,
    each journalled as a `window_probe` row; exit 75 when a window is closed
    or a 429 persisted, 4 on another failure, 0 when every model answered."""
    ids = [c["id"] for c in CELLS]
    wanted = a.cells.split(",") if a.cells else ids
    unknown = [w for w in wanted if w not in ids]
    if unknown:
        print(f"unknown cell(s): {unknown}", file=sys.stderr)
        return EXIT_USAGE
    st = window_state()
    t = _epoch(a.now) if a.now else now()
    verdict = window_verdict(st, t)
    wait_max = getattr(a, "wait_max_min", None)
    waited = None
    if wait_max is not None and verdict in ("closed_per_statement", "statement_expiring"):
        # D128: one bounded wait, never a loop. Past the bound nothing is asked.
        bind = binding_statement(st)
        need = _epoch(bind["reset_latest_utc"]) - t
        if wait_max < 0 or need > wait_max * 60:
            print(json.dumps({"as_of_utc": _iso(t), "verdict": verdict, "asked": False,
                              "wait_needed_s": int(need), "wait_max_min": wait_max,
                              "not_before_utc": bind["reset_latest_utc"]},
                             indent=1, sort_keys=True))
            return EXIT_QUOTA
        sleep(need)
        waited, t = int(need), t + need
        verdict = window_verdict(st, t)
    if not a.probe:
        print(json.dumps({"as_of_utc": _iso(t), "verdict": verdict,
                          **({"waited_s": waited} if waited is not None else {}), **st},
                         indent=1, sort_keys=True))
        return EXIT_QUOTA if verdict == "closed_per_statement" else EXIT_OK
    if not os.environ.get(KEY_ENV):
        print(f"{KEY_ENV} is not set: nothing probed, nothing written", file=sys.stderr)
        return EXIT_USAGE
    plan = {c["id"]: c for c in plan_cells(set(wanted))}
    targets: dict[tuple[str, str], list[str]] = {}
    for cell in CELLS:
        if cell["id"] not in wanted or plan[cell["id"]]["complete"]:
            continue
        ref = plan[cell["id"]]["reference"]
        model = (ref.get("models") or ["opencode-go/glm-5.3-flash"])[0]
        url = (ref.get("api_base_urls") or ["https://opencode.ai/zen/v1"])[0]
        targets.setdefault((model, url), []).append(cell["id"])
    code, results = EXIT_OK, []
    for (model, url), cells in targets.items():
        row = _probe_row(probe_fn(model, url))
        # D327: the row is stamped with the command's logical clock (the
        # injected --now, advanced by the bounded wait), not the unrelated
        # wall clock of the machine. With the default clock this is the same
        # instant to the second; with an injected clock the episode logic of
        # `window_state` stays a function of the committed rows alone.
        journal({"event": "window_probe", "cells": cells, "probe_model": model,
                 "head": _head(), **({"waited_s": waited} if waited is not None else {}), **row},
                ts=_iso(t))
        results.append({"model": model, "cells": cells, **row})
        if row["probe_http"] == 429:
            code = EXIT_QUOTA
        elif row["probe_http"] != 200 and code == EXIT_OK:
            code = EXIT_ERRORS
    print(json.dumps({"probes": results, "exit": code}, indent=1, sort_keys=True))
    return code


# ---------------------------------------------------------------------- prepare
SCRATCH_POOL = Path("results/generated/missing_cells_pool")


def _verify_pool(slice_name: str, noise: str, scratch: Path, workers: int) -> int:
    return subprocess.run(
        [sys.executable, "scripts/verify_pool_repro.py", "--slice", slice_name, "--noise", noise,
         "--workers", str(workers), "--keep", "--pool", str(scratch),
         "--out", str(scratch / f"repro_{slice_name}_{noise}.json")],
        cwd=REPO, check=False).returncode


def cmd_prepare(a, verify=_verify_pool) -> int:
    """Put the pool worlds of the chosen open cells on disk without an operator
    (D081). Each needed slice x noise is regenerated in a scratch directory by
    scripts/verify_pool_repro.py, which compares every world with the committed
    POOL_MANIFEST.json hash; only a slice x noise whose worlds all match is
    linked into results/v22/pool. A mismatch links nothing (exit 4). The legacy
    pool has no generator in this tree and is reported, not built (exit 2 if it
    was asked for by name). No model call, no credential."""
    ids = {c["id"] for c in CELLS}
    wanted = a.cells.split(",") if a.cells else sorted(ids)
    unknown = [w for w in wanted if w not in ids]
    if unknown:
        print(f"unknown cell(s): {unknown}", file=sys.stderr)
        return EXIT_USAGE
    plan = {c["id"]: c for c in plan_cells(set(wanted))}
    need: dict[tuple[str, str], list[str]] = {}
    blocked = []
    for cell in CELLS:
        if cell["id"] not in wanted or plan[cell["id"]]["complete"]:
            continue
        root = REPO / POOLS[cell["pool"]]["root"]
        if any((root / cell["noise"]).glob("seed*")):
            continue
        if cell["pool"] == "legacy_v2":
            blocked.append(cell["id"])
            continue
        need.setdefault((root.name, cell["noise"]), []).append(cell["id"])
    code = EXIT_OK
    for (slice_name, noise), cells in sorted(need.items()):
        scratch = REPO / SCRATCH_POOL
        scratch.mkdir(parents=True, exist_ok=True)
        rc = verify(slice_name, noise, scratch, a.workers)
        src = scratch / slice_name / noise
        if rc != 0 or not any(src.glob("seed*")):
            print(f"{slice_name}/{noise}: regeneration did not match the committed manifest "
                  f"(rc={rc}); nothing linked. Needed by: {', '.join(cells)}", file=sys.stderr)
            code = EXIT_ERRORS
            continue
        dst = REPO / "results/v22/pool" / slice_name / noise
        dst.symlink_to(src.resolve(), target_is_directory=True)
        print(f"{slice_name}/{noise}: every regenerated world matches the committed hash; "
              f"linked {dst.relative_to(REPO)} -> {src}")
    for cid in blocked:
        print(f"{cid}: {POOLS['legacy_v2']['regenerate']}", file=sys.stderr)
    if blocked and a.cells and code == EXIT_OK:
        code = EXIT_USAGE
    return code


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("plan")
    p.add_argument("--check", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--cells", default=None, help="comma list of cell ids (default: all open)")
    r.add_argument("--max-usd", type=float, default=None)
    r.add_argument("--max-tokens", type=int, default=None)
    r.add_argument("--batch", type=int, default=4, help="episodes per launch (images: x5)")
    r.add_argument("--workers", type=int, default=2)
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--no-probe", action="store_true")
    r.add_argument("--headroom", type=float, default=1.0,
                   help="multiply the per-unit worst case the guard charges (>= 1)")
    r.add_argument("--canary", action="store_true",
                   help="launch one unit at a time until this run has measured one "
                        "successful unit of the cell (D091)")
    r.add_argument("--max-wall-min", type=float, default=None,
                   help="stop between launches (exit 6) once elapsed time plus the longest "
                        "launch seen would pass this many minutes (D104)")
    r.add_argument("--stop-file", default=None,
                   help=f"stop between launches (exit 6) when this file exists "
                        f"(default {STOP_FILE})")
    r.add_argument("--overload-rechecks", type=int, default=2,
                   help="after a launch that ended on 429 rows none of which names a usage "
                        "window, ask the provider once and go on if it answers; at most this "
                        "many times per invocation (0 = stop on every 429, as before D128)")
    r.add_argument("--ignore-window-statement", action="store_true",
                   help="send requests although the last committed provider statement says a "
                        "usage window is closed (D138); without it such a run exits 75 with "
                        "nothing sent and nothing written")
    r.add_argument("--retry-nonprovider", action="store_true",
                   help="retry cells whose last row is a non-provider error (disclose: D054)")
    q = sub.add_parser("prepare")
    q.add_argument("--cells", default=None, help="comma list of cell ids (default: all open)")
    q.add_argument("--workers", type=int, default=4)
    j = sub.add_parser("journal")
    j.add_argument("--check", action="store_true")
    w = sub.add_parser("window")
    w.add_argument("--cells", default=None, help="comma list of cell ids (default: all open)")
    w.add_argument("--probe", action="store_true",
                   help="one 1-token request per model of the chosen open cells; journalled")
    w.add_argument("--now", default=None,
                   help="compare the statement with this UTC time (YYYY-MM-DDTHH:MM:SSZ) "
                        "instead of the clock")
    w.add_argument("--wait-max-min", type=float, default=None,
                   help="when the last committed statement says the window is closed: wait "
                        "for its later reset bound if that is at most this many minutes away, "
                        "otherwise exit 75 without asking the provider (D128)")
    v = sub.add_parser("provenance")
    v.add_argument("--verify-local", action="store_true",
                   help="also compare trajectory files on this machine with committed digests")
    a = ap.parse_args(argv)
    if a.cmd == "provenance":
        return cmd_provenance(a)
    if a.cmd == "journal":
        return cmd_journal(a)
    if a.cmd == "window":
        return cmd_window(a)
    if a.cmd == "run":
        return cmd_run(a)
    if a.cmd == "prepare":
        return cmd_prepare(a)
    if a.cmd is None:
        a.check = False
    return cmd_plan(a)


if __name__ == "__main__":
    sys.exit(main())
