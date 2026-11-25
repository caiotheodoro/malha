#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
set -a; source .env 2>/dev/null; set +a
while pgrep -f "run_v2_ablation.py api --family deepseek --noises clean" > /dev/null; do
  sleep 120
done
echo "$(date): deepseek clean done — launching noise" >> /tmp/malha-chain.log
uv run python -u scripts/run_v2_ablation.py api --family deepseek \
  --noises mild_scan,noisy_scan --workers 2 >> /tmp/malha-deepseek-noise.log 2>&1
echo "$(date): deepseek chain complete" >> /tmp/malha-chain.log
