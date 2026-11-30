#!/usr/bin/env python3
"""Recompute results/v22/continuation/STATUS.json from files on disk (no model, no API).

Counts only: episodes done / missing per cell, error-row history, retries after a
non-provider failure, VLM transcript cache counts, and the quota probe log. It
reports no loss and no contrast; those come from the registered analysis scripts.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
os.chdir(REPO)
HERE = Path("results/v22/continuation")
GLM = Path("results/v22/glm_agent_shards")
SCOPE = {  # cell -> (seeds, k, why); the cells this continuation owns
    "v22/noisy_scan/agent_v2_vlm+glm-flash": (range(601, 661), 1, "H2, H3"),
    "v22/noisy_scan/agent_v2_fixed+glm-flash": (range(601, 661), 1, "H3"),
    "v22/noisy_scan/agent_v2_vlm_book4+glm-flash": (range(601, 661), 1, "H1"),
    "v22_subtle/clean/agent_v2_fixed+glm-flash": (range(701, 731), 1, "H5"),
    "v22/clean/agent_v2_fixed+glm-flash": (range(601, 661), 1, "H5 companion"),
}
NOT_IN_SCOPE = [
    "v22_subtle/noisy_scan/agent_v2_{fixed,vlm,vlm_book4}+glm-flash (0/30 each)",
    "legacy_v2/noisy_scan/agent_v2_vlm_book4+glm-flash k=3 (0/90)",
    "VLM transcripts: confirmatory mild_scan, subtle noisy_scan (incomplete caches)",
    "agent_v2_ledger+deepseek / agent_v2_sql+deepseek (non-registered lane)",
]


def scrub(txt: str) -> str:
    return re.sub(r"wrk_[A-Za-z0-9]+", "wrk_REDACTED", txt)


def cell_status(cell: str, seeds, k: int, why: str) -> dict:
    hist = collections.defaultdict(list)
    for f in sorted(glob.glob(str(GLM / cell / "shard-*.jsonl"))):
        if f.endswith(".runs.jsonl"):
            continue
        for line in Path(f).read_text().splitlines():
            try:
                r = json.loads(line)
            except Exception:  # noqa: BLE001, S112 — torn line
                continue
            hist[(r["seed"], r["episode"])].append(r)
    want = [(s, e) for s in seeds for e in range(k)]
    ok = {key for key, rows in hist.items() if any(not r.get("error_kind") and not r.get("error")
                                                    for r in rows)}
    missing = [list(x) for x in want if x not in ok]
    errs = collections.Counter(r.get("error_kind") or "error" for rows in hist.values()
                               for r in rows if r.get("error_kind") or r.get("error"))
    nonprov = []
    for (seed, ep), rows in sorted(hist.items()):
        for r in rows:
            if (r.get("error_kind") or r.get("error")) and r.get("error_kind") not in (
                    "quota", "transient"):
                nonprov.append({
                    "seed": seed, "episode": ep, "error_kind": r.get("error_kind"),
                    "error": scrub(str(r.get("error")))[:200], "ts_utc": r.get("ts_utc"),
                    "later_success": (seed, ep) in ok,
                    "note": "retry after a non-provider failure; per DECISIONS D054 report the "
                            "contrast with and without this world" if (seed, ep) in ok
                            else "lost world unless retried; a retry must be disclosed (D054)"})
    okrows = [r for key in ok for r in hist[key] if not r.get("error_kind") and not r.get("error")]
    return {
        "hypotheses": why, "planned_episodes": len(want), "ok_episodes": len(ok & set(want)),
        "missing_episodes": missing, "complete": not missing,
        "worlds_without_success": sorted({s for s in seeds
                                          if not any((s, e) in ok for e in range(k))}),
        "error_rows_by_kind": dict(errs), "non_provider_error_rows": nonprov,
        "duplicate_ok_rows": sum(1 for key in ok
                                 if sum(1 for r in hist[key] if not r.get("error_kind")
                                        and not r.get("error")) > 1),
        "gen_versions": sorted({str(r.get("gen_version")) for r in okrows}),
        "response_models": sorted({m for r in okrows for m in (r.get("response_models") or [])}),
        "ok_ts_utc_range": [min((r.get("ts_utc") or "" for r in okrows), default=None),
                            max((r.get("ts_utc") or "" for r in okrows), default=None)],
        "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in okrows),
        "completion_tokens": sum(r.get("completion_tokens") or 0 for r in okrows),
    }


def vlm_legacy() -> dict:
    out = subprocess.run([".venv/bin/python", "scripts/run_vlm_ocr_floor.py", "status",
                          "--noise", "noisy_scan", "--seeds", "501-530"],
                         check=False, capture_output=True, text=True).stdout
    m = re.search(r"vlm_glm-5\.3-flash\s+worlds=(\d+) (\{.*\})", out)
    if not m:
        return {"error": "status unreadable", "raw": out[-300:]}
    c = json.loads(m.group(2).replace("'", '"'))
    return {"cell": "legacy_v21/noisy_scan transcripts (ocr_rules_vlm, ocr_rules_book4_vlm)",
            "worlds": int(m.group(1)), **c,
            "complete": c["n_ok"] + c["failed"] == c["n_scans"] and not c["missing"]
            and not c["stale"],
            "scored": "only when complete: run_vlm_ocr_floor.py eval skips an incomplete cell"}


def probes() -> dict:
    p = HERE / "logs" / "quota_probes.jsonl"
    rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
    first_ok = next((r["ts_utc"] for r in rows if r["http"] == 200), None)
    return {"n_probes": len(rows), "first_http_200_ts_utc": first_ok,
            "last": rows[-1] if rows else None}


cells = {c: cell_status(c, *v) for c, v in SCOPE.items()}
vlm = vlm_legacy()
pr = probes()
pidf = HERE / "logs" / "continue.pid"
alive = []
if pidf.exists():
    pid = pidf.read_text().strip()
    cmdl = Path(f"/proc/{pid}/cmdline")
    if cmdl.exists() and b"continuation/continue.py" in cmdl.read_bytes():
        alive = [pid]
all_done = all(c["complete"] for c in cells.values()) and vlm.get("complete")
blocked = bool(pr["last"]) and pr["last"]["http"] != 200
state = ("complete" if all_done else "blocked_on_provider_quota" if blocked
         else "running" if alive else "incomplete_not_running")
out = {
    "artifact": "measurement-continuation status (counts only; no loss, no contrast)",
    "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "git_head": subprocess.run(["git", "rev-parse", "--short", "HEAD"], check=False,
                               capture_output=True, text=True).stdout.strip(),
    "state": state, "orchestrator_pids": alive,
    "missing_episode_total": sum(len(c["missing_episodes"]) for c in cells.values()),
    "agent_cells": cells, "vlm_legacy_noisy": vlm, "quota_probes": pr,
    "not_in_scope_and_still_unrun": NOT_IN_SCOPE,
    "downstream_not_run_here": "scripts/rebuild_v22.sh (merge, analysis, verdicts, tables, paper) "
                               "is not run by this lane; committed tables are the 08:14Z snapshot",
}
(HERE / "STATUS.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
print(state, {c: f"{v['ok_episodes']}/{v['planned_episodes']}" for c, v in cells.items()},
      {k: vlm.get(k) for k in ("n_ok", "n_scans")})
