#!/usr/bin/env bash
# User-space Tesseract 5 with `por` traineddata, no sudo, nothing on PATH.
#
# The registered v2.2 pools require a Tesseract 5.x binary (PRE-REGISTRATION-V3
# section 6.5); their manifests record the build that wrote them. Ubuntu 22.04's
# apt ships 4.1.1, which the generator refuses for registered slices. This
# installs the exact conda-forge package set pinned in
# tools/tesseract5-linux-64.lock (URL + md5 per package) into .tools/tesseract5
# and prints the MALHA_TESSERACT_CMD to use. The Makefile picks it up by itself.
# The micromamba downloader requires python3 (stdlib only), retries the pinned
# API/direct/release artifact endpoints, validates archive and binary SHA-256 pins, and
# uses a cache only after those pins hold; cached bytes are availability input,
# never evidence.
#
#   bash scripts/install_tesseract5.sh            # install (idempotent)
#   bash scripts/install_tesseract5.sh --print    # print the binary path only
#
# linux-64 only. On macOS use `brew install tesseract tesseract-lang` and check
# the version with `make doctor`.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PREFIX=${MALHA_TOOLS_DIR:-$ROOT/.tools}
ENV=$PREFIX/tesseract5
LOCK=$ROOT/tools/tesseract5-linux-64.lock
MAMBA_VERSION=2.10.0
MAMBA_SHA256=701f39c06f8e6a670a0e186c8479b9e5c0502a2f0cda6cef65d83bdd2875e8bd
BIN=$ENV/bin/tesseract

if [ "${1:-}" = "--print" ]; then
  [ -x "$BIN" ] || { echo "not installed: $BIN" >&2; exit 1; }
  echo "$BIN"; exit 0
fi
if [ "$(uname -s)-$(uname -m)" != "Linux-x86_64" ]; then
  echo "install_tesseract5.sh supports linux-64 only (found $(uname -s)-$(uname -m))." >&2
  echo "macOS: brew install tesseract tesseract-lang   # then: make doctor" >&2
  exit 2
fi
if [ ! -x "$BIN" ]; then
  mkdir -p "$PREFIX/micromamba"
  MM=$PREFIX/micromamba/bin/micromamba
  # D351: the artifact is an availability input, never trusted because a cache
  # or endpoint served it. scripts/micromamba_provision.py retries the pinned
  # endpoints, validates the downloaded archive before extraction, uses a cache
  # only after the same pin holds, validates the extracted binary, and only then
  # atomically replaces $MM. A provisioning failure remains an infrastructure
  # failure; it is neither a project-test failure nor validation evidence.
  echo "provisioning micromamba $MAMBA_VERSION (pinned archive, retry + validated cache fallback)"
  python3 "$ROOT/scripts/micromamba_provision.py" --prefix "$PREFIX" \
    || { echo "micromamba provisioning failed; Tesseract installation did not start" >&2; exit 1; }
  echo "$MAMBA_SHA256  $MM" | sha256sum -c - >/dev/null \
    || { echo "micromamba checksum mismatch after validated provisioning: $MM" >&2; exit 1; }
  echo "installing $(grep -c '^https://' "$LOCK") pinned packages into $ENV"
  "$MM" create -y -q -r "$PREFIX/micromamba/root" -p "$ENV" --file "$LOCK"
fi
"$BIN" --version 2>&1 | head -1
"$BIN" --list-langs 2>/dev/null | grep -qx por \
  || { echo "por traineddata missing in $ENV" >&2; exit 1; }
echo "ok: export MALHA_TESSERACT_CMD=$BIN"
