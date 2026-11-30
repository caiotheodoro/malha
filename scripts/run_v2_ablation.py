"""Phase 4 v2 ablation runner — generate pool, oracle gate, scripted + API arms.

Usage:
  uv run python scripts/run_v2_ablation.py generate   # 30 seeds x 3 noises
  uv run python scripts/run_v2_ablation.py gate       # oracle agreement 100% or die
  uv run python scripts/run_v2_ablation.py scripted   # free arms everywhere
  uv run python scripts/run_v2_ablation.py api --family gemini-flash [--noises clean,mild_scan,noisy_scan]

All output is resume-safe JSONL under results/v2/ — reruns skip completed cells.
Raw findings + defects + receita are stored per episode so build_v2_tables.py
can re-score across the full sensitivity grid (Gate 4: single scoring path).
"""
from __future__ import annotations

import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

from malha.eval.scorer import score
from malha.forge.generator import build_world, emit

ROOT = Path("results/v2")


def load_local_env() -> None:
    """Load .env for unattended runs without printing or overriding shell env."""
    p = Path(".env")
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")


load_local_env()
POOL = ROOT / "pool"
SEEDS = list(range(501, 531))
NOISES = ["clean", "mild_scan", "noisy_scan"]
SCRIPTED_ARMS = ["file_as_is", "flag_everything", "malha_rules", "ocr_rules", "malha_rules_book4", "ocr_rules_book4"]


def world_dir(seed: int, noise: str) -> Path:
    return POOL / noise / f"seed{seed}"


def generate() -> None:
    t0 = time.time()
    n = 0
    for noise in NOISES:
        for seed in SEEDS:
            d = world_dir(seed, noise)
            if (d / "world.json").exists():
                continue
            emit(build_world(seed, defect_classes=None), d, scan_noise=noise)
            n += 1
    print(f"generated {n} worlds in {time.time() - t0:.0f}s")


def gate() -> None:
    """Guard §5.1: oracle recomputation must recover every injected defect in
    every pool world, from artifacts only."""
    from malha.oracle.oracle import agreement, recompute
    bad = []
    total = 0
    for noise in NOISES:
        for seed in SEEDS:
            d = world_dir(seed, noise)
            if not (d / "world.json").exists():
                bad.append((noise, seed, "missing"))
                continue
            findings = recompute((d / "ecd.txt").read_text(),
                                 (d / "efd_contrib.txt").read_text(),
                                 (d / "postings.jsonl").read_text())
            defects = json.loads((d / "defects.json").read_text())
            ocr_texts = {}
            # oracle evidence base: the perfect cache (truth/), never the
            # degraded agent-visible one — the gate judges the WORLD, not the OCR
            ocr_dir = d / "truth" / "ocr_perfect"
            if not ocr_dir.is_dir():
                ocr_dir = d / "docs" / "ocr"
            if ocr_dir.is_dir():
                for jp in ocr_dir.glob("*.json"):
                    ocr_texts[jp.stem] = json.loads(jp.read_text()).get("full_text", "")
            g = agreement(defects, findings, (d / "efd_contrib.txt").read_text(),
                          (d / "postings.jsonl").read_text(), ocr_texts)
            total += 1
            if g["agreement"] != 1.0:
                bad.append((noise, seed, f"agreement {g['agreement']:.2f}"))
    report = {"n_worlds": total, "n_fail": len(bad), "failures": bad}
    (ROOT / "oracle_gate.json").write_text(json.dumps(report, indent=1))
    if bad:
        print(f"ORACLE GATE FAILED: {len(bad)}/{total}")
        for b in bad[:10]:
            print(" ", b)
        sys.exit(1)
    print(f"ORACLE GATE: {total}/{total} worlds 100%")


def _world_ctx(d: Path):
    defects = json.loads((d / "defects.json").read_text())
    manifest = json.loads((d / "world.json").read_text())
    receita = Decimal(manifest["truth_fields"]["receita_bruta"])
    return defects, receita, manifest["world_id"], manifest


def _done_keys(path: Path) -> set:
    if not path.exists():
        return set()
    keys = set()
    for ln in path.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            if "error" not in r:  # errors are retried, never treated as done
                keys.add((r["arm"], r["noise"], r["seed"], r.get("episode", 0)))
    return keys


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def scripted() -> None:
    from malha.eval.arms import run_arm
    out = ROOT / "episodes_scripted.jsonl"
    done = _done_keys(out)
    n = 0
    for noise in NOISES:
        for seed in SEEDS:
            d = world_dir(seed, noise)
            defects, receita, wid, manifest = _world_ctx(d)
            for arm in SCRIPTED_ARMS:
                if (arm, noise, seed, 0) in done:
                    continue
                res = run_arm(arm, d)
                findings = [f.model_dump() if hasattr(f, "model_dump") else f
                            for f in res.findings]
                s = score(defects, findings, receita, "neutral")
                _append(out, {
                    "arm": arm, "noise": noise, "seed": seed, "episode": 0,
                    "world_id": wid, "findings": findings, "defects": defects,
                    "receita_bruta": str(receita),
                    "gen_version": manifest.get("gen_version"),
                    "scan_noise": manifest.get("scan_noise"),
                    "ocr_backend": manifest.get("ocr_backend"),
                    "n_tool_calls": res.n_tool_calls, "n_rejected": 0,
                    "neutral_loss": s["expected_loss_brl"],
                    "tp": s["tp"], "fp": s["fp"], "fn": s["fn"]})
                n += 1
    print(f"scripted: {n} episodes written")


