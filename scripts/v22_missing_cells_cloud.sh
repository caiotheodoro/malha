#!/usr/bin/env bash
# Operator-free run of open v2.2 cells on a fresh machine (docs/DECISIONS.md D081).
#
#   OPENCODE_API_KEY=... bash scripts/v22_missing_cells_cloud.sh \
#       --cells <id>[,<id>...] --max-usd <USD> [--max-tokens <N>] [--headroom 1.5] \
#       [--canary] [...]
#
# Every argument is passed to `scripts/v22_missing_cells.py run` unchanged; an
# explicit budget is required there. The steps, in order, each of which stops
# the script when it fails:
#   1. the credential is present in the environment (its value is never
#      echoed, logged or written);
#   2. locked environment with the `api` extra, pinned Tesseract 5 in .tools/;
#   2b. `window --probe` (D118): one 1-token request per model of the chosen
#      cells, journalled. A closed usage window ends the script here with exit
#      75, before any pool is regenerated, so asking again later costs one
#      request and no pool build. Skipped with `--no-probe`.
#      With WINDOW_WAIT_MAX_MIN=<minutes> in the environment (D121) the step
#      first reads the provider's last committed statement: while it says the
#      window stays closed for longer than that, no request is sent (exit 75);
#      otherwise the step waits once until the stated reset and then asks.
#   3. `prepare`: the pools the cells need are regenerated in scratch, compared
#      with the committed manifest hashes and linked only when every world
#      matches (no model call);
#   4. `run --dry-run`: the commands and what the caps admit (no model call);
#   5. `run`: the budget-guarded resume. Exit 75 = provider usage window
#      closed, exit 5 = budget reached, exit 6 = stopped between launches by
#      --max-wall-min or the stop file (D104); in each case run the same
#      command again later, finished units are skipped. A launch that ends
#      on 429 rows none of which names a usage window is followed by one
#      1-token request, and the run goes on only when it is answered
#      (`--overload-rechecks`, default 2 per invocation, D121).
#      With `--canary` (D091) each cell starts one unit at a time until one
#      unit of it has been measured in this invocation.
#   6. `plan`: recount from the files on disk and rewrite the ledger.
# The script commits nothing, pushes nothing and scores nothing. New rows are a
# post-freeze change: record them in a dated DECISIONS entry before they are
# read (docs/V22_MISSING_CELLS.md, "After any cell completes").
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
KEY_ENV=OPENCODE_API_KEY
if [ -z "${!KEY_ENV:-}" ]; then
  echo "$KEY_ENV is not set: nothing installed, nothing run, nothing written" >&2
  exit 2
fi
CELLS=""
PROBE=1
prev=""
for a in "$@"; do
  [ "$prev" = "--cells" ] && CELLS=$a
  case "$a" in --cells=*) CELLS=${a#--cells=} ;; --no-probe) PROBE=0 ;; --dry-run) echo "use v22_missing_cells.py run --dry-run directly" >&2; exit 2 ;; esac
  prev=$a
done
step() { printf '\n##### %s  %s\n' "$(date -u +%FT%TZ)" "$1"; }

step "2/6 environment"
uv sync --locked --extra dev --extra api || exit 1
bash scripts/install_tesseract5.sh || exit 1
MALHA_TESSERACT_CMD=$(bash scripts/install_tesseract5.sh --print) || exit 1
export MALHA_TESSERACT_CMD
export OMP_THREAD_LIMIT=${OMP_THREAD_LIMIT:-1}
PY=.venv/bin/python

if [ $PROBE -eq 1 ]; then
  step "2b/6 provider window (one 1-token request per model; no pool is built inside a closed window)"
  $PY scripts/v22_missing_cells.py window --probe ${CELLS:+--cells "$CELLS"} \
    ${WINDOW_WAIT_MAX_MIN:+--wait-max-min "$WINDOW_WAIT_MAX_MIN"}
  rc=$?
  if [ $rc -ne 0 ]; then
    $PY scripts/v22_missing_cells.py plan
    case $rc in
      75) echo "provider usage window closed (exit 75): no pool built, nothing launched; rerun the same command after the reset stated in docs/V22_MISSING_CELLS.md" ;;
      *)  echo "probe failed (exit $rc): no pool built, nothing launched; see results/v22/missing_cells/run_journal.jsonl" ;;
    esac
    exit $rc
  fi
fi

step "3/6 pools (regenerate in scratch, compare with committed hashes, link)"
$PY scripts/v22_missing_cells.py prepare ${CELLS:+--cells "$CELLS"} --workers "${POOL_WORKERS:-4}"
rc=$?
if [ $rc -ne 0 ] && { [ $rc -ne 2 ] || [ -n "$CELLS" ]; }; then
  echo "prepare failed (exit $rc): nothing run" >&2
  exit $rc
fi

step "4/6 dry run"
$PY scripts/v22_missing_cells.py run --dry-run "$@" || exit $?

step "5/6 guarded run"
$PY scripts/v22_missing_cells.py run "$@"
rc=$?

step "6/6 recount"
$PY scripts/v22_missing_cells.py plan
case $rc in
  0)  echo "run finished: every chosen cell is complete or was already" ;;
  5)  echo "budget reached (exit 5): rerun with a new budget; finished units are skipped" ;;
  6)  echo "stopped between launches (exit 6, --max-wall-min or stop file): rerun the same command; finished units are skipped" ;;
  75) echo "provider usage window closed (exit 75): rerun the same command after the reset" ;;
  *)  echo "run stopped with exit $rc: see results/v22/missing_cells/run_journal.jsonl" ;;
esac
exit $rc
