#!/usr/bin/env bash
# Rebuild every v2.2 analysis artifact from the committed shards and fail unless
# the tracked tree is byte-identical afterwards. No API call, no world
# generation, no Tesseract. This is a stricter statement than "the rebuild exits
# 0": a drifted table, figure, macro or summary is a failure.
#
#   bash scripts/repro_check.sh      # or: make repro-v22
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
SCOPE=(results paper README.md docs)
if [ -n "$(git status --porcelain -- "${SCOPE[@]}")" ]; then
  echo "repro_check: uncommitted changes under ${SCOPE[*]} — commit or stash first," >&2
  echo "otherwise a drift cannot be told apart from your edits:" >&2
  git status --short -- "${SCOPE[@]}" | head -20 >&2
  exit 2
fi
[ -x .venv/bin/python ] || uv sync --locked --extra dev
bash scripts/rebuild_v22.sh
DRIFT=$(git status --porcelain -- "${SCOPE[@]}")
if [ -n "$DRIFT" ]; then
  echo "repro_check: FAIL — the rebuild changed or added tracked-scope files:" >&2
  echo "$DRIFT" | head -40 >&2
  git --no-pager diff --stat -- "${SCOPE[@]}" | tail -5 >&2
  exit 1
fi
echo "repro_check: ok — rebuild is byte-identical to the committed artifacts ($(git rev-parse --short HEAD), $(.venv/bin/python -V 2>&1))"
