#!/bin/bash
# waits for sft eval completion, then runs grpo smoke with exclusive gpu,
# then (if smoke validates reward variance) the full grpo run.
cd "$(dirname "$0")/.." || exit 1
echo "$(date): chain armed — waiting for eval" >> /tmp/malha-chain.log
while true; do
  if ! pgrep -f "mlx_eval.py" > /dev/null; then
    rows=$(grep -c seed /tmp/malha-eval-sft.log 2>/dev/null || echo 0)
    if [ "$rows" -ge 28 ]; then
      echo "$(date): eval done ($rows rows) — launching grpo smoke" >> /tmp/malha-chain.log
      uv run python -u training/mlx_grpo.py --worlds 301-302 --samples 2 --iters 2 > /tmp/malha-grpo-smoke.log 2>&1
      echo "$(date): grpo smoke exited rc=$?" >> /tmp/malha-chain.log
      if [ -f training/grpo_report.json ]; then
        # launch full run ONLY if the smoke shows nonzero reward variance —
        # zero-variance groups carry no gradient signal (skip telemetry).
        nz=$(python3 -c "
import json
r = json.load(open('training/grpo_report.json'))
iters = r.get('iters', [])
nz = sum(1 for i in iters if i.get('reward_std', 0) > 1e-9)
print(nz)" 2>/dev/null || echo 0)
        if [ "${nz:-0}" -gt 0 ]; then
          echo "$(date): smoke shows reward variance ($nz nonzero groups) — launching full grpo" >> /tmp/malha-chain.log
          uv run python -u training/mlx_grpo.py --worlds 301-308 --samples 4 --iters 20 > /tmp/malha-grpo-full.log 2>&1
          echo "$(date): full grpo exited rc=$?" >> /tmp/malha-chain.log
        else
          echo "$(date): smoke reward_std=0 everywhere — full grpo NOT launched (no signal; needs data/init repair)" >> /tmp/malha-chain.log
        fi
      fi
      break
    fi
  fi
  sleep 120
done