def _one_episode(job: dict) -> dict:
    """Run one API episode — worker fn, threads are IO-bound on the API."""
    from malha.env.env import AuditoriaEnv, AuditoriaEnvV2
    from malha.model.api import make_arm, make_arm_v2
    d = world_dir(job["seed"], job["noise"])
    defects, receita, wid, manifest = _world_ctx(d)
    arm_name = job["arm"]
    # env construction lives inside the runner closure: retry attempts must
    # get a FRESH env — reusing one re-runs reset() on a non-empty ledger and
    # the genesis assertion (correctly) fires. Fresh env per attempt.
    if arm_name.startswith("agent_v1"):
        # v1 architecture contrast: v1 env (voluntary run_check, pagination
        # tools, no ledger) driven by the v1 driver — same underlying model
        family = arm_name.split("+", 1)[1] if "+" in arm_name else "gemini-flash"
        def runner(family=family):
            return make_arm(family).run(
                AuditoriaEnv(d, arm=arm_name),
                ROOT / "traj" / f"{job['seed']}_{job['noise']}_{arm_name}_ep{job['episode']}.jsonl")
    else:
        enforce = not arm_name.startswith("agent_v2_sql")
        def runner(enforce=enforce):
            return make_arm_v2(arm_name).run(
                AuditoriaEnvV2(d, arm=arm_name, enforce_ledger=enforce),
                ROOT / "traj" / f"{job['seed']}_{job['noise']}_{arm_name}_ep{job['episode']}.jsonl")
    t0 = time.time()
    res = None
    err_txt = ""
    for attempt in range(5):
        try:
            res = runner()
            break
        except Exception as e:  # noqa: BLE001 — batch loop must survive transient API failures
            err_txt = str(e)[:300]
            if "429" in err_txt:
                break  # outer batch/orchestrator retries after quota reset; do not burn hours per episode
            if "Connection" in err_txt or "rate" in err_txt.lower():
                time.sleep(min(30 * (2 ** attempt), 240))
                continue
            break
    if res is None:
        return {"arm": arm_name, "noise": job["noise"], "seed": job["seed"],
                "episode": job["episode"], "world_id": wid,
                "gen_version": manifest.get("gen_version"),
                "scan_noise": manifest.get("scan_noise"),
                "ocr_backend": manifest.get("ocr_backend"),
                "error": err_txt}
    s = score(defects, res["findings"], receita, "neutral")
    u = res.get("api_usage") or {}
    return {
        "arm": arm_name, "noise": job["noise"], "seed": job["seed"],
        "episode": job["episode"], "world_id": wid, "findings": res["findings"],
        "defects": defects, "receita_bruta": str(receita),
        "gen_version": manifest.get("gen_version"),
        "scan_noise": manifest.get("scan_noise"),
        "ocr_backend": manifest.get("ocr_backend"),
        "n_tool_calls": res["n_tool_calls"], "n_rejected": res.get("n_rejected", 0),
        "wall_s": round(time.time() - t0, 1),
        "prompt_tokens": u.get("prompt_tokens", 0),
        "completion_tokens": u.get("completion_tokens", 0),
        "neutral_loss": s["expected_loss_brl"],
        "tp": s["tp"], "fp": s["fp"], "fn": s["fn"]}


def api(family: str, noises: list[str], episodes: int = 3, workers: int = 8,
        variants: list[str] | None = None, out_name: str = "episodes_api.jsonl") -> None:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    out = ROOT / out_name
    done = _done_keys(out)
    if variants is None:
        variants = ["agent_v2_sql", "agent_v2_ledger"]
        if "--with-v1" in sys.argv:
            variants.append("agent_v1")
    jobs = []
    for noise in noises:
        for seed in SEEDS:
            for variant in variants:
                # cost control: noise sensitivity measured on ledger/vlm/fixed variants
                if noise != "clean" and variant == "agent_v2_sql":
                    continue
                if variant == "agent_v1" and noise != "clean":
                    continue
                arm_name = f"{variant}+{family}"
                for ep in range(episodes):
                    if (arm_name, noise, seed, ep) not in done:
                        jobs.append({"arm": arm_name, "noise": noise,
                                     "seed": seed, "episode": ep})
    print(f"api: {len(jobs)} episodes to run with {workers} workers")
    lock = __import__("threading").Lock()
    n = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one_episode, j): j for j in jobs}
        for fut in as_completed(futs):
            row = fut.result()
            with lock:
                _append(out, row)
                n += 1
                if "error" in row:
                    print(f"  [{n}/{len(jobs)}] ERROR {row['arm']} {row['noise']} "
                          f"seed{row['seed']}: {row['error'][:80]}")
                else:
                    print(f"  [{n}/{len(jobs)}] {row['arm']} {row['noise']} seed{row['seed']} "
                          f"ep{row['episode']}: loss {row['neutral_loss']} "
                          f"tp{row['tp']} fp{row['fp']} calls{row['n_tool_calls']}")
    print(f"api: {n} episodes written")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "generate"
    if cmd == "generate":
        generate()
    elif cmd == "gate":
        gate()
    elif cmd == "scripted":
        scripted()
    elif cmd == "api":
        fam = "gemini-flash"
        noises = NOISES
        variants = None
        episodes = 3
        out_name = "episodes_api.jsonl"
        args = sys.argv[2:]
        if "--family" in args:
            fam = args[args.index("--family") + 1]
        if "--noises" in args:
            noises = args[args.index("--noises") + 1].split(",")
        if "--variants" in args:
            variants = args[args.index("--variants") + 1].split(",")
        if "--episodes" in args:
            episodes = int(args[args.index("--episodes") + 1])
        if "--out" in args:
            out_name = args[args.index("--out") + 1]
        w = 8
        if "--workers" in args:
            w = int(args[args.index("--workers") + 1])
        api(fam, noises, episodes=episodes, workers=w, variants=variants, out_name=out_name)
