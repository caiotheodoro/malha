# malha — Pre-Registration v2

**Committed before any v2 experiment runs. Tag: `prereg-v2`.**

Date: 2026-11-25
Repo state at registration: see the git tag `prereg-v2`.

This document fixes the v2 hypotheses, the primary endpoint, the decision
rules and the outcome branches **before** the experiments that decide them.
It extends — never edits — `PRE-REGISTRATION.md` (tag `prereg-v1`); v1
results are frozen and final. If something below turns out to be badly
specified, the revision is a dated amendment in `docs/DECISIONS.md`, and the
affected analysis is reported as exploratory rather than confirmatory.

---

## 1. Why v2 exists — the v1 results that force the redesign

v1 (n=30, seeds 201–230) established, priced in statutory exposure:

1. Agents spent most of their tool budget paginating, not auditing.
2. `run_check` was voluntary; agents missed engine-detectable defects the
   deterministic engine catches for free — hydrogen lost more money to
   uncaught engine-detectable defects (R$7.1k/ep) than to substantive ones
   (R$4.7k/ep), despite real substantive recall (0.578 vs rules 0.0).
3. All v1 documents were clean text: the substantive classes were still too
   codifiable — `ocr_rules`-style regex is a credible floor.
4. The 8B SFT→GRPO attempt collapsed: trajectories far longer than the
   training context, terminal rewards with zero variance, an SFT checkpoint
   that learned opening loops and emitted zero findings.

v2's architecture answers each point structurally: mandatory deterministic
pre-pass outside the agent's budget, a hash-chained Trust Ledger that makes
`flag_finding` fail-closed on provenance receipts, a scanned-document layer
whose evidence exists only as pixels, and a horizon-compressed task shape
(median ≤10 tool calls, 95th-pct trajectories ≤3,500 tokens, MAX_CTX 4096)
sized for 8B RLVR.

## 2. Hypotheses

- **H1 (live hybrid superiority).** `agent_v2_ledger` separates decisively
  *below* `malha_rules` on neutral expected loss — 95% paired bootstrap CI
  upper bound < 0 — on live rollouts.
- **H2 (fail-closed FP suppression).** On over-flagging models,
  `agent_v2_ledger` reduces false-positive cost by ≥ 80% relative to
  `agent_v2_sql` without reducing true-positive recall by more than 0.05.
- **H3 (multimodal separation over `ocr_rules`).** On the 4 scan-substantive
  classes under `mild_scan` and `noisy_scan`, the frontier `agent_v2_ledger`
  beats `ocr_rules` with 95% CI excluding zero, and degrades less than
  `ocr_rules` from `clean → noisy_scan`.
- **H4 (8B horizon-compressed RLVR).** `qwen3_8b_v2_rl` beats both
  `qwen3-8b-base` and `malha_rules` on the v2 test split — or hits the
  reversal clause in §10.

All four are publishable in either direction. H1's negation — "even with the
pre-pass done for it and a fail-closed ledger, the LLM arm does not beat the
deterministic engine, priced" — is a capability result, not a broken
experiment.

## 3. Primary endpoint (single, confirmatory)

**ΔEL = EL(malha_rules) − EL(agent_v2_ledger)** on the frozen v2 test pool
(seeds 501–530, see §4), under the neutral loss profile, with a 95% paired
bootstrap over worlds (10,000 resamples, same resampled world indices for
both arms, bootstrap seed 11).

**Decision rule:** H1 is supported iff ΔEL > 0 and its 95% CI excludes 0 and
every guard in §5 holds. All three enforcement regimes and both FP rework
rates are reported; the primary is neutral / R$250 — the sensitivity grid is
mandatory context, never a substitute endpoint.

Exactly one primary endpoint is declared. Accuracy, per-class recall, scan
vs non-scan slices, precision, FP counts, rejected-finding rates, token
cost, and the rule-detectable subset are **secondary** — reported in full,
never used to declare support.

## 4. Matched conditions

1. **Same worlds.** Identical world pool, order, scoring code, tool surface
   for all agent arms. v2 evaluation worlds: seeds **501–530** (test pool,
   locked here before any generation for evaluation). Smoke/debug seeds
   **101–105**; nothing measured on 101–105 is evidence.
2. **Same budget.** Every v2 agent arm gets the same tool budget
   (`TOOL_BUDGET_V2 = 25`); exceeded budgets truncate, never retry silently.
   The deterministic pre-pass runs before the episode and does not consume
   budget.
