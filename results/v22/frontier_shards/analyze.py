#!/usr/bin/env python3
"""Readings fixed in SPEC.md, computed from shard rows only. Read-only on other lanes' files.
Usage: .venv/bin/python results/v22/frontier_shards/analyze.py  -> writes analysis.json beside this file."""
import glob, hashlib, json, random
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
V22 = HERE.parent
N_BOOT, BOOT_SEED = 10_000, 11
SEEDS = list(range(601, 661))[0::2]


def rows(pattern):
    out, files = [], sorted(glob.glob(str(pattern)))
    for f in files:
        if f.endswith(".runs.jsonl"):
            continue
        for ln in Path(f).read_text().splitlines():
            if ln.strip():
                out.append(json.loads(ln))
    return out, [{"path": str(Path(f).relative_to(V22.parent.parent)),
                  "sha256": hashlib.sha256(Path(f).read_bytes()).hexdigest()}
                 for f in files if not f.endswith(".runs.jsonl")]


def cell(rs, arm):
    """seed -> successful row (noisy_scan, episode 0, restricted to the 30 lane seeds)."""
    out = {}
    for r in rs:
        if (r.get("arm") == arm and r.get("noise") == "noisy_scan" and r.get("seed") in SEEDS
                and not r.get("error_kind") and r.get("neutral_loss") is not None
                and r.get("episode", 0) == 0):
            out.setdefault(r["seed"], r)
    return out


def summary(c):
    if not c:
        return {"n_worlds": 0}
    n = len(c)
    loss = [Decimal(r["neutral_loss"]) for r in c.values()]
    tp = sum(r["tp"] for r in c.values()); fp = sum(r["fp"] for r in c.values())
    fn = sum(r["fn"] for r in c.values())
    return {"n_worlds": n, "mean_neutral_loss": str((sum(loss) / n).quantize(Decimal("0.01"))),
            "tp": tp, "fp": fp, "fn": fn, "fp_per_episode": round(fp / n, 4),
            "recall_pooled": round(tp / (tp + fn), 4) if tp + fn else None,
            "worlds_with_fp": sum(1 for r in c.values() if r["fp"] > 0),
            "mean_tool_calls": round(sum(r.get("n_tool_calls") or 0 for r in c.values()) / n, 2),
            "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in c.values()),
            "completion_tokens": sum(r.get("completion_tokens") or 0 for r in c.values()),
            "missing_seeds": [s for s in SEEDS if s not in c]}


def paired(a, b, f=lambda r: float(Decimal(r["neutral_loss"]))):
    """mean over shared worlds of f(a) - f(b); percentile bootstrap over worlds."""
    seeds = sorted(set(a) & set(b))
    if not seeds:
        return {"n_paired": 0}
    d = [f(a[s]) - f(b[s]) for s in seeds]
    rng = random.Random(BOOT_SEED)
    n = len(d)
    means = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(N_BOOT))
    return {"n_paired": n, "mean_diff": round(sum(d) / n, 2),
            "ci95": [round(means[int(0.025 * N_BOOT)], 2), round(means[int(0.975 * N_BOOT) - 1], 2)],
            "worlds_a_gt_b": sum(x > 0 for x in d), "worlds_a_lt_b": sum(x < 0 for x in d),
            "complete": n >= 27}


fr, fr_files = rows(HERE / "v22/noisy_scan/*/shard-00-of-02.jsonl")
fl, fl_files = rows(V22 / "floor_shards/inworld/v22/noisy_scan/*.jsonl")
gl, gl_files = rows(V22 / "glm_agent_shards/v22/noisy_scan/agent_v2_fixed+glm-flash/*.jsonl")

led, sql = cell(fr, "agent_v2_ledger+deepseek"), cell(fr, "agent_v2_sql+deepseek")
book4, rules = cell(fl, "ocr_rules_book4"), cell(fl, "malha_rules")
glm = cell(gl, "agent_v2_fixed+glm-flash")
errors = {}
for r in fr:
    if r.get("error_kind"):
        errors.setdefault(r["arm"], {}).setdefault(r["error_kind"], []).append(r["seed"])

out = {
    "status": "exploratory, post hoc w.r.t. prereg-v3; see SPEC.md",
    "spec_sha256": hashlib.sha256((HERE / "SPEC.md").read_bytes()).hexdigest(),
    "seeds": SEEDS, "bootstrap": {"n": N_BOOT, "seed": BOOT_SEED, "interval": "percentile"},
    "inputs": fr_files + fl_files + gl_files,
    "error_rows": errors,
    "cells": {"agent_v2_ledger+deepseek": summary(led), "agent_v2_sql+deepseek": summary(sql),
              "ocr_rules_book4": summary(book4), "malha_rules": summary(rules),
              "agent_v2_fixed+glm-flash": summary(glm)},
    "F1_book4_minus_ledger_deepseek": paired(book4, led),
    "F2_glmflash_fixed_minus_ledger_deepseek": paired(glm, led),
    "context_malha_rules_minus_ledger_deepseek": paired(rules, led),
    "H2v2_sql_minus_ledger_loss": paired(sql, led),
    "H2v2_sql_minus_ledger_fp": paired(sql, led, lambda r: float(r["fp"])),
}
s, l = out["cells"]["agent_v2_sql+deepseek"], out["cells"]["agent_v2_ledger+deepseek"]
h2 = {"gate_fp_per_episode_sql": s.get("fp_per_episode"),
      "gate_met": bool(s.get("n_worlds")) and s["fp_per_episode"] >= 1.0}
if s.get("n_worlds") and l.get("n_worlds"):
    shared = sorted(set(sql) & set(led))
    fps, fpl = sum(sql[x]["fp"] for x in shared), sum(led[x]["fp"] for x in shared)
    rec = lambda c: (sum(c[x]["tp"] for x in shared) /
                     max(1, sum(c[x]["tp"] + c[x]["fn"] for x in shared)))
    h2.update({"n_paired": len(shared), "fp_sql": fps, "fp_ledger": fpl,
               "fp_reduction": round(1 - fpl / fps, 4) if fps else None,
               "recall_sql": round(rec(sql), 4), "recall_ledger": round(rec(led), 4),
               "recall_drop": round(rec(sql) - rec(led), 4)})
    if len(shared) < 27:
        h2["reading"] = "incomplete: fewer than 27 paired worlds; no reading"
    elif not h2["gate_met"]:
        h2["reading"] = "gate not met: model does not over-flag here; H2 (prereg-v2) remains untested"
    else:
        ok = h2["fp_reduction"] is not None and h2["fp_reduction"] >= 0.80 and h2["recall_drop"] <= 0.05
        h2["reading"] = "H2 criteria met (exploratory)" if ok else "H2 criteria not met (exploratory)"
else:
    h2["reading"] = "not run / incomplete"
out["H2v2_probe"] = h2
(HERE / "analysis.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps({k: v for k, v in out.items() if k not in ("inputs", "seeds")}, indent=1))
