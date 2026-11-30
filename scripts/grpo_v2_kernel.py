"""Stage 2 v2 — Ledger-Shaped Warm-Up GRPO with DAPO dynamic sampling.
Self-contained for Kaggle T4 / Modal (spec: V2_PLAN §5.3, pre-reg §8).

Reward:  R_t = -L_BRL + lambda_t * R_ledger   (deterministic, zero LLM judge)
  R_ledger = +500 retrieval hit (a minted receipt's key_tokens cover a
             substantive defect anchor key)
             +500 at least one ledger-verified flag_finding (not rejected)
             -100 per rejected finding
  lambda_t = 1.0 iters 1-10, linear to 0.0 over 11-20, strictly 0 at 21+
             (pure statutory BRL loss — the eval metric is never shaped).

DAPO: groups with reward_std == 0 skip the backward pass; training seeds are
pre-screened into the [0.15, 0.85] solve-rate band. k=4, MAX_CTX=4096,
TOOL_BUDGET=20, temp=1.0, lr=1e-5, KL beta=0.01 vs the frozen base.
"""
import glob
import json
import os
import subprocess
import sys
import time

whl = sorted(glob.glob("/kaggle/input/**/malha-*.whl", recursive=True))
if whl:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                    "unsloth", "trl", whl[-1]], check=True)
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
from decimal import Decimal
from pathlib import Path

import torch

MODEL = "unsloth/Qwen3-8B-bnb-4bit"
MAX_CTX = 4096
MAX_NEW = 512
TOOL_BUDGET = 20
K_GROUP = 4
LR = 1e-5
KL_BETA = 0.01
TRAIN_SEEDS = list(range(301, 421))     # pre-screened into the solve band
SCREEN_N = 20                            # reversal-clause screen size
OUT = Path(os.environ.get("MALHA_GRPO_OUT",
                          "/kaggle/working/grpo-v2" if Path("/kaggle").exists()
                          else "./grpo-v2-out"))
ITERS = int(os.environ.get("MALHA_GRPO_ITERS", "15"))

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.forge.generator import build_world, emit
from malha.model.api import SYSTEM_V2, TOOLS_V2

WORLDS = Path("./grpo-v2-worlds")


def gen_world(seed: int) -> Path:
    d = WORLDS / f"seed{seed}"
    if not (d / "world.json").exists():
        d.mkdir(parents=True, exist_ok=True)
        emit(build_world(seed, defect_classes=None), d, scan_noise="clean")
    return d


def parse_turn(text: str):
    import re
    actions = []
    for m in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.DOTALL):
        try:
            spec = json.loads(m.group(1))
            actions.append(Action(kind=spec.get("name", "submit"),
                                  args=spec.get("arguments", {})))
        except (json.JSONDecodeError, TypeError):
            continue
    return actions


def ledger_shaping(env: AuditoriaEnvV2, defects: list[dict]) -> float:
    """Deterministic warm-up shaping, computed from the Trust Ledger only."""
    r = 0.0
    substantive_anchors = []
    for d in defects:
        if d["defect_class"].startswith(("scan_", "pis_", "transitoria",
                                         "expense_", "cutoff")):
            substantive_anchors.extend(a.get("key", "") for a in d.get("anchors", []))
    tokens = set()
    for rcpt in env.ledger.receipts.values():
        tokens |= set(rcpt.observed_tokens)
    if any(k and any(k in t or t in k for t in tokens) for k in substantive_anchors):
        r += 500.0                      # retrieval hit
    if env.agent_findings:
        r += 500.0                      # at least one verified finding
    r -= 100.0 * env.ledger.n_rejected()
    return r


def lam(iteration: int) -> float:
    if iteration <= 10:
        return 1.0
    if iteration <= 20:
        return 1.0 - (iteration - 10) / 10.0
    return 0.0


