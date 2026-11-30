#!/usr/bin/env bash
# measure-vlm-ocr lane driver. Run from repo root. Never prints credentials.
# usage: run_measure.sh tess|vlm
set -u
export MALHA_TESSERACT_CMD=$HOME/.local/malha-tess5/env/bin/tesseract
export PATH=$HOME/.local/malha-tess5/env/bin:$PATH
export OMP_THREAD_LIMIT=1
R=".venv/bin/python scripts/run_vlm_ocr_floor.py"
LEG="--seeds 501-530"
CONF="--pool-root results/v22/pool/confirmatory --pool-tag confirmatory --out-root results/v22/vlm_ocr_shards --seeds 601-660"
SUB="--pool-root results/v22/pool/subtle --pool-tag subtle --out-root results/v22/vlm_ocr_shards --seeds 701-730"
ts() { date -u +%FT%TZ; }
if [ "$1" = tess ]; then
  for be in tess_raw tess_deskew; do
    for noise in noisy_scan mild_scan; do
      echo "$(ts) tess $be $noise confirmatory"; $R ocr-cache --backend $be --noise $noise $CONF --workers 3
      echo "$(ts) tess $be $noise legacy";       $R ocr-cache --backend $be --noise $noise $LEG  --workers 3
      echo "$(ts) tess $be $noise subtle";       $R ocr-cache --backend $be --noise $noise $SUB  --workers 3
    done
  done
  echo "$(ts) tess DONE"
else
  cell() { # label noise args...
    local label=$1 noise=$2; shift 2
    for pass in 1 2 3 4 5 6; do
      echo "$(ts) vlm $label $noise pass $pass"
      if $R transcribe --noise $noise "$@" --workers ${VLM_WORKERS:-4}; then echo "$(ts) vlm $label $noise COMPLETE"; return 0; fi
      sleep $((60 * pass))
    done
    echo "$(ts) vlm $label $noise INCOMPLETE after 6 passes"; return 1
  }
  cell confirmatory noisy_scan $CONF
  cell legacy       noisy_scan $LEG
  cell legacy       mild_scan  $LEG
  cell subtle       noisy_scan $SUB
  cell confirmatory mild_scan  $CONF
  cell subtle       mild_scan  $SUB
  echo "$(ts) vlm DONE"
fi
