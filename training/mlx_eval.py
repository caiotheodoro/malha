"""8B evaluation on locked test seeds 501-530 (pre-reg H4).

Runs base Qwen3-8B and the SFT adapter through the v2 environment on the
locked pool, scores with the canonical scorer, and compares against the
scripted floor. The arm names match the pre-registered matrix:
qwen3-8b-base / qwen3-8b-v2-sft (+grpo later).

  uv run python -u training/mlx_eval.py --variant sft [--seeds 501-510] [--noise clean]
  uv run python -u training/mlx_eval.py --variant base

Episodes are resumable per (variant, noise, seed): rows append to
results/v2/episodes_8b.jsonl and existing keys are skipped.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.model.api import SYSTEM_V2, TOOLS_V2

TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
OUT = Path("results/v2/episodes_8b.jsonl")


def _format_prompt(tok, messages: list[dict], use_tools: bool) -> str:
    kw: dict = {"tokenize": False, "add_generation_prompt": True}
    if use_tools:
        kw["tools"] = TOOLS_V2
    try:
        return tok.apply_chat_template(messages, enable_thinking=False, **kw)
    except TypeError:
        return tok.apply_chat_template(messages, **kw)


def run_episode(model, tok, seed: int, noise: str, variant: str,
                max_turns: int = 25, use_tools: bool = True) -> dict:
    world = f"results/v2/pool/{noise}/seed{seed}"
    env = AuditoriaEnvV2(world, arm=variant, enforce_ledger=True)
    obs = env.reset()
    brief = (f"{obs['instruction']}\n\n"
             f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
    messages = [{"role": "system", "content": SYSTEM_V2},
                {"role": "user", "content": brief}]
    from mlx_lm.generate import generate
    wellformed = turns = 0
    t0 = time.time()
    for _ in range(max_turns):
        prompt = _format_prompt(tok, messages, use_tools=use_tools)
        out = generate(model, tok, prompt=prompt, max_tokens=700, verbose=False)
        turns += 1
        m = TOOL_RE.search("<tool_call>" + out)
        messages.append({"role": "assistant", "content": out})
        if not m:
            continue
        wellformed += 1
        try:
            call = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        ob = env.step(Action(kind=call.get("name", ""), args=call.get("arguments", {})))
        messages.append({"role": "tool", "content": ob.result[:2000]})
        if env.done:
            break
    if not env.done:
        env.step(Action(kind="submit"))
    res = env.result().model_dump()
    defects = json.loads(Path(world, "defects.json").read_text())
    manifest = json.loads(Path(world, "world.json").read_text())
    receita = Decimal(manifest["truth_fields"]["receita_bruta"])
    s = score(defects, res["findings"], receita, "neutral")
    return {"arm": variant, "noise": noise, "seed": seed,
            "findings": res["findings"], "defects": defects,
            "receita_bruta": str(receita),
            "wellformed": wellformed, "turns": turns, "use_tools": use_tools,
            "n_tool_calls": res["n_tool_calls"], "n_rejected": res.get("n_rejected", 0),
            "wall_s": round(time.time() - t0, 1),
            "neutral_loss": s["expected_loss_brl"],
            "tp": s["tp"], "fp": s["fp"], "fn": s["fn"], "redundant": s.get("redundant", 0)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="sft", choices=["sft", "base", "grpo"])
    ap.add_argument("--noise", default="clean")
    ap.add_argument("--seeds", default="501-530")
    ap.add_argument("--adapter", default="training/mlx_adapter")
    tools = ap.add_mutually_exclusive_group()
    tools.add_argument("--use-tools", action="store_true", default=None)
    tools.add_argument("--no-use-tools", action="store_false", dest="use_tools")
    args = ap.parse_args()
    lo, hi = (int(x) for x in args.seeds.split("-"))
    seeds = list(range(lo, hi + 1))

    done = set()
    if OUT.exists():
        for ln in OUT.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                done.add((r["arm"], r["noise"], r["seed"]))
    variant = f"qwen3-8b-v2-{args.variant}" if args.variant != "base" else "qwen3-8b-base"
    if args.use_tools is None:
        use_tools = args.variant in ("base", "grpo")
        print("WARNING: historical asymmetric default in use — SFT uses no tools while base/GRPO do. "
              "Pass --use-tools or --no-use-tools explicitly for future comparable runs.", file=sys.stderr)
    else:
        use_tools = args.use_tools

    from mlx_lm import load
    kw = {"adapter_path": args.adapter} if args.variant != "base" else {}
    model, tok = load("mlx-community/Qwen3-8B-4bit", **kw)

    with OUT.open("a") as fh:
        for seed in seeds:
            if (variant, args.noise, seed) in done:
                continue
            try:
                row = run_episode(model, tok, seed, args.noise, variant,
                                  use_tools=use_tools)
            except Exception as e:  # noqa: BLE001 — batch loop survives transient failures
                row = {"arm": variant, "noise": args.noise, "seed": seed,
                       "error": str(e)[:200]}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            if "error" not in row:
                print(f"{variant} {args.noise} seed{seed}: loss {row['neutral_loss']} "
                      f"tp{row['tp']} fp{row['fp']} wf{row['wellformed']} "
                      f"rej{row['n_rejected']} ({row['wall_s']}s)", flush=True)
            else:
                print(f"{variant} seed{seed}: ERROR {row['error'][:80]}", flush=True)


if __name__ == "__main__":
    main()
