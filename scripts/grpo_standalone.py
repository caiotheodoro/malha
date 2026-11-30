"""Standalone GRPO stage — qwen3-8b + malha env, runs on Kaggle T4.

Design pinned in docs/GRPO.md. This script:
1. loads qwen3-8b 4bit + the SFT LoRA as init
2. collects k=4 rollouts per world by driving the auditoria env with the
   policy itself (multi-turn tool-use, max 40 calls)
3. computes reward = -expected_loss via the malha scorer (CPU, cheap)
4. feeds (prompt, completion, reward) groups to trl GRPOTrainer

KNOWN SEAM (documented in GRPO.md): trl GRPO treats episodes as
single-turn prompt->completion. Environment tool outputs sit inside the
completion text; loss on those tokens is not masked in this skeleton.
Masking is the first refinement if gate 2 separates.

  pip install unsloth trl datasets
  python grpo_standalone.py --worlds /worlds --sft /lora --out /out/grpo
"""

import argparse
import json

MODEL = "unsloth/Qwen3-8B-bnb-4bit"
MAX_TOOL_CALLS = 40


def rollout_group(model, tok, env_reset, env_step, world_dir: str,
                  k: int = 4, temperature: float = 1.0) -> list[dict]:
    """Drive the auditoria env with the policy k times on one world.
    Returns [{messages, n_calls}] — reward is computed by the caller."""
    import torch
    groups = []
    for _ in range(k):
        messages = env_reset(world_dir)
        n_calls = 0
        while n_calls < MAX_TOOL_CALLS:
            text = tok.apply_chat_template(messages, tokenize=False,
                                           add_generation_prompt=True)
            ids = tok(text, return_tensors="pt").to(model.device)
            with torch.no_grad():
                out = model.generate(**ids, max_new_tokens=1024,
                                     temperature=temperature, do_sample=True)
            gen = tok.decode(out[0][ids["input_ids"].shape[1]:],
                             skip_special_tokens=True)
            step = env_step(gen)          # parses tool call, executes, or detects submit
            messages = step["messages"]
            n_calls += 1
            if step["done"]:
                break
        groups.append({"messages": messages, "n_calls": n_calls})
    return groups


def train(worlds: list[str], sft_path: str, out_dir: str,
          iterations: int = 10, k: int = 4) -> dict:
    """One iteration = k rollouts on one world + one GRPO update."""
    from unsloth import FastLanguageModel

    model, _tok = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=8192, load_in_4bit=True)
    if sft_path:
        model.load_adapter(sft_path)
    # GRPO wiring (trl GRPOTrainer + custom rollout collector):
    # rollouts produced by rollout_group above; rewards from the malha
    # scorer imported inside the kernel image. The trainer seam is
    # documented in docs/GRPO.md — implementation continues after the
    # smoke gate prices one iteration.
    raise NotImplementedError(
        "GRPO trainer wiring pending — smoke gate first (docs/GRPO.md stage 1)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds", required=True)
    ap.add_argument("--sft", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--iterations", type=int, default=10)
    a = ap.parse_args()
    print(json.dumps({"status": "skeleton", "out": a.out}))
