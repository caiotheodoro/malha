"""Stage 2 v2 GRPO on Apple Silicon — MLX implementation.

VALIDATION STATUS: implemented 2026-11-25 against mlx_lm 0.32.2 API
(generate_step yields (token, logprobs); make_sampler for temperature).
Not yet run end-to-end — validate with --worlds 301-302 --samples 2 --iters 2
before the real run. Watch reward_std per world group: pre-reg reversal
clause fires if reward_std == 0 on >80% of screened worlds.

Design (pre-reg §8 Stage 2):
- group of K sampled rollouts per training world (temperature 0.9)
- reward: -loss/receita + 0.1 submitted-with-depth bonus - 0.05 per rejection
- advantage: (r - group_mean) / (group_std + 1e-6); zero-advantage groups skipped
- PG update over LoRA params only: maximize advantage-weighted completion
  logprobs; per-turn sequences keep memory bounded (prompt+completion ~2-4k)
- train seeds ONLY (301-450); locked 501-530 never enter training

  uv run python -u training/mlx_grpo.py --worlds 301-308 --samples 4 --iters 20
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

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.model.api import SYSTEM_V2

TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
REPORT = Path("training/grpo_report.json")
ADAPTER = "training/mlx_adapter_v2"
OUT_ADAPTER = "training/mlx_adapter_grpo"


def rollout(model, tok, seed: int, max_turns: int = 20) -> dict:
    """One sampled episode; returns reward + (prompt_ids, completion_ids) spans."""
    from mlx_lm.generate import generate_step
    from mlx_lm.sample_utils import make_sampler

    world = f"results/v2/train_pool/seed{seed}"
    env = AuditoriaEnvV2(world, arm="grpo", enforce_ledger=True)
    obs = env.reset()
    brief = (f"{obs['instruction']}\n\n"
             f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
    messages = [{"role": "system", "content": SYSTEM_V2},
                {"role": "user", "content": brief}]
    sampler = make_sampler(temp=0.9)
    spans: list[tuple[list[int], list[int]]] = []
    wellformed = 0
    for _ in range(max_turns):
        prompt = tok.apply_chat_template(messages, tokenize=False,
                                         add_generation_prompt=True)
        prompt_ids = tok.encode(prompt)
        completion_ids: list[int] = []
        stop_at = None
        for tok_id, _lp in generate_step(prompt=mx.array(prompt_ids), model=model,
                                         max_tokens=600, sampler=sampler):
            completion_ids.append(int(tok_id))
            # stop once a full tool call closes — trailing text is noise
            txt = tok.decode(completion_ids[-40:])
            if "</tool_call>" in txt:
                stop_at = len(completion_ids)
                break
        out = tok.decode(completion_ids)
        spans.append((prompt_ids, completion_ids))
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
    receita = Decimal(json.loads(Path(world, "world.json").read_text())["truth_fields"]["receita_bruta"])
    s = score(defects, res["findings"], receita, "neutral")
    reward = float(-Decimal(s["expected_loss_brl"]) / max(receita, Decimal("1")))
    reward += 0.1 if res["submitted"] and wellformed >= 2 else 0.0
    reward -= 0.05 * res.get("n_rejected", 0)
    return {"seed": seed, "reward": reward, "spans": spans,
            "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
            "wellformed": wellformed, "submitted": res["submitted"]}


def completion_logprobs(model, prompt_ids: list[int], completion_ids: list[int]):
    """Differentiable sum-logprob of the completion tokens given the prompt.
    Standard LM teacher-forcing forward — memory bounded by sequence length."""
    ids = prompt_ids + completion_ids
    if len(ids) < 2 or not completion_ids:
        return mx.array(0.0)
    x = mx.array(ids[:-1])[None, :]
    logits = model(x)
    logprobs = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
    # positions in x that predict completion tokens:
    # completion starts at index len(prompt_ids) in `ids`, i.e. predicted from
    # position len(prompt_ids)-1 in x
    start = len(prompt_ids) - 1
    comp = mx.array(completion_ids)
    pl = logprobs[0, start:start + len(completion_ids), :]
    return mx.take_along_axis(pl, comp[:, None], axis=-1).sum()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds", default="301-308")
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--adapter", default=ADAPTER, help="path or 'none' for fresh-init on base")
    args = ap.parse_args()
    lo, hi = (int(x) for x in args.worlds.split("-"))
    seeds = list(range(lo, hi + 1))

    from mlx_lm import load
    from mlx_lm.tuner import linear_to_lora_layers
    # correct incantation per mlx_lm.lora: base model -> wrap lora structure ->
    # load trained adapter weights into the lora params with strict=False.
    # (loading with adapter_path first would be overwritten by the re-wrap)
    model, tok = load("mlx-community/Qwen3-8B-4bit")
    model.freeze()
    linear_to_lora_layers(model, num_layers=16,
                          config={"rank": 16, "scale": 20.0, "dropout": 0.0})
    if args.adapter.lower() != "none":
        model.load_weights(str(Path(args.adapter) / "adapters.safetensors"), strict=False)
    # else: fresh LoRA on base — D031 salvage path. base emits flag attempts
    # (12 rejections in the probe) so reward variance exists; SFT-init is
    # measurably signal-free (reward_std=0 on all smoke groups).
    opt = optim.Adam(learning_rate=args.lr)

    report = {"iters": [], "validated": False}
    t0 = time.time()
    for it in range(args.iters):
        seed = seeds[it % len(seeds)]
        group = [rollout(model, tok, seed) for _ in range(args.samples)]
        rewards = [g["reward"] for g in group]
        mean_r = sum(rewards) / len(rewards)
        var_r = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)
        std_r = var_r ** 0.5
        if std_r < 1e-6:
            print(f"iter{it} seed{seed}: reward_std=0 — group skipped (reversal-clause telemetry)", flush=True)
            report["iters"].append({"iter": it, "seed": seed, "reward_mean": round(mean_r, 4),
                                    "reward_std": 0.0, "skipped": True})
            REPORT.write_text(json.dumps(report, indent=2))
            continue
        advs = [(r - mean_r) / std_r for r in rewards]

        # per-span gradient accumulation: one value_and_grad per span keeps
        # a single backward graph resident at a time. batching all spans into
        # one graph OOMs on 24GB (40+ spans x ~2k-token backward graphs).
        from mlx.utils import tree_map
        spans_flat = [(gi, span) for gi, g in enumerate(group) for span in g["spans"]]
        n_spans = max(len(spans_flat), 1)
        acc_grads = None
        loss_val = 0.0
        for gi, (prompt_ids, completion_ids) in spans_flat:
            adv = advs[gi]
            if abs(adv) < 1e-9:
                continue

            def span_loss(model, pi=prompt_ids, ci=completion_ids, a=adv):
                return -a * completion_logprobs(model, pi, ci) / n_spans

            lv, gr = mx.value_and_grad(span_loss)(model)
            loss_val += float(lv)
            mx.eval(gr)  # materialize then release the graph
            acc_grads = gr if acc_grads is None else tree_map(lambda a, b: a + b, acc_grads, gr)
        if acc_grads is None:
            continue
        opt.update(model, acc_grads)
        mx.eval(model.parameters())
        row = {"iter": it, "seed": seed, "reward_mean": round(mean_r, 4),
               "reward_std": round(std_r, 4), "loss": float(loss_val),
               "tp": sum(g["tp"] for g in group), "fp": sum(g["fp"] for g in group)}
        report["iters"].append(row)
        print(f"iter{it} seed{seed}: R {mean_r:.3f}±{std_r:.3f} pg_loss {float(loss_val):.3f} "
              f"tp{row['tp']} fp{row['fp']} ({time.time()-t0:.0f}s)", flush=True)
        REPORT.write_text(json.dumps(report, indent=2))
    Path(OUT_ADAPTER).mkdir(parents=True, exist_ok=True)
    model.save_weights(str(Path(OUT_ADAPTER) / "adapters.safetensors"))
    print(f"adapter saved to {OUT_ADAPTER}")


if __name__ == "__main__":
    main()
