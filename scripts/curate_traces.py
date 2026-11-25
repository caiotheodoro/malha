"""Curate an SFT trace dataset:

  rules_trace on a fresh world pool  +  winning ApiArm trajectories
  -> data/traces.jsonl (+ manifest with per-source counts).

Usage:
  uv run python scripts/curate_traces.py --seeds 201,202,203 --traj-dir results/trajectories
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from malha.forge.generator import build_world, emit
from malha.model.train.traces import rules_trace, trajectory_to_messages

SUBS = ["transitoria_parking", "expense_personal_mixed",
        "cutoff_violation", "pis_cofins_ineligible_credit"]
RULES = ["unbalanced_entry", "unrecorded_nfe", "participant_master_break"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="201,202,203,204,205")
    ap.add_argument("--traj-dir", type=Path, default=Path("results/trajectories"))
    ap.add_argument("--out", type=Path, default=Path("data/traces.jsonl"))
    ap.add_argument("--world-root", type=Path, default=Path("worlds/sft"))
    args = ap.parse_args()

    args.world_root.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    manifest = {"rules": 0, "api_perfect": 0, "api_skipped": 0}
    lines = []

    for i, s in enumerate(int(x) for x in args.seeds.split(",")):
        wdir = args.world_root / f"seed{s}"
        if not (wdir / "world.json").exists():
            emit(build_world(s, defect_classes=[RULES[i % 3]]), wdir)
        tr = rules_trace(wdir)
        lines.append(json.dumps(tr, ensure_ascii=False))
        manifest["rules"] += 1

    # ApiArm trajectories: keep only episodes whose score card says perfect.
    # The k-episode runner writes per-episode losses in the report; read them.
    for report in Path("results").glob("rollout_*.json"):
        r = json.loads(report.read_text())
        for row in r.get("rows", []):
            losses = row.get("episode_losses")
            if losses is None or row.get("arm", "") not in (
                    "gemini-flash", "gemini-pro", "gemini-hydrogen", "deepseek", "deepseek-flash"):
                continue
            wname = f"seed{row['world_id'].rsplit('-', 1)[-1].lstrip('0')}"
            for ep, loss in enumerate(losses):
                if loss != "0.00":
                    manifest["api_skipped"] += 1
                    continue
                tp = args.traj_dir / f"{wname}_{row['arm']}_ep{ep}.jsonl"
                wdir = next((p for p in Path("results").rglob(wname)
                             if (p / "world.json").exists()), None)
                if not tp.exists() or wdir is None:
                    manifest["api_skipped"] += 1
                    continue
                m = trajectory_to_messages(tp, wdir)
                if m:
                    lines.append(json.dumps(m, ensure_ascii=False))
                    manifest["api_perfect"] += 1

    args.out.write_text("\n".join(lines) + "\n")
    print(json.dumps({"out": str(args.out), "n_traces": len(lines), **manifest}))


if __name__ == "__main__":
    main()
