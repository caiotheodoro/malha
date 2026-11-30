#!/bin/bash
# persistent fill: loops noisy+v1 until coverage complete or 36h pass.
# gemini free-tier quota resets daily; 429 storms are expected and ignored.
cd "$(dirname "$0")/.." || exit 1
set -a; source .env 2>/dev/null; set +a
end=$((SECONDS + 129600))
while [ $SECONDS -lt $end ]; do
  good=$(python3 -c "
import json
rows = [json.loads(l) for l in open('results/v2/episodes_api.jsonl') if l.strip()]
gn = sum(1 for r in rows if 'gemini' in r['arm'] and r.get('noise')=='noisy_scan' and 'error' not in r)
v1 = sum(1 for r in rows if r['arm'].startswith('agent_v1') and 'error' not in r)
print(f'{gn} {v1}')" 2>/dev/null)
  gn=$(echo "$good" | cut -d' ' -f1); v1=$(echo "$good" | cut -d' ' -f2)
  [ "${gn:-0}" -ge 90 ] && [ "${v1:-0}" -ge 88 ] && echo "$(date): gemini coverage complete" >> /tmp/malha-chain.log && break
  if [ "${gn:-0}" -lt 90 ]; then
    uv run python -u scripts/run_v2_ablation.py api --family gemini-flash --noises noisy_scan --workers 1 >> /tmp/malha-flash-noise.log 2>&1
  fi
  if [ "${v1:-0}" -lt 88 ]; then
    uv run python -u scripts/run_v2_ablation.py api --family gemini-flash --noises clean --with-v1 --workers 1 >> /tmp/malha-flash-v1.log 2>&1
  fi
  sleep 600
done
