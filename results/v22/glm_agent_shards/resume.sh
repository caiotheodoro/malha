#!/usr/bin/env bash
# measure-glm-agents RESUME (not launched by the lane that wrote it — see STATUS.json).
# Differences from orchestrate.sh, both learned from the 2026-11-30 07:08Z run:
#  1. A provider usage-window 429 ("usage limit reached") stops the WHOLE run at once
#     (orchestrate.sh retried every lane 4x in 6 minutes and would have walked into
#     the next phases writing only error rows).
#  2. Phase order follows PRE-REGISTRATION-V3 §3/§5: finish the confirmatory noisy cells
#     (H1-H3), then the two clean `fixed` cells H5 needs, then subtle noisy (secondary),
#     then the legacy hybrid (exploratory) last.
# Resume-safe: finished (seed, episode) cells are skipped by the runner; one writer per shard.
set -u
cd "$(dirname "$0")/../../.."
D=results/v22/glm_agent_shards
COST_CAP_USD=${COST_CAP_USD:-45}
MAX_TRIES=${MAX_TRIES:-2}
olog=$D/logs/orchestrator.log
STOP=$D/logs/STOP_QUOTA
rm -f "$STOP"
say(){ echo "$(date -u +%FT%TZ) [resume] $*" >>"$olog"; }
cost(){ python3 - <<'P'
import json,glob
t=0.0
for f in glob.glob('results/v22/glm_agent_shards/**/shard-*.jsonl',recursive=True):
    if f.endswith('.runs.jsonl'): continue
    for l in open(f):
        try: t+=json.loads(l).get('cost_usd') or 0
        except Exception: pass
print(f"{t:.4f}")
P
}
over(){ python3 -c "import sys;sys.exit(0 if float('$1')>float('$COST_CAP_USD') else 1)"; }
window_exhausted(){ # shard file: is its last row a usage-window 429?
  python3 - "$1" <<'P'
import json,sys
try: r=json.loads(open(sys.argv[1]).read().strip().splitlines()[-1])
except Exception: sys.exit(1)
sys.exit(0 if r.get('error_kind')=='quota' and 'usage limit' in str(r.get('error','')) else 1)
P
}
lane(){ # pool noise variant i n
  local t rc=0 out
  out="$D/$1/$2/$3+glm-flash/$(printf 'shard-%02d-of-%02d' "$4" "$5").jsonl"
  for t in $(seq 1 "$MAX_TRIES"); do
    [ -e "$STOP" ] && return 98
    c=$(cost); if over "$c"; then say "COST CAP hit ($c > $COST_CAP_USD) before $*"; touch "$STOP"; return 99; fi
    "$D/run_lane.sh" "$@" --quota-breaker 2; rc=$?
    say "lane $* try=$t rc=$rc cost_so_far=$(cost)"
    [ "$rc" = 0 ] && return 0
    [ "$rc" = 3 ] && return 3
    if window_exhausted "$out"; then say "usage window exhausted at lane $* -> STOP"; touch "$STOP"; return 98; fi
    [ "$t" -lt "$MAX_TRIES" ] && sleep 120
  done
  return "$rc"
}
phase(){ # name pool noise n variants...
  local name=$1 pool=$2 noise=$3 n=$4; shift 4
  [ -e "$STOP" ] && { say "PHASE $name skipped (STOP)"; return; }
  say "PHASE $name start"
  local pids=()
  for v in "$@"; do for i in $(seq 0 $((n-1))); do lane "$pool" "$noise" "$v" "$i" "$n" & pids+=($!); done; done
  local bad=0; for p in "${pids[@]}"; do wait "$p" || bad=$((bad+1)); done
  say "PHASE $name end failed_lanes=$bad cost=$(cost)"
  [ -e "$STOP" ] && { say "STOP: quota window or cost cap; rerun after the window resets"; exit 98; }
}
say "resume start pid=$$ cap=$COST_CAP_USD"
phase P1_v22_noisy    v22        noisy_scan 4 agent_v2_vlm agent_v2_fixed agent_v2_vlm_book4
phase P4_subtle_clean v22_subtle clean      2 agent_v2_fixed
phase P3_v22_clean    v22        clean      4 agent_v2_fixed
phase P5_subtle_noisy v22_subtle noisy_scan 2 agent_v2_vlm_book4 agent_v2_vlm agent_v2_fixed
phase P2_legacy_noisy legacy_v2  noisy_scan 3 agent_v2_vlm_book4
say "resume done cost=$(cost)"
