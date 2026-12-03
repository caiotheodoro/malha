> **SUPERSEDED DRAFT (notice added 2026-12-03, docs/DECISIONS.md D177; the text below is unchanged).** This is a November 2026 working draft of the first study (v1). It is kept as history and is not the paper: the current paper is `paper/malha.tex` / `paper/malha.pdf`. Since it was written, the v1 agent rows were found to be leak-exposed (the v1 filesystem showed defect-class metadata, D042) and are reported as exploratory; a stronger deterministic floor was measured; and two v2.1 scan readings did not replicate. Statements below that results are pre-registered and measured, and links to a public Hugging Face collection, describe the state when the draft was written, not what the repository holds now (`README.md`, `docs/PROVENANCE.md`).

# Priced, not passed: what accounting agents actually lose

**malha: a SPED-native RLVR environment that scores agent audits in statutory fines**

*Working draft. All numbers are drawn from committed artifacts in the project
repository (`results/`) and the public Hugging Face collection
`caiotheodoro/malha`. Hypotheses and decision rules were frozen before
measurement (`PRE-REGISTRATION.md`, tag `prereg-v1`); every post-freeze
interpretation is a dated entry in `DECISIONS.md`.*

---

## Abstract

Agentic evaluations score pass/fail or rubric points. The economy runs on
expected loss. We present **malha**, an environment that generates a synthetic
Brazilian company's complete fiscal year — NF-e XMLs, double-entry journal,
trial balances, and the statutory ECD and EFD-Contribuições filings — injects
defects from a frozen 15-class taxonomy, and prices an agent's audit in the
fines the law actually charges (Lei 8.218/1991, art. 12). The oracle verifies
audits by recomputation from artifacts and never reads the answer key. We
measure two frontier agent loops on 30 worlds × 3 episodes, paired bootstrap
over worlds. Both beat trivial floors decisively; neither beats the
deterministic rules engine the agents were supposed to obsolete, and one arm
is statistically decisively *worse* (+4,815 BRL/episode, 95% CI excludes
zero). The verdict is not a boolean but a regime map: as enforcement
intensity rises, the engine's blindness to judgment defects gets expensive and
the agents' real substantive capability — recall 0.578 where the engine is
definitionally blind — starts to pay. Failure modes have geometry, and the
geometry differs by model family: stochastic whiff-or-solve, precision
collapse, deterministic per-class blindness, bimodal engagement. Finally, we
report a measured training negative at 8B scale: supervised fine-tuning on 80
verified traces produces format-competent degenerate investigation loops, and
group-relative policy optimization cannot start because outcome variance is
exactly zero across seeds, initializations, and temperatures. Environment,
benchmark data, traces, and the failed adapter are public.

## 1. Introduction

An auditor who misses R$40,000 of unrecorded revenue and an auditor who flags
53 phantom defects are both "wrong" in a binary evaluation. They cost wildly
different money — and the *direction* of error matters, because precision and
recall failures are priced asymmetrically by the fine table. A missed defect
costs the statutory fine times the probability the tax authority audits; a
false finding costs the billable hours of a accountant chasing a ghost. No
mainstream agentic benchmark prices either.

This matters because the deployment question for accounting agents is not
"can it pass the audit task" but "what does it cost to let it run." A firm
deciding between a deterministic rules engine, an LLM agent, or a hybrid needs
the answer in currency, under a declared enforcement regime, with error bars.

malha prices agents in the fines the law actually charges. The contributions:

1. **The environment** (C1): a SPED-native world generator and verifier whose
   oracle recomputes audits from artifacts — never reading the injected-defect
   key — with 100% gate agreement across 15 defect classes, and byte-identical
   regeneration under fixed seeds.
2. **Two capability tables** (C2): frontier agent loops vs. trivial floors and
   a deterministic rules engine, n=30 worlds × k=3 episodes, priced in BRL.
3. **A failure-mode taxonomy**: four model families fail in four geometrically
   distinct ways, invisible to binary scoring.
4. **A measured training negative** (C3): free-tier imitation and RLVR at 8B
   scale cannot climb this task, with the mechanism identified rather than
   inferred.

The pre-registration wrote both branches of every hypothesis before the race.
The negative results below are load-bearing, not caveats.

## 2. The environment

### 2.1 World generation

A world is a complete fiscal year of a synthetic Brazilian company: NF-e XML
documents for sales and purchases, the double-entry journal, monthly trial
balances (balancetes), the ECD (Escrituração Contábil Digital) and the
EFD-Contribuições — the actual filing formats companies submit to the Receita
Federal. Generation is seed-deterministic: same seed, byte-identical world,
enforced by test. The company's chart of accounts, counterparties, and amounts
are drawn fresh per seed; CNPJs pass check-digit validation and are verifiably
unassigned.

