# HANDOFF — operator log and open questions

## Compute topology (4 × 32 GB CPU VMs)

| VM | Name | Runs |
|---|---|---|
| VM1 | `forge` | generator dev, oracle, engine, env server, world store |
| VM2 | `farm-api` | deepseek + gemini rollout runners, trajectory store |
| VM3 | `farm-local` | qwen3-8b gguf loops, SFT trace curation, **Tinker rollout/training driver** |
| VM4 | `data-ops` | SICONFI/CGU/CVM/CNPJ pipelines, `make validate` CI, assay-on-malha, paper builds |

Sync medium: git + `results/` artifacts. Heavy compute etiquette: training is
Tinker-side; no local GPU training ever — including smoke tests.

## Open questions (each with its resolution trigger)

- **Q1 — Tinker gate.** Do we have `TINKER_API_KEY` access, and does a 1-job
  LoRA smoke run end-to-end on `Inkling-2-Mini`? **Trigger:** first P3 need.
  **Fallback:** `Qwen3-8B` LoRA on AWS A10G (plumb HANDOFF pattern).
- **Q2 — Inkling-2-Mini served inference.** Playground/inference stability
  for eval arms; the model is days old. **Trigger:** P2 arm rollout smoke.
  **Fallback:** drop the zero-shot Inkling row, keep it as trained candidate
  only.
- **Q3 — Município/CFOP/NCM domain tables.** Which reference tables to vendor
  (IBGE município codes are public; CFOP/NCM validity sets are public). L3
  rules need the subset they cite only. **Trigger:** first L3 rule requiring
  a domain table — vendor that one, not the whole catalog.
- **Q4 — Official referencial chart.** Vendor the real RFB plano de contas
  referencial table? **Trigger:** when `coa_referencial_gap` injector needs
  realistic target codes. Until then `MALHA-REF` subset stands (COVERAGE).
- **Q5 — Loss-profile publication.** Do the three P_aut profiles hold the
  ordering, or is the ranking profile-dependent? **Trigger:** first floors
  table — the sensitivity result is itself reportable either way.

## Operator notes

- Two `malha generate` against the same out dir overwrite silently — use
  fresh dirs or `--force`.
- `eval` writes `results/` next to the world pool; `intervals.py --out` is
  required or it overwrites the canonical file (reconforge footgun, ported).
- Agent arms need `DEEPSEEK_API_KEY` / `GEMINI_API_KEY` in env; absence skips
  the arm with a log line, never a silent zero.
- `docs/private/` is gitignored and enforced by `make privacy-gate`.

## Session log

| Date | Who | What |
|---|---|---|
| 2026-11-23 | devin | repo scaffolded: doc spine, prereg-v1, spec extraction, P0 slice |
