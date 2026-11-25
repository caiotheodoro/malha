"""malha GRPO smoke — qwen3-8b + SFT-init LoRA, group-baseline policy gradient.

Self-contained for Kaggle T4. Installs malha from the public repo, generates
training worlds in-kernel (seeds 301+; eval seeds 201-230 are LOCKED),
collects k=4 rollouts/world, rewards = -expected_loss, REINFORCE-with-group-
baseline update on assistant-generated tokens only.

Smoke simplifications (documented in docs/GRPO.md):
- sequences left-truncated to 6k tokens for training forward passes
- no clipping, no KL term in v0 (smoke measures cost + pipeline correctness)
"""

import json
import os
import subprocess
import sys
import time

import glob
whl = sorted(glob.glob("/kaggle/input/**/malha-*.whl", recursive=True))
assert whl, "malha wheel not found in inputs"
subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                "unsloth", "trl", whl[-1]], check=True)

import os
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
import torch
from decimal import Decimal
from pathlib import Path

MODEL = "unsloth/Qwen3-8B-bnb-4bit"
MAX_CTX = 2048
MAX_NEW = 512
TOOL_BUDGET = 40
K_GROUP = 4
SEEDS = [303, 304]
OUT = Path("/kaggle/working/grpo-smoke")

from malha.env.env import AuditoriaEnv
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.forge.generator import build_world, emit
from malha.model.api import SYSTEM, TOOLS


def gen_world(seed: int) -> Path:
    from malha.forge.defects import INJECTORS, POST_INJECTORS
    reg = sorted(set(INJECTORS) | set(POST_INJECTORS))
    cls = reg[seed % len(reg)]
    w = build_world(seed, defect_classes=[cls])
    d = Path(f"/kaggle/working/worlds/seed{seed}")
    emit(w, d)
    return d


def rollout(model, tok, wdir: Path, temperature: float = 1.2) -> dict:
    """One episode. Returns messages + per-turn (context_len, gen_ids) spans
    for the policy-gradient loss, plus the scorer reward."""
    env = AuditoriaEnv(wdir, arm="qwen-grpo")
    obs = env.reset()
    brief = (f"{obs['instruction']}\n\nArquivos do conjunto:\n" +
             "\n".join(f"- {f}" for f in obs["files"]))
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": brief}]
    spans = []
    n_calls = 0
    while n_calls < TOOL_BUDGET and not env.done:
        text = tok.apply_chat_template(messages, tokenize=False,
                                       add_generation_prompt=True, tools=TOOLS)
        ids = tok(text, return_tensors="pt").input_ids
        if ids.shape[1] > MAX_CTX:
            ids = ids[:, -MAX_CTX:]
        ids = ids.to(model.device)
        with torch.no_grad():
            out = model.generate(input_ids=ids, max_new_tokens=MAX_NEW,
                                 temperature=temperature, do_sample=True,
                                 pad_token_id=tok.eos_token_id)
        gen_ids = out[0][ids.shape[1]:].tolist()
        gen_text = tok.decode(gen_ids, skip_special_tokens=True)
        spans.append({"context_len": ids.shape[1], "gen_ids": gen_ids,
                      "prefix_ids": ids[0].tolist()})
        # Parse tool calls the model emitted (qwen3 format in chat template).
        msgs, actions = parse_turn(gen_text)
        messages.append({"role": "assistant", "content": gen_text})
        if not actions:
            n_calls += 1
            continue
        for act in actions:
            ob = env.step(act)
            n_calls += 1
            messages.append({"role": "tool", "tool_call_id": f"c{n_calls}",
                             "content": ob.result[:2000]})
            if env.done:
                break
    if not env.done:
        env.step(Action(kind="submit"))
    res = env.result()
    defects = json.loads((wdir / "defects.json").read_text())
    receita = Decimal(str(json.loads((wdir / "truth" / "company.json").read_text())
                          ["receita_bruta_periodo"]))
    findings = [f.model_dump() if hasattr(f, "model_dump") else dict(f)
                for f in res.findings]
    sc = score(defects, findings, receita)
    return {"spans": spans, "reward": -float(sc["expected_loss_brl"]),
            "n_calls": n_calls, "loss_brl": sc["expected_loss_brl"]}


