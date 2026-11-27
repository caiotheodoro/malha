#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
set -a; source .env 2>/dev/null; set +a
# retry smoke until pass (quota storms expected), then launch v2.1 matrix
for i in $(seq 1 200); do
  if grep -q "VLM SMOKE" /tmp/malha-v21-smoke.log 2>/dev/null; then break; fi
  uv run python -u -c "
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
print('VLM SMOKE:', {k: str(s[k]) for k in ('tp','fp','fn','expected_loss_brl')}, 'calls:', res['n_tool_calls'], 'rej:', res['n_rejected'])
" > /tmp/malha-v21-smoke.log 2>&1
  grep -q "VLM SMOKE" /tmp/malha-v21-smoke.log && break
  sleep 300
done
if grep -q "VLM SMOKE" /tmp/malha-v21-smoke.log; then
  echo "$(date): vlm smoke passed — launching v2.1 matrix" >> /tmp/malha-chain.log
  uv run python -u scripts/run_v2_ablation.py api --family gemini-flash --variants agent_v2_vlm --noises clean,mild_scan,noisy_scan --workers 2 --out episodes_v21.jsonl > /tmp/malha-v21-matrix.log 2>&1
  uv run python -u scripts/run_v2_ablation.py api --family gemini-flash --variants agent_v2_fixed --noises clean --workers 2 --out episodes_v21.jsonl >> /tmp/malha-v21-matrix.log 2>&1
  echo "$(date): v2.1 api matrix complete" >> /tmp/malha-chain.log
else
  echo "$(date): vlm smoke never passed after retries" >> /tmp/malha-chain.log
fi
