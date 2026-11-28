"""Stage 2 v2 GRPO on Apple Silicon — MLX implementation.

VALIDATION STATUS: implemented 2026-11-25 against mlx_lm 0.32.2 API
(generate_step yields (token, logprobs); make_sampler for temperature).
Not yet run end-to-end — validate with --worlds 301-302 --samples 2 --iters 2
before the real run. Watch reward_std per world group: pre-reg reversal
clause fires if reward_std == 0 on >80% of screened worlds.

Design (pre-reg §8 Stage 2):
- group of K sampled rollouts per training world (temperature 0.9)
- reward: -loss/receita + receita-scaled V2_PLAN retrieval/verified-flag shaping
- advantage: (r - group_mean) / (group_std + 1e-6); zero-advantage groups skipped
- PG update over LoRA params only: maximize advantage-weighted completion
  logprobs; per-turn sequences keep memory bounded (prompt+completion ~2-4k)
- train seeds ONLY (301-450); locked 501-530 never enter training

  uv run python -u training/mlx_grpo.py --worlds 301-308 --samples 4 --iters 20
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

import mlx.core as mx
import mlx.optimizers as optim
from mlx import nn

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.model.api import SYSTEM_V2, TOOLS_V2

TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
REPORT = Path("training/grpo_report.json")
ADAPTER = "training/mlx_adapter_v2"
OUT_ADAPTER = "training/mlx_adapter_grpo"
MAX_CTX = 4096
MAX_NEW = 512


def _patch_qwen3_attention_for_training() -> None:
    """Force Qwen3 attention onto MLX's backward-capable full kernel.

    MLX's inference vector attention kernel is selected automatically at head
    dim 128 but does not emit the logsumexp needed by its VJP. Padding q/k/v
    with two zero channels makes the kernel dispatcher choose the full kernel;
    zeros do not change attention scores, and the padded output channels are
    sliced away. This is a kernel-selection workaround, not a model change.
    """
    from mlx_lm.models import qwen3

    if getattr(qwen3, "_malha_training_patch", False):
        return

    def pad_head(x: mx.array, target: int = 130) -> mx.array:
        d = x.shape[-1]
        if d >= target:
            return x
        return mx.pad(x, [(0, 0)] * (x.ndim - 1) + [(0, target - d)])

    def trainable_sdpa(queries, keys, values, cache, scale, mask, sinks=None):
        d = queries.shape[-1]
        if d == 128:
            out = mx.fast.scaled_dot_product_attention(
                pad_head(queries), pad_head(keys), pad_head(values),
                scale=scale, mask=mask, sinks=sinks)
            return out[..., :d]
        return mx.fast.scaled_dot_product_attention(
            queries, keys, values, scale=scale, mask=mask, sinks=sinks)

    qwen3.scaled_dot_product_attention = trainable_sdpa
    qwen3._malha_training_patch = True


def _format_prompt(tok, messages: list[dict]) -> str:
    kw: dict = {"tokenize": False, "add_generation_prompt": True, "tools": TOOLS_V2}
    try:
        return tok.apply_chat_template(messages, enable_thinking=False, **kw)
    except TypeError:
        return tok.apply_chat_template(messages, **kw)


def _retrieval_hits(env: AuditoriaEnvV2, defects: list[dict]) -> tuple[int, int]:
    """Programmatic ledger shaping (V2_PLAN §5.3, zero LLM judge): count how
    many non-baseline defect anchors were observed in minted receipts."""
    targets = []
    for d in defects:
        anchors = [str(a.get("key", "")) for a in d.get("anchors", []) if a.get("key")]
        if not anchors:
            continue
        # Baseline-covered defects are already locked into the union score;
        # retrieving them cannot represent marginal agent capability.
        if any(bf.get("defect_class") == d["defect_class"]
               and (bf.get("key", "") or "") in anchors
               for bf in env.baseline_findings):
            continue
        targets.append(set(anchors))
    if not targets:
        return 0, 0
    seen_keys: set[str] = set()
    for rcpt in env.ledger.receipts.values():
        for rec in rcpt.observed_records:
            if rec.key:
                seen_keys.add(str(rec.key))
        for tok_s in rcpt.observed_tokens:
            seen_keys.add(str(tok_s))
    hits = sum(1 for tset in targets if any(
        any(k in sk for sk in seen_keys) for k in tset))
    return hits, len(targets)


def rollout(model, tok, seed: int, max_turns: int = 16,
            shape_weight: float = 1.0) -> dict:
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
        prompt = _format_prompt(tok, messages)
        prompt_ids = tok.encode(prompt)
        if len(prompt_ids) > MAX_CTX:
            prompt_ids = prompt_ids[-MAX_CTX:]
        completion_ids: list[int] = []
        for tok_id, _lp in generate_step(prompt=mx.array(prompt_ids), model=model,
                                         max_tokens=MAX_NEW, sampler=sampler):
            completion_ids.append(int(tok_id))
            # stop once a full tool call closes — trailing text is noise
            txt = tok.decode(completion_ids[-40:])
            if "</tool_call>" in txt:
                break
        out = tok.decode(completion_ids)
        spans.append((prompt_ids, completion_ids))
        messages.append({"role": "assistant", "content": out})
        # qwen3's template pre-fills the opening <tool_call> tag in the PROMPT;
        # completions start with bare JSON. prepend the opener so call #1 parses
        # (eval only ever counted later calls — same bug, masked by long generation)
        m = TOOL_RE.search("<tool_call>" + out)
        if not m:
            continue
        try:
            call = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        from pydantic import ValidationError
        try:
            action = Action(kind=call.get("name", ""), args=call.get("arguments", {}))
        except ValidationError:
            valid = ", ".join(Action.model_fields["kind"].annotation.__args__)
            messages.append({"role": "tool", "content": f"invalid tool name; use one of: {valid}"})
            continue
        wellformed += 1
        ob = env.step(action)
        messages.append({"role": "tool", "content": ob.result[:2000]})
        if env.done:
            break
    if not env.done:
        env.step(Action(kind="submit"))
    res = env.result().model_dump()
    defects = json.loads(Path(world, "defects.json").read_text())
    receita = Decimal(json.loads(Path(world, "world.json").read_text())["truth_fields"]["receita_bruta"])
    s = score(defects, res["findings"], receita, "neutral")
    r_loss = float(-Decimal(s["expected_loss_brl"]) / max(receita, Decimal(1)))
    ret_hits, ret_total = _retrieval_hits(env, defects)
    n_model_flags = len(env.agent_findings) + len(env.confirmed_warnings)
    # V2_PLAN §5.3 prices shaping in BRL units against raw statutory loss.
    # Because r_loss is reported as a fraction of receita, scale the shaping
    # terms by the same receita so the planned relative weight is preserved.
    # In particular the verified-flag bonus is binary: it rewards crossing the
    # ledger-verification threshold once and cannot be farmed by flag spam.
    hit500 = float(Decimal(500) / max(receita, Decimal(1)))
    hit100 = float(Decimal(100) / max(receita, Decimal(1)))
    r_ledger = (
        hit500 * (ret_hits / max(ret_total, 1))
        + (hit500 if n_model_flags else 0.0)
        - hit100 * res.get("n_rejected", 0)
    )
    reward = r_loss + shape_weight * r_ledger
    return {"seed": seed, "reward": reward, "r_loss": r_loss, "r_ledger": r_ledger,
            "ret_hits": ret_hits, "ret_total": ret_total,
            "n_model_flags": n_model_flags, "n_rejected": res.get("n_rejected", 0),
            "spans": spans, "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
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


def save_adapter(model, note: str = "final", out_adapter: str = OUT_ADAPTER) -> None:
    """Save only trainable LoRA weights, never the frozen quantized base."""
    from mlx.utils import tree_flatten

    out = Path(out_adapter)
    out.mkdir(parents=True, exist_ok=True)
    (out / "adapter_config.json").write_text(json.dumps({
        "fine_tune_type": "lora", "num_layers": 16,
        "lora_parameters": {"rank": 16, "scale": 20.0, "dropout": 0.0}}, indent=2))
    adapter_weights = dict(tree_flatten(model.trainable_parameters()))
    mx.save_safetensors(str(out / "adapters.safetensors"), adapter_weights)
    print(f"adapter checkpoint saved ({note}, {len(adapter_weights)} tensors)", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds", default="301-308")
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--span-batch", type=int, default=8,
                    help="uniform stochastic minibatch of trajectory spans per update; 0 = all spans")
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--adapter", default=ADAPTER, help="path or 'none' for fresh-init on base")
    ap.add_argument("--out-adapter", default=OUT_ADAPTER)
    ap.add_argument("--report", default=str(REPORT))
    ap.add_argument("--start-iter", type=int, default=0,
                    help="resume loop index; with an existing report, appends rather than overwriting")
    args = ap.parse_args()
    out_adapter = args.out_adapter
    report_path = Path(args.report)
    lo, hi = (int(x) for x in args.worlds.split("-"))
    seeds = list(range(lo, hi + 1))

    _patch_qwen3_attention_for_training()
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
    if args.start_iter and report_path.exists():
        report = json.loads(report_path.read_text())
    t0 = time.time()
    for it in range(args.start_iter, args.iters):
        seed = seeds[it % len(seeds)]
        lam = max(0.2, 1.0 - 0.8 * (it / max(args.iters - 1, 1)))
        print(f"iter{it} seed{seed}: rollout start ({time.time()-t0:.0f}s)", flush=True)
        group = []
        for sample_i in range(args.samples):
            rt0 = time.time()
            g = rollout(model, tok, seed, shape_weight=lam)
            n_tok = sum(len(c) for _p, c in g["spans"])
            print(f"iter{it} sample{sample_i}: reward {g['reward']:.6f}, "
                  f"{len(g['spans'])} spans/{n_tok} completion tokens, "
                  f"{time.time()-rt0:.0f}s", flush=True)
            group.append(g)
        rewards = [g["reward"] for g in group]
        mean_r = sum(rewards) / len(rewards)
        var_r = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)
        std_r = var_r ** 0.5
        if std_r < 1e-6:
            print(f"iter{it} seed{seed}: reward_std=0 — group skipped (reversal-clause telemetry)", flush=True)
            report["iters"].append({"iter": it, "seed": seed, "reward_mean": round(mean_r, 8),
                                    "reward_std": 0.0, "skipped": True,
                                    "wellformed": sum(g["wellformed"] for g in group),
                                    "ret_hits": sum(g["ret_hits"] for g in group),
                                    "n_model_flags": sum(g["n_model_flags"] for g in group)})
            report_path.write_text(json.dumps(report, indent=2))
            continue
        advs = [(r - mean_r) / std_r for r in rewards]

        # per-span gradient accumulation: one value_and_grad per span keeps
        # a single backward graph resident at a time. batching all spans into
        # one graph OOMs on 24GB (40+ spans x ~2k-token backward graphs).
        from mlx.utils import tree_map
        spans_flat = [(gi, span) for gi, g in enumerate(group) for span in g["spans"]]
        if args.span_batch and len(spans_flat) > args.span_batch:
            # Uniform timestep minibatching: the mean over sampled spans is an
            # unbiased estimator of the mean full-trajectory span loss. This is
            # the standard stochastic-optimizer version of the full sum, up to
            # a positive constant absorbed by the learning rate.
            rng = random.Random(20261127 + it)
            train_spans = rng.sample(spans_flat, args.span_batch)
        else:
            train_spans = spans_flat
        n_spans = max(len(train_spans), 1)
        acc_grads = None
        loss_val = 0.0
        print(f"iter{it}: backward start over {len(train_spans)}/{len(spans_flat)} spans "
              f"({time.time()-t0:.0f}s)", flush=True)
        for gi, (prompt_ids, completion_ids) in train_spans:
            adv = advs[gi]
            if abs(adv) < 1e-9:
                continue

            def span_loss(pi=prompt_ids, ci=completion_ids, a=adv, ns=n_spans):
                return -a * completion_logprobs(model, pi, ci) / ns

            # nn.value_and_grad differentiates only trainable_parameters.
            # Plain mx.value_and_grad traverses the frozen quantized base
            # weights and raises QuantizedMatmul::vjp before any update.
            bt0 = time.time()
            lv, gr = nn.value_and_grad(model, span_loss)()
            loss_val += float(lv)
            mx.eval(gr)  # materialize then release the graph
            print(f"iter{it} span g{gi}: len{len(prompt_ids) + len(completion_ids)} "
                  f"backward {time.time()-bt0:.0f}s", flush=True)
            acc_grads = gr if acc_grads is None else tree_map(lambda a, b: a + b, acc_grads, gr)
        if acc_grads is None:
            continue
        opt.update(model, acc_grads)
        mx.eval(model.parameters())
        row = {"iter": it, "seed": seed, "reward_mean": round(mean_r, 8),
               "reward_std": round(std_r, 8), "loss": float(loss_val),
               "shape_weight": round(lam, 3),
               "span_batch": len(train_spans), "spans_total": len(spans_flat),
               "max_ctx": MAX_CTX, "max_new": MAX_NEW,
               "tp": sum(g["tp"] for g in group), "fp": sum(g["fp"] for g in group),
               "wellformed": sum(g["wellformed"] for g in group),
               "ret_hits": sum(g["ret_hits"] for g in group),
               "n_model_flags": sum(g["n_model_flags"] for g in group),
               "n_rejected": sum(g["n_rejected"] for g in group)}
        report["validated"] = True
        report["iters"].append(row)
        print(f"iter{it} seed{seed}: R {mean_r:.6f}±{std_r:.6f} pg_loss {float(loss_val):.3f} "
              f"tp{row['tp']} fp{row['fp']} ret{row['ret_hits']} mf{row['n_model_flags']} "
              f"wf{row['wellformed']} ({time.time()-t0:.0f}s)", flush=True)
        report_path.write_text(json.dumps(report, indent=2))
        save_adapter(model, note=f"iter{it}", out_adapter=out_adapter)
    Path(out_adapter).mkdir(parents=True, exist_ok=True)
    # save adapter_config.json alongside adapters.safetensors so mlx_lm.load(adapter_path=...) works!
    (Path(out_adapter) / "adapter_config.json").write_text(json.dumps({
        "fine_tune_type": "lora", "num_layers": 16,
        "lora_parameters": {"rank": 16, "scale": 20.0, "dropout": 0.0}}, indent=2))
    save_adapter(model, note="final", out_adapter=out_adapter)
    print(f"adapter saved to {out_adapter}")


if __name__ == "__main__":
    main()
