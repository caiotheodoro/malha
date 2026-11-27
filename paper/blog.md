---
Title: 'Malha: Priced, Not Passed — What Accounting Agents Actually Lose in a SPED Audit'
Slug: malha-priced-not-passed
Description: An accounting agent that misses R$40,000 of unrecorded revenue and one that flags 53 phantoms are both wrong in a binary eval. I built a SPED-native audit environment priced in Brazilian statutory fines and measured two frontier agents plus an 8B training run against the deterministic rules engine they were meant to replace.
PublishDate: 2026-11-25
Draft: true
Repo: https://github.com/caiotheodoro/malha
HuggingFace: https://huggingface.co/collections/caiotheodoro/malha-6b071d26ff68721ad0fcabb4
Tags:
- ML
- Agent Systems
---

This project measures what an accounting agent is worth in reais, not in pass rate. `malha` generates a synthetic Brazilian company's complete fiscal year — NF-e XMLs, double-entry journal, trial balances, ECD, and EFD-Contribuições — injects defects from a frozen 15-class taxonomy, re-derives every downstream artifact so the books stay internally consistent, and prices an agent's audit in the statutory fines the law actually charges (Lei 8.218/1991, art. 12).

On 30 worlds with 3 episodes each, both frontier agents I tested beat the trivial floors decisively. Neither beat the deterministic rules engine (`malha_rules`) — even though that engine was exposed as a tool inside their loop — and one arm was decisively worse (+4,815 BRL per episode, 95% CI +1,333 to +8,815). The surprise is why: the better agent recalls 57.8% of substantive defects where the engine is blind by construction, then gives back all of that edge by dropping engine-detectable defects at the exact same rate. Simply unioning `malha_rules` with the better agent's committed episodes drops mean loss to 5,073 BRL (−4,067 vs. rules, 95% CI −6,231 to −2,257). A free-tier training study on Qwen3-8B failed for a sharper reason: imitation on 80 verified traces worsened mean loss relative to the untrained base model by collapsing erratic behaviour into a zero-variance loop, leaving GRPO with zero gradient to start.

- **Measured**: 30 benchmark worlds × 3 episodes per frontier arm (`gemini-hydrogen`, `deepseek-v4-pro`), plus smaller diagnostic runs (`gemini-flash` n=5, `gemini-pro` n=4) and an 8B SFT→GRPO study (`Qwen3-8B` on Kaggle T4)
- **Pre-registered**: frozen at tag `prereg-v1` before the first measured run, with both positive and honest-negative branches written up front; 24 dated entries in `DECISIONS.md`
- **Headline (neutral enforcement)**: `malha_rules` 9,140 BRL/ep; `gemini-hydrogen` 12,331 (+3,191, CI crosses zero); `deepseek-v4-pro` 13,955 (+4,815, separated worse)
- **Hybrid bound**: `malha_rules ∪ gemini-hydrogen` = 5,073 BRL/ep (−4,067 vs. rules, CI [−6,231, −2,257], separated ahead)
- **Training (8B)**: SFT-v2 on 80 verified traces hits 0 findings on all 5 eval seeds (mean loss 17,185 BRL vs. base 11,410 BRL); GRPO reward std is 0.0 across 4 seeds, both inits, and temperatures up to 1.2

## Why binary scoring lies in accounting

An auditor who misses R$40,000 of unrecorded revenue and an auditor who flags 53 phantom defects are both wrong in a binary benchmark. In practice they cost different money, in opposite directions: a miss is priced by the tax code times the probability the Receita Federal audits you, and a phantom is priced in professional hours spent chasing nothing.

Mainstream agent benchmarks — OSWorld, WorkArena, WebArena, $\tau$-bench, Terminal-Bench — score tasks as passed or failed. Even newer accounting benchmarks (FinBalance, APEX-Accounting, CAB) target internal books rather than government-specified regulatory filings, and none prices errors in statutory currency. The deployment question for an accounting agent isn't whether it can pass a task; it's what it costs to let one run against the deterministic validator you already have.

## The environment

Brazil is an unusually clean domain for RL with verifiable rewards: double-entry bookkeeping is self-verifying, the Receita Federal publishes the exact pipe-delimited filing layouts (SPED ECD and EFD-Contribuições), and Lei 8.218/1991 art. 12 publishes the fine table.

