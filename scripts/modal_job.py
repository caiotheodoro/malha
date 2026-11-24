"""Modal app for the same SFT job — runs inside the $30/mo free credit pool.

  modal run scripts/modal_job.py

One-off setup already done (`modal profile current` -> dev-caiotheodoro).
Uploads traces.jsonl + sft_standalone.py into a volume, runs on T4.
"""

import modal

app = modal.App("malha-sft")
vol = modal.Volume.from_name("malha-data", create_if_missing=True)
image = (modal.Image.debian_slim()
         .pip_install("unsloth", "trl", "datasets", "torch")
         .add_local_file("scripts/sft_standalone.py", "/root/sft_standalone.py")
         .add_local_file("data/traces.jsonl", "/data/traces.jsonl"))


@app.function(image=image, gpu="T4", volumes={"/out": vol}, timeout=3600)
def train(epochs: int = 2):
    import json
    import subprocess
    import sys
    r = subprocess.run(
        [sys.executable, "/root/sft_standalone.py",
         "--dataset", "/data/traces.jsonl",
         "--out", "/out/lora-qwen3-8b-v1", "--epochs", str(epochs)],
        check=False, capture_output=True, text=True)
    print(r.stdout[-3000:])
    print(r.stderr[-1500:], file=sys.stderr)
    vol.commit()
    return {"done": r.returncode == 0}


@app.local_entrypoint()
def main(epochs: int = 2):
    print(train.remote(epochs))
