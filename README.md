# malha

**A SPED-native RLVR environment for accounting agents.** The oracle is the
Brazilian government's own validation spec — the ECD and EFD-Contribuições
leiautes — and the score is expected loss priced in the fines the law actually
charges: Lei 8.218/1991, art. 12.

The name is the adversary. A company that *cai na malha fina* was caught by the
Receita Federal's cross-validation between a taxpayer's own digital filings.
`malha` turns that net into a training ground: generate a company's complete
fiscal year, inject known defects, and measure — in reais — what an agent's
audit is worth before the filing leaves the building.

## The claim, in one line

Double-entry bookkeeping is a self-verifying formalism, and Brazil publishes
both the artifact spec and the price of each defect. Accounting is therefore
the cheapest domain in the world to do RL with verifiable rewards — and nobody
has built the environment. We measure whether agents add anything on top of the
deterministic rule engine that the spec itself gives us for free, at prices a
reviewer cannot call invented.

## Status

Scaffold. `prereg-v1` is tagged: hypotheses, the primary endpoint, guards and
both outcome branches are committed before the experiment code that decides
them. Every number this repo ever publishes is a measured number; the tables
below name what is not yet measured instead of claiming it.

Measured at n=30 worlds, k=3 episodes, mixed defect draws over all 15
classes (`results/rollout_c2_h2_k3_30.json`; margins are paired bootstrap
over worlds, D016):

| Arm | Mean loss (BRL) | vs `gemini-hydrogen` |
|---|---|---|
| `flag_everything` (floor) | 28,110 | −15.8k CI [−21.7k, −10.5k] — separated |
| `file_as_is` | 24,360 | −12.0k CI [−17.9k, −6.8k] — separated |
| `gemini-hydrogen` | 12,331 | — |
| `malha_rules` (deterministic engine as an arm) | 9,140 | +3.2k CI [−1.5k, +8.3k] — **not separated** |

The pre-registered reading: capability confirmed against the floor and the
do-nothing baseline; superiority over the deterministic engine **not
established** — the honest-negative branch. The deepseek table (D021,
`results/rollout_c2_ds_k3_30_merged.json`) sharpens it: vs `malha_rules`
**+4.8k CI [+1.3k, +8.8k] — separated positive**. No agent arm beats the
deterministic engine; deepseek proves an agent can be decisively *worse*.

| Arm | Mean loss (BRL) | vs `malha_rules` | Failure mode |
|---|---|---|---|
| `malha_rules` | 9,140 | — | blind on judgment classes by design |
| `gemini-hydrogen` | 12,331 | +3.2k, CI crosses zero | deterministic per-class blindness `[X,X,X]` |
| `deepseek` (v4-pro) | 13,955 | **+4.8k CI [+1.3k, +8.8k] — worse, separated** | stochastic bimodal whiffs, precision never collapses |
| `gemini-flash` (n=5) | — | not separated | coin-flip whiff-or-solve variance |
| `gemini-pro` (partial) | — | — | over-flags, precision 0.3–0.5 |
| `qwen3-8b` base/SFT | ≈ file_as_is | — | degenerate investigation loops, never flags (D018/D020) |

C3 update (D020): free-tier SFT→GRPO on qwen3-8b is a measured dead end —
zero outcome variance across 4 seeds × k=4 regardless of init or
temperature; RL cannot start with nothing to reinforce. The pipeline is
green end-to-end on $0; the failure is in the model class at this scale.

### v2 / v2.1 update (`prereg-v2`, D033)

v2 adds a mandatory deterministic pre-pass, read-only SQLite index, fail-closed
hash-chained Trust Ledger, and a deterministic scanned-document + Tesseract OCR
layer (19 classes, locked seeds 501–530, 1,759 scored episodes in
`results/v2/analysis.json`). After fixing three v2.0 harness defects (D033:
`adjudicate_warning` schema mismatch, SQL `schema_text` column names, and
wiring real PNG pixels into `inspect_scan`), **both H1 and H3 separate
decisively across the complete 30-world × k=3 matrix** (neutral profile, R$250
FP rework, paired bootstrap over worlds):

| Arm | `clean` (BRL) | `mild_scan` (BRL) | `noisy_scan` (BRL) | Key paired contrast [95% CI] |
|---|---:|---:|---:|---|
| `malha_rules` | 15,719 | 15,719 | 15,719 | — |
| `ocr_rules` (Tesseract regex floor) | 6,241 | 7,991 | 11,070 | +77.4% degradation clean→noisy |
| `agent_v2_ledger+deepseek-flash` *(v2.0 pre-fix)* | 13,749 | 14,470 | 14,799 | H1 crosses 0 (+1,970 [−3,586, +7,461]) |
| **`agent_v2_fixed+deepseek-flash`** *(v2.1 text)* | **7,387** | **9,107** | **8,714** | **H1 SEPARATED: +8,332 [+4,116, +13,235]** |
| `agent_v2_fixed+glm-flash` *(v2.1 text ablation)* | — | — | 7,733 | Same-model text baseline for vision ablation |
| **`agent_v2_vlm+glm-flash`** *(v2.1 pixel vision)* | **5,699** | **6,447** | **5,986** | **H1 +10,020 [+5,106, +15,755]; H3 (noisy) +5,084 [+1,476, +9,531] vs `ocr_rules` (+5.0% noise degradation)** |