```mermaid
flowchart LR
  G["World generator<br/>seed-deterministic<br/>lucro real fiscal year"]
  I["Defect injector<br/>15-class frozen taxonomy<br/>+ downstream re-derivation"]
  A["Agent tool loop<br/>6 tools, 60-call budget<br/>(incl. run_check)"]
  O["Oracle by recomputation<br/>never reads defects.json<br/>100% pilot gate"]
  L["Statutory loss (BRL)<br/>Lei 8.218/1991 art. 12<br/>+ R$250/FP rework"]
  G --> I --> A --> O --> L
```

Every world is a seed-deterministic fiscal year for a synthetic *lucro real* company: NF-e XMLs, double-entry postings, monthly trial balances, ECD (26 covered records), and EFD-Contribuições (33 covered records). CNPJs pass check-digit validation and are drawn from the reserved `99.xxx.xxx` synthetic base.

Defects come from a frozen 15-class taxonomy split into two groups:
- **11 engine-detectable classes** across L1 layout (`layout_violation`, `control_total_forgery`), L2 accounting invariants (`unbalanced_entry`, `coa_referencial_gap`), L3 cross-filing rules (`j100_vs_i155_break`, `duplicate_posting`, `unrecorded_nfe`, `nfe_value_mismatch`, `apuracao_vs_dre`, `participant_master_break`), and L3-assisted sequence checks (`sequence_gap`).
- **4 substantive classes** excluded from `malha_rules` by design: `cutoff_violation`, `pis_cofins_ineligible_credit`, `transitoria_parking`, and `expense_personal_mixed`.

After posting-level injection, the generator re-derives every downstream artifact (trial balances, J100/J150 statements, M-block apuração) so the filing set stays internally consistent with the defect present. The verifier never reads `truth/defects.json`; it recomputes every checkable quantity directly from the artifacts and had to pass a 100% agreement gate across all 15 classes before any agent ran.

Agents interact through 6 tools under a 60-call budget: `list_records`, `query_records`, `read_document`, `run_check` (which runs the deterministic L1–L3 engine), `flag_finding`, and `submit`. Matching is citation-anchored (D007): a finding counts only if the defect class matches *and* at least one citation hits the defect's anchor record and key. That's why `flag_everything` — which emits one blanket finding per class — scores 0.0 recall and pays `15 × R$250 = R$3,750` on top of `file_as_is`.

Expected loss is cents-exact decimal BRL:
- **Presentation** (art. 12, I): `0.5% × receita_bruta`
- **Operation** (art. 12, II): `min(5% × vl_doc, 1% × receita_bruta)`
- **Substantive**: `P(autuação) × (1 + 0.75) × vl_doc` (principal + 75% *multa de ofício*)
- **Unrecorded NF-e**: art. 12, II penalty + the substantive term
- **False positive**: `R$250.00` rework cost per unmatched finding

`P(autuação)` is a judgment parameter, not a fact of nature, so every verdict is reported across three declared regimes: conservative (`0.05`), neutral (`0.15`), and aggressive (`0.40`).

## The headline numbers

Thirty worlds (seeds 201–230), each injecting one substantive and one engine-detectable defect in rotation across the 15 classes. Each frontier arm ran `k = 3` independent episodes per world at temperature `0.0`, budget `60`, with `run_check` available in the tool list and named in the system prompt. Because episodes on the same world share its defects, the statistical unit is the world: every confidence interval is a 10,000-resample paired bootstrap over worlds.

| arm | mean loss (BRL/ep) | margin vs `malha_rules` [95% CI] |
|---|---:|---:|
| `flag_everything` | 28,110.42 | +18,970.69 |
| `file_as_is` | 24,360.42 | +15,220.69 |
| `deepseek-v4-pro` | 13,954.81 | +4,815.08 [+1,333.23, +8,815.25] |
| `gemini-hydrogen` | 12,331.06 | +3,191.33 [−1,532.25, +8,326.65] |
| `malha_rules` | 9,139.73 | — |
| `malha_rules ∪ hydrogen` (post-hoc union) | 5,072.94 | −4,066.79 [−6,230.57, −2,257.20] |

