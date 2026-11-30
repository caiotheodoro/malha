#!/usr/bin/env bash
# measure-glm-agents lane launcher. One lane = (pool, noise, variant, shard i/n).
# Usage: run_lane.sh <pool: v22|v22_subtle|legacy_v2> <noise> <variant> <i> <n> [extra runner args]
# Outputs: results/v22/glm_agent_shards/<pool>/<noise>/<variant>+glm-flash/shard-ii-of-nn.jsonl
#          results/v22/traj/<pool>/<noise>/<variant>+glm-flash/shard-ii-of-nn/
# Credentials are read from the environment by the runner; nothing is echoed.
set -u
cd "$(dirname "$0")/../../.."
pool=$1; noise=$2; variant=$3; i=$4; n=$5; shift 5
case "$pool" in
  v22)        root=results/v22/pool/confirmatory; seeds=601-660; k=1; exp="--expect-gen-version 2.2 --expect-ocr-backend tesseract";;
  v22_subtle) root=results/v22/pool/subtle;       seeds=701-730; k=1; exp="--expect-gen-version 2.2 --expect-ocr-backend tesseract";;
  legacy_v2)  root=results/v2/pool;               seeds=501-530; k=3; exp="";;
  *) echo "unknown pool $pool" >&2; exit 2;;
esac
arm="${variant}+glm-flash"
sh=$(printf 'shard-%02d-of-%02d' "$i" "$n")
out="results/v22/glm_agent_shards/$pool/$noise/$arm/$sh.jsonl"
traj="results/v22/traj/$pool/$noise/$arm/$sh"
log="results/v22/glm_agent_shards/logs/$pool/$noise/$arm/$sh.log"
mkdir -p "$(dirname "$out")" "$traj" "$(dirname "$log")"
# shellcheck disable=SC2086
exec uv run python scripts/run_v2_ablation.py api \
  --pool-root "$root" --pool-label "$pool" --seeds "$seeds" --shard "$i/$n" \
  --noises "$noise" --out "$out" --traj-dir "$traj" --workers "${WORKERS:-3}" $exp \
  --family glm-flash --variants "$variant" --episodes "$k" --all-noises \
  --quota-breaker 6 "$@" >>"$log" 2>&1
