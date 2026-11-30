#!/usr/bin/env bash
# External-transcript $0 floors: ocr_rules[_book4]_reocr (tess_raw) and _deskew (tess_deskew).
# No model call. Caches live OUTSIDE the worlds, under results/v22/floor_shards/external/cache/.
# Resume-safe: valid cache rows are kept; `eval` rewrites episodes_<tag>.jsonl deterministically.
# Run from repo root:  bash results/v22/floor_shards/run_external.sh [cache|eval|all]
set -u
cd "$(git rev-parse --show-toplevel)"
export MALHA_TESSERACT_CMD=$HOME/.local/malha-tess5/env/bin/tesseract   # 5.5.5 (system tesseract is 4.1.1)
export PATH=$HOME/.local/malha-tess5/env/bin:$PATH
export OMP_THREAD_LIMIT=1
PY=.venv/bin/python
R="$PY scripts/run_vlm_ocr_floor.py"
OUT=results/v22/floor_shards/external
WORKERS=${WORKERS:-6}
STEP=${1:-all}
ARMS=malha_rules_book4,ocr_rules,ocr_rules_book4,ocr_rules_reocr,ocr_rules_book4_reocr,ocr_rules_deskew,ocr_rules_book4_deskew
mkdir -p "$OUT" results/v22/floor_shards/logs
rc_all=0
pool() { # tag pool_root seeds
  L=results/v22/floor_shards/logs/external_$1.log
  if [ "$STEP" = cache ] || [ "$STEP" = all ]; then
    for b in tess_raw tess_deskew; do
      $R ocr-cache --backend $b --pool-root "$2" --pool-tag "$1" --out-root "$OUT" \
         --noise all --seeds "$3" --workers "$WORKERS" >> "$L" 2>&1 || rc_all=1
      echo "$1 cache $b done rc_all=$rc_all"
    done
  fi
  if [ "$STEP" = eval ] || [ "$STEP" = all ]; then
    $R status   --pool-root "$2" --pool-tag "$1" --out-root "$OUT" --noise all --seeds "$3" >> "$L" 2>&1 || rc_all=1
    $R eval     --pool-root "$2" --pool-tag "$1" --out-root "$OUT" --noise all --seeds "$3" --arms "$ARMS" --strict >> "$L" 2>&1 || rc_all=1
    $R fidelity --pool-root "$2" --pool-tag "$1" --out-root "$OUT" --noise all --seeds "$3" >> "$L" 2>&1 || rc_all=1
    $R summary  --pool-root "$2" --pool-tag "$1" --out-root "$OUT" >> "$L" 2>&1 || rc_all=1
    echo "$1 eval done rc_all=$rc_all"
  fi
}
pool v22        results/v22/pool/confirmatory 601-660
pool v22_subtle results/v22/pool/subtle       701-730
pool legacy_v2  results/v2/pool               501-530
exit $rc_all
