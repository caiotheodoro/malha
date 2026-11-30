"""Multi-seed rollout runner + paired bootstrap intervals.

Intervals resample WORLDS (not findings) — the unit of randomness in the
experiment. Reports carry a 'why' field saying so, per the assay convention.
"""

from __future__ import annotations

import random
from decimal import Decimal
from pathlib import Path

from ..forge.generator import build_world, emit
from .arms import evaluate_world
from .scorer import score


def generate_pool(seeds: list[int], root: Path, year: int = 2025,
                  defect_classes: list[str] | None = None) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    dirs = []
    for s in seeds:
        d = root / f"seed{s}"
        if not (d / "world.json").exists():
            emit(build_world(s, year=year, defect_classes=defect_classes), d)
        dirs.append(d)
    return dirs


def run_arms(world_dirs: list[Path], defects_by_dir: dict[str, list[dict]],
             receita_by_dir: dict[str, Decimal], arms: list[str],
             seed: int = 0, profile: str = "neutral",
             traj_root: Path | None = None, episodes: int = 1) -> list[dict]:
    """API arms run `episodes` times per world (D012: single episodes are not
    estimates). The row carries the per-world mean loss + the episode losses,
    so callers publish spread, not a point draw."""
    rows = []
    for d in world_dirs:
        wname = d.name
        for arm in arms:
            from ..model.api import ARMS as API_ARMS
            if arm.startswith("agent_v2_"):
                from ..env.env import AuditoriaEnvV2
                from ..model.api import make_arm_v2
                ep_scores, ep_calls = [], []
                for ep in range(episodes):
                    env = AuditoriaEnvV2(d, arm=arm,
                                         enforce_ledger=arm.startswith("agent_v2_ledger"))
                    res = make_arm_v2(arm).run(
                        env, traj_root / f"{wname}_{arm}_ep{ep}.jsonl"
                        if traj_root else None)
                    s = score(defects_by_dir[wname], res["findings"],
                              receita_by_dir[wname], profile)
                    ep_scores.append(s)
                    ep_calls.append(res["n_tool_calls"])
                losses = [Decimal(x["expected_loss_brl"]) for x in ep_scores]
                mean_loss = sum(losses) / len(losses)
                rows.append({
                    "arm": arm, "world_id": res["world_id"], "episodes": episodes,
                    "episode_losses": [str(x) for x in losses],
                    "episode_calls": ep_calls,
                    "loss_spread_brl": str(max(losses) - min(losses)),
                    "n_findings": len(res["findings"]),
                    "n_tool_calls": sum(ep_calls) // len(ep_calls),
                    "n_rejected": res.get("n_rejected", 0),
                    "tp": sum(x["tp"] for x in ep_scores) / episodes,
                    "fp": sum(x["fp"] for x in ep_scores) / episodes,
                    "fn": sum(x["fn"] for x in ep_scores) / episodes,
                    "precision": sum(x["precision"] for x in ep_scores) / episodes,
                    "recall": sum(x["recall"] for x in ep_scores) / episodes,
                    "expected_loss_brl": str(mean_loss.quantize(Decimal("0.01"))),
                    "matched_defects": ep_scores[-1]["matched_defects"],
                })
            elif arm in API_ARMS:
                from ..env.env import AuditoriaEnv
                from ..model.api import make_arm
                ep_scores, ep_calls = [], []
                for ep in range(episodes):
                    env = AuditoriaEnv(d, arm=arm)
                    res = make_arm(arm).run(
                        env, traj_root / f"{wname}_{arm}_ep{ep}.jsonl"
                        if traj_root else None)
                    s = score(defects_by_dir[wname], res["findings"],
                              receita_by_dir[wname], profile)
                    ep_scores.append(s)
                    ep_calls.append(res["n_tool_calls"])
                losses = [Decimal(x["expected_loss_brl"]) for x in ep_scores]
                mean_loss = sum(losses) / len(losses)
                rows.append({
                    "arm": arm, "world_id": res["world_id"], "episodes": episodes,
                    "episode_losses": [str(x) for x in losses],
                    "episode_calls": ep_calls,
                    "loss_spread_brl": str(max(losses) - min(losses)),
                    "n_findings": len(res["findings"]),
                    "n_tool_calls": sum(ep_calls) // len(ep_calls),
                    "tp": sum(x["tp"] for x in ep_scores) / episodes,
                    "fp": sum(x["fp"] for x in ep_scores) / episodes,
                    "fn": sum(x["fn"] for x in ep_scores) / episodes,
                    "precision": sum(x["precision"] for x in ep_scores) / episodes,
                    "recall": sum(x["recall"] for x in ep_scores) / episodes,
                    "expected_loss_brl": str(mean_loss.quantize(Decimal("0.01"))),
                    "matched_defects": ep_scores[-1]["matched_defects"],
                })
            else:
                rows.append(evaluate_world(d, defects_by_dir[wname],
                                           receita_by_dir[wname], arm, seed, profile))
    return rows


def paired_bootstrap(rows: list[dict], primary: str, baseline: str,
                     n_resamples: int = 10_000, seed: int = 11) -> dict:
    """Paired bootstrap over worlds: mean loss difference (primary - baseline)
    with a 95% percentile interval."""
    by_world: dict[str, dict[str, Decimal]] = {}
    for r in rows:
        by_world.setdefault(r["world_id"], {})[r["arm"]] = Decimal(r["expected_loss_brl"])
    worlds = [w for w, v in by_world.items() if primary in v and baseline in v]
    if not worlds:
        return {"error": "no paired worlds"}
    diffs = [by_world[w][primary] - by_world[w][baseline] for w in worlds]
    rng = random.Random(seed)
    boots = sorted(
        sum(diffs[i] for i in (rng.randrange(len(diffs)) for _ in diffs)) / len(diffs)
        for _ in range(n_resamples))
    lo, hi = boots[int(0.025 * n_resamples)], boots[int(0.975 * n_resamples)]
    return {
        "primary": primary, "baseline": baseline, "n_worlds": len(worlds),
        "mean_diff_brl": str(sum(diffs) / len(diffs)),
        "ci95_brl": [str(lo), str(hi)],
        "why": "intervals resample worlds, not findings — the world is the "
               "unit of randomness in this experiment",
    }
