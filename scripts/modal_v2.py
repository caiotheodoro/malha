"""Modal runner for malha v2.1 GPU workloads (8B base eval, ledger-shaped GRPO,
and GRPO locked-seed eval on A10G 24GB).

  modal run scripts/modal_v2.py::run_base_eval   # H4 baseline (seeds 501-530)
  modal run scripts/modal_v2.py::run_grpo        # Stage 2 shaped GRPO + eval
"""
from __future__ import annotations

import json
from pathlib import Path

import modal

app = modal.App("malha-v21")
vol = modal.Volume.from_name("malha-data", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("unsloth", "trl", "datasets", "torch", "pydantic", "pillow",
                 "numpy", "typer", "openai")
    .add_local_file("scripts/grpo_v2_kernel.py", "/root/grpo_v2_kernel.py")
    .add_local_dir("src/malha", "/root/malha_src/malha")
    .add_local_dir("data/spec", "/root/data/spec")
)


def _eval_loop(model, tok, seeds: list[int], variant: str,
               max_turns: int = 20) -> list[dict]:
    import re
    import sys
    import time
    from decimal import Decimal
    from pathlib import Path as _P

    import torch

    sys.path.insert(0, "/root/malha_src")
    from malha.env.env import AuditoriaEnvV2
    from malha.env.schema import Action
    from malha.eval.scorer import score
    from malha.forge.generator import build_world, emit
    from malha.model.api import SYSTEM_V2, TOOLS_V2

    tool_re = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
    rows = []
    for seed in seeds:
        wdir = _P(f"/tmp/malha_eval/seed{seed}")
        if not (wdir / "world.json").exists():
            emit(build_world(seed, defect_classes=None), wdir, scan_noise="clean")
        env = AuditoriaEnvV2(wdir, arm=variant, enforce_ledger=True)
        obs = env.reset()
        brief = (f"{obs['instruction']}\n\n"
                 f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
        messages = [{"role": "system", "content": SYSTEM_V2},
                    {"role": "user", "content": brief}]
        wellformed = turns = 0
        t0 = time.time()
        for _ in range(max_turns):
            try:
                prompt = tok.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True,
                    tools=TOOLS_V2, enable_thinking=False)
            except TypeError:
                prompt = tok.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True,
                    tools=TOOLS_V2)
            ids = tok(prompt, return_tensors="pt").input_ids
            if ids.shape[1] > 4096:
                ids = ids[:, -4096:]
            ids = ids.to(model.device)
            with torch.no_grad():
                out = model.generate(
                    input_ids=ids, max_new_tokens=512, do_sample=False,
                    pad_token_id=tok.eos_token_id)
            gen = tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True)
            turns += 1
            messages.append({"role": "assistant", "content": gen})
            m = tool_re.search(gen)
            if not m:
                continue
            wellformed += 1
            try:
                call = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            ob = env.step(Action(kind=call.get("name", ""),
                                 args=call.get("arguments", {})))
            messages.append({"role": "tool", "content": ob.result[:2000]})
            if env.done:
                break
        if not env.done:
            env.step(Action(kind="submit"))
        res = env.result().model_dump()
        defects = json.loads((wdir / "defects.json").read_text())
        receita = Decimal(json.loads((wdir / "world.json").read_text())
                          ["truth_fields"]["receita_bruta"])
        s = score(defects, res["findings"], receita, "neutral")
        row = {
            "arm": variant, "noise": "clean", "seed": seed,
            "findings": res["findings"], "defects": defects,
            "receita_bruta": str(receita),
            "wellformed": wellformed, "turns": turns,
            "n_tool_calls": res["n_tool_calls"],
            "n_rejected": res.get("n_rejected", 0),
            "wall_s": round(time.time() - t0, 1),
            "neutral_loss": s["expected_loss_brl"],
            "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
            "redundant": s.get("redundant", 0),
        }
        rows.append(row)
        print(f"{variant} seed{seed}: loss={row['neutral_loss']} "
              f"tp{row['tp']} fp{row['fp']} wf{wellformed} rej{row['n_rejected']} "
              f"({row['wall_s']}s)", flush=True)
    return rows


@app.function(image=image, gpu="A10G", volumes={"/out": vol}, timeout=7200)
def eval_8b_remote(variant: str = "qwen3-8b-base", adapter_dir: str = "",
                   seed_lo: int = 501, seed_hi: int = 530) -> list[dict]:
    from unsloth import FastLanguageModel

    model_name = adapter_dir if adapter_dir else "unsloth/Qwen3-8B-bnb-4bit"
    model, tok = FastLanguageModel.from_pretrained(
        model_name, max_seq_length=4608, load_in_4bit=True)
    FastLanguageModel.for_inference(model)
    rows = _eval_loop(model, tok, list(range(seed_lo, seed_hi + 1)), variant)
    out_p = Path(f"/out/v2/{variant}_eval.jsonl")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    vol.commit()
    return rows


@app.function(image=image, gpu="A10G", volumes={"/out": vol}, timeout=14400)
def grpo_remote(iters: int = 12) -> dict:
    import os
    import subprocess
    import sys

    env = {
        **os.environ,
        "PYTHONPATH": "/root/malha_src",
        "MALHA_GRPO_OUT": "/out/v2/grpo-v21",
        "MALHA_GRPO_ITERS": str(iters),
    }
    r = subprocess.run([sys.executable, "-u", "/root/grpo_v2_kernel.py"],
                       env=env, check=False, capture_output=True, text=True)
    print(r.stdout[-4000:])
    if r.stderr:
        print(r.stderr[-2000:], file=sys.stderr)
    vol.commit()
    out_dir = Path("/out/v2/grpo-v21")
    summary = json.loads((out_dir / "summary.json").read_text()) if (out_dir / "summary.json").exists() else {}
    log = json.loads((out_dir / "log.json").read_text()) if (out_dir / "log.json").exists() else []
    adapter_exists = (out_dir / "adapter").is_dir()
    return {"returncode": r.returncode, "summary": summary, "log": log,
            "adapter_exists": adapter_exists}


@app.local_entrypoint()
def run_base_eval():
    rows = eval_8b_remote.remote(variant="qwen3-8b-base", seed_lo=501, seed_hi=530)
    out = Path("results/v2/episodes_8b.jsonl")
    existing = set()
    if out.exists():
        for ln in out.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                existing.add((r["arm"], r["noise"], r["seed"]))
    with out.open("a") as fh:
        n = 0
        for r in rows:
            key = (r["arm"], r["noise"], r["seed"])
            if key not in existing:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
    print(f"appended {n} qwen3-8b-base rows to {out}")


@app.local_entrypoint()
def run_grpo(iters: int = 12):
    res = grpo_remote.remote(iters=iters)
    Path("training/grpo_v21_report.json").write_text(json.dumps(res, indent=2))
    print("GRPO summary:", res.get("summary"), "adapter_exists:", res.get("adapter_exists"))
    if res.get("adapter_exists"):
        rows = eval_8b_remote.remote(
            variant="qwen3-8b-v2-grpo",
            adapter_dir="/out/v2/grpo-v21/adapter",
            seed_lo=501, seed_hi=530)
        out = Path("results/v2/episodes_8b.jsonl")
        with out.open("a") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"appended {len(rows)} qwen3-8b-v2-grpo rows to {out}")
