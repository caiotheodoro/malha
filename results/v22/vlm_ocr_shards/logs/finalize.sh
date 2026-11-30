#!/usr/bin/env bash
# measure-vlm-ocr lane: re-score every cell from the caches (no model call) and
# rewrite episodes/fidelity/summary/USAGE_REPORT. Idempotent. Run from repo root.
set -u
S=results/v22/vlm_ocr_shards
R=".venv/bin/python scripts/run_vlm_ocr_floor.py"
LEG="--seeds 501-530 --out-root $S/legacy_v21"
CONF="--pool-root results/v22/pool/confirmatory --pool-tag confirmatory --out-root $S --seeds 601-660"
SUB="--pool-root results/v22/pool/subtle --pool-tag subtle --out-root $S --seeds 701-730"
date -u +%FT%TZ
for a in "$LEG" "$CONF" "$SUB"; do
  echo "##### $a"
  for n in mild_scan noisy_scan; do $R eval --noise $n $a; done
  $R fidelity --noise all $a | grep -v "^clean"
  $R summary $a
done
.venv/bin/python $S/usage_report.py
date -u +%FT%TZ
echo FINALIZE DONE
