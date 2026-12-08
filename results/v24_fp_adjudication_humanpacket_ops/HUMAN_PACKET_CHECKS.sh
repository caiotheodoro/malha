#!/bin/sh
# D323 read-only human-packet checks. No label, adjudication or owner decision is created.
# In the repository this file locates the root through git; an exported copy needs MALHA_REPO.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if root=$(git -C "$here" rev-parse --show-toplevel 2>/dev/null); then
    cd "$root"
elif [ "${MALHA_REPO:-}" ]; then
    cd "$MALHA_REPO"
else
    echo "set MALHA_REPO to the malha repository root for an exported copy" >&2
    exit 2
fi
echo "== D309 executable blind workflow"
uv run python scripts/fp_adjudication_blind_workflow.py verify
echo "== D323 human-packet operations"
uv run python scripts/fp_adjudication_humanpacket_ops.py verify
echo "human-packet checks: ok (no label, adjudication or decision created)"
