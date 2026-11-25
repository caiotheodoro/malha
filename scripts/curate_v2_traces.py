"""Curate verified agent_v2_ledger SFT traces from training seeds 301-450.

A trace is admitted iff ALL hold (pre-reg §8):
  - episode submitted inside budget (not truncated)
  - zero false-positive findings (TPs and correct-negatives only)
  - estimated length <= 3500 tokens (chars/4 proxy with margin)
  - world seeds disjoint from locked test pool 501-530

Usage: uv run python scripts/curate_v2_traces.py [--target 160] [--family gemini-flash]
Output: results/v2/sft_traces.jsonl + results/v2/curation_report.json
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

from malha.env.env import AuditoriaEnvV2
from malha.eval.scorer import score
from malha.forge.generator import build_world, emit
from malha.model.api import make_arm_v2

ROOT = Path("results/v2")
TRAIN_POOL = ROOT / "train_pool"
TRAIN_SEEDS = list(range(301, 451))
OUT = ROOT / "sft_traces.jsonl"
REPORT = ROOT / "curation_report.json"


def token_est(messages: list[dict]) -> int:
    """chars/4 upper-ish proxy — gate with margin, exact counts measured in-kernel."""
    return sum(len(str(m.get("content") or "")) for m in messages) // 4


def main(target: int = 160, family: str = "gemini-flash") -> None:
    admitted = rejected = 0
    stats = {"admitted": 0, "rejected_fp": 0, "rejected_len": 0,
             "rejected_unsubmitted": 0, "clean_negatives": 0, "episodes": 0}
    done_seeds = set()
    if OUT.exists():
        for ln in OUT.read_text().splitlines():
            if ln.strip():
                done_seeds.add(json.loads(ln)["seed"])
    for seed in TRAIN_SEEDS:
        if admitted >= target:
            break
        if seed in done_seeds:
            admitted += 1  # count prior admissions toward target
            continue
        d = TRAIN_POOL / f"seed{seed}"
        if not (d / "world.json").exists():
            emit(build_world(seed, defect_classes=None), d, scan_noise="clean")
        defects = json.loads((d / "defects.json").read_text())
        manifest = json.loads((d / "world.json").read_text())
        receita = Decimal(manifest["truth_fields"]["receita_bruta"])
        arm_name = f"agent_v2_ledger+{family}"
        env = AuditoriaEnvV2(d, arm=arm_name, enforce_ledger=True)
        traj_base = ROOT / "train_traj" / f"seed{seed}"
        try:
            res = make_arm_v2(arm_name).run(env, traj_base.with_suffix(".jsonl"))
        except Exception as e:  # noqa: BLE001 — batch loop must survive transient API failures
            print(f"seed{seed}: api error {str(e)[:80]}")
            continue
        stats["episodes"] += 1
        s = score(defects, res["findings"], receita, "neutral")
        msg_path = traj_base.with_suffix(".messages.json")
        if not msg_path.exists():
            continue
        messages = json.loads(msg_path.read_text())["messages"]
        est = token_est(messages)
        if not res.get("submitted"):
            stats["rejected_unsubmitted"] += 1
            print(f"seed{seed}: rejected (unsubmitted)")
            continue
        if s["fp"] > 0:
            stats["rejected_fp"] += 1
            rejected += 1
            print(f"seed{seed}: rejected ({s['fp']} fp)")
            continue
        if est > 3500:
            stats["rejected_len"] += 1
            print(f"seed{seed}: rejected (~{est} tokens)")
            continue
        if not defects:
            stats["clean_negatives"] += 1
        row = {"seed": seed, "messages": messages, "n_defects": len(defects),
               "n_findings": len(res["findings"]), "recall": s["recall"],
               "est_tokens": est, "noise": "clean", "family": family}
        with OUT.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        admitted += 1
        print(f"seed{seed}: ADMITTED recall={s['recall']:.2f} ~{est}tok "
              f"({admitted}/{target})")
    stats["admitted"] = admitted
    REPORT.write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    fam = "gemini-flash"
    tgt = 160
    args = sys.argv[1:]
    if "--family" in args:
        fam = args[args.index("--family") + 1]
    if "--target" in args:
        tgt = int(args[args.index("--target") + 1])
    main(tgt, fam)
