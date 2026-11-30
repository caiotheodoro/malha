#!/usr/bin/env bash
# extra parallel VLM transcription drivers (distinct cells from run_measure.sh's current cell)
# usage: run_measure_extra.sh B|C
set -u
R=".venv/bin/python -u scripts/run_vlm_ocr_floor.py"
LEG="--seeds 501-530"
CONF="--pool-root results/v22/pool/confirmatory --pool-tag confirmatory --out-root results/v22/vlm_ocr_shards --seeds 601-660"
SUB="--pool-root results/v22/pool/subtle --pool-tag subtle --out-root results/v22/vlm_ocr_shards --seeds 701-730"
ts() { date -u +%FT%TZ; }
cell() {
  local label=$1 noise=$2; shift 2
  for pass in 1 2 3 4 5 6; do
    echo "$(ts) vlm $label $noise pass $pass"
    if $R transcribe --noise $noise "$@" --workers 4; then echo "$(ts) vlm $label $noise COMPLETE"; return 0; fi
    sleep $((60 * pass))
  done
  echo "$(ts) vlm $label $noise INCOMPLETE after 6 passes"; return 1
}
if [ "$1" = B ]; then
  cell subtle mild_scan $SUB
  cell confirmatory mild_scan $CONF
else
  cell legacy mild_scan $LEG
  cell subtle noisy_scan $SUB
fi
echo "$(ts) vlm $1 DONE"
