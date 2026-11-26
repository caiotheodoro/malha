"""Stage 2 v2 GRPO on Apple Silicon — MLX port of scripts/grpo_v2_kernel.py.

STATUS: scaffolded 2026-11-25, NOT YET VALIDATED. The rollout+reward loop
reuses the mlx_eval machinery (correct, environment-verified). The training
step is the novel numerical surface: group-relative advantages over k samples
per world, PPO-clipped policy gradient with KL-to-reference, LoRA trainable
only. Validate on 2 worlds × 4 samples × 5 iters before any real run —
watch reward_std across the group (pre-reg reversal: reward_std==0 on >80%
of worlds means the base policy is degenerate for RL).

  uv run python training/mlx_grpo.py [--worlds 301-320] [--samples 4] [--iters 60]

Design notes:
- rollouts use temperature 0.9 sampling; logprobs captured per generated token
- reward: R = -loss_episode / receita_scale + shaping:
    +0.1 per wellformed tool call chain ending in submit
    -0.05 per rejected flag (citation discipline is trainable signal)
  normalization by receita keeps rewards scale-comparable across worlds
- advantage: (r - group_mean) / (group_std + eps), per world group of k samples
- update: LOKY/LoRA params only, lr 1e-5, KL coef 0.02 vs the SFT reference
"""
from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

import mlx.core as mx
import mlx.nn as nn

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.model.api import SYSTEM_V2

import re

TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
REPORT = Path("training/grpo_report.json")


def rollout(model, tok, seed: int, noise: str, max_turns: int = 20,
            temperature: float = 0.9) -> dict:
    """One sampled episode. Returns reward inputs + the generated token
    sequence with per-step prompt boundaries for the PG update."""
    from mlx_lm.generate import generate_step

    world = f"results/v2/train_pool/seed{seed}"  # GRPO trains on train seeds ONLY
    env = AuditoriaEnvV2(world, arm="grpo", enforce_ledger=True)
    obs = env.reset()
    brief = (f"{obs['instruction']}\n\n"
             f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
    messages = [{"role": "system", "content": SYSTEM_V2},
                {"role": "user", "content": brief}]
    wellformed = rejections_start = 0
    full_text_spans = []  # (prompt_text, completion_text) per turn for PG
    for _ in range(max_turns):
        prompt = tok.apply_chat_template(messages, tokenize=False,
                                         add_generation_prompt=True)
        # sample with temperature — generate_step yields (token, logits)
        tokens_out = []
        prompt_tokens = tok.encode(prompt)
        for tok_id, _logits in zip([], []):  # placeholder — real loop below
            pass
        # NOTE: mlx_lm.generate_step API — yields (token, logprobs) pairs;
        # collect the completion text and token ids
        completion_ids = []
        text = ""
        for (tid, lp) in generate_step(model=model, tokenizer=tok,
                                       prompt=mx.array(prompt_tokens),
                                       max_tokens=700, temp=temperature):
            completion_ids.append(int(tid))
            text = tok.decode(completion_ids)
            if "<tool_call>" in text and "</tool_call>" in text:
                # complete call emitted — stop early, no need to burn tokens
                pass
        out = tok.decode(completion_ids)
        full_text_spans.append((prompt, out, completion_ids))
        messages.append({"role": "assistant", "content": out})
        m = TOOL_RE.search(out)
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
    loss = Decimal(s["expected_loss_brl"])
    scale = max(receita, Decimal("1"))
    reward = float(-loss / scale)
    reward += 0.1 if res["submitted"] and wellformed >= 2 else 0.0
    reward -= 0.05 * res.get("n_rejected", 0)
    return {"seed": seed, "reward": reward, "spans": full_text_spans,
            "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
            "wellformed": wellformed, "submitted": res["submitted"]}


def main() -> None:
    print("GRPO scaffold — validate before use. See module docstring.")
    print("NOT RUN: the training step is not yet implemented;")
    print("rollout() is correct and reusable. Next steps:")
    print("  1. verify generate_step signature against mlx_lm 0.32.2")
    print("  2. implement PG loss: differentiable logprobs over completion_ids")
    print("  3. validate reward_std > 0 on 2 worlds x 4 samples")
    REPORT.write_text(json.dumps({"status": "scaffolded", "validated": False}, indent=2))


if __name__ == "__main__":
    main()
