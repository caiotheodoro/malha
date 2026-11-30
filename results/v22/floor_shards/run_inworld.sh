#!/usr/bin/env bash
# In-world deterministic floors, every pool x noise cell. $0, no model call.
# Resume-safe: run_v2_ablation.py skips completed (arm, noise, seed, episode) cells.
# Run from repo root:  bash results/v22/floor_shards/run_inworld.sh
set -u
cd "$(git rev-parse --show-toplevel)"
PY=.venv/bin/python
OUT=results/v22/floor_shards
ARMS=file_as_is,flag_everything,malha_rules,ocr_rules,malha_rules_book4,ocr_rules_book4
rc_all=0
run() { # label pool_root seeds gen_version
  for noise in clean mild_scan noisy_scan; do
    mkdir -p "$OUT/inworld/$1/$noise" "$OUT/logs"
    $PY scripts/run_v2_ablation.py scripted --pool-root "$2" --pool-label "$1" --seeds "$3" \
      --shard 0/1 --noises "$noise" --arms "$ARMS" --workers 6 \
      --expect-gen-version "$4" --expect-ocr-backend tesseract \
      --out "$OUT/inworld/$1/$noise/shard-00-of-01.jsonl" \
      >> "$OUT/logs/inworld_$1_$noise.log" 2>&1
    rc=$?; echo "$1 $noise rc=$rc"; [ $rc -ne 0 ] && rc_all=$rc
  done
}
run v22        results/v22/pool/confirmatory 601-660 2.2
run v22_subtle results/v22/pool/subtle       701-730 2.2
run legacy_v2  results/v2/pool               501-530 2.0
exit $rc_all