### 2.2 Defect injection

Each world draws defects from a frozen 15-class taxonomy spanning two kinds:

- **Engine-detectable** classes: duplicated postings, control-total forgery,
  unbalanced entries, CFOP/value inconsistencies between XML and filing —
  irregularities a deterministic program can, in principle, always find.
- **Substantive (judgment) classes**: personal expenses mixed into the
  business, cutoff violations dressed as legitimate accruals, referential
  chart-of-accounts gaps, unrecorded NF-e — defects whose detection requires
  judging intent, plausibility, or documentation that does not trivially
  cross-reference.

Injection is followed by **re-derivation**: after the defect is in, every
downstream artifact (balances, filings) is recomputed so the world is
internally consistent with the defect present. The defect is not a
contradiction in the data; it is a fact about the company that the data
conceals or reveals only under investigation.

### 2.3 Oracle by recomputation

The verifier never reads `truth/defects.json`. It re-derives every checkable
quantity from the artifacts themselves — including XML↔filing cross-checks
(`MALHA-NFE-VAL`, `MALHA-NFE-CFOP`) — and matches an agent's findings against
what recomputation supports. The pilot gate required 100% agreement between
oracle verdicts and injected ground truth across all 15 classes; the run
exists because the gate passed.

### 2.4 The loss model

Expected loss is priced from Lei 8.218/1991, art. 12 and the surrounding fine
structure, in BRL, cents-exact decimal arithmetic. Each missed defect costs
its statutory exposure times **P(autuação)** — the probability the Receita
audits and the exposure crystallizes. P(autuação) is a judgment parameter, not
a fact; we report three regimes: conservative 0.05, neutral 0.15, aggressive
0.40. False positives are priced as wasted professional cost. Money, not
points, is the reward — which is what makes the environment RLVR-native
rather than accuracy-native.

## 3. Capability measurement

### 3.1 Protocol

Thirty worlds, seeds 201–230, each drawing one substantive and one
engine-detectable defect in mixed rotation across all 15 classes. Each arm
runs k=3 independent episodes per world under a 60-tool-call budget. The
statistical unit is the world: confidence intervals are paired bootstrap over
worlds, because episodes within a world share its defects and are not
independent evidence. All numbers below are from the committed artifacts
`results/rollout_c2_h2_k3_30.json` and `rollout_c2_ds_k3_30_merged.json`.

Arms: `file_as_is` (submit nothing — the cost of no audit), `flag_everything`
(the trivial floor — maximal recall, precision zero), `malha_rules` (the
deterministic engine), `gemini-hydrogen` and `deepseek-v4-pro` (frontier
agent loops), with partial evidence from two further Gemini-family arms.

### 3.2 The comparator, owned upfront

`malha_rules` is blind to judgment classes *by design choice, not by law of
nature*. Every rule it lacks is codifiable in principle — someone could write
the cutoff-violation heuristic tomorrow. So the honest question is not
"agent vs. engine" as a boolean. It is: **what is the engine's blindness
worth, and what does an agent cost you in exchange for covering it?** Both
sides of that trade are priced by the same parameter, P(autuação): enforcement
intensity prices the engine's missed judgment defects *and* the agent's
non-selective misses. We therefore report the comparison as a regime map over
that parameter (§3.4), not a single verdict.

### 3.3 Headline table (neutral profile, P = 0.15)

| arm | mean expected loss (BRL/ep) | margin vs `malha_rules` [95% CI] |
|---|---|---|
| `flag_everything` | 28,110.42 | — |
| `file_as_is` | 24,360.42 | — |
| `deepseek-v4-pro` | 13,954.81 | **+4,815.08 [+1,333.23, +8,815.25] — worse, separated** |
| `gemini-hydrogen` | 12,331.06 | +3,191.33 [−1,532.25, +8,326.65] — not separated |
| `malha_rules` | 9,139.73 | — |

Both agents beat the floors decisively: hydrogen is −12,029.36 [−17,914.51,
−6,785.94] against `file_as_is` and −15,779.36 [−21,664.51, −10,535.94]
against `flag_everything`; deepseek −10,405.61 [−15,196.99, −5,948.72] and
−14,155.61 respectively. **The capability is real.** But against the engine:
hydrogen's interval crosses zero with a *positive* mean — the point estimate
is that it costs more than the engine, not less — and deepseek is
statistically decisively worse. This is, to our knowledge, the first priced
result in which an agentic arm is cleanly separated *below* a deterministic
comparator on its own task. Agents pass the floors. They do not pass the
incumbent.

