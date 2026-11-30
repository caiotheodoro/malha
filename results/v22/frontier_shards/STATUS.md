# Frontier bonus lane — status: PARTIAL, stopped on quota (no reading drawn)

Every number below is from `analysis.json` in this directory (regenerate with
`.venv/bin/python results/v22/frontier_shards/analyze.py`). Design and readings: `SPEC.md`
(sha256 in `SPEC.sha256`, written before the first episode). Exploratory / post hoc with
respect to `prereg-v3`.

- **Closed-lab frontier models (Claude / GPT / Gemini-pro): blocked.** Re-probed 2026-11-30:
  `claude-sonnet-5-5`, `gpt-5.5`, `gemini-4-hydrogen` on the Zen gateway return HTTP 402
  (pay-as-you-go balance; the key is an OpenCode Go key). `GEMINI_API_KEY` is not set and
  there is no `.env`.
- **Run instead:** `opencode-go/deepseek-v4-pro` (repo arm `deepseek`), non-flash reasoning,
  text-only (OCR text, no pixels).
- **`agent_v2_ledger+deepseek`: 7 of 30 worlds succeeded** (seeds 601–613 odd), 6 quota error
  rows (615–625 odd, retriable), 17 never started. The OpenCode Go 5-hour limit was reached at
  2026-11-30T07:32Z ("resets in 3h 27m"); the runner's breaker exited 75. Per SPEC the lane
  stopped and did not retry.
- **`agent_v2_sql+deepseek`: not run.** The H2 (prereg-v2) probe therefore has no data.
- 7 < 27 paired worlds, so by the SPEC completeness rule the cell is **incomplete: numbers
  are shown in `analysis.json`, no reading is drawn** for F1, F2 or H2. The seven worlds are
  the first seven in seed order, not a random subset.
- The quota is shared with the registered glm-flash lanes, which hit the same 429 in the
  same minutes. This lane's successful episodes used 115 requests / 1,773,026 prompt tokens.

Resume (only after the registered lanes are done, same spec, appends to the same shard):
`results/v22/frontier_shards/run_lane.sh agent_v2_ledger` then `... agent_v2_sql`, then
`analyze.py`.
