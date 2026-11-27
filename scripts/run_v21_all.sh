#!/usr/bin/env bash
# Turnkey D033 v2.1 execution script (run on host macOS with network + Metal GPU).
# Closes all open v2.1 cells without mutating frozen v2.0 artifacts:
#   1. VLM smoke test (seed 101 noisy_scan)
#   2. True multimodal VLM arm (agent_v2_vlm+gemini-flash) on clean/mild/noisy -> episodes_v21.jsonl
#   3. Fixed text-only ledger arm (agent_v2_fixed+gemini-flash) on clean -> episodes_v21.jsonl
#   4. Locked-seed base Qwen3-8B eval (seeds 501-530, clean) -> episodes_8b.jsonl
#   5. Ledger-shaped warm-up GRPO on train seeds 301-308 -> training/mlx_adapter_grpo
#   6. Locked-seed GRPO eval (seeds 501-530, clean) -> episodes_8b.jsonl
#   7. Rebuild all canonical Gate-4 tables & recompile paper/malha.pdf
set -euo pipefail

cd "$(dirname "$0")/.."

# Load API keys from .env if present
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

echo "=== [1/7] VLM smoke test (seed 101, noisy_scan) ==="
uv run python -c "
import json
from decimal import Decimal
from pathlib import Path
from malha.forge.generator import build_world, emit
from malha.env.env import AuditoriaEnvV2
from malha.model.api import make_arm_v2
from malha.eval.scorer import score

d = Path('/tmp/malha_v21_smoke')
w = build_world(101, defect_classes=['sequence_gap', 'cutoff_violation', 'scan_value_alteration'])
emit(w, d, scan_noise='noisy_scan')
env = AuditoriaEnvV2(d, arm='agent_v2_vlm+gemini-flash', enforce_ledger=True)
res = make_arm_v2('agent_v2_vlm+gemini-flash').run(env, Path('/tmp/malha_v21_smoke_traj.jsonl'))
defects = json.loads((d / 'defects.json').read_text())
receita = Decimal(json.loads((d / 'world.json').read_text())['truth_fields']['receita_bruta'])
s = score(defects, res['findings'], receita, 'neutral')
print('VLM SMOKE:', {k: s[k] for k in ('tp','fp','fn','expected_loss_brl')}, 'calls:', res['n_tool_calls'], 'rej:', res['n_rejected'])
assert s['tp'] >= 1, 'VLM smoke produced 0 TP'
"

echo "=== [2/7] True VLM matrix (agent_v2_vlm+gemini-flash, clean/mild/noisy) ==="
uv run python -u scripts/run_v2_ablation.py api \
  --family gemini-flash \
  --variants agent_v2_vlm \
  --noises clean,mild_scan,noisy_scan \
  --workers 3 \
  --out episodes_v21.jsonl

echo "=== [3/7] Fixed text-only ledger arm (agent_v2_fixed+gemini-flash, clean) ==="
uv run python -u scripts/run_v2_ablation.py api \
  --family gemini-flash \
  --variants agent_v2_fixed \
  --noises clean \
  --workers 3 \
  --out episodes_v21.jsonl

echo "=== [4/7] Locked-seed base Qwen3-8B eval (H4 baseline) ==="
uv run python -u training/mlx_eval.py --variant base --noise clean --seeds 501-530

echo "=== [5/7] Ledger-shaped warm-up GRPO (train seeds 301-308) ==="
uv run python -u training/mlx_grpo.py --adapter none --worlds 301-308 --samples 4 --iters 16

echo "=== [6/7] Locked-seed GRPO eval (if validated) ==="
if uv run python -c "import json; r=json.load(open('training/grpo_report.json')); raise SystemExit(0 if r.get('validated') else 1)"; then
  uv run python -u training/mlx_eval.py --variant grpo --adapter training/mlx_adapter_grpo --noise clean --seeds 501-530
else
  echo "GRPO reversal clause fired (no nonzero variance group); skipping GRPO test eval."
fi

echo "=== [7/7] Rebuild Gate-4 tables and recompile PDF ==="
uv run python scripts/build_v2_tables.py
(cd paper && tectonic malha.tex)
echo "ALL DONE."