### 3.4 The regime map

Re-scoring every episode under the three enforcement regimes (artifact
`results/loss_profile_sensitivity.json`; trajectory re-scoring, so treat as
regime shape rather than point estimates):

| P(autuação) | hydrogen vs rules [CI] | deepseek vs rules [CI] |
|---|---|---|
| 0.05 conservative | **+5,086.80 [+1,107.09, +9,729.39]** worse, separated | **+5,417.32 [+2,442.37, +8,927.65]** worse, separated |
| 0.15 neutral | +2,682.31 [−2,043.76, +7,901.51] | +4,439.02 [+1,218.89, +8,132.84] worse, separated |
| 0.40 aggressive | −3,328.92 [−10,909.89, +4,230.98] **ahead, not separated** | +1,993.27 [−2,981.44, +6,965.46] |

The boolean verdict dissolves into a map. Under weak enforcement the agents
are decisively worse — their non-selective misses cost real money while the
engine's blindness is cheap. As enforcement intensifies, the engine's
structural blindness to judgment defects is increasingly priced, and hydrogen
— the arm with genuine substantive recall — crosses into the lead. Deepseek
never crosses. *Which arm you should deploy depends on how much you believe
the Receita audits*, and that is a judgment the paper refuses to make for the
reader. Fig 2(a) is this map.

## 4. The class-conditional slice: capability is real, selectivity is the failure

Why does the engine still win the neutral regime if agents can see what it
cannot? Re-scoring all 90 episodes per arm with defects attributed by class
(artifact `results/class_slice.json`):

| arm | recall, substantive | recall, engine-detectable | mean loss from substantive (BRL) | mean loss from engine-detectable (BRL) | false-positive cost |
|---|---|---|---|---|---|
| `gemini-hydrogen` | **0.578** | 0.578 | 4,722.84 | 7,099.20 | **0.00** |
| `deepseek-v4-pro` | 0.289 | 0.533 | 6,247.85 | 7,264.24 | 66.67 |
| `malha_rules` | 0.0 by construction | ~1.0 | — | — | ~0 |

Three observations carry the paper:

1. **The capability is real and measured.** Hydrogen recalls 57.8% of
   substantive defects — instances the deterministic engine is definitionally
   incapable of catching. This is not a ceiling effect or a coincidence of
   the draw: it is 52 of 90 substantive instances found by reading ledgers,
   XMLs, and filings and judging them. On the slice where the comparison is
   fair to the agent, the agent delivers something the incumbent cannot.
2. **The failure is non-selectivity, not absence of judgment.** Hydrogen's
   recall on engine-detectable defects is *the same* 0.578 — it drops, at
   exactly the rate it drops judgment defects, balls the engine catches for
   free. It loses more money to uncaught engine-detectable defects (7.1k
   BRL/episode) than to the substantive defects (4.7k) that justify its
   existence. The agent's problem is not that it cannot judge; it is that it
   cannot be *boringly reliable*.
3. **Precision is a model property, not an agent property.** Hydrogen's
   false-positive cost across 90 episodes is exactly zero. The over-flagging
   collapse observed in the `pro` arm (precision 0.3–0.5) is a behavior of
   some models, not of the agentic approach.

The implication is immediate and the environment already half-implements it:
`run_check` exists as a tool inside the agent loop. An agent that delegates
the engine-detectable slice to the engine and spends its judgment budget on
the substantive slice inherits both reliability profiles. **The future this
data points to is engine-as-tool inside the agent loop, not
agent-instead-of-engine.** Testing that hybrid arm is the natural follow-up
experiment, and the environment is built for it.

## 5. The failure-mode taxonomy

Per-episode, per-world loss geometry separates four failure families that
binary scoring conflates (Fig 3):

- **flash** — stochastic whiff-or-solve: identical world, episodes scoring
  0 or full exposure with nothing in between (e.g. seed 103: `[74.3k, 0,
  41.1k]`). A coin flip per episode.
- **pro** — precision collapse: flags everything plausible, precision
  0.3–0.5. The expensive direction of error: false positives are billed,
  and they dominate its loss.
- **hydrogen** — deterministic per-class blindness: misses are identical
  across all k episodes of a world (`[X, X, X]`), meaning entire defect
  classes are systematically invisible to the model, not occasionally
  missed. 14 clean worlds, 10 deterministic-miss worlds, no stochasticity
  in which is which.
- **deepseek** — bimodal engagement: thorough investigation, full budget
  burned, precision intact when engaged — but stochastic total whiffs
  (seed 201: `[0, 0, 55.8k]`) alongside graded partial credit.

