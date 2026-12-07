#!/bin/sh
# D304 read-only owner packet checks. This script makes no owner decision and writes no review file.
set -eu
cd "$(dirname "$0")/../.."
echo "== D299 pre-label contract"
uv run python scripts/fp_adjudication_protocol_contract.py --check
echo "== D304 workflow artifacts"
uv run python scripts/fp_adjudication_blind_workflow.py verify
echo "== current consequence preview"
uv run python scripts/fp_adjudication_blind_workflow.py cascade-preview >/dev/null
echo "owner packet checks: ok (no label, adjudication or decision created)"
