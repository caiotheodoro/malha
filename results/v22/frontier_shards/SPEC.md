# Frontier-reasoning bonus shard — specification written before any episode

Written 2026-11-30T07:09Z at tree commit `e24f30378bc5ddc80b03b9bff350c6500267ee06`,
before the first episode of this lane. `sha256` of this file is recorded in
`SPEC.sha256` at the same moment; this lane cannot commit or tag (swarm rule),
so that hash plus the `.runs.jsonl` sidecar timestamps are the only chronology
evidence. It is weaker than a tag and is stated as such.

## Status: exploratory, post hoc with respect to `prereg-v3`

`PRE-REGISTRATION-V3.md` (tag `prereg-v3`) registers no frontier arm and no
ledger-vs-sql contrast. Everything here is therefore **post hoc / exploratory**
under §7 of that file ("Any other contrast is post hoc"). Nothing here may be
reported as a test of prereg-v3 H1–H5. "H2" below always means the
**`prereg-v2` H2** (fail-closed FP suppression, `PRE-REGISTRATION-V2.md` line 44),
not the prereg-v3 H2.

## What was available (probed 2026-11-30, no secrets recorded)

Only credential in the environment: `OPENCODE_API_KEY` (an OpenCode **Go** key).

| Route | Result |
|---|---|
| `claude-sonnet-5-5`, `gpt-5.5`, `gemini-4-hydrogen` (pay-as-you-go Zen) | HTTP 402 "Insufficient balance … OpenCode Go covers only requests to the OpenCode Go provider" |
| `GEMINI_API_KEY` (arms `gemini-pro`, `gemini-hydrogen` in `malha.model.api.ARMS`) | not set in this environment |
| `opencode-go/deepseek-v4-pro` (arm `deepseek` in `ARMS`, pre-existing repo config) | HTTP 200, text + reasoning |
| same, with an image part | HTTP 200 but the model answered `NO_IMAGE` when asked to transcribe a clean scan — the image is not seen |
| `opencode-go/glm-5.3` with an image part | HTTP 400 |

So: **no closed-lab frontier model (Claude / GPT / Gemini-pro) is runnable.**
The one non-flash reasoning model that is both runnable and already in the
repo's arm config is `deepseek-v4-pro` — the model `docs/DECISIONS.md` D030/D037
name as "the frontier pro model originally probed" and as owed. It is run as
what it is: a non-flash reasoning model, text-only. It is **not** a vision
arm; `agent_v2_vlm+deepseek` is not run because the route does not deliver
pixels to the model and the row would be mislabelled.

## Design

- Pool: `results/v22/pool/confirmatory`, gen 2.2, `noisy_scan`, Tesseract OCR.
- Worlds: runner shard `0/2` of seeds 601–660 = the 30 odd seeds 601, 603, …, 659
  (position-based partition in `scripts/run_v2_ablation.py::shard_seeds`).
  Chosen before any result; design composition of this half (from
  `results/v22/design/confirmatory_601_660.json`): 60 defects; scan-class
  worlds 9 / 9 / 7 / 6 (personal_expense / value_alteration /
  ineligible_credit_desc / cutoff_delivery); 4 worlds with no scan defect.
- k = 1 episode per world, temperature 0, 25-call budget (driver defaults).
- Arms, both on the `deepseek` family (`opencode-go/deepseek-v4-pro`):
  1. `agent_v2_ledger+deepseek` — v2 env, `malha_rules` pre-pass, ledger enforced, OCR text.
     Same `VARIANT_SPECS` entry as `agent_v2_fixed`; it doubles as the
     "non-flash reasoning model on noisy_scan" cell.
  2. `agent_v2_sql+deepseek` — same, ledger not enforced.
- Run order: arm 1, then arm 2. Workers ≤ 2, quota breaker on, so the
  registered glm-flash lanes sharing the Go key are not starved. If the Go
  quota trips, this lane stops and reports the partial cell; it does not retry
  in a loop and does not switch to a flash model.

## Readings fixed in advance

Paired bootstrap over worlds, 10,000 resamples, seed 11, percentile interval
(the prereg-v3 §7 recipe), neutral loss, FP rework R$250, default scorer as
written into the rows by the runner.

- **F1 (frontier vs floor).** Δ(`ocr_rules_book4`, `agent_v2_ledger+deepseek`)
  on these 30 worlds. Positive with CI excluding 0 = the reasoning model beats
  the deterministic floor on degraded scans, text-only; otherwise it does not
  at n = 30.
- **F2 (frontier vs flash, same harness).** Δ(`agent_v2_fixed+glm-flash`,
  `agent_v2_ledger+deepseek`) on the worlds both have. Confounds tier with
  model family; reported as an arm-level difference only.
- **H2-v2 probe.** Applicability gate first: the probe is a test of H2 only if
  `agent_v2_sql+deepseek` averages ≥ 1.0 false positives per episode. If it
  does: H2 holds when FP count (hence FP cost, at a fixed R$250 each) under
  `agent_v2_ledger` is ≥ 80% lower than under `agent_v2_sql` and recall
  (TP / injected defects, pooled) drops by no more than 0.05. If the gate
  fails, the reading is "this model does not over-flag here; H2 remains
  untested", not support and not refutation.
- Completeness: a world with no successful episode in an arm is dropped from
  that arm's paired contrasts and counted. Fewer than 27 of 30 paired worlds =
  "incomplete", numbers shown but no reading drawn.
- n = 30, k = 1 is small; a CI including 0 is "no detected effect at this n".