Whiff rates, flag-spam, and class-blindness all average into the same accuracy
number. Only the priced, per-episode, per-class view separates them — which is
the methodological claim of the paper: **the geometry of failure is a model
property, and you cannot see it without money on the axes.**

## 6. Trainability: a measured negative at 8B scale

The free-tier training path was executed end-to-end and measured at each gate
(artifacts in the HF collection; decision trail D017–D020):

**SFT works mechanically and fails behaviorally.** 80 verified traces (5
rules-gold, 75 perfect frontier episodes) were curated with queue-based
tool-call pairing; training completed on a free Kaggle T4 with final loss
0.390. Then behavioral evaluation on seeds 201–205: **zero findings on every
seed** — expected loss indistinguishable from not auditing. The probe shows
why: the model emits perfectly parseable tool-call syntax, then loops the
modal action — 59 of 60 calls are `list_records` on the same block — and
never reads, never flags, never submits. Imitation learned the *shape* of the
opening moves and none of the investigation. Meanwhile the base model is
erratic but non-degenerate (one seed emits 53 findings — floor behavior, but
behavioral variance exists).

**GRPO cannot start.** Group-relative policy optimization needs outcome
variance within a group: if all k episodes of a world earn the same reward,
the advantage is zero and there is no gradient. Across seeds 301–304 —
spanning the taxonomy's hardness range, including pattern-visible
`duplicate_posting` — with k=4, both SFT-init and base-init, temperatures up
to 1.2: identical losses across every episode of every group,
`reward_std = 0.0`, `episodes_trained = 0`. Zero variance is not a tuning
problem; it is the measured property of this model class on this task at this
scale.

The iron law of agentic RL is usually stated as "RL needs a seed policy with
non-trivial solve rate." Here the inversion is sharper: **SFT destroyed the
outcome variance the base model had** — collapsing erratic-but-varied behavior
into a single degenerate fixed point — and thereby removed exactly the signal
RL would have needed. Whether this collapse is fundamental at 8B scale or a
data-composition artifact (traces are frontier-teacher behavior, possibly
unlearnably far from the student's policy) is an open question the public
traces and adapter are published to enable.

## 7. Limitations

n=30 worlds, k=3 episodes — the experiment itself proved episode-level
variance is high, so the intervals are honest but wide. Single task mode
(auditoria). Synthetic texture: generated companies are cleaner than real
filings, though the SPED formats are the real ones. The loss model is one
reading of the fine table; the regime map partially controls for this but
P(autuação) is not the only judgment in the pricing. Hydrogen and deepseek
are moving vendor targets, and the vendor names are codenames pending
publication decisions; results are dated. The `pro` arm evidence is partial
(its API was rate-limited to the point of abandonment — itself a deployment
data point). No human accountant baseline: what a professional costs on these
worlds is the missing comparison we most want.

## 8. Related work

OSWorld, WorkArena, τ-bench and Terminal-Bench score binary task completion
or rubric-shaped success; GDPval prices economically flavored tasks in rubric
points but not in statutory money, and none of them verify by recomputation
against an answer-key-free oracle. The accounting NLP literature measures
extraction and classification, not agentic investigation. Published negative
results in RLVR are scarce — negative capability results at frontier scale
rarer still — which is part of why C3 is reported in full mechanism rather
than as a footnote.

## 9. Open questions

- Does the agent–engine gap close with scaffolding (sub-agents, memory,
  engine-as-tool discipline) rather than model class? The hybrid arm is the
  experiment the environment is already built for.
- Is the 8B collapse fundamental at scale or a data-composition artifact?
  Traces and adapter are public so others can hill-climb or refute.
- Do priced-loss rewards change RL outcomes where binary rewards fail — at
  scales where RL can start at all? Dense monetary reward is exactly the
  property this environment offers that binary benchmarks cannot.

## Artifacts

Code, worlds, taxonomy, and result tables: project repository.
Data and models: Hugging Face collection `caiotheodoro/malha` —
`malha-benchmark` (30 worlds + tables), `malha-traces` (80 verified SFT
traces), `malha-qwen3-8b-sft-v2` (the failed adapter, card leads with the
behavioral negative). Figures: `docs/article/fig2_regime_map.pdf`,
`docs/article/fig3_failure_geometry.pdf`.

---

*Figure list: Fig 1 pipeline schematic; Fig 2 regime map + class-conditional
recall; Fig 3 failure-geometry heatmap; Fig 4 the 8B collapse; Fig 5 defect
class × detection matrix (optional). Figure assets exist for Fig 2–3;
Fig 1, 4, 5 to be built at typesetting.*