```json
// cv-chart
{"type":"bars",
 "title":"Mean expected loss per episode under neutral enforcement (BRL, lower is better)",
 "series":[{"key":"loss","label":"mean loss (BRL/ep)","color":0}],
 "domain":[0,30000],
 "data":[
   {"label":"flag_everything","loss":28110.42},
   {"label":"file_as_is","loss":24360.42},
   {"label":"deepseek-v4-pro","loss":13954.81},
   {"label":"gemini-hydrogen","loss":12331.06},
   {"label":"malha_rules","loss":9139.73},
   {"label":"rules ∪ hydrogen","loss":5072.94}],
 "caption":"30 worlds × 3 episodes, neutral profile (P(autuação) = 0.15, R$250/FP). From rollout_c2_h2_k3_30.json and rollout_c2_ds_k3_30_merged.json."}
```

Both agents beat the trivial floors cleanly: `gemini-hydrogen` is −12,029 [−17,915, −6,786] against `file_as_is` and −15,779 [−21,665, −10,536] against `flag_everything`; `deepseek-v4-pro` is −10,406 [−15,197, −5,949] and −14,156 [−18,947, −9,699]. Capability is real.

Against `malha_rules`, neither standalone agent wins. `gemini-hydrogen` trends worse (+3,191, interval crossing zero) and `deepseek-v4-pro` separates decisively worse (+4,815, interval excluding zero). On the small 5-world pilot (D015), `gemini-hydrogen` had leaned −9.9k *ahead* of rules; scaling to 30 worlds reversed the sign. That is what the scale-up was for.

## The verdict is a regime map, not a boolean

`malha_rules` is blind to substantive classes by design choice, not by law of nature. How much that blindness costs depends on how aggressively the tax authority audits. Re-scoring all 90 episodes per arm across the three declared `P(autuação)` regimes turns the single-number verdict into a regime map (re-scoring from JSONL trajectories shifts neutral point values by −509 BRL on hydrogen and −376 BRL on deepseek relative to the live pipeline table above, so the table above holds the committed neutral estimates and this chart holds the regime shape; D024):

```json
// cv-chart
{"type":"forest",
 "title":"Paired margin vs malha_rules across enforcement regimes (BRL/ep; negative = agent ahead)",
 "panels":[
   {"metric":"margin vs malha_rules (BRL/ep, 95% paired bootstrap CI)","rows":[
     {"label":"Conservative (0.05) — hydrogen","point":5086.80,"ci":[1107.09,9729.39],"color":1},
     {"label":"Conservative (0.05) — deepseek","point":5417.32,"ci":[2442.37,8927.65],"color":1},
     {"label":"Neutral (0.15) — hydrogen (traj)","point":2682.31,"ci":[-2043.76,7901.51],"color":1},
     {"label":"Neutral (0.15) — deepseek (traj)","point":4439.02,"ci":[1218.89,8132.84],"color":1},
     {"label":"Aggressive (0.40) — hydrogen","point":-3328.92,"ci":[-10909.89,4230.98],"color":0},
     {"label":"Aggressive (0.40) — deepseek","point":1993.27,"ci":[-2981.44,6965.46],"color":1},
     {"label":"Neutral (0.15) — rules ∪ hydrogen","point":-4066.79,"ci":[-6230.57,-2257.20],"color":0}]}],
 "caption":"30 worlds × 3 episodes. Under weak enforcement both standalone agents are decisively worse; under aggressive enforcement hydrogen flips sign while crossing zero. The post-hoc hybrid union separates cleanly below zero even at neutral enforcement."}
```

Under conservative enforcement (`0.05`), both standalone agents are decisively worse than the deterministic engine. As enforcement intensifies (`0.40`), `malha_rules`'s structural blindness gets expensive and `gemini-hydrogen` crosses into the lead (−3,329 BRL, interval still crossing zero). `deepseek-v4-pro` never crosses.

## Why the engine wins: non-selective reliability, not lack of judgment

If `gemini-hydrogen` catches substantive defects the engine can never see, why does it still trail in the neutral regime? Slicing all 90 episodes by defect kind (`class_slice.json`, alongside exact `malha_rules` figures from `rollout_c2_h2_k3_30.json`) answers it immediately:

| arm | recall (substantive) | recall (engine) | loss (substantive) | loss (engine) | FP cost |
|---|---:|---:|---:|---:|---:|
| `gemini-hydrogen` | 0.578 | 0.578 | 4,722.84 | 7,099.20 | 0.00 |
| `deepseek-v4-pro` | 0.289 | 0.533 | 6,247.85 | 7,264.24 | 66.67 |
| `malha_rules` | 0.000* | 0.933 | 9,048.06 (combined) | — | 91.67 |

