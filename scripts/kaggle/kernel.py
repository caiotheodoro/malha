# Kaggle kernel — malha qwen3-8b SFT smoke. Self-contained: the kernel only
# needs the malha-traces dataset attached (traces.jsonl) — no private repo.
#
# Push: kaggle kernels push -p scripts/kaggle (needs kernel-metadata.json).
# Quota: ~30 GPU-hrs/week on T4/P100; 14 traces x 2 epochs is minutes.

import json
import subprocess
import sys

DATASET = "/kaggle/input/malha-traces/traces.jsonl"
OUT = "/kaggle/working/lora-qwen3-8b-v1"
SCRIPT = "/kaggle/working/sft_standalone.py"

subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                "unsloth", "trl", "datasets"], check=True)

# the standalone trainer ships inside this repo at scripts/sft_standalone.py;
# kaggle uploads the whole code_file dir, so it sits next to this file.
import shutil
shutil.copy("sft_standalone.py", SCRIPT)

r = subprocess.run([sys.executable, SCRIPT,
                    "--dataset", DATASET, "--out", OUT, "--epochs", "2"],
                   check=False, capture_output=True, text=True)
print(r.stdout[-3000:])
print(r.stderr[-2000:], file=sys.stderr)

subprocess.run(["tar", "-czf", "/kaggle/working/lora.tar.gz",
                "-C", "/kaggle/working", "lora-qwen3-8b-v1"], check=False)
print(json.dumps({"done": True, "out": OUT}))