def parse_turn(text: str):
    """Extract tool calls from qwen3-format generation. Falls back to submit
    on unparseable output (the episode ends, priced as file_as_is)."""
    import re
    actions = []
    for m in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.S):
        try:
            spec = json.loads(m.group(1))
            actions.append(Action(kind=spec.get("name", "submit"),
                                  args=spec.get("arguments", {})))
        except (json.JSONDecodeError, TypeError):
            continue
    return None, actions


def update(model, tok, optimizer, episodes: list[dict]) -> dict:
    """Group-baseline REINFORCE: A_i = R_i - mean(R). Loss over assistant
    tokens only; one backward per episode, accumulate, single step."""
    rewards = torch.tensor([e["reward"] for e in episodes], dtype=torch.float32)
    adv = rewards - rewards.mean()
    if rewards.std() > 1e-6:
        adv = adv / (rewards.std() + 1e-6)
    total_loss = 0.0
    n_trained = 0
    for ep, a in zip(episodes, adv):
        if float(a) == 0.0:
            continue
        ep_loss = torch.zeros(1, device=model.device)
        ntok = 0
        for span in ep["spans"]:
            seq = (span["prefix_ids"] + span["gen_ids"])[-MAX_CTX:]
            gen_start = len(seq) - len(span["gen_ids"])
            if gen_start < 1:
                continue
            ids = torch.tensor([seq], device=model.device)
            out = model(input_ids=ids)
            logits = out.logits[0]
            tgt = ids[0, 1:]
            # chunked log-softmax: never materialize a second vocab-width copy
            sel_sum = torch.zeros(1, device=model.device)
            cnt = 0
            for c0 in range(gen_start - 1, logits.shape[0] - 1, 128):
                cend = min(c0 + 128, logits.shape[0] - 1)
                lp_c = torch.log_softmax(logits[c0:cend].float(), dim=-1)
                sel_sum = sel_sum + lp_c.gather(1, tgt[c0:cend].unsqueeze(1)).sum()
                cnt += cend - c0
                del lp_c
            del out, logits
            if cnt == 0:
                continue
            ep_loss = ep_loss + sel_sum
            ntok += cnt
        if ntok == 0:
            continue
        loss = -float(a) * ep_loss / ntok
        loss.backward()
        total_loss += float(loss)
        n_trained += 1
    if n_trained:
        torch.nn.utils.clip_grad_norm_(
            [p for p in model.parameters() if p.requires_grad], 1.0)
        optimizer.step()
        optimizer.zero_grad()
    return {"loss": total_loss / max(n_trained, 1), "episodes_trained": n_trained,
            "mean_reward": float(rewards.mean()), "reward_std": float(rewards.std())}


def main():
    from unsloth import FastLanguageModel
    model, tok = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=MAX_CTX + MAX_NEW, load_in_4bit=True)
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, use_gradient_checkpointing="unsloth",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"])
    # D019: train from BASE — sft-init collapse leaves zero advantage variance
    model.train()
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=1e-5)
    log = []
    OUT.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    for seed in SEEDS:
        wdir = gen_world(seed)
        t0 = time.time()
        episodes = [rollout(model, tok, wdir) for _ in range(K_GROUP)]
        stats = update(model, tok, optimizer, episodes)
        rec = {"seed": seed, "iter_time_s": round(time.time() - t0),
               "losses_brl": [e["loss_brl"] for e in episodes],
               "calls": [e["n_calls"] for e in episodes], **stats}
        log.append(rec)
        print(json.dumps(rec), flush=True)
        (OUT / "log.json").write_text(json.dumps(log, indent=1))
        model.save_pretrained(str(OUT / "adapter"))
        tok.save_pretrained(str(OUT / "adapter"))
    print(json.dumps({"total_time_s": round(time.time() - t_start),
                      "iterations": len(log), "out": str(OUT)}))


main()
