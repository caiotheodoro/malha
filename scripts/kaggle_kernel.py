"""Kaggle kernel for the qwen3-8b SFT run — paste/push as a Kaggle notebook.

Setup on the Kaggle side:
  1. New notebook on kaggle.com, accelerator = T4 x2 (or P100).
  2. Add dataset "malha-traces" holding traces.jsonl (upload artifacts via
     `kaggle datasets create -p data/ -u` after curating).
  3. Attach the malha repo: Settings > Add-Ons can't pull private repos, so
     bundle what training needs — this script vendored inline + the wheel.
     `uv build` produces dist/malha-*.whl; upload it into the dataset too.
  4. pip install unsloth trl datasets, then run this file's cells.

Weekly quota is ~30 GPU-hrs; one epoch over a few hundred short traces fits
in a fraction of it. Checkpoint lands in /kaggle/working/lora — download it
or push to a Kaggle dataset for the eval VM.
"""

# cell 1 — deps (uncomment inside Kaggle)
# !pip install -q unsloth trl datasets

# cell 2 — data + train
DATASET = "/kaggle/input/malha-traces/traces.jsonl"
OUT = "/kaggle/working/lora-qwen3-8b-v1"

import subprocess
import sys

print(subprocess.run([
    sys.executable, "-m", "malha.model.train.entry",
    "--dataset", DATASET, "--out", OUT, "--epochs", "2"],
    check=False, capture_output=True, text=True).stdout[-2000:])

# cell 3 — archive
# !tar -czf /kaggle/working/lora.tar.gz -C /kaggle/working lora-qwen3-8b-v1
