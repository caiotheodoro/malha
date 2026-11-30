# Kaggle kernel — malha qwen3-8b SFT smoke. Self-contained: the kernel only
# needs the malha-traces dataset attached (traces.jsonl) — no private repo.
# sft_standalone.py is embedded below because script kernels ship one file.
#
# Push: kaggle kernels push -p scripts/kaggle
# Quota: ~30 GPU-hrs/week on T4/P100; 14 traces x 2 epochs is minutes.

import json
import subprocess
import sys

OUT = "/kaggle/working/lora-qwen3-8b-v2"

SFT_SRC = r'''
import argparse
import json

MODEL = "unsloth/Qwen3-8B-bnb-4bit"   # 4-bit base + LoRA fits T4 16GB


def train(dataset_path: str, out_dir: str, epochs: int = 2,
          max_len: int = 4096) -> dict:
    import torch
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    rows = [json.loads(l) for l in open(dataset_path) if l.strip()]
    for r in rows:
        for m in r["messages"]:
            if m.get("content") is None:
                m["content"] = ""
    ds = Dataset.from_list([{"messages": r["messages"]} for r in rows])
    model, tok = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=max_len, load_in_4bit=True,
        dtype=torch.float16)
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"])
    import inspect
    want = {"output_dir": out_dir, "num_train_epochs": epochs,
            "per_device_train_batch_size": 1, "gradient_accumulation_steps": 8,
            "learning_rate": 2e-4, "logging_steps": 5, "save_strategy": "epoch",
            "report_to": [], "seed": 11, "max_length": max_len,
            "bf16": False,
            
            "max_seq_length": max_len}
    ok = set(inspect.signature(SFTConfig.__init__).parameters)
    cfg = SFTConfig(**{k: v for k, v in want.items() if k in ok})
    tkw = {"model": model, "train_dataset": ds, "args": cfg,
           "tokenizer": tok, "processing_class": tok}
    ok2 = set(inspect.signature(SFTTrainer.__init__).parameters)
    trainer = SFTTrainer(**{k: v for k, v in tkw.items() if k in ok2})
    stats = trainer.train()
    trainer.save_model(out_dir)
    return {"train_loss": stats.training_loss, "out": out_dir,
            "model": MODEL, "n_traces": len(rows)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=int, default=2)
    a = ap.parse_args()
    print(json.dumps(train(a.dataset, a.out, a.epochs)))
'''

import glob
import os

print("input tree:", os.listdir("/kaggle/input") if os.path.isdir("/kaggle/input") else "NONE")
hits = glob.glob("/kaggle/input/**/traces.jsonl", recursive=True)
print("traces found:", hits)
DATASET = hits[0]

subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                "unsloth", "trl", "datasets"], check=True)

with open("/kaggle/working/sft_standalone.py", "w") as f:
    f.write(SFT_SRC)

r = subprocess.run([sys.executable, "/kaggle/working/sft_standalone.py",
                    "--dataset", DATASET, "--out", OUT, "--epochs", "2"],
                   check=False, capture_output=True, text=True)
print(r.stdout[-3000:])
print(r.stderr[-2000:], file=sys.stderr)

subprocess.run(["tar", "-czf", "/kaggle/working/lora.tar.gz",
                "-C", "/kaggle/working", "lora-qwen3-8b-v2"], check=False)
print(json.dumps({"done": True, "out": OUT}))
