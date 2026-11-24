"""Modal app for the same SFT job — runs inside the $30/mo free credit pool.

  modal run scripts/modal_job.py --dataset-path data/traces.jsonl

One-off setup: `pip install modal && modal setup` (token lives in
~/.modal.toml — do it on a machine with the repo).
"""

import modal

app = modal.App("malha-sft")
vol = modal.Volume.from_name("malha-traces", create_if_missing=True)
image = (modal.Image.debian_slim()
         .pip_install("unsloth", "trl", "datasets", "torch"))


@app.function(image=image, gpu="T4", volumes={"/data": vol}, timeout=3600)
def train(dataset_path: str, out: str = "/data/lora-qwen3-8b-v1", epochs: int = 2):
    import sys
    sys.path.insert(0, "/data/repo")  # repo tree synced to the volume
    from malha.model.train.entry import train_sft
    return train_sft(dataset_path, out, epochs)


@app.local_entrypoint()
def main(dataset_path: str = "/data/traces.jsonl", epochs: int = 2):
    print(train.remote(dataset_path, epochs=epochs))
