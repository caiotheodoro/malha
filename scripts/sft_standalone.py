"""Standalone qwen3-8b QLoRA SFT — zero malha deps, runs on Kaggle T4 or Modal.

  pip install unsloth trl datasets
  python sft_standalone.py --dataset traces.jsonl --out /out/lora
"""

import argparse
import json

MODEL = "unsloth/Qwen3-8B-bnb-4bit"   # 4-bit base + LoRA fits T4 16GB


def train(dataset_path: str, out_dir: str, epochs: int = 2,
          max_len: int = 4096) -> dict:
    import torch
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    with open(dataset_path) as fh:
        rows = [json.loads(l) for l in fh if l.strip()]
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
