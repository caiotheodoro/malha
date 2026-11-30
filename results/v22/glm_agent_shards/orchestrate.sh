#!/usr/bin/env bash
# measure-glm-agents orchestrator: phases in priority order, bounded retries, cost guard.
# Stops (does not loop) when total measured cost exceeds COST_CAP_USD or a lane
# still fails after MAX_TRIES attempts.
set -u
cd "$(dirname "$0")/../../.."
D=results/v22/glm_agent_shards
COST_CAP_USD=${COST_CAP_USD:-45}
MAX_TRIES=${MAX_TRIES:-4}
olog=$D/logs/orchestrator.log
say(){ echo "$(date -u +%FT%TZ) $*" >>"$olog"; }
cost(){ python3 - <<'P'
import json,glob
t=0.0
for f in glob.glob('results/v22/glm_agent_shards/**/*.jsonl',recursive=True):
    if f.endswith('.runs.jsonl'): continue
    for l in open(f):
        try: t+=json.loads(l).get('cost_usd') or 0
        except Exception: pass
print(f"{t:.4f}")
P
}
over(){ python3 -c "import sys;sys.exit(0 if float('$1')>float('$COST_CAP_USD') else 1)"; }
lane(){ # pool noise variant i n
  local t rc
  for t in $(seq 1 "$MAX_TRIES"); do
    c=$(cost); if over "$c"; then say "COST CAP hit ($c > $COST_CAP_USD) before $*"; return 99; fi
    "$D/run_lane.sh" "$@"; rc=$?
    say "lane $* try=$t rc=$rc cost_so_far=$(cost)"
    [ "$rc" = 0 ] && return 0
    [ "$rc" = 3 ] && return 3
    if [ "$rc" = 75 ]; then sleep 600; else sleep 90; fi
  done
  return "$rc"
}
phase(){ # name pool noise n variants...
  local name=$1 pool=$2 noise=$3 n=$4; shift 4
  say "PHASE $name start"
  local pids=()
  for v in "$@"; do for i in $(seq 0 $((n-1))); do lane "$pool" "$noise" "$v" "$i" "$n" & pids+=($!); done; done
  local bad=0; for p in "${pids[@]}"; do wait "$p" || bad=$((bad+1)); done
  say "PHASE $name end failed_lanes=$bad cost=$(cost)"
  c=$(cost); if over "$c"; then say "STOP: cost cap"; exit 99; fi
}
say "orchestrator start pid=$$ cap=$COST_CAP_USD"
phase P1_v22_noisy    v22        noisy_scan 4 agent_v2_vlm agent_v2_fixed agent_v2_vlm_book4
phase P2_legacy_noisy legacy_v2  noisy_scan 3 agent_v2_vlm_book4
phase P3_v22_clean    v22        clean      4 agent_v2_fixed
phase P4_subtle_clean v22_subtle clean      2 agent_v2_fixed
phase P5_subtle_noisy v22_subtle noisy_scan 2 agent_v2_fixed agent_v2_vlm agent_v2_vlm_book4
say "orchestrator done cost=$(cost)"