*(In `malha_rules`, substantive recall is 0.000 by construction; engine recall is 28/30 worlds = 0.933, with 11 false positives across 30 worlds = 91.67 BRL/ep FP cost and 9,048.06 BRL/ep combined missed-defect exposure.)*

Three things stand out:
1. **Substantive capability is real.** `gemini-hydrogen` catches 57.8% of substantive defects where `malha_rules` is blind by construction.
2. **The failure is non-selectivity.** `gemini-hydrogen`'s recall on engine-detectable defects is the exact same `0.578`. It loses more money to uncaught engine-detectable defects (7,099 BRL/ep) than to the substantive defects (4,723 BRL/ep) that justify using an agent in the first place.
3. **Precision is a model property, not an agent property.** Across 90 episodes, `gemini-hydrogen` paid R$0.00 in false positives.

The architectural lesson is sharper than "give the agent a rules tool." `run_check` was *already* in the agent's tool list and named in the system prompt, and agents still burned through 60 calls without flagging on 38–42% of episodes. Making `run_check` voluntary does not buy deterministic reliability. Running `malha_rules` as a **mandatory programmatic pre-pass** outside the agent's budget — and unioning its output with the agent's findings — drops expected loss from 9,140 to **5,073 BRL/ep** (−4,067, 95% CI [−6,231, −2,257]). Every `gemini-hydrogen` episode in the committed 30-world pool has zero false positives and either solves both defects (`0.00` loss) or exhausts budget with zero findings (`file_as_is` loss), so that union bound is exact from the committed episodes.

## Failure modes have geometry binary scoring hides

Looking at per-episode loss across worlds separates four distinct failure families that collapse into the same average accuracy:

| arm | sample | failure geometry | signature |
|---|---|---|---|
| `gemini-flash` | 5 worlds × 3 (`rollout_c2_k3.json`) | stochastic per-episode coin flips | seed 103 scores `[74.3k, 0, 41.1k]` on identical runs; +4,134 vs. rules [−2,346, +12,220] |
| `gemini-pro` | 4 worlds × 3, partial (`rollout_c2_pro_k3.json`) | over-flagging (expensive error direction) | precision 0.30–0.56 on multi-finding worlds (2–5 FPs/ep); abandoned due to API 429s |
| `gemini-hydrogen` | 30 worlds × 3 (`rollout_c2_h2_k3_30.json`) | deterministic per-world/class blindness | 14/30 clean `[0, 0, 0]`, 10/30 deterministic total misses `[X, X, X]` at 61 calls, 0 FPs |
| `deepseek-v4-pro` | 30 worlds × 3 (`rollout_c2_ds_k3_30_merged.json`) | bimodal engagement, precision intact | thorough when engaged (precision 0.67–1.0, FP cost 66.67 BRL), total whiffs otherwise (`[0, 0, 55.8k]`) |

Whiff rates, flag-spam, and deterministic class blindness average into the same accuracy number. You only see the geometry when you put money on the axes and run multiple episodes per world.

## What happened when I tried to train an 8B model

The third pre-registered claim tested whether free-tier SFT → GRPO on `unsloth/Qwen3-8B-bnb-4bit` (LoRA `r=16`, `α=32`, Kaggle T4) could climb the task.

**Imitation worked mechanically and broke the policy.** I curated 80 verified traces (5 rules-gold, 75 perfect frontier episodes) with queue-based tool-call pairing. SFT-v2 converged cleanly to final loss `0.390`. On locked seeds 201–205 (`k = 1`, `MAX_CTX = 6144`, budget 60, temperature 0.0), SFT-v2 flagged **zero findings on every single seed** — worse than the untrained base model by +5,775 BRL:

| seed | base findings (TP/FP) | base loss (BRL) | SFT-v2 findings | SFT-v2 loss (BRL) |
|---|---:|---:|---:|---:|
| 201 | 3 (1/2) | 14,322.70 | 0 | 55,820.19 |
| 202 | 53 (1/52) | 15,084.48 | 0 | 2,462.10 |
| 203 | 0 (0/0) | 25,008.96 | 0 | 25,008.96 |
| 204 | 0 (0/0) | 1,766.89 | 0 | 1,766.89 |
| 205 | 0 (0/0) | 865.79 | 0 | 865.79 |
| **mean** | **11.2 (0.4/10.8)** | **11,409.76** | **0.0** | **17,184.79** |

