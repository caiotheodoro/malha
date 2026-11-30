#!/usr/bin/env bash
# frontier bonus lane. Usage: run_lane.sh <variant> [extra runner args]
# Credentials come from the environment; nothing is echoed.
set -u
cd "$(dirname "$0")/../../.."
variant=$1; shift
arm="${variant}+deepseek"; sh=shard-00-of-02
out="results/v22/frontier_shards/v22/noisy_scan/$arm/$sh.jsonl"
traj="results/v22/frontier_traj/v22/noisy_scan/$arm/$sh"
log="results/v22/frontier_shards/logs/$arm.$sh.log"
mkdir -p "$(dirname "$out")" "$traj"
exec .venv/bin/python scripts/run_v2_ablation.py api \
  --pool-root results/v22/pool/confirmatory --pool-label v22 --seeds 601-660 --shard 0/2 \
  --noises noisy_scan --out "$out" --traj-dir "$traj" --workers "${WORKERS:-2}" \
  --expect-gen-version 2.2 --expect-ocr-backend tesseract \
  --family deepseek --variants "$variant" --episodes 1 --all-noises \
  --quota-breaker 4 "$@" >>"$log" 2>&1