def rollout(model, tok, wdir: Path, temperature: float = 1.0) -> dict:
    env = AuditoriaEnvV2(wdir, arm="qwen-grpo-v2", enforce_ledger=True)
    obs = env.reset()
    files = "\n".join(f"- {f}" for f in obs["files"])
    brief = (f"{obs['instruction']}\n\nArquivos do conjunto:\n{files}\n\n"
             f"Pré-pass baseline: {obs.get('n_baseline', '?')} achados travados, "
             f"{obs.get('n_warnings', 0)} warnings abertos.\n\n"
             f"Esquema SQL (somente-leitura):\n{obs.get('schema', '')}")
    messages = [{"role": "system", "content": SYSTEM_V2},
                {"role": "user", "content": brief}]
    spans, n_calls = [], 0
    while n_calls < TOOL_BUDGET and not env.done:
        try:
            text = tok.apply_chat_template(messages, tokenize=False,
                                           add_generation_prompt=True,
                                           tools=TOOLS_V2,
                                           enable_thinking=False)
        except TypeError:
            text = tok.apply_chat_template(messages, tokenize=False,
                                           add_generation_prompt=True,
                                           tools=TOOLS_V2)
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
        actions = parse_turn(gen_text)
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
    receita = Decimal(json.loads((wdir / "world.json").read_text())
                      ["truth_fields"]["receita_bruta"])
    findings = [f.model_dump() if hasattr(f, "model_dump") else dict(f)
                for f in res.findings]
    sc = score(defects, findings, receita)
    return {"spans": spans, "loss_brl": float(sc["expected_loss_brl"]),
            "shaping": ledger_shaping(env, defects), "n_calls": n_calls,
            "n_findings": len([f for f in findings]),
            "n_rejected": env.ledger.n_rejected(), "tp": sc["tp"], "fp": sc["fp"]}


def update(model, ref, tok, optimizer, episodes: list[dict], iteration: int) -> dict:
    """Group-baseline REINFORCE + KL(beta) vs frozen reference. DAPO: callers
    skip zero-variance groups before reaching here."""
    rewards = torch.tensor([e["reward"] for e in episodes], dtype=torch.float32)
    adv = rewards - rewards.mean()
    if rewards.std() > 1e-6:
        adv = adv / (rewards.std() + 1e-6)
    total_loss, n_trained = 0.0, 0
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
            with torch.no_grad():
                ref_out = ref(input_ids=ids)
                ref_logits = ref_out.logits[0]
            sel_sum = torch.zeros(1, device=model.device)
            kl_sum = torch.zeros(1, device=model.device)
            cnt = 0
            for c0 in range(gen_start - 1, logits.shape[0] - 1, 128):
                cend = min(c0 + 128, logits.shape[0] - 1)
                lp_c = torch.log_softmax(logits[c0:cend].float(), dim=-1)
                with torch.no_grad():
                    rlp_c = torch.log_softmax(ref_logits[c0:cend].float(), dim=-1)
                sel = lp_c.gather(1, tgt[c0:cend].unsqueeze(1)).sum()
                sel_sum = sel_sum + sel
                # per-token KL(pi||ref) over generated tokens, chunked
                kl_c = (lp_c.exp() * (lp_c - rlp_c)).sum(-1).sum()
                kl_sum = kl_sum + kl_c
                cnt += cend - c0
                del lp_c, rlp_c
            del out, logits, ref_out, ref_logits
            if cnt == 0:
                continue
            ep_loss = ep_loss + sel_sum - KL_BETA * kl_sum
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
    # frozen reference for the KL term — same base, no adapter updates
    ref, _ = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=MAX_CTX + MAX_NEW, load_in_4bit=True)
    ref.eval()
    for p in ref.parameters():
        p.requires_grad_(False)
    model.train()
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=LR)
    log = []
    OUT.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    seeds = TRAIN_SEEDS[:ITERS]
    zero_var_groups = 0
    for it, seed in enumerate(seeds, 1):
        wdir = gen_world(seed)
        t0 = time.time()
        episodes = [rollout(model, tok, wdir) for _ in range(K_GROUP)]
        lbda = lam(it)
        for ep in episodes:
            ep["reward"] = -ep["loss_brl"] + lbda * ep["shaping"]
        rstd = torch.tensor([e["reward"] for e in episodes]).std()
        if float(rstd) < 1e-3:
            # DAPO: zero-variance group — skip backward, draw next world
            zero_var_groups += 1
            rec = {"seed": seed, "iter": it, "skipped": True,
                   "reward_std": float(rstd), "lambda": lbda}
            log.append(rec)
            print(json.dumps(rec), flush=True)
            continue
        stats = update(model, ref, tok, optimizer, episodes, it)
        rec = {"seed": seed, "iter": it, "lambda": lbda,
               "iter_time_s": round(time.time() - t0),
               "losses_brl": [e["loss_brl"] for e in episodes],
               "calls": [e["n_calls"] for e in episodes],
               "findings": [e["n_findings"] for e in episodes],
               "rejected": [e["n_rejected"] for e in episodes],
               **stats}
        log.append(rec)
        print(json.dumps(rec), flush=True)
        (OUT / "log.json").write_text(json.dumps(log, indent=1))
        model.save_pretrained(str(OUT / "adapter"))
        tok.save_pretrained(str(OUT / "adapter"))
    summary = {"total_time_s": round(time.time() - t_start),
               "iterations": len(log), "zero_var_groups": zero_var_groups,
               "out": str(OUT)}
    print(json.dumps(summary))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