Probing the raw generations showed why: SFT-v2 emitted perfectly parseable tool-call syntax, then looped the identical `list_records` call 58 times out of 60 without reading a document, flagging a finding, or submitting. Imitation learned the shape of the opening moves and none of the investigation.

**Reinforcement could not start.** Group-relative policy optimisation (`R = −expected_loss`, `k = 4`, `MAX_CTX = 2048`, budget 40, `lr = 1e-5`, ~2,700–4,300s/iter on T4) needs outcome variance inside a group so advantages are non-zero. Across training seeds 301–304 — spanning the taxonomy's hardness range, including pattern-visible `duplicate_posting` — from both SFT-v2 and base initialisations at temperatures up to `1.2`, every episode in every group produced byte-identical losses: `reward_std = 0.0`, `episodes_trained = 0`.

The usual rule of thumb in agentic RL is that reinforcement needs an SFT seed policy with non-trivial solve rate. Here the inversion was sharper: imitation destroyed the erratic outcome variance the base model had (seed 201's 3 findings, seed 202's 53-finding spam) and collapsed it into a degenerate fixed point, while even base initialisation stayed stuck at zero variance under the T4 rollout budget. Whether larger models, dense intermediate shaping, or closer teacher trajectories escape this attractor is open — the 80 traces and the failed adapter are public so anyone can test it.

## Limits

**30 worlds, one task mode.** Episode-level variance is high, so intervals are honest and wide. Only `auditoria` is measured here; `escrituracao` and `retificacao` share the same worlds and are not run yet.

**Two complete frontier arms.** `gemini-flash` (`n = 5`) and `gemini-pro` (`n = 4`, abandoned under persistent 429s) are diagnostic only. Both complete arms run behind dated vendor codenames logged in `DECISIONS.md` and named openly at publication.

**Synthetic filings and declared record coverage.** Private Brazilian ECDs are not public. Worlds are synthetic *lucro real* single-establishment companies covering 26 ECD and 33 EFD-Contribuições records (`docs/COVERAGE.md`). Transfer to real filings is unmeasured.

**One reading of the fine table, and no inference cost.** The regime map varies `P(autuação)` while holding `c_fp = R$250.00` fixed, and omits API token cost (small relative to R$10k fines, non-zero at scale).

**The hybrid union is post hoc.** The 5,073 BRL/ep figure is an exact analytical union over committed episodes rather than a separate live rollout.

**No human accountant baseline.** What a practitioner costs on these 30 worlds is the comparison most wanted and not yet measured.

**I work on a commercial AI gateway.** Nothing from that product is used here; every component is open source and all data is synthetic.

**An AI coding assistant did much of the work.** Code, analysis scripts, and text were written with an AI assistant under my direction and review.

## What to check before deploying an accounting agent

1. **Never replace a deterministic validator with an agent that merely has it as a tool.** Both frontier models had `run_check` in their tool loop and still dropped 42–47% of engine-detectable defects. Run the rules engine unconditionally outside the agent's budget, then let the agent hunt where rules are blind.
2. **Price both error directions in currency before picking a model.** A model that whiffs stochastically (`deepseek`), a model that over-flags (`pro`), and a model with deterministic class blindness (`hydrogen`) require completely different guardrails even when their accuracy looks similar.
3. **Declare your enforcement assumption.** Whether an agent beats a deterministic rules engine can flip sign as `P(autuação)` moves from 0.05 to 0.40. Any vendor claim without an enforcement regime attached is incomplete.
4. **Check outcome variance before launching GRPO after SFT.** A clean SFT loss curve (`0.390`) can actively destroy the behavioural variance your RL stage needs to get a non-zero gradient.

Everything — code, frozen pre-registration, 24-entry decision log, 30 benchmark worlds, 80 verified traces, and the failed 8B adapter — is public:

- Paper: [malha.pdf](https://github.com/caiotheodoro/malha/blob/main/paper/malha.pdf)
- Code, pre-registration (`prereg-v1`), and decision log: [github.com/caiotheodoro/malha](https://github.com/caiotheodoro/malha)
- Hugging Face collection (worlds, traces, failed adapter): [huggingface.co/collections/caiotheodoro/malha](https://huggingface.co/collections/caiotheodoro/malha-6b071d26ff68721ad0fcabb4)
