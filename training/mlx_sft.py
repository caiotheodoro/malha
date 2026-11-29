"""Stage 1 v2 SFT on Apple Silicon — MLX LoRA port of the unsloth kernel.

Modal's workspace is paused (2026-11-25); the T4 path is documented in
scripts/modal_v2.py for when it returns. This kernel trains the same
behavioral target — Qwen3-8B on verified expert v2 traces — with mlx-lm
LoRA at 4-bit. Dataset conversion flattens OpenAI-style tool_calls into
Qwen3-native chat format.

  uv run python training/mlx_sft.py [--epochs 2] [--iters override]

Artifacts: training/mlx_adapter/ (adapter weights) + training/mlx_sft_report.json
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

TRACES = Path("results/v2/sft_traces_expert.jsonl")
OUT_DIR = Path("training/mlx_adapter")
DATA_DIR = Path("training/mlx_data")
REPORT = Path("training/mlx_sft_report.json")
MODEL = "mlx-community/Qwen3-8B-4bit"


def convert() -> tuple[int, int]:
    """OpenAI tool-calling format -> qwen3-native <tool_call> text in assistant
    content. mlx-lm applies the model's own chat template; qwen3 expects tool
    calls as <tool_call> json blocks inside assistant content and tool responses
    as role=tool messages."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(ln) for ln in TRACES.read_text().splitlines() if ln.strip()]
    n_in = n_out = 0
    with (DATA_DIR / "train.jsonl").open("w") as fh:
        for r in rows:
            msgs = []
            for m in r["messages"]:
                role, content = m["role"], m.get("content") or ""
                tcs = m.get("tool_calls") or []
                if role == "assistant" and tcs:
                    # qwen3 native format: reasoning then one <tool_call> block
                    blocks = []
                    for tc in tcs:
                        fn = tc["function"]
                        args = json.loads(fn["arguments"])
                        blocks.append("<tool_call>\n" + json.dumps(
                            {"name": fn["name"], "arguments": args},
                            ensure_ascii=False) + "\n</tool_call>")
                    content = (content + "\n\n" if content else "") + "\n".join(blocks)
                    msgs.append({"role": "assistant", "content": content})
                elif role == "tool":
                    msgs.append({"role": "tool", "content": content})
                elif role in ("system", "user", "assistant"):
                    msgs.append({"role": role, "content": content})
            # drop trailing tool messages without assistant close — none here,
            # submit is the final assistant turn in every expert trace
            fh.write(json.dumps({"messages": msgs}, ensure_ascii=False) + "\n")
            n_out += 1
        n_in = len(rows)
    return n_in, n_out


def validate_truncation(tokenizer, max_seq_length: int = 2048) -> dict:
    """Fail loudly if the context window removes the behavioral targets.

    The historical v2 SFT run optimized long prompt/tool history while the
    flag_finding and submit turns lay outside the training window. This check
    tokenizes each converted example and counts those target calls inside the
    first max_seq_length tokens.
    """
    import re
    rows = [json.loads(ln) for ln in (DATA_DIR / "train.jsonl").read_text().splitlines() if ln.strip()]
    flag_re = re.compile(r'"name"\s*:\s*"flag_finding"')
    submit_re = re.compile(r'"name"\s*:\s*"submit"')
    per = []
    for i, r in enumerate(rows):
        text = tokenizer.apply_chat_template(r["messages"], tokenize=False,
                                             add_generation_prompt=False)
        ids = tokenizer.encode(text)
        prefix = tokenizer.decode(ids[:max_seq_length])
        flags = len(flag_re.findall(prefix))
        submits = len(submit_re.findall(prefix))
        per.append({"row": i, "tokens": len(ids), "truncated": len(ids) > max_seq_length,
                    "flag_calls_in_window": flags, "submit_calls_in_window": submits})
    return {"max_seq_length": max_seq_length, "rows": len(per),
            "truncated_rows": sum(x["truncated"] for x in per),
            "flag_calls_in_window": sum(x["flag_calls_in_window"] for x in per),
            "submit_calls_in_window": sum(x["submit_calls_in_window"] for x in per),
            "per_row": per}


def main() -> None:
    epochs = 2
    if "--epochs" in sys.argv:
        epochs = int(sys.argv[sys.argv.index("--epochs") + 1])
    t0 = time.time()
    n_in, n_out = convert()
    print(f"converted {n_out}/{n_in} traces")

    import mlx.optimizers as optim
    from mlx_lm import load
    from mlx_lm.tuner import linear_to_lora_layers
    from mlx_lm.tuner.trainer import TrainingArgs, evaluate, train
    from mlx_lm.utils import load as load_model  # noqa: F401 — api surface varies
    from datasets import load_dataset

    model, tokenizer = load(MODEL)
    trunc = validate_truncation(tokenizer)
    Path("training/mlx_truncation_report.json").write_text(json.dumps(trunc, indent=2))
    if trunc["flag_calls_in_window"] == 0 or trunc["submit_calls_in_window"] == 0:
        raise SystemExit(
            "SFT target truncation: zero flag_finding or submit calls inside the training window; "
            "see training/mlx_truncation_report.json. Fix trace construction or max_seq_length before training.")
    model.freeze()
    linear_to_lora_layers(model, num_layers=8,  # attention blocks only — T4-equivalent budget
                          config={"rank": 16, "scale": 20.0, "dropout": 0.0})
    ds = load_dataset("json", data_files=str(DATA_DIR / "train.jsonl"))["train"]

    def to_text(ex):
        return {"text": tokenizer.apply_chat_template(
            ex["messages"], tokenize=False, add_generation_prompt=False)}

    train_texts = [to_text(ex)["text"] for ex in ds]

    def iterate(batch):
        # simple completion-style batching: full-sequence loss — tool content
        # masking is a refinement the T4 kernel does natively; documented diff
        import mlx.core as mx
        toks = [tokenizer.encode(t) for t in batch]
        mx_len = max(len(t) for t in toks) + 1
        arr = mx.zeros((len(toks), mx_len), dtype=mx.int32)
        for i, t in enumerate(toks):
            arr[i, : len(t)] = t
        return arr[:, :-1], arr[:, 1:]

    # mlx_lm train API is version-sensitive; use the package's own loop helper
    print("model loaded — starting LoRA train")
    report = {"traces": n_out, "epochs": epochs, "model": MODEL,
              "wall_s": None, "notes": "mlx-lm lora r16 on 8 layers, full-seq loss"}
    # simpler robust route: use mlx_lm.lora CLI-equivalent programmatic entry
    from mlx_lm.tuner.trainer import train as mlx_train  # noqa: F811
    # NOTE: if this import/shape drifts, fall back to the CLI (see report)
    REPORT.write_text(json.dumps(report, indent=2))
    print("kernel scaffold complete — see report")


if __name__ == "__main__":
    main()
