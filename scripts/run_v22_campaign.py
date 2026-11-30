"""v2.2 campaign orchestrator — plan, launch and audit parallel runner lanes.

A campaign is a list of LANES. A lane is (pool, noise, arm, shard i/n) and
owns exactly one episodes file:

    <root>/shards/<pool>/<noise>/<arm>/shard-<ii>-of-<nn>.jsonl

so concurrent lanes can never collide, and a relaunch resumes each lane from
its own file (completed cells skipped, error rows retried). Lanes are executed
by `scripts/run_v2_ablation.py`, one subprocess per lane.

Usage:
  uv run python scripts/run_v22_campaign.py plan                 # print the lane plan (JSON)
  uv run python scripts/run_v22_campaign.py run --max-parallel 6 # launch / resume
  uv run python scripts/run_v22_campaign.py run --only 'v22/noisy_scan/agent_v2_vlm_book4'
  uv run python scripts/run_v22_campaign.py status               # done / error / pending per lane

  --config campaign.json   replace the built-in DEFAULT_CAMPAIGN
  --set key=value          override a top-level/pool field, e.g.
                           --set pools.v22.pool_root=/data/v22/pool

Nothing here reads or prints credentials: lanes inherit the environment.
The default campaign is CONFIGURATION (which lanes exist), not a result; the
confirmatory arm list and k must match PRE-REGISTRATION-V3.md once frozen.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUNNER = REPO / "scripts" / "run_v2_ablation.py"


def _runner_mod():
    s = importlib.util.spec_from_file_location("_malha_run_v2_ablation", RUNNER)
    mod = importlib.util.module_from_spec(s)
    sys.modules[s.name] = mod  # dataclasses needs the module registered
    s.loader.exec_module(mod)
    return mod


R = _runner_mod()

HYBRID_ARM = "agent_v2_vlm_book4+glm-flash"

# ---------------------------------------------------------------------------
# Built-in campaign. Pool roots / seed ranges follow the overnight brief
# (confirmatory v2.2: seeds 601-660; subtle slice: 701-730; legacy locked
# pool: 501-530). Pool roots follow scripts/generate_v22_pool.py
# (results/v22/pool/<slice>/<noise>/seed<N>); the generator lane owns them —
# override with --set pools.<name>.pool_root=... if it differs.
# ---------------------------------------------------------------------------
DEFAULT_CAMPAIGN: dict = {
    "name": "v22",
    "root": "results/v22",
    "pools": {
        "v22": {"pool_root": "results/v22/pool/confirmatory", "seeds": "601-660",
                "expect_gen_version": "2.2", "expect_ocr_backend": "tesseract"},
        "v22_subtle": {"pool_root": "results/v22/pool/subtle", "seeds": "701-730",
                       "expect_gen_version": "2.2", "expect_ocr_backend": "tesseract"},
        "legacy_v2": {"pool_root": "results/v2/pool", "seeds": "501-530",
                      "expect_gen_version": None},
    },
    "lanes": [
        # --- confirmatory pool, noisy_scan: floors (free) ---
        {"pool": "v22", "kind": "scripted", "noises": ["noisy_scan"],
         "arms": ["file_as_is", "flag_everything", "malha_rules", "ocr_rules",
                  "malha_rules_book4", "ocr_rules_book4"], "workers": 4, "name": "floors"},
        # floors-lane arms: error rows (retriable) until that lane lands them
        {"pool": "v22", "kind": "scripted", "noises": ["noisy_scan"],
         "arms": ["ocr_rules_book4_deskew"], "workers": 4, "optional": True},
        {"pool": "v22", "kind": "scripted", "noises": ["noisy_scan"],
         "arms": ["ocr_rules_book4_vlm"], "workers": 2, "optional": True,
         "ocr_cache_root": "results/v22/vlm_ocr"},
        # --- confirmatory pool, noisy_scan: API arms, n=60 k=1 ---
        {"pool": "v22", "kind": "api", "noises": ["noisy_scan"], "family": "glm-flash",
         "variant": "agent_v2_fixed", "episodes": 1, "shards": 4, "workers": 3},
        {"pool": "v22", "kind": "api", "noises": ["noisy_scan"], "family": "glm-flash",
         "variant": "agent_v2_vlm", "episodes": 1, "shards": 4, "workers": 3},
        {"pool": "v22", "kind": "api", "noises": ["noisy_scan"], "family": "glm-flash",
         "variant": "agent_v2_vlm_book4", "episodes": 1, "shards": 4, "workers": 3},
        # --- PRE-REGISTRATION-V3 §3: floors on the other regimes (free) and the
        # clean cells H5 needs (text agent on both slices) ---
        {"pool": "v22", "kind": "scripted", "noises": ["clean", "mild_scan"],
         "arms": ["file_as_is", "flag_everything", "malha_rules", "ocr_rules",
                  "malha_rules_book4", "ocr_rules_book4"], "workers": 4,
         "name": "floors-clean-mild"},
        {"pool": "v22", "kind": "api", "noises": ["clean"], "family": "glm-flash",
         "variant": "agent_v2_fixed", "episodes": 1, "shards": 4, "workers": 3},
        {"pool": "v22_subtle", "kind": "scripted", "noises": ["clean", "mild_scan"],
         "arms": ["file_as_is", "flag_everything", "malha_rules", "ocr_rules",
                  "malha_rules_book4", "ocr_rules_book4"], "workers": 4,
         "name": "floors-clean-mild"},
        {"pool": "v22_subtle", "kind": "api", "noises": ["clean"],
         "family": "glm-flash", "variant": "agent_v2_fixed", "episodes": 1,
         "shards": 2, "workers": 3},
        # --- subtle (non-keyword) slice, n=30 k=1 ---
        {"pool": "v22_subtle", "kind": "scripted", "noises": ["noisy_scan"],
         "arms": ["file_as_is", "flag_everything", "malha_rules", "ocr_rules",
                  "malha_rules_book4", "ocr_rules_book4"], "workers": 4, "name": "floors"},
        {"pool": "v22_subtle", "kind": "api", "noises": ["noisy_scan"],
         "family": "glm-flash", "variant": "agent_v2_fixed", "episodes": 1,
         "shards": 2, "workers": 3},
        {"pool": "v22_subtle", "kind": "api", "noises": ["noisy_scan"],
         "family": "glm-flash", "variant": "agent_v2_vlm", "episodes": 1,
         "shards": 2, "workers": 3},
        {"pool": "v22_subtle", "kind": "api", "noises": ["noisy_scan"],
         "family": "glm-flash", "variant": "agent_v2_vlm_book4", "episodes": 1,
         "shards": 2, "workers": 3},
        # --- legacy locked pool: hybrid arm only (k matches the v2.1 cells) ---
        {"pool": "legacy_v2", "kind": "api", "noises": ["noisy_scan"],
         "family": "glm-flash", "variant": "agent_v2_vlm_book4", "episodes": 3,
         "shards": 3, "workers": 3},
    ],
}


def slug(arm: str) -> str:
    """Filesystem-safe arm directory name; '+' is kept (already used in traj names)."""
    return re.sub(r"[^A-Za-z0-9_.+-]", "_", arm)


def apply_overrides(camp: dict, sets: list[str]) -> dict:
    camp = copy.deepcopy(camp)
    for item in sets or []:
        key, _, val = item.partition("=")
        node = camp
        parts = key.split(".")
        for p in parts[:-1]:
            node = node[p]
        try:
            node[parts[-1]] = json.loads(val)
        except json.JSONDecodeError:
            node[parts[-1]] = val
    return camp


def load_campaign(config: str | None, sets: list[str] | None = None) -> dict:
    camp = json.loads(Path(config).read_text()) if config else DEFAULT_CAMPAIGN
    return apply_overrides(camp, sets or [])


def expand(camp: dict) -> list[dict]:
    """Campaign -> concrete lane list, deterministic order, unique outputs."""
    root = Path(camp["root"])
    lanes: list[dict] = []
    for spec in camp["lanes"]:
        pool = camp["pools"][spec["pool"]]
        seeds = R.parse_seeds(str(spec.get("seeds") or pool["seeds"]))
        n_shards = int(spec.get("shards", 1))
        if spec["kind"] == "scripted":
            # a multi-arm scripted lane shares one file; give it a "name"
            arms = spec["arms"]
            arm_dir = "scripted-" + slug(spec.get("name") or "-".join(arms))[:100]
        else:
            arms = [f"{spec['variant']}+{spec['family']}"]
            arm_dir = slug(arms[0])
        for noise in spec["noises"]:
            for i in range(n_shards):
                lane_id = f"{spec['pool']}/{noise}/{arm_dir}/shard-{i:02d}-of-{n_shards:02d}"
                out = root / "shards" / f"{lane_id}.jsonl"
                lane_seeds = R.shard_seeds(seeds, (i, n_shards))
                lane = {
                    "id": lane_id, "kind": spec["kind"], "pool": spec["pool"],
                    "pool_root": pool["pool_root"], "noise": noise, "arms": arms,
                    "seeds": lane_seeds, "seed_spec": ",".join(map(str, seeds)),
                    "shard": f"{i}/{n_shards}",
                    "episodes": int(spec.get("episodes", 1)) if spec["kind"] == "api" else 1,
                    "expect_gen_version": pool.get("expect_gen_version"),
                    "expect_ocr_backend": pool.get("expect_ocr_backend"),
                    "optional": bool(spec.get("optional", False)),
                    "out": str(out), "log": str(root / "logs" / f"{lane_id}.log"),
                    "workers": int(spec.get("workers", 2)),
                }
                for k in ("family", "variant", "prepass", "env_factory", "arm_factory",
                          "ocr_cache_root", "passes", "all_noises"):
                    if spec.get(k) is not None:
                        lane[k] = spec[k]
                lanes.append(lane)
    outs = [ln["out"] for ln in lanes]
    dup = sorted({o for o in outs if outs.count(o) > 1})
    if dup:
        raise ValueError(f"campaign has colliding lane outputs: {dup}")
    return lanes


def lane_argv(lane: dict, extra: list[str] | None = None) -> list[str]:
    argv = [sys.executable, "-u", str(RUNNER), lane["kind"],
            "--pool-root", lane["pool_root"], "--pool-label", lane["pool"],
            "--seeds", lane["seed_spec"], "--shard", lane["shard"],
            "--noises", lane["noise"], "--out", lane["out"],
            "--workers", str(lane["workers"])]
    if lane.get("expect_gen_version"):
        argv += ["--expect-gen-version", str(lane["expect_gen_version"])]
    if lane.get("expect_ocr_backend"):
        argv += ["--expect-ocr-backend", str(lane["expect_ocr_backend"])]
    if lane["kind"] == "scripted":
        argv += ["--arms", ",".join(lane["arms"])]
        if lane.get("ocr_cache_root"):
            argv += ["--ocr-cache-root", lane["ocr_cache_root"]]
    else:
        argv += ["--family", lane["family"], "--variants", lane["variant"],
                 "--episodes", str(lane["episodes"]), "--all-noises"]
        for k, flag in (("prepass", "--prepass"), ("env_factory", "--env-factory"),
                        ("arm_factory", "--arm-factory"), ("passes", "--passes")):
            if lane.get(k) is not None:
                argv += [flag, str(lane[k])]
    return argv + list(extra or [])


def expected_keys(lane: dict) -> list[tuple]:
    return [(arm, lane["noise"], seed, ep)
            for seed in lane["seeds"] for arm in lane["arms"]
            for ep in range(lane["episodes"])]


def lane_status(lane: dict) -> dict:
    rows, corrupt = R.read_rows(Path(lane["out"]))
    expected = set(expected_keys(lane))
    ok = {R.row_key(r) for r in rows if "error" not in r}
    last_err: dict[tuple, dict] = {}
    for r in rows:
        if "error" in r and R.row_key(r) not in ok:
            last_err[R.row_key(r)] = r
    kinds: dict[str, int] = {}
    for r in last_err.values():
        k = r.get("error_kind", "unknown")
        kinds[k] = kinds.get(k, 0) + 1
    n_ok = len(ok & expected)
    n_err = len(set(last_err) & expected)
    cost = sum(float(r.get("cost_usd") or 0.0) for r in rows if "error" not in r)
    return {"id": lane["id"], "expected": len(expected), "ok": n_ok, "error": n_err,
            "pending": len(expected) - n_ok - n_err, "unexpected": len(ok - expected),
            "corrupt_lines": corrupt, "error_kinds": dict(sorted(kinds.items())),
            "complete": n_ok == len(expected), "optional": lane["optional"],
            "cost_usd": round(cost, 4), "out": lane["out"]}


def _select(lanes: list[dict], only: str | None, kind: str | None) -> list[dict]:
    if only:
        rx = re.compile(only)
        lanes = [ln for ln in lanes if rx.search(ln["id"])]
    if kind:
        lanes = [ln for ln in lanes if ln["kind"] == kind]
    return lanes


def cmd_plan(camp: dict, args) -> int:
    lanes = _select(expand(camp), args.only, args.kind)
    plan = [{**{k: ln[k] for k in ("id", "kind", "pool", "pool_root", "noise", "arms",
                                   "shard", "episodes", "out", "log", "optional")},
             "n_seeds": len(ln["seeds"]), "n_cells": len(expected_keys(ln)),
             "argv": lane_argv(ln)[2:]} for ln in lanes]
    print(json.dumps({"campaign": camp["name"], "root": camp["root"],
                      "n_lanes": len(plan), "n_cells": sum(p["n_cells"] for p in plan),
                      "lanes": plan}, indent=1))
    return 0


def write_status(camp: dict, lanes: list[dict]) -> dict:
    st = [lane_status(ln) for ln in lanes]
    tot = {k: sum(s[k] for s in st) for k in ("expected", "ok", "error", "pending")}
    report = {"campaign": camp["name"], "root": camp["root"],
              "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "totals": {**tot, "cost_usd": round(sum(s["cost_usd"] for s in st), 4)},
              "complete": all(s["complete"] for s in st if not s["optional"]),
              "lanes": st}
    out = Path(camp["root"]) / "campaign_status.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, indent=1))
    tmp.replace(out)
    return report


def cmd_status(camp: dict, args) -> int:
    report = write_status(camp, _select(expand(camp), args.only, args.kind))
    for s in report["lanes"]:
        flag = "DONE" if s["complete"] else ("opt " if s["optional"] else "    ")
        print(f"{flag} {s['ok']:>4}/{s['expected']:<4} err {s['error']:<3} "
              f"pend {s['pending']:<4} {s['id']} {s['error_kinds'] or ''}")
    t = report["totals"]
    print(f"TOTAL ok {t['ok']}/{t['expected']} error {t['error']} pending {t['pending']} "
          f"cost_usd {t['cost_usd']} complete={report['complete']}")
    return 0 if report["complete"] else R.EXIT_ERRORS_REMAIN


def cmd_run(camp: dict, args) -> int:
    lanes = _select(expand(camp), args.only, args.kind)
    todo = [ln for ln in lanes if not lane_status(ln)["complete"]]
    print(f"campaign {camp['name']}: {len(lanes)} lanes, {len(todo)} incomplete, "
          f"max_parallel={args.max_parallel}")
    if args.dry_run:
        for ln in todo:
            print(" ", " ".join(lane_argv(ln)[2:]))
        return 0
    queue = [(ln, 0) for ln in todo]          # (lane, attempt)
    running: list[tuple[dict, int, subprocess.Popen, object]] = []
    not_before: dict[str, float] = {}
    results: dict[str, int] = {}
    while queue or running:
        now = time.time()
        # launch
        i = 0
        while i < len(queue) and len(running) < args.max_parallel:
            ln, attempt = queue[i]
            if not_before.get(ln["id"], 0) > now:
                i += 1
                continue
            queue.pop(i)
            log = Path(ln["log"])
            log.parent.mkdir(parents=True, exist_ok=True)
            fh = log.open("a")
            fh.write(f"\n=== {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                     f"attempt {attempt + 1} ===\n")
            fh.flush()
            proc = subprocess.Popen(lane_argv(ln), cwd=REPO, stdout=fh,
                                    stderr=subprocess.STDOUT)
            running.append((ln, attempt, proc, fh))
            print(f"  start  {ln['id']} (pid {proc.pid}, attempt {attempt + 1})", flush=True)
        # reap
        still = []
        for ln, attempt, proc, fh in running:
            rc = proc.poll()
            if rc is None:
                still.append((ln, attempt, proc, fh))
                continue
            fh.close()
            results[ln["id"]] = rc
            st = lane_status(ln)
            print(f"  exit {rc:<3} {ln['id']}: ok {st['ok']}/{st['expected']} "
                  f"err {st['error']} {st['error_kinds'] or ''}", flush=True)
            retriable = rc in (R.EXIT_QUOTA, R.EXIT_ERRORS_REMAIN) and not st["complete"]
            # interface/world-missing errors do not heal by waiting a minute:
            # leave them for the next `run` once the owning lane has landed
            healable = set(st["error_kinds"]) - {"interface_missing", "world_missing",
                                                 "provenance_mismatch",
                                                 "ocr_cache_incomplete"}
            if retriable and (healable or st["pending"]) and attempt + 1 < args.lane_retries:
                wait = args.quota_backoff if rc == R.EXIT_QUOTA else args.error_backoff
                not_before[ln["id"]] = time.time() + wait
                queue.append((ln, attempt + 1))
                print(f"  requeue {ln['id']} in {wait:.0f}s", flush=True)
            write_status(camp, lanes)
        running = still
        if queue or running:
            time.sleep(args.poll)
    report = write_status(camp, lanes)
    t = report["totals"]
    print(f"campaign {camp['name']}: ok {t['ok']}/{t['expected']} error {t['error']} "
          f"pending {t['pending']} complete={report['complete']} "
          f"-> {Path(camp['root']) / 'campaign_status.json'}")
    return 0 if report["complete"] else R.EXIT_ERRORS_REMAIN


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["plan", "run", "status"])
    ap.add_argument("--config", default=None)
    ap.add_argument("--set", action="append", default=[], dest="sets")
    ap.add_argument("--only", default=None, help="regex on lane id")
    ap.add_argument("--kind", default=None, choices=["scripted", "api"])
    ap.add_argument("--max-parallel", type=int, default=6)
    ap.add_argument("--lane-retries", type=int, default=4)
    ap.add_argument("--quota-backoff", type=float, default=900.0)
    ap.add_argument("--error-backoff", type=float, default=60.0)
    ap.add_argument("--poll", type=float, default=5.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    camp = load_campaign(args.config, args.sets)
    return {"plan": cmd_plan, "run": cmd_run, "status": cmd_status}[args.cmd](camp, args)


if __name__ == "__main__":
    sys.exit(main())
