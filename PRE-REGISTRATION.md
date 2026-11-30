# malha — Pre-Registration

**Committed before any experiment code runs. Tag: `prereg-v1`.**

Date: 2026-11-24
Repo state at registration: see the git tag `prereg-v1`.

This document fixes the hypotheses, the primary endpoint, the decision rules
and the outcome branches **before** the experiments that decide them. Nothing
below may be revised after seeing a result. If something turns out to be
badly specified, the revision is a dated amendment, and the affected analysis
is reported as exploratory rather than confirmatory.

---

## 1. Background and the claim under test

`malha` is a SPED-native RLVR environment: a generator produces a synthetic
Brazilian company's complete fiscal year — source docs, journal, balancetes,
the ECD file and the EFD-Contribuições filing — plus seeded defective variants
from a 15-class taxonomy. Findings are priced in statutory exposure (Lei
8.218/1991, art. 12), not counted. The lead task mode is **`auditoria`**: an
agent reviews a defective filing set and flags findings with citations.

The workspace this descends from already knows the failure mode to pre-empt:
reconforge's headline died to across-training-seed variance nobody measured,
and assay's honest number is the one that had to beat `flag_everything`. The
structural risk here is different and stated up front: the deterministic
`malha_rules` engine (the L3 verifier run as an arm) may dominate every LLM on
every priced profile. That outcome is pre-registered as a publishable result,
not as a failure — see §10.

## 2. Hypotheses

- **H1 (metric).** Statutory-priced expected loss separates audit policies in
  ways defect-count accuracy does not: the arm ordering under expected loss
  differs from the ordering under plain precision/recall on at least one
  declared cost profile.
- **H2 (capability).** On the frozen test pool, an agentic LLM arm achieves
  lower expected loss than `malha_rules` **on the `agent_judgment` defect
  subset** (`cutoff_violation`, `pis_cofins_ineligible_credit`,
  `transitoria_parking`, `expense_personal_mixed`), with a 95% paired
  bootstrap over worlds excluding 0 — while `malha_rules` is allowed to be
  better on rule-detectable classes.
- **H3 (training, paper 2).** A Tinker-RL `Inkling-2-Mini` reaches parity or
  better against the strongest API arm **at mean − 1 SD across ≥3 training
  seeds**, on the frozen test pool scored once.

All three are publishable in either direction. H2's negation is the headline
"the deterministic malha engine beats every LLM, priced" — a capability
result, not a broken experiment.

## 3. Primary endpoint (single, confirmatory)

**ΔEL = EL(malha_rules) − EL(best_agent_arm)**, restricted to findings on
`agent_judgment`-class defects, on the frozen test pool (seed 999), under the
`neutral` loss profile, with a 95% paired bootstrap over worlds (10,000
resamples, same resampled world indices for both arms, seed 11).

**Decision rule:** H2 is supported iff ΔEL > 0 and its 95% CI excludes 0 and
every guard in §5 holds. All three loss profiles are reported; the primary is
`neutral`.

Exactly one primary endpoint is declared. Accuracy, per-class recall,
precision, FP counts, token cost, and the rule-detectable subset are
**secondary** — reported in full, never used to declare support.

## 4. Matched conditions

1. **Same worlds.** Identical world pool, identical order, identical scoring
   code, identical tool surface for all agent arms.
2. **Same budget.** Every agent arm gets the same tool-call and episode-length
   budget (declared in `env/schema.py`); exceeded budgets truncate, never
   retry silently.
3. **Same rubric.** `defect_class` vocabulary and the finding schema are fixed
   in CONTRACTS before rollouts; arms may not emit classes outside it.
4. **Held-out surface forms.** Company names, sectors, document textures and
   defect instantiations in the test pool are drawn from generators disjoint
   from any trace used for SFT/RL — signature-disjoint *and* MinHash-checked
   (Jaccard < 0.8 to nearest training neighbor).
5. **k runs.** Non-deterministic arms run k=3 episodes per world at declared
   temperature; the reported value is the median expected loss; k-grid {1,3}
   reported as secondary.

