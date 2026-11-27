"""Stage 1 v2 SFT — Qwen3-8B QLoRA on verified agent_v2_ledger traces.
Self-contained for Kaggle T4 / Modal. Dataset: results/v2/sft_traces.jsonl
(curated by scripts/curate_v2_traces.py — zero-FP, submitted, <=3500 tokens).

  pip install unsloth trl datasets
  python sft_v2_kernel.py --dataset sft_traces.jsonl --out /out/lora-v2

Behavioral gate (pre-reg §8 reversal): after training, the checkpoint must
emit well-formed <tool_call> blocks and at least one flag_finding on 3 probe
worlds — a checkpoint that only learned opening loops is not evaluated.
"""
import argparse
import json

MODEL = "unsloth/Qwen3-8B-bnb-4bit"
MAX_LEN = 4096


def train(dataset_path: str, out_dir: str, epochs: int = 2) -> dict:
    import torch
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    with open(dataset_path) as fh:
        rows = [json.loads(ln) for ln in fh if ln.strip()]
    for r in rows:
        for m in r["messages"]:
            if m.get("content") is None:
                m["content"] = ""
    # training on assistant turns only: TRL completion-only loss masking keeps
    # tool observations out of the loss — the model learns decisions, not data
    ds = Dataset.from_list([{"messages": r["messages"]} for r in rows])
    model, tok = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=MAX_LEN, load_in_4bit=True, dtype=torch.float16)
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"])
    import inspect
    want = {"output_dir": out_dir, "num_train_epochs": epochs,
            "per_device_train_batch_size": 1, "gradient_accumulation_steps": 8,
            "learning_rate": 2e-4, "logging_steps": 5, "save_strategy": "epoch",
            "report_to": [], "seed": 11, "max_length": MAX_LEN, "bf16": False,
            "assistant_only_loss": True, "max_seq_length": MAX_LEN}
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
