"""Training driver — QLoRA SFT on curated auditoria traces (qwen3-8b).

Runs wherever torch + unsloth exist: Kaggle T4/P100 sessions, Modal jobs.
GRPO is deliberately a stub: the RLVR phase is a custom rollout loop
(generate env episodes under the served policy, score with the verifier,
policy-gradient the log-probs — the reconforge recipe) and lands when SFT
shows the arm moves.

  python -m malha.model.train.entry --dataset traces.jsonl --out /kaggle/working/lora
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

MODEL = "unsloth/Qwen3-8B-bnb-4bit"   # 4-bit base + LoRA fits T4 16GB


def load_messages_dataset(path: str | Path):
    from datasets import Dataset
    rows = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    return Dataset.from_list([{"messages": r["messages"]} for r in rows])


def train_sft(dataset_path: str, out_dir: str, epochs: int = 1,
              max_len: int = 4096) -> dict:
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    model, tok = FastLanguageModel.from_pretrained(
        MODEL, max_seq_length=max_len, load_in_4bit=True)
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=32, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"])
    ds = load_messages_dataset(dataset_path)
    cfg = SFTConfig(
        output_dir=out_dir, num_train_epochs=epochs,
        per_device_train_batch_size=1, gradient_accumulation_steps=8,
        learning_rate=2e-4, lr_scheduler_type="cosine", warmup_ratio=0.05,
        logging_steps=5, save_strategy="epoch", bf16=False, fp16=True,
        report_to=[], seed=11, max_seq_length=max_len,
        dataset_text_field="messages")
    trainer = SFTTrainer(model=model, tokenizer=tok, train_dataset=ds, args=cfg)
    stats = trainer.train()
    trainer.save_model(out_dir)
    return {"train_loss": stats.training_loss, "out": out_dir, "model": MODEL}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["sft", "grpo"], default="sft")
    ap.add_argument("--epochs", type=int, default=1)
    args = ap.parse_args()
    if args.mode == "grpo":
        raise NotImplementedError(
            "GRPO is a custom env-rollout loop (verifier-scored episodes), "
            "not a stock trainer — lands after the SFT arm shows movement; "
            "see docs/DECISIONS.md D014")
    print(json.dumps(train_sft(args.dataset, args.out, args.epochs)))


if __name__ == "__main__":
    main()
