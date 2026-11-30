#!/usr/bin/env bash
# Fresh-clone bootstrap: locked Python environment + a report of which
# reproduction tiers this machine can run (docs/REPRODUCTION.md).
#
#   bash scripts/bootstrap.sh                   # sync + doctor; fails if `make validate` cannot pass
#   bash scripts/bootstrap.sh --with-tesseract  # also install pinned Tesseract 5 (linux-64, no sudo)
#   bash scripts/bootstrap.sh --doctor          # report only, install nothing
#
# Nothing here relaxes a test or a gate: a machine without Tesseract + `por`
# is reported as unable to pass `make validate`, and the exit code says so.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
WITH_TESS=0; DOCTOR=0
for a in "$@"; do
  case "$a" in
    --with-tesseract) WITH_TESS=1 ;;
    --doctor) DOCTOR=1 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say() { printf '%-22s %s\n' "$1" "$2"; }
FAIL=0

if ! command -v uv >/dev/null 2>&1; then
  echo "uv not found. Install it (https://docs.astral.sh/uv/), e.g.:" >&2
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 1
fi
say "uv" "$(uv --version)"

if [ $DOCTOR -eq 0 ]; then
  # --locked: fail instead of silently re-resolving if uv.lock is stale
  uv sync --locked --extra dev
  [ $WITH_TESS -eq 1 ] && bash scripts/install_tesseract5.sh
fi
if [ -x .venv/bin/python ]; then
  say "python" "$(.venv/bin/python -V 2>&1) (.venv; pin: $(cat .python-version 2>/dev/null || echo none))"
else
  say "python" "MISSING .venv — run: bash scripts/bootstrap.sh"; FAIL=1
fi
if uv lock --check >/dev/null 2>&1; then say "uv.lock" "in sync with pyproject.toml"
else say "uv.lock" "STALE against pyproject.toml"; FAIL=1; fi

# same resolution order as src/malha/ocr/tesseract.py, plus the local install
TESS=${MALHA_TESSERACT_CMD:-}
[ -z "$TESS" ] && [ -x .tools/tesseract5/bin/tesseract ] && TESS=$ROOT/.tools/tesseract5/bin/tesseract
[ -z "$TESS" ] && TESS=$(command -v tesseract || true)
TESS_OK=0; TESS5=0
if [ -n "$TESS" ] && [ -x "$TESS" ]; then
  TV=$("$TESS" --version 2>&1 | head -1 | sed -E 's/^tesseract v?//')
  if "$TESS" --list-langs 2>/dev/null | grep -qx por; then
    TESS_OK=1; case "$TV" in 5.*) TESS5=1 ;; esac
    say "tesseract" "$TV with por ($TESS)"
  else
    say "tesseract" "$TV WITHOUT por traineddata ($TESS)"
  fi
else
  say "tesseract" "MISSING"
fi
if command -v tectonic >/dev/null 2>&1; then say "tectonic" "$(tectonic --version)"
else say "tectonic" "missing (only needed to compile paper/malha.tex)"; fi

echo
echo "Reproduction tiers (docs/REPRODUCTION.md):"
[ -x .venv/bin/python ] && T1=yes || T1=no
say "  1 rebuild analysis" "$T1   make repro-v22"
if [ $TESS_OK -eq 1 ]; then say "  2 make validate" "yes"
else say "  2 make validate" "NO   6 scan tests need tesseract + por"; FAIL=1; fi
if [ $TESS5 -eq 1 ]; then say "  3 regenerate pools" "yes  make repro-pool  (needs Tesseract 5.x)"
else say "  3 regenerate pools" "NO   needs Tesseract 5.x + por"; fi
say "  4 API arms" "not reproducible bit-for-bit (provider sampling); rows are committed"

if [ $TESS_OK -eq 0 ]; then
  echo
  echo "Tesseract with por is required by 'make validate'. Options:"
  echo "  linux-64, no sudo : bash scripts/bootstrap.sh --with-tesseract"
  echo "  macOS             : brew install tesseract tesseract-lang"
  echo "  Ubuntu >= 24.04   : sudo apt-get install tesseract-ocr tesseract-ocr-por"
  echo "  (Ubuntu 22.04 apt ships 4.1.1: enough for the tests, refused for registered pools)"
fi
exit $FAIL
