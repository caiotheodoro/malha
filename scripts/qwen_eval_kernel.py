"""malha qwen eval — base qwen3-8b vs SFT-v2 adapter on C2 pool seeds 201-205.

Same protocol as API arms: TOOL_BUDGET=60, temperature 0, identical SYSTEM +
TOOLS + scoring. k=1 smoke — first read, variance caveat applies (D012).
Base arm episodes double as the never-measured qwen3-8b baseline.
"""

import json
import subprocess
import sys

import glob
whl = sorted(glob.glob("/kaggle/input/**/malha-*.whl", recursive=True))
assert whl, "malha wheel missing"
subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                "unsloth", whl[-1]], check=True)

import gc
import tarfile
import time
from decimal import Decimal
from pathlib import Path

MODEL = "unsloth/Qwen3-8B-bnb-4bit"
MAX_CTX = 6144
MAX_NEW = 512
TOOL_BUDGET = 60
SEEDS = [201]
OUT = Path("/kaggle/working/qwen_eval")

from malha.env.env import AuditoriaEnv
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.model.api import SYSTEM, TOOLS


def find_world(seed: int) -> Path:
    for p in glob.glob(f"/kaggle/input/**/c2pool/seed{seed}", recursive=True):
        return Path(p)
    root = Path("/kaggle/working/pool")
    if not (root / "c2pool").exists():
        tars = glob.glob("/kaggle/input/**/c2pool.tar.gz", recursive=True)
        assert tars, "c2pool missing (neither dir nor tarball)"
        import tarfile
        root.mkdir(exist_ok=True)
        with tarfile.open(tars[0]) as t:
            t.extractall(root)
    return root / "c2pool" / f"seed{seed}"


def rollout(model, tok, wdir: Path) -> dict:
    env = AuditoriaEnv(wdir, arm="qwen-eval")
    probe = []
    obs = env.reset()
    brief = (f"{obs['instruction']}\n\nArquivos do conjunto:\n" +
             "\n".join(f"- {f}" for f in obs["files"]))
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": brief}]
    import torch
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
                                 do_sample=False,
                                 pad_token_id=tok.eos_token_id)
        gen_text = tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True)
        probe.append({"turn": n_calls, "raw": gen_text[:600]})
        messages.append({"role": "assistant", "content": gen_text})
        actions = parse_actions(gen_text)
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
    Path("/kaggle/working/probe.json").write_text(json.dumps(probe, indent=1))
    return {"loss_brl": sc["expected_loss_brl"], "n_calls": n_calls,
            "n_findings": len(findings), "tp": sc["tp"], "fp": sc["fp"],
            "fn": sc["fn"]}


def parse_actions(text: str):
    import re
    actions = []
    for m in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.S):
        try:
            spec = json.loads(m.group(1))
            actions.append(Action(kind=spec.get("name", "submit"),
                                  args=spec.get("arguments", {})))
        except (json.JSONDecodeError, TypeError):
            continue
    return actions


def run_arm(model, tok, arm_name: str) -> list[dict]:
    rows = []
    for seed in SEEDS:
        wdir = find_world(seed)
        t0 = time.time()
        r = rollout(model, tok, wdir)
        rows.append({"arm": arm_name, "seed": seed, "time_s": round(time.time() - t0), **r})
        print(json.dumps(rows[-1]), flush=True)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "rows.json").write_text(json.dumps(rows, indent=1))
    return rows


def main():
    from unsloth import FastLanguageModel
    all_rows = []
    # base arm rows already measured (results/qwen_eval_base_rows.json in repo)
    # 2) sft arm
    model, tok = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=MAX_CTX + MAX_NEW, load_in_4bit=True)
    tars = glob.glob("/kaggle/input/**/lora.tar.gz", recursive=True)
    if tars:
        adir = Path("/kaggle/working/sft_adapter")
        adir.mkdir(exist_ok=True)
        with tarfile.open(tars[0]) as t:
            t.extractall(adir)
    else:
        # kaggle auto-extracts tarballs — use the exploded dir in place
        hits = sorted(glob.glob("/kaggle/input/**/adapter_config.json", recursive=True))
        assert hits, "adapter missing (neither tarball nor extracted)"
        adir = Path(hits[0]).parent
    inner = sorted(Path(adir).glob("**/adapter_config.json"))
    assert inner, "adapter_config.json not found under extracted tree"
    model.load_adapter(str(inner[0].parent))
    all_rows += run_arm(model, tok, "qwen3-8b-sft-v2")
    (OUT / "rows.json").write_text(json.dumps(all_rows, indent=1))
    print(json.dumps({"status": "complete", "n_rows": len(all_rows)}))


main()
