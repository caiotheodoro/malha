#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
set -a; source .env 2>/dev/null; set +a
while pgrep -f "mlx_eval.py" > /dev/null; do sleep 120; done
echo "$(date): base eval done — launching shaped grpo" >> /tmp/malha-chain.log
uv run python -u training/mlx_grpo.py --adapter none --worlds 301-308 --samples 4 --iters 16 > /tmp/malha-v21-grpo.log 2>&1
echo "$(date): shaped grpo exited rc=$?" >> /tmp/malha-chain.log
if uv run python -c "import json; r=json.load(open('training/grpo_report.json')); raise SystemExit(0 if r.get('validated') else 1)" 2>/dev/null; then
  echo "$(date): grpo validated — launching locked-seed grpo eval" >> /tmp/malha-chain.log
  uv run python -u training/mlx_eval.py --variant grpo --adapter training/mlx_adapter_grpo --noise clean --seeds 501-530 > /tmp/malha-v21-grpoeval.log 2>&1
  echo "$(date): grpo eval done rc=$?" >> /tmp/malha-chain.log
else
  echo "$(date): grpo reversal clause fired — no validated groups" >> /tmp/malha-chain.log
fi
uv run python scripts/build_v2_tables.py > /tmp/malha-v21-tables.log 2>&1
echo "$(date): tables rebuilt" >> /tmp/malha-chain.log
