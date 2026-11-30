#!/bin/bash
# self-continuing chain: when the flash clean matrix exits, launch noise cells
# + the agent_v1 contrast arm. Keeps the pipeline moving unattended.
cd "$(dirname "$0")/.." || exit 1
set -a; source .env 2>/dev/null; set +a

# wait for the flash clean matrix (run_v2_ablation api gemini-flash) to exit
while pgrep -f "run_v2_ablation.py api --family gemini-flash --noises clean" > /dev/null; do
  sleep 120
done
echo "$(date): flash clean matrix done — launching noise matrix" >> /tmp/malha-chain.log

uv run python -u scripts/run_v2_ablation.py api --family gemini-flash \
  --noises mild_scan,noisy_scan --workers 4 >> /tmp/malha-flash-noise.log 2>&1
echo "$(date): flash noise matrix done — launching v1 contrast" >> /tmp/malha-chain.log

uv run python -u scripts/run_v2_ablation.py api --family gemini-flash \
  --noises clean --with-v1 --workers 4 >> /tmp/malha-flash-v1.log 2>&1
echo "$(date): chain complete" >> /tmp/malha-chain.log