On `noisy_scan`, pixel vision (`agent_v2_vlm+glm-flash`) separates ahead of
`ocr_rules` on the 4 scan-substantive classes alone (**+2,532 [+9, +6,150]**)
and separates ahead of its own identical-weight text-only ablation
(`agent_v2_fixed+glm-flash`) on the 4 scan classes (**+2,163 [+157, +5,465]**),
doubling recall on both OCR-degraded classes (`scan_value_alteration` 28%→56%,
`scan_ineligible_credit_desc` 22%→44%). All unflattering v1 and v2.0 rows
remain in full in `results/v2/analysis.json` and `paper/malha.pdf`.

## What it is

One world generator produces a synthetic Brazilian company's full fiscal year:
source documents (NF-e XMLs textured on the public CGU corpus), the journal
and ledger, monthly balancetes, the **ECD** file itself, and the
**EFD-Contribuições** filing — plus a clean ground truth and seeded defective
variants drawn from a frozen 15-class taxonomy (`taxonomy.json`).

Three task modes share one world:

- **`auditoria`** (leads paper 1): flag what's wrong, citing record IDs.
- **`escrituracao`**: post the year from source documents; produce a valid ECD.
- **`retificacao`**: repair a defective filing set until the malha engine goes
  quiet.

The verifier is three-layered and none of it is a model:

1. **L1 layout** — field/format rules for the declared record subset
   (`data/spec/`), extracted from encodings of the official leiaute.
2. **L2 invariants** — double-entry, I150/I155 reconciliation, J100/J150 ties,
   bloco-9 control totals. Free reward; no oracle needed.
3. **L3 malha** — cross-filing consistency: ECD↔EFD documents, participant
   masters, apuração↔DRE reconciliation — the Receita's own logic, mapped
   rule-by-rule to legal citation.
4. **L4 oracle** — the injection log; the reward that makes this RLVR.

Findings are priced, not counted. Each defect class maps to its statutory
exposure — 5% of operation value (cap 1% of gross revenue) for omitted or
incorrect information, 0.5% of gross revenue for non-compliant presentation,
with the codified reductions — and each false positive pays rework. Severity
weights come from the penal code, not from judgment. The one parameter that is
a judgment call — the probability that a substantive defect triggers autuação —
is declared in `CONTRACTS.md` with three profiles and a mandatory sensitivity
table, never smuggled as fact.

## Why this is not another accounting benchmark

2026 produced a wave of them: FinBalance, APEX-Accounting, Ramp's
AccountingBench, CAB, closebench, LedgerGym, Ledgerline. All model the *books*.
None models the *regulatory filing* — a government-specified, cross-validated
artifact where correctness is defined by a national tax authority's own public
validation logic. None is Brazilian. None trains a model; all are eval-only.
And none prices outcomes in a currency a court would recognize. The
differentiation is recorded, with sources, in `docs/SURVEY.md` and
`docs/LINEAGE.md`.

The honest floor is also stated up front: if the deterministic `malha_rules`
engine — the L3 verifier run as an arm — beats every LLM on every priced
profile, the published result is *that*: a negative capability result with the
env and the metric as the contribution. The branch is written in
`PRE-REGISTRATION.md` before the race is run.

## Reproduce

```bash
uv sync --extra dev
uv run pytest                                        # the gate
uv run python scripts/extract_spec.py                # spec tables from vendored sources
uv run malha generate --seed 42 --out results/generated/seed42
uv run malha verify results/generated/seed42
uv run malha eval --arm file_as_is --seed 42         # floors, before any model exists
```

`make validate` is the exit condition: lint + tests + the privacy gate.

## Documentation

`CONTRACTS.md` is the frozen coordination contract: schemas, taxonomy, fine
table, split rules, ownership. `PRE-REGISTRATION.md` fixes the hypotheses and
decision rules. The rest of the spine lives in `docs/`: methodology,
ARCHITECTURE, METHOD, RUBRIC, SURVEY, DECISIONS, COVERAGE, LINEAGE,
REPRODUCTION, RED-TEAM, ETHICS, HANDOFF, and the card stubs.

## Compute model

Four 32 GB CPU VMs carry generation, verification, eval rollouts and data
pipelines. Training runs through Thinking Machines' **Tinker** API
(`inkling-2-mini`, LoRA SFT → RL against the verifier) — the VMs orchestrate,
they never train. A Qwen3 fallback path is pre-wired because the Tinker gate
is a named open question (`docs/HANDOFF.md`).

## What this repo does not claim

Private-company ECD files are not public; world texture is calibrated against
adjacent public sources (SICONFI MSC, CVM DFP, the CGU NF-e corpus) and the
transfer to real filings is **unmeasured** and named as such in
`docs/COVERAGE.md`. The validator checks a declared record subset — the
unchecked remainder is listed, not hidden.

Apache-2.0.
