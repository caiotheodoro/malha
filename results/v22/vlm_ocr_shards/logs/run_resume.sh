#!/usr/bin/env bash
# measure-vlm-ocr lane: quota-aware resume of the incomplete VLM cells.
# Probes with ONE request; only when it succeeds does it run a full pass.
# While the provider quota is exhausted it sleeps instead of hammering 429s.
# Never prints credentials. Run from repo root:  run_resume.sh [deadline_epoch]
set -u
R=".venv/bin/python -u scripts/run_vlm_ocr_floor.py"
LEG="--seeds 501-530"
CONF="--pool-root results/v22/pool/confirmatory --pool-tag confirmatory --out-root results/v22/vlm_ocr_shards --seeds 601-660"
SUB="--pool-root results/v22/pool/subtle --pool-tag subtle --out-root results/v22/vlm_ocr_shards --seeds 701-730"
DEADLINE=${1:-$(( $(date +%s) + 8*3600 ))}
ts() { date -u +%FT%TZ; }
cell() { # label noise args...
  local label=$1 noise=$2; shift 2
  while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    echo "$(ts) probe $label $noise"
    if ! $R transcribe --noise $noise "$@" --workers 1 --limit 1; then
      echo "$(ts) probe failed (quota/transport); sleeping 600s"; sleep 600; continue
    fi
    echo "$(ts) pass $label $noise"
    if $R transcribe --noise $noise "$@" --workers ${VLM_WORKERS:-3}; then
      echo "$(ts) vlm $label $noise COMPLETE"; return 0
    fi
    sleep 120
  done
  echo "$(ts) vlm $label $noise INCOMPLETE at deadline"; return 1
}
cell legacy       noisy_scan $LEG
cell subtle       noisy_scan $SUB
cell confirmatory mild_scan  $CONF
echo "$(ts) resume DONE"