## 5. Guard conditions (pre-declared; all must hold for H2)

| Guard | Threshold | Rationale |
|---|---|---|
| **G-a** FP cost share | agent FP rework ≤ 25% of its total loss | An agent may not win by flagging everything; `flag_everything` already pays this bill |
| **G-b** rule-class recall | agent ≥ 0.5 × malha_rules recall on L2/L3 classes | An agent that misses what the free engine catches is not auditing |
| **G-c** parse/citation rate | ≥ 0.95 of findings carry a citation resolving inside the filing set | A finding you cannot point at is not a finding |
| **G-d** coverage | every defect class instantiated in ≥ 20 test-pool worlds | Otherwise the subset comparison is anecdote |
| **G-e** floor sanity | `flag_everything` ≥ max over arms on the conservative profile | If the trivial floor wins everywhere, the env is broken, not the agents |

**Disclosure.** Thresholds are set before any arm has run; if they later look
miscalibrated, the fix is an amendment — the published comparison always shows
the pre-registered threshold next to the result.

## 6. Variance protocol

Three quantities, reported separately, never conflated:

- **World-resampling** — 95% paired percentile bootstrap over worlds.
- **Sampling marginal** — spread across the k episodes of the same arm.
- **Training-seed variance** — ≥3 Tinker jobs of the identical recipe.
  **H3 must hold at mean − 1 SD, not at the best run.** reconforge's
  retraction is the standing evidence for why this clause exists.

## 7. Data versioning

- The generator is versioned (`GEN_VERSION`). v1 is frozen once the test pool
  is drawn; every published artifact cites the version.
- Defect taxonomy changes are CONTRACTS changes: a new class is a DECISIONS
  entry plus a taxonomy.json minor bump; removing a class invalidates the test
  pool (new seed, recorded).

## 8. Data splits and the single-use rule

- **Dev**: seeds 7/13/42 + the dev pool; used freely for every choice.
- **Test**: seed 999, signatures committed before scoring, **scored at most
  once per published claim**, never for selection. Burned on selection use →
  rotate and record.

## 9. Stopping rules

- **Eval**: stop when every declared arm has a result on every test-pool
  world, or the world is marked unrunnable with the reason committed.
- **Training**: stop on the dev-ladder full profile, not on reward; a reward
  improvement accompanied by a regression drop is a stop, not a success.
- **Analysis**: no metric is added to the primary after seeing results; new
  metrics are secondary and labelled exploratory.

## 10. Outcome branches, written before the result

**If H2 fires** (ΔEL > 0, CI excludes 0, guards hold):

> Headline: on Brazilian statutory-priced audit, an agentic LLM finds what the
> rule engine cannot — priced at the fines the law assigns. Paper 1 claims the
> env, the metric, and the capability result.

**If H2 fails** (CI includes 0 or ΔEL ≤ 0 or a guard fails):

> Headline: the deterministic malha engine beats every LLM on priced audit;
> the contribution is the env, the metric, and a negative capability result
> with the exact regime where agents *do* help, if any, decomposed. Consistent
> with this workspace's negative-result record (assay's GRPO challenger).

**Either way, published regardless:** all floors incl. `malha_rules` and
`flag_everything`, all three loss profiles, the per-class decomposition, the
sampling marginals, the MinHash/signature leak probes, and the unflattering
numbers in the README — not a footnote.

## 11. What would falsify the whole approach

- If `flag_everything` wins every profile: the pricing model has no teeth →
  the metric is broken, not the agents; report that.
- If L2/L3 rules recover ≥ 95% of *injected* defects: the environment is too
  easy; the interesting surface moved to a defect class we haven't designed →
  expand taxonomy before claiming anything.
- If oracle agreement < 100% on the pilot gate: the oracle is unfit → no
  experiment exists until the gate holds (reconforge rule).
- If across-seed SD exceeds the observed margin: the comparison is
  underpowered; the honest report says so instead of picking the top run.

---

## Amendments

None at registration. Each future amendment must be dated, justified, and
state whether it touches anything the outcome depends on.