3. **Same rubric.** The 19-class taxonomy (15 v1 + 4 scan-substantive) is
   frozen in `taxonomy.json` v2.0; arms may not emit classes outside it.
4. **Scan noise regime per world is part of the world**, not of the arm.
   Every arm sees the same pixels and the same OCR cache. Noise level is a
   sensitivity axis, crossed with every arm — never tuned per arm.
5. **Ledger honesty.** `agent_v2_ledger` may not cite receipts it did not
   mint through tool observations; `UNBACKED_CITATION` rejections are
   telemetry, never scorer false positives, and are reported as a rate.
6. **Held-out surface forms.** Company names, sectors, document textures,
   scan layouts and defect instantiations in the test pool are disjoint from
   any trace used for SFT/RL — signature-disjoint and MinHash-checked
   (Jaccard < 0.8 to nearest training neighbor), as in v1.

## 5. Guards (all must hold for confirmatory claims)

1. **Oracle agreement 100%** on the pilot gate — every injected defect of
   all 19 classes recomputed from artifacts (OCR caches included), never
   read from `defects.json`.
2. **Determinism.** Same seed → byte-identical world: text artifacts, scan
   PNGs and OCR caches alike (enforced in `tests/test_scans.py`).
3. **Scorer recomputation.** Every finding re-scored from the episode
   trajectory/ledger, never trusted from the arm's self-report.
4. **The floor is reported.** `file_as_is`, `flag_everything`, `malha_rules`
   and `ocr_rules` are arms in the main table, not footnotes.
5. **Cost is reported.** API token cost per episode in BRL alongside every
   loss number.

## 6. Mandatory sensitivity grid

Every headline number is reported across the full cross:

- enforcement regime P(autuação) ∈ {0.05, 0.15, 0.40};
- FP rework cost ∈ {R$250, R$1,500};
- scan noise ∈ {clean, mild_scan, noisy_scan}.

A claim that holds only inside one cell of the grid is reported as a cell
claim, not a headline.

## 7. Ablation matrix (as fixed in `docs/V2_PLAN.md` §6.1)

`file_as_is`, `flag_everything`, `malha_rules`, `ocr_rules`, `agent_v1`,
`agent_v2_sql`, `agent_v2_ledger`, `qwen3_8b_v2_rl` — 30 worlds × k=3
episodes, paired bootstrap over worlds. The `agent_v2_sql` vs
`agent_v2_ledger` contrast is the H2 measurement; `malha_rules` vs
`ocr_rules` prices the naive-regex floor on the scan layer.

## 8. RL training protocol (H4)

- **Stage 1 SFT:** 120–200 verified traces, including clean-world negative
  traces (episodes that correctly find nothing). Traces verified against the
  oracle before inclusion; unverified traces are excluded, never
  downweighted.
- **Stage 2 GRPO:** ledger-shaped warm-up rewards; DAPO-style dynamic
  sampling to keep advantage variance nonzero; MAX_CTX 4096.
- **Shape targets:** median ≤ 10 tool calls per episode; 95th-percentile
  trajectory ≤ 3,500 tokens. A checkpoint that misses the shape targets is
  not evaluated on the test pool — shape is a gate, not a result.
- **Selection:** checkpoint selected on validation seeds (disjoint from
  501–530) by neutral-regime expected loss, scored once on the test pool.
  ≥ 3 training seeds; report mean − 1 SD as in v1.

## 9. What would falsify the v2 premise

- `ocr_rules` matching or beating every agent arm on the scan-substantive
  classes under all noise regimes → the scan layer is too codifiable; the
  multimodal claim collapses to "regex suffices", which is itself the
  reported result.
- `agent_v2_sql` ≈ `agent_v2_ledger` on FP cost → the ledger's fail-closed
  verification buys nothing; H2 dead, reported as such.
- Mandatory pre-pass closing the substantive/engine gap so thoroughly that
  no arm separates from `malha_rules` on any profile → the hybrid endgame
  is deterministic; the publishable headline is the negative capability
  result.

## 10. Reversal clauses

- H4 reverses if, after Stage 2, `qwen3_8b_v2_rl` does not beat
  `qwen3-8b-base` at mean − 1 SD across training seeds: the conclusion is
  that horizon compression alone does not make 8B RLVR viable on this task,
  reported with the training curves.
- Any arm found to have contaminated the test pool (signature or MinHash
  overlap with training traces) is excluded post hoc and the exclusion is
  documented in DECISIONS.

## 11. Amendments

None at registration time. Amendments are dated entries in
`docs/DECISIONS.md` (D025 onward) and the affected analysis is exploratory.
