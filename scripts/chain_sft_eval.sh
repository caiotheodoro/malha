#!/bin/bash
# when SFT v2 training exits: gate probe -> sft eval -> base eval, unattended.
cd "$(dirname "$0")/.." || exit 1
while pgrep -f "mlx_lm.lora" > /dev/null; do sleep 60; done
echo "$(date): training done — gate probe" >> /tmp/malha-chain.log
uv run python -u training/mlx_gate_probe.py --adapter training/mlx_adapter_v2 \
  >> /tmp/malha-gate.log 2>&1
GATE=$(python3 -c "import json; print(json.load(open('training/gate_probe_report.json'))['gate'])" 2>/dev/null)
echo "$(date): gate=$GATE" >> /tmp/malha-chain.log
if [ "$GATE" = "pass" ]; then
  uv run python -u training/mlx_eval.py --variant sft --adapter training/mlx_adapter_v2 \
    --noise clean >> /tmp/malha-eval-sft.log 2>&1
  echo "$(date): sft eval done — base eval" >> /tmp/malha-chain.log
  uv run python -u training/mlx_eval.py --variant base --noise clean \
    >> /tmp/malha-eval-base.log 2>&1
  echo "$(date): base eval done" >> /tmp/malha-chain.log
else
  echo "$(date): GATE FAIL — eval not run, inspect gate probe" >> /tmp/malha-chain.log
fi
